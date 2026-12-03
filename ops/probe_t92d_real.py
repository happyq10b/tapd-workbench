# -*- coding: utf-8 -*-
"""T-267i92d：真实页面端到端验证 —— 「后续流程」三环节是否真的显示。

走真实服务端页面 + 真实 cookie 鉴权 + 真实 /api/weekly/flow，
不做任何 DOM mock（用户报的问题正是「真实页面不显示」）。
"""
import asyncio, base64, json, os, shutil, subprocess, sys, time, urllib.request

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'src'))
os.environ.setdefault('APP_SECRET', 'local-dev-secret-not-for-production')
from app.app import make_token   # noqa: E402

BASE = 'http://127.0.0.1:8100'
OPS = os.path.dirname(os.path.abspath(__file__))
CHROME = r"C:\Program Files\Google\Chrome\Application\chrome.exe"
PORT = 9437
WEEK = '2026年第48周'

# 找中心文书账号（该角色才有 can_edit，最能体现三环节）
import sqlite3
DB = os.path.join(os.path.dirname(OPS), 'src', 'app.db')
c = sqlite3.connect(DB)
row = c.execute("""SELECT m.account FROM org_appointments a JOIN team_members m ON m.id=a.member_id
                    WHERE a.role_key='center_clerk' LIMIT 1""").fetchone()
c.close()
ACC = row[0] if row else 'admin'
TOK = make_token(ACC)
print('用账号：%s' % ACC)

COOKIE = 'tk=' + TOK


async def main():
    html = urllib.request.urlopen(BASE + '/', timeout=20).read().decode('utf-8')
    tmp = os.path.join(OPS, '.shots', 'i92d_real.html')
    open(tmp, 'w', encoding='utf-8').write(html)

    prof = os.path.join(os.environ.get('TEMP', '.'), 'cdp_i92d%d' % PORT)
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
        await send('Network.setCookie', {'name': 'tk', 'value': TOK, 'domain': '127.0.0.1',
                                         'path': '/'})
        await send('Emulation.setDeviceMetricsOverride',
                   {'width': 1500, 'height': 900, 'deviceScaleFactor': 1, 'mobile': False})
        await send('Page.navigate', {'url': BASE + '/'})
        await asyncio.sleep(4.0)
        # 切到周报工作台
        await send('Runtime.evaluate', {
            'expression': "(function(){if(typeof switchPage==='function'){switchPage('weekly');return 'switched';}"
                          "var b=[].slice.call(document.querySelectorAll('button,a')).find(function(x){return /周报/.test(x.textContent);});"
                          "if(b){b.click();return 'clicked';}return 'none';})()", 'returnByValue': True})
        await asyncio.sleep(4.0)
        m = await send('Runtime.evaluate', {
            'expression': """(function(){
              var tf=document.getElementById('wkTopFlow');
              if(!tf)return JSON.stringify({err:'no wkTopFlow'});
              var steps=tf.querySelectorAll('.wkfstep');
              var lab=tf.querySelector('.wkfgroup-lab');
              var flow=window.WK&&window.WK.flow;
              return JSON.stringify({
                flowBarHtmlLen:tf.innerHTML.length,
                wkfSteps:steps.length,
                groupLab:lab?lab.textContent:null,
                arrows:tf.querySelectorAll('.wkfarrow').length,
                flowApiSteps:(flow&&flow.steps)?flow.steps.length:null,
                canEdit:flow?flow.can_edit:null,
                stepTexts:[].slice.call(steps).map(function(s){return s.textContent.trim();}),
                chainNodes:tf.querySelectorAll('.wx-step').length
              });})()""", 'returnByValue': True})
        print('真实页面量测:', m.get('result', {}).get('value'))
        # 截图
        box = await send('Runtime.evaluate', {
            'expression': "(function(){var h=document.getElementById('wkTopFlow');if(!h)return null;"
                          "var b=h.getBoundingClientRect();"
                          "return JSON.stringify({x:Math.max(0,b.left-14),y:Math.max(0,b.top-20),"
                          "w:Math.min(1470,b.width+28),h:b.height+40});})()", 'returnByValue': True})
        clip = json.loads(box.get('result', {}).get('value') or '{}')
        if clip and clip.get('h', 0) > 10:
            sh = await send('Page.captureScreenshot', {'format': 'png', 'captureBeyondViewport': True,
                                                       'clip': {'x': clip['x'], 'y': clip['y'],
                                                                'width': clip['w'], 'height': clip['h'],
                                                                'scale': 1}})
            out = os.path.join(OPS, '.shots', 'i92d_real.png')
            open(out, 'wb').write(base64.b64decode(sh['data']))
            print('shot:', out)
            # 整条顶栏截图（看流程条与卡片右边缘的余量）
            top = await send('Runtime.evaluate', {
                'expression': "(function(){var t=document.querySelector('#pageWeekly .wk-top');if(!t)return null;"
                              "var b=t.getBoundingClientRect();"
                              "return JSON.stringify({x:Math.max(0,b.left-6),y:Math.max(0,b.top-8),"
                              "w:Math.min(1910,b.width+12),h:b.height+16});})()", 'returnByValue': True})
            # 编辑头（退出编辑 + 勾选按钮）
            ed = await send('Runtime.evaluate', {
                'expression': "(function(){var e=document.getElementById('wkFillSec');if(!e)return null;"
                              "var h=e.querySelector('h4');if(!h)return null;"
                              "var b=h.getBoundingClientRect();"
                              "return JSON.stringify({x:Math.max(0,b.left-14),y:Math.max(0,b.top-12),"
                              "w:Math.min(1400,b.width+560),h:b.height+24});})()", 'returnByValue': True})
            ec = json.loads(ed.get('result', {}).get('value') or '{}')
            if ec and ec.get('h', 0) > 10:
                she = await send('Page.captureScreenshot', {'format': 'png', 'captureBeyondViewport': True,
                                                            'clip': {'x': ec['x'], 'y': ec['y'],
                                                                     'width': ec['w'], 'height': ec['h'],
                                                                     'scale': 1}})
                out3 = os.path.join(OPS, '.shots', 'i94_edit.png')
                open(out3, 'wb').write(base64.b64decode(she['data']))
                print('shot3:', out3)
            tc = json.loads(top.get('result', {}).get('value') or '{}')
            if tc:
                sh2 = await send('Page.captureScreenshot', {'format': 'png', 'captureBeyondViewport': True,
                                                            'clip': {'x': tc['x'], 'y': tc['y'],
                                                                     'width': tc['w'], 'height': tc['h'],
                                                                     'scale': 1}})
                out2 = os.path.join(OPS, '.shots', 'i92e_top.png')
                open(out2, 'wb').write(base64.b64decode(sh2['data']))
                print('shot2:', out2)
        else:
            print('（流程条区域高度异常，跳过截图）', clip)


asyncio.run(main())
