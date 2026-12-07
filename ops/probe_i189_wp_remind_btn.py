# -*- coding: utf-8 -*-
"""T-267i189 前端探针：事项详情「每周进展」当周条目的【催更】按钮。

账号维度：
  · chf（该板块负责人）→ 当周条目有 1 个【催更】，其他周没有
  · zqq（非板块负责人，既非管理员）→ 无【催更】
  · admin → 有【催更】（管理员特权）
只读：不点击按钮（点击会发通知）。
"""
import asyncio
import json
import os
import subprocess
import sys
import time
import urllib.request

PORT = 9757
CHROME = r"C:\Program Files\Google\Chrome\Application\chrome.exe"
BASE = 'http://127.0.0.1:8100'
OPS = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(os.path.dirname(OPS), 'src'))
os.environ.setdefault('APP_SECRET', 'local-dev-secret-not-for-production')
from app.app import make_token  # noqa: E402

CID = '1162069797001013445'

JS = r'''
(async ()=>{
  var out=[];
  function ok(c,m,d){out.push({ok:!!c,msg:m,detail:d===undefined?null:d});}
  var sleep=function(ms){return new Promise(function(r){setTimeout(r,ms);});};
  try{
    window.__errs=[];
    window.addEventListener('error',function(e){window.__errs.push(String(e.message||e));});
    await sleep(1200);
    await openDetail('__CID__');
    await sleep(2200);
    var cur=cpWeekOf();
    var btns=[].slice.call(document.querySelectorAll('#d_wp_list .wp-remind'));
    var curItem=[].slice.call(document.querySelectorAll('#d_wp_list .wp-item')).filter(function(it){
      var w=it.querySelector('.wp-week');return w&&(w.textContent||'').trim()===cur;})[0];
    var curHasBtn=!!(curItem&&curItem.querySelector('.wp-remind'));
    return {list:out,cur:cur,btnCount:btns.length,curHasBtn:curHasBtn,
            canRemind:!!WP_CAN_REMIND,errs:(window.__errs||[]).slice(0,3)};
  }catch(e){ok(false,'异常',String(e&&e.stack||e));return {list:out};}
})()
'''


async def run_as(acc, port, expect_btn):
    jwt = make_token(acc)
    profile = os.path.join(os.environ.get('TEMP', '.'), 'cdp_i189_%s_%d' % (acc, port))
    import shutil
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
            await send('Runtime.enable')
            await send('Network.enable')
            await send('Network.setCacheDisabled', {'cacheDisabled': True})
            await send('Network.setCookie', {'name': 'tk', 'value': jwt, 'domain': '127.0.0.1',
                                             'path': '/', 'httpOnly': False, 'sameSite': 'Lax'})
            await send('Page.navigate', {'url': BASE + '/?v=%d' % int(time.time())})
            await asyncio.sleep(5)
            r = await send('Runtime.evaluate',
                           {'expression': '(async()=>JSON.stringify(await (' + JS.replace('__CID__', CID) + ')))()',
                            'returnByValue': True, 'awaitPromise': True})
            raw_v = r.get('result', {}).get('value')
            return json.loads(raw_v) if raw_v else {}
    finally:
        try:
            subprocess.run(['taskkill', '/PID', str(proc.pid), '/F'], capture_output=True, text=True)
        except Exception:
            pass
        time.sleep(0.4)
        shutil.rmtree(profile, ignore_errors=True)


async def main():
    fails = 0
    for acc, expect in (('chf', True), ('zqq', False), ('admin', True)):
        d = await run_as(acc, PORT, expect)
        cnt = d.get('btnCount')
        cur = d.get('cur')
        has = d.get('curHasBtn')
        can = d.get('canRemind')
        cond = (bool(has) == expect) and (cnt == (1 if expect else 0)) and not (d.get('errs') or [])
        print('  %-5s canRemind=%-5s 当周=%s 当周有按钮=%-5s 按钮总数=%s → %s'
              % (acc, can, cur, has, cnt, 'PASS' if cond else 'FAIL'))
        if not cond:
            fails += 1
            print('    detail:', json.dumps(d, ensure_ascii=False)[:300])
    print('---- %d/3' % (3 - fails))
    return fails


sys.exit(0 if asyncio.run(main()) == 0 else 1)
