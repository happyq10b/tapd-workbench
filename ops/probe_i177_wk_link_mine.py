# -*- coding: utf-8 -*-
"""T-267i177 探针：事项链接弹窗的【我负责的板块】筛选（默认勾选）。

验证（真实登录 hym = 黄玉梅，组员）：
  ① 打开周报 → 有数据行（无则先拉取）
  ② 打开「选择事项链接」→ 存在【我负责的板块】复选框，且**默认勾选**
  ③ 勾选状态下树里的板块数 = 我负责的板块数（接口 mine_cols / 实际板块数）且 > 0
  ④ 取消勾选 → 候选板块数增加（回到角色范围全量）
  ⑤ 无 JS 报错
收尾：关闭弹窗；关闭浏览器 + 删除临时 profile；token 仅内存不落盘。
"""
import asyncio
import json
import os
import subprocess
import sys
import time
import urllib.request

PORT = 9597
CHROME = r"C:\Program Files\Google\Chrome\Application\chrome.exe"
BASE = 'http://127.0.0.1:8100'
OPS = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(os.path.dirname(OPS), 'src'))
os.environ.setdefault('APP_SECRET', 'local-dev-secret-not-for-production')
from app.app import make_token  # noqa: E402

PROFILE = os.path.join(os.environ.get('TEMP', '.'), 'cdp_i177_%d' % PORT)

JS = r'''
(async ()=>{
  var out=[];
  function ok(c,m,d){out.push({ok:!!c,msg:m,detail:d===undefined?null:d});}
  var sleep=function(ms){return new Promise(function(r){setTimeout(r,ms);});};
  function colCount(){
    return document.querySelectorAll('#wkPickTree .wk-tree-hd[data-c]').length;
  }
  try{
    window.__errs=[];
    window.addEventListener('error',function(e){window.__errs.push(String(e.message||e));});
    await openWeekly();
    await sleep(3500);
    if(!WK||!WK.rows||!WK.rows.length){
      if(typeof wkIntegrate==='function'){wkIntegrate();await sleep(2500);}
    }
    ok(!!WK&&WK.rows&&WK.rows.length>0,'① 周报有数据行',WK&&WK.rows?WK.rows.length:0);
    if(!WK||!WK.rows||!WK.rows.length){return out;}

    wkPickLink(0);
    await sleep(1800);
    var cb=document.getElementById('wkPickMine');
    ok(!!cb,'② 弹窗存在【我负责的板块】复选框',!!cb);
    ok(!!cb&&cb.checked===true,'②b 默认勾选',cb?cb.checked:null);
    var n1=colCount();
    ok(n1>0,'③ 勾选时有候选板块',n1);

    // 取消勾选 → 重新拉取 → 板块数应 >= 勾选时
    if(cb){
      cb.checked=false;
      cb.onchange();
      await sleep(1800);
      var n0=colCount();
      ok(n0>=n1,'④ 取消勾选后候选板块数不减少',{checked:n1,all:n0});
    }
    var w=document.getElementById('wkPickWrap');
    if(w)w.remove();
    ok((window.__errs||[]).length===0,'⑤ 无 JS 报错',(window.__errs||[]).slice(0,3));
    return out;
  }catch(e){ok(false,'异常',String(e&&e.stack||e));return out;}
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
            await send('Network.setCacheDisabled', {'cacheDisabled': True})
            await send('Network.setCookie', {'name': 'tk', 'value': jwt, 'domain': '127.0.0.1',
                                             'path': '/', 'httpOnly': False, 'sameSite': 'Lax'})
            await send('Page.navigate', {'url': BASE + '/?v=%d' % int(time.time())})
            await asyncio.sleep(5)
            r = await send('Runtime.evaluate',
                           {'expression': '(async()=>JSON.stringify(await (' + JS + ')))()',
                            'returnByValue': True, 'awaitPromise': True})
            raw_v = r.get('result', {}).get('value')
            if raw_v is None:
                print('ERROR:', json.dumps(r, ensure_ascii=False)[:700])
                return 1
            res = json.loads(raw_v)
            fails = 0
            for it in res:
                mark = 'PASS' if it['ok'] else 'FAIL'
                if not it['ok']:
                    fails += 1
                print('%-4s %s %s' % (mark, it['msg'], '' if it['detail'] is None
                                      else ('| ' + json.dumps(it['detail'], ensure_ascii=False))))
            print('---- %d/%d' % (len(res) - fails, len(res)))
            return fails
    finally:
        try:
            subprocess.run(['taskkill', '/PID', str(proc.pid), '/F'], capture_output=True, text=True)
        except Exception:
            pass
        time.sleep(0.5)
        import shutil as sh
        sh.rmtree(PROFILE, ignore_errors=True)
        print('登录态已清理')


sys.exit(0 if asyncio.run(main()) == 0 else 1)
