# -*- coding: utf-8 -*-
"""T-267i157 探针：组员（level=1）在【周报集成】卡必须看到【我】行并可拉取。

用户反馈「我消失了」：组员登录周报工作台，集成卡按钮在、人员行没有 → 无法勾选【我】拉取。
本探针以黄玉梅(hym，费用组组员、板块负责人)登录真实页面验证：
  ① 集成卡渲染【我】行（无下级时仅 1 行）
  ② 行内含「我」+ 角色「组员」，复选框可勾选
  ③ 勾选后 asmSel.__me__ = true
  ④ 点【集成】→ 拉取到本人负责板块的事项（WK.rows 非空、来源含本人）
  ⑤ 全程无 JS 报错

收尾（HANDOFF §3.7）：结束浏览器、删除临时 profile；token 仅内存使用不落盘。
"""
import asyncio
import json
import os
import subprocess
import sys
import time
import urllib.request

PORT = 9497
CHROME = r"C:\Program Files\Google\Chrome\Application\chrome.exe"
BASE = 'http://127.0.0.1:8100'
OPS = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(os.path.dirname(OPS), 'src'))
os.environ.setdefault('APP_SECRET', 'local-dev-secret-not-for-production')
from app.app import make_token  # noqa: E402

PROFILE = os.path.join(os.environ.get('TEMP', '.'), 'cdp_i157_%d' % PORT)

JS = r'''
(async ()=>{
  var out=[];
  function ok(c,m,d){out.push({ok:!!c,msg:m,detail:d===undefined?null:d});}
  var sleep=function(ms){return new Promise(function(r){setTimeout(r,ms);});};
  try{
    window.__errs=[];
    window.addEventListener('error',function(e){window.__errs.push(String(e.message||e));});
    if(typeof ME==='undefined'||!ME||!ME.username){ok(false,'登录态未就绪');return out;}
    ok(ME.username==='hym'||ME.user==='hym','① 以组员 hym 登录',{u:ME.username||ME.user});
    await openWeekly();
    await sleep(3500);
    var brief=document.getElementById('wkChildrenBrief');
    ok(!!brief,'② 集成卡容器存在');
    var rows=brief?brief.querySelectorAll('.wk-child'):[];
    ok(rows.length===1,'③ 组员渲染【我】行（无下级=仅 1 行）',{rows:rows.length});
    var first=rows[0];
    var txt=first?first.textContent:'' ;
    ok(first&&txt.indexOf('\u6211')>=0,'④ 行内含「我」',{txt:txt.slice(0,60)});
    ok(first&&txt.indexOf('\u7ec4\u5458')>=0,'⑤ 角色徽标=组员',{txt:txt.slice(0,60)});
    var cb=first?first.querySelector('input[type=checkbox]'):null;
    ok(!!cb&&!cb.disabled,'⑥ 复选框可勾选',{exists:!!cb,disabled:cb?cb.disabled:null});
    if(cb){cb.checked=true;cb.dispatchEvent(new Event('change'));}
    ok(!!(WK.asmSel&&WK.asmSel['__me__']),'⑦ 勾选【我】写入 asmSel',WK.asmSel);
    if(typeof wkIntegrate==='function'){wkIntegrate();}
    await sleep(3000);
    var rs=(WK.rows||[]);
    var mine=rs.filter(function(x){return String(x.src_name||'').indexOf('\u9ec4\u7389\u6885')>=0;});
    ok(rs.length>0,'⑧ 点【集成】拉到本人负责板块的事项',{rows:rs.length,sample:(rs[0]||{}).board});
    ok(mine.length>0,'⑨ 拉取行来源=本人',{mine:mine.length});
    var errs=window.__errs||[];
    ok(errs.length===0,'⑩ 全程无 JS 报错',errs.slice(0,3));
    return out;
  }catch(e){ok(false,'探针异常',String(e&&e.stack||e));return out;}
})()
'''


async def main():
    jwt = make_token('hym')
    import shutil
    shutil.rmtree(PROFILE, ignore_errors=True)
    proc = subprocess.Popen([CHROME, '--headless=new', '--disable-gpu', '--no-first-run',
                             '--remote-debugging-port=%d' % PORT, '--user-data-dir=' + PROFILE,
                             '--no-proxy-server', 'about:blank'],
                            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    try:
        for _ in range(60):
            try:
                urllib.request.urlopen('http://127.0.0.1:%d/json/version' % PORT, timeout=2)
                break
            except Exception:
                time.sleep(0.5)
        import websockets
        t = json.loads(urllib.request.urlopen('http://127.0.0.1:%d/json' % PORT, timeout=5).read())
        ws = [x['webSocketDebuggerUrl'] for x in t if x.get('type') == 'page'][0]
        async with websockets.connect(ws, max_size=40 * 1024 * 1024) as w:
            i = 0

            async def send(m, p=None):
                nonlocal i
                i += 1
                await w.send(json.dumps({'id': i, 'method': m, 'params': p or {}}))
                while True:
                    msg = json.loads(await w.recv())
                    if msg.get('id') == i:
                        return msg.get('result', {})

            await send('Page.enable')
            await send('Network.enable')
            await send('Emulation.setDeviceMetricsOverride', {'width': 1600, 'height': 1000,
                                                             'deviceScaleFactor': 1, 'mobile': False})
            await send('Network.setCookie', {'name': 'tk', 'value': jwt, 'domain': '127.0.0.1',
                                             'path': '/', 'httpOnly': False, 'sameSite': 'Lax'})
            await send('Page.navigate', {'url': BASE + '/'})
            await asyncio.sleep(4.5)
            r = await send('Runtime.evaluate',
                           {'expression': '(async()=>JSON.stringify(await (' + JS + ')))()',
                            'returnByValue': True, 'awaitPromise': True})
            raw_v = r.get('result', {}).get('value')
            if raw_v is None:
                print('PROBE ERROR:', json.dumps(r, ensure_ascii=False)[:900])
                return
            res = json.loads(raw_v)
            fails = 0
            for it in res:
                mark = 'PASS' if it['ok'] else 'FAIL'
                if not it['ok']:
                    fails += 1
                print('%-4s %s %s' % (mark, it['msg'], '' if it['detail'] is None
                                      else ('| ' + json.dumps(it['detail'], ensure_ascii=False))))
            print('---- %d/%d 通过' % (len(res) - fails, len(res)))
    finally:
        try:
            subprocess.run(['taskkill', '/PID', str(proc.pid), '/F'], capture_output=True, text=True)
        except Exception:
            pass
        time.sleep(0.5)
        import shutil as sh
        sh.rmtree(PROFILE, ignore_errors=True)
        print('登录态已清理（浏览器关闭 + profile 删除）')


asyncio.run(main())
