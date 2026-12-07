# -*- coding: utf-8 -*-
"""T-267i198 探针：事项人员下拉「点外部关闭」。

  ① 打开负责人下拉 → 点页面空白 → 关闭
  ② 打开负责人下拉 → 点参与人控件 → 负责人关、参与人开
  ③ 打开参与人下拉 → 按 Esc → 关闭
"""
import asyncio
import json
import os
import subprocess
import sys
import time
import urllib.request

PORT = 9957
CHROME = r"C:\Program Files\Google\Chrome\Application\chrome.exe"
BASE = 'http://127.0.0.1:8100'
OPS = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(os.path.dirname(OPS), 'src'))
os.environ.setdefault('APP_SECRET', 'local-dev-secret-not-for-production')
from app.app import make_token  # noqa: E402

PROFILE = os.path.join(os.environ.get('TEMP', '.'), 'cdp_i198_%d' % PORT)

JS = r'''
(async ()=>{
  var out=[];
  function ok(c,m,d){out.push({ok:!!c,msg:m,detail:d===undefined?null:d});}
  var sleep=function(ms){return new Promise(function(r){setTimeout(r,ms);});};
  var vis=function(id){var e=document.getElementById(id);return !!e&&!e.hidden;};
  try{
    window.__errs=[];
    window.addEventListener('error',function(e){window.__errs.push(String(e.message||e));});
    await sleep(1500);
    if(typeof switchPage==='function')switchPage('workbench');
    await sleep(800);
    var b=(ME.boards||[]).filter(function(x){return x.board_name==='\u8d39\u7528\u5de5\u4f5c\u4e8b\u9879';})[0]||(ME.boards||[])[0];
    if(b){curBoards=new Set([b.board_id]);curBoard=b.board_id;reload(1);await sleep(2400);}

    // ① 打开负责人 → 点空白
    document.getElementById('cardPersonInput').click();
    await sleep(400);
    ok(vis('cardPersonDrop'),'① 负责人下拉已打开',null);
    document.body.click();
    await sleep(300);
    ok(!vis('cardPersonDrop'),'①b 点空白后关闭',null);

    // ② 打开负责人 → 点参与人控件
    document.getElementById('cardPersonInput').click();
    await sleep(400);
    document.getElementById('cardCcInput').click();
    await sleep(400);
    ok(!vis('cardPersonDrop')&&vis('cardCcDrop'),'② 切换控件时先关前者再开后者',
       {person:vis('cardPersonDrop'),cc:vis('cardCcDrop')});

    // ③ Esc 关闭
    document.dispatchEvent(new KeyboardEvent('keydown',{key:'Escape',bubbles:true}));
    await sleep(300);
    ok(!vis('cardCcDrop'),'③ Esc 关闭',null);
    ok((window.__errs||[]).length===0,'④ 无 JS 报错',(window.__errs||[]).slice(0,3));
    return out;
  }catch(e){ok(false,'异常',String(e&&e.stack||e));return out;}
})()
'''


async def main():
    jwt = make_token('admin')
    import shutil
    shutil.rmtree(PROFILE, ignore_errors=True)
    proc = subprocess.Popen([CHROME, '--headless=new', '--disable-gpu', '--no-first-run',
                             '--remote-debugging-port=%d' % PORT, '--user-data-dir=' + PROFILE,
                             '--no-proxy-server', '--window-size=1440,980', 'about:blank'],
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
            await send('Runtime.enable')
            await send('Network.enable')
            await send('Emulation.setDeviceMetricsOverride',
                       {'width': 1440, 'height': 980, 'deviceScaleFactor': 1, 'mobile': False})
            await send('Network.setCacheDisabled', {'cacheDisabled': True})
            await send('Network.setCookie', {'name': 'tk', 'value': jwt, 'domain': '127.0.0.1',
                                             'path': '/', 'httpOnly': False, 'sameSite': 'Lax'})
            await send('Page.navigate', {'url': BASE + '/?v=%d' % int(time.time())})
            await asyncio.sleep(6)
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
                print('%-4s %s %s' % (mark, it['msg'], '' if it.get('detail') is None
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
