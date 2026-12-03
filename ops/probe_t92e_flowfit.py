# -*- coding: utf-8 -*-
"""T-267i92e：量测周报流程条在顶栏的溢出情况 + 验证左移后不溢出。"""
import asyncio, base64, json, os, shutil, subprocess, sys, time, urllib.request

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'src'))
os.environ.setdefault('APP_SECRET', 'local-dev-secret-not-for-production')
from app.app import make_token   # noqa: E402

BASE = 'http://127.0.0.1:8100'
OPS = os.path.dirname(os.path.abspath(__file__))
CHROME = r"C:\Program Files\Google\Chrome\Application\chrome.exe"
PORT = 9441

import sqlite3
DB = os.path.join(os.path.dirname(OPS), 'src', 'app.db')
c = sqlite3.connect(DB)
row = c.execute("""SELECT m.account FROM org_appointments a JOIN team_members m ON m.id=a.member_id
                    WHERE a.role_key='center_clerk' LIMIT 1""").fetchone()
c.close()
ACC = row[0] if row else 'admin'
TOK = make_token(ACC)

MEASURE_JS = r"""
(function(){
  var top=document.querySelector('#pageWeekly .wk-top');
  var tf=document.getElementById('wkTopFlow');
  var sel=document.getElementById('wkTopSel');
  if(!top||!tf)return JSON.stringify({err:'no el'});
  var tb=top.getBoundingClientRect(), fb=tf.getBoundingClientRect();
  var sb=sel?sel.getBoundingClientRect():null;
  var chain=tf.querySelector('.wx-steps');
  var grp=tf.querySelector('.wkfgroup');
  var lab=tf.querySelector('.wkfgroup-lab');
  return JSON.stringify({
    viewW:window.innerWidth,
    topW:Math.round(tb.width), topRight:Math.round(tb.right),
    flowW:Math.round(fb.width), flowLeft:Math.round(fb.left), flowRight:Math.round(fb.right),
    overflowPx:Math.round(fb.right-tb.right),
    chainW:chain?Math.round(chain.getBoundingClientRect().width):null,
    grpW:grp?Math.round(grp.getBoundingClientRect().width):null,
    labW:lab?Math.round(lab.getBoundingClientRect().width):null,
    gapSelToFlow:sb?Math.round(fb.left-sb.right):null,
    selRight:sb?Math.round(sb.right):null,
    sepW:(tf.querySelector('.wx-step-sep')||{getBoundingClientRect:function(){return{width:0};}}).getBoundingClientRect().width,
    arrowW:(tf.querySelector('.wkfarrow')||{getBoundingClientRect:function(){return{width:0};}}).getBoundingClientRect().width
  });})()
"""


async def measure(send, tag):
    m = await send('Runtime.evaluate', {'expression': MEASURE_JS, 'returnByValue': True})
    print('%s %s' % (tag, m.get('result', {}).get('value')))
    return json.loads(m.get('result', {}).get('value') or '{}')


async def main():
    html = urllib.request.urlopen(BASE + '/', timeout=20).read().decode('utf-8')
    tmp = os.path.join(OPS, '.shots', 'i92e_real.html')
    open(tmp, 'w', encoding='utf-8').write(html)

    prof = os.path.join(os.environ.get('TEMP', '.'), 'cdp_i92e%d' % PORT)
    shutil.rmtree(prof, ignore_errors=True)
    subprocess.Popen([CHROME, '--headless=new', '--disable-gpu', '--no-first-run',
                      '--remote-debugging-port=%d' % PORT, '--user-data-dir=' + prof,
                      '--no-proxy-server', 'about:blank'],
                     stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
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
        await send('Network.setCookie', {'name': 'tk', 'value': TOK, 'domain': '127.0.0.1', 'path': '/'})
        # 1440 宽（常见笔记本）
        await send('Emulation.setDeviceMetricsOverride',
                   {'width': 1440, 'height': 900, 'deviceScaleFactor': 1, 'mobile': False})
        await send('Page.navigate', {'url': BASE + '/'})
        await asyncio.sleep(4.0)
        await send('Runtime.evaluate', {
            'expression': "(function(){if(typeof switchPage==='function'){switchPage('weekly');return 1;}"
                          "return 0;})()", 'returnByValue': True})
        await asyncio.sleep(4.0)
        r = await measure(send, '【1440宽】现状:')
        # 1920 宽（用户截图环境）
        await send('Emulation.setDeviceMetricsOverride',
                   {'width': 1920, 'height': 900, 'deviceScaleFactor': 1, 'mobile': False})
        await asyncio.sleep(1.2)
        await measure(send, '【1920宽】现状:')
        # 1280 宽
        await send('Emulation.setDeviceMetricsOverride',
                   {'width': 1280, 'height': 900, 'deviceScaleFactor': 1, 'mobile': False})
        await asyncio.sleep(1.2)
        await measure(send, '【1280宽】现状:')


asyncio.run(main())
