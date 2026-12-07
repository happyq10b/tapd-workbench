# -*- coding: utf-8 -*-
"""T-267i196-b：真实鼠标悬停验证「事项 ⋯」菜单的二级子菜单不越界（1200 视口）。"""
import asyncio
import json
import os
import subprocess
import sys
import time
import urllib.request

PORT = 9907
CHROME = r"C:\Program Files\Google\Chrome\Application\chrome.exe"
BASE = 'http://127.0.0.1:8100'
OPS = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(os.path.dirname(OPS), 'src'))
os.environ.setdefault('APP_SECRET', 'local-dev-secret-not-for-production')
from app.app import make_token  # noqa: E402

PROFILE = os.path.join(os.environ.get('TEMP', '.'), 'cdp_i196b_%d' % PORT)


async def main():
    jwt = make_token('admin')
    import shutil
    shutil.rmtree(PROFILE, ignore_errors=True)
    proc = subprocess.Popen([CHROME, '--headless=new', '--disable-gpu', '--no-first-run',
                             '--remote-debugging-port=%d' % PORT, '--user-data-dir=' + PROFILE,
                             '--no-proxy-server', '--window-size=1200,900', 'about:blank'],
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
                       {'width': 1200, 'height': 900, 'deviceScaleFactor': 1, 'mobile': False})
            await send('Network.setCacheDisabled', {'cacheDisabled': True})
            await send('Network.setCookie', {'name': 'tk', 'value': jwt, 'domain': '127.0.0.1',
                                             'path': '/', 'httpOnly': False, 'sameSite': 'Lax'})
            await send('Page.navigate', {'url': BASE + '/?v=%d' % int(time.time())})
            await asyncio.sleep(6)
            await send('Runtime.evaluate', {'expression': "switchPage('workbench')"})
            await asyncio.sleep(0.8)
            # 打开事项栏菜单
            await send('Runtime.evaluate', {'expression': "document.getElementById('cardOpsBtn').click()"})
            await asyncio.sleep(0.5)
            r = await send('Runtime.evaluate', {'expression': '''(()=>{
  var m=document.getElementById('rowOpsMenu');
  var hs=m?m.querySelector('.row-ops-item.has-sub'):null;
  if(!hs)return JSON.stringify(null);
  var b=hs.getBoundingClientRect();
  var btn=document.getElementById('cardOpsBtn').getBoundingClientRect();
  return JSON.stringify({x:Math.round(b.left+b.width/2),y:Math.round(b.top+b.height/2),
    left:Math.round(b.left),right:Math.round(b.right),menuLeft:Math.round(m.getBoundingClientRect().left),
    menuRight:Math.round(m.getBoundingClientRect().right),btnRight:Math.round(btn.right),viewport:window.innerWidth});
})()''', 'returnByValue': True})
            info = json.loads(r['result']['value'])
            print('主菜单:', json.dumps(info, ensure_ascii=False))
            # 真实 hover 到「启用勾选」
            await send('Input.dispatchMouseEvent', {'type': 'mouseMoved', 'x': info['x'], 'y': info['y'], 'button': 'none'})
            await asyncio.sleep(0.5)
            r2 = await send('Runtime.evaluate', {'expression': '''(()=>{
  var sub=document.querySelector('#rowOpsMenu .row-ops-sub');
  var m=document.getElementById('rowOpsMenu');
  if(!sub)return JSON.stringify({sub:null});
  var b=sub.getBoundingClientRect();
  var mb=m?m.getBoundingClientRect():{left:0};
  return JSON.stringify({display:getComputedStyle(sub).display,left:Math.round(b.left),right:Math.round(b.right),
    width:Math.round(b.width),viewport:window.innerWidth,menuClass:m?m.className:null,
    menuLeft:Math.round(mb.left)});
})()''', 'returnByValue': True})
            st = json.loads(r2['result']['value'])
            print('二级菜单:', json.dumps(st, ensure_ascii=False))
            fails = 0
            ok_main = abs(info['menuRight'] - info['btnRight']) <= 8 and info['menuRight'] <= info['viewport'] - 4
            print(('PASS ' if ok_main else 'FAIL ') + '主菜单贴住按钮右缘且不越界 (menu=%d btn=%d viewport=%d)'
                  % (info['menuRight'], info['btnRight'], info['viewport']))
            fails += 0 if ok_main else 1
            ok_sub = (st.get('display') == 'block' and st.get('right', 9999) <= st.get('menuLeft', 0) + 8
                      and st.get('left', -1) >= 0)
            print(('PASS ' if ok_sub else 'FAIL ') + '二级子菜单向左弹出且完整（display=%s left=%s right=%s menuLeft=%s）'
                  % (st.get('display'), st.get('left'), st.get('right'), st.get('menuLeft')))
            fails += 0 if ok_sub else 1
            print('---- %d/2' % (2 - fails))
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
