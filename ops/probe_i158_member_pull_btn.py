# -*- coding: utf-8 -*-
"""T-267i158 探针：组员界面【我】固定勾选（不显示）+ 集成按钮改【拉取】。

用户口径（2026-12-04）：
  · 组员界面没必要点「我」和「集成」——【我】背后固定勾选、不可取消，外部不显示；
  · 组员按钮：【拉取】/ 追加 / 剔除（原「集成」改名「拉取」）；
  · 仅限组员界面，组长及以上保持勾选行 + 集成/追加/剔除。

验证（真实登录）：
  A. 组员 hym：无勾选行、按钮=拉取/追加/剔除、点【拉取】拉到本人板块事项、_wkIntSel().hasMe=true
  B. 组长 wtt：有【我】行、按钮=集成/追加/剔除
  C. 两侧均无 JS 报错

收尾（HANDOFF §3.7）：关闭浏览器 + 删临时 profile；token 仅内存不落盘。
"""
import asyncio
import json
import os
import subprocess
import sys
import time
import urllib.request

PORT = 9498
CHROME = r"C:\Program Files\Google\Chrome\Application\chrome.exe"
BASE = 'http://127.0.0.1:8100'
OPS = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(os.path.dirname(OPS), 'src'))
os.environ.setdefault('APP_SECRET', 'local-dev-secret-not-for-production')
from app.app import make_token  # noqa: E402

JS_MEMBER = r'''
(async ()=>{
  var out=[];
  function ok(c,m,d){out.push({ok:!!c,msg:m,detail:d===undefined?null:d});}
  var sleep=function(ms){return new Promise(function(r){setTimeout(r,ms);});};
  try{
    window.__errs=[];
    window.addEventListener('error',function(e){window.__errs.push(String(e.message||e));});
    if(typeof ME==='undefined'||!ME||!ME.username){ok(false,'登录态未就绪');return out;}
    await openWeekly();
    await sleep(3500);
    ok(WK.info&&WK.info.ctx&&WK.info.ctx.level===1,'① 组员视角 level=1',WK.info&&WK.info.ctx&&WK.info.ctx.level);
    var brief=document.getElementById('wkChildrenBrief');
    ok(brief&&brief.querySelectorAll('.wk-child').length===0,'② 组员界面不显示【我】勾选行',
       brief?brief.querySelectorAll('.wk-child').length:null);
    var sec=document.getElementById('wkAsmSec');
    var btns=sec?[].slice.call(sec.querySelectorAll('button')).map(function(b){return b.textContent.trim();}):[];
    ok(btns.indexOf('\u62c9\u53d6')>=0,'③ 按钮含【拉取】',btns);
    ok(btns.indexOf('\u96c6\u6210')<0,'④ 组员界面不再出现【集成】',btns);
    ok(btns.indexOf('\u8ffd\u52a0')>=0&&btns.indexOf('\u5254\u9664')>=0,'⑤ 追加/剔除保留',btns);
    ok(_wkIntSel().hasMe===true,'⑥ 【我】背后固定勾选（hasMe=true）',_wkIntSel());
    var pullBtn=sec?[].slice.call(sec.querySelectorAll('button')).find(function(b){return b.textContent.trim()==='\u62c9\u53d6';}):null;
    if(pullBtn)pullBtn.click();
    await sleep(3000);
    var rs=(WK.rows||[]);
    ok(rs.length>0,'⑦ 点【拉取】拉到本人负责板块的事项',{rows:rs.length,sample:(rs[0]||{}).board});
    ok(rs.filter(function(x){return String(x.src_name||'').indexOf('\u9ec4\u7389\u6885')>=0;}).length>0,
       '⑧ 拉取行来源=本人',{mine:rs.length});
    ok((window.__errs||[]).length===0,'⑨ 组员界面无 JS 报错',(window.__errs||[]).slice(0,3));
    return out;
  }catch(e){ok(false,'探针异常',String(e&&e.stack||e));return out;}
})()
'''

JS_LEADER = r'''
(async ()=>{
  var out=[];
  function ok(c,m,d){out.push({ok:!!c,msg:m,detail:d===undefined?null:d});}
  var sleep=function(ms){return new Promise(function(r){setTimeout(r,ms);});};
  try{
    window.__errs=[];
    window.addEventListener('error',function(e){window.__errs.push(String(e.message||e));});
    if(typeof ME==='undefined'||!ME||!ME.username){ok(false,'登录态未就绪');return out;}
    await openWeekly();
    await sleep(3500);
    ok(WK.info&&WK.info.ctx&&WK.info.ctx.level>=2,'① 组长视角 level>=2',WK.info&&WK.info.ctx&&WK.info.ctx.level);
    var brief=document.getElementById('wkChildrenBrief');
    var rows=brief?brief.querySelectorAll('.wk-child'):[];
    ok(rows.length>=1,'② 组长界面保留人员行（含【我】）',{rows:rows.length});
    ok(rows.length&&rows[0].textContent.indexOf('\u6211')>=0,'③ 第一行=我',rows.length?rows[0].textContent.slice(0,40):'');
    var sec=document.getElementById('wkAsmSec');
    var btns=sec?[].slice.call(sec.querySelectorAll('button')).map(function(b){return b.textContent.trim();}):[];
    ok(btns.indexOf('\u96c6\u6210')>=0,'④ 组长界面仍为【集成】',btns);
    ok(btns.indexOf('\u62c9\u53d6')<0,'⑤ 组长界面不出现【拉取】',btns);
    ok((window.__errs||[]).length===0,'⑥ 组长界面无 JS 报错',(window.__errs||[]).slice(0,3));
    return out;
  }catch(e){ok(false,'探针异常',String(e&&e.stack||e));return out;}
})()
'''


async def run_as(acc, js, port):
    jwt = make_token(acc)
    import shutil
    profile = os.path.join(os.environ.get('TEMP', '.'), 'cdp_i158_%s_%d' % (acc, port))
    shutil.rmtree(profile, ignore_errors=True)
    proc = subprocess.Popen([CHROME, '--headless=new', '--disable-gpu', '--no-first-run',
                             '--remote-debugging-port=%d' % port, '--user-data-dir=' + profile,
                             '--no-proxy-server', 'about:blank'],
                            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    try:
        for _ in range(60):
            try:
                urllib.request.urlopen('http://127.0.0.1:%d/json/version' % port, timeout=2)
                break
            except Exception:
                time.sleep(0.5)
        import websockets
        t = json.loads(urllib.request.urlopen('http://127.0.0.1:%d/json' % port, timeout=5).read())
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
                           {'expression': '(async()=>JSON.stringify(await (' + js + ')))()',
                            'returnByValue': True, 'awaitPromise': True})
            raw_v = r.get('result', {}).get('value')
            if raw_v is None:
                print('PROBE ERROR:', json.dumps(r, ensure_ascii=False)[:900])
                return 1
            res = json.loads(raw_v)
            fails = 0
            for it in res:
                mark = 'PASS' if it['ok'] else 'FAIL'
                if not it['ok']:
                    fails += 1
                print('%-4s %s %s' % (mark, it['msg'], '' if it['detail'] is None
                                      else ('| ' + json.dumps(it['detail'], ensure_ascii=False))))
            print('---- %s: %d/%d 通过' % (acc, len(res) - fails, len(res)))
            return fails
    finally:
        try:
            subprocess.run(['taskkill', '/PID', str(proc.pid), '/F'], capture_output=True, text=True)
        except Exception:
            pass
        time.sleep(0.5)
        import shutil as sh
        sh.rmtree(profile, ignore_errors=True)


async def main():
    print('== A. 组员 hym ==')
    f1 = await run_as('hym', JS_MEMBER, PORT)
    print('\n== B. 组长 lsy（仅组长任命，避免多角色默认切组员） ==')
    f2 = await run_as('lsy', JS_LEADER, PORT + 1)
    print('\n登录态已清理（两个浏览器均关闭 + profile 删除）')
    return f1 + f2


sys.exit(0 if asyncio.run(main()) == 0 else 1)
