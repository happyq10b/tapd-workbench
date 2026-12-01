# -*- coding: utf-8 -*-
"""T-267g2 探针：@ 候选下拉——滚轮翻列表不收起、容器滚动重新锚定、点击选人不受影响。"""
import asyncio, json, os, shutil, subprocess, sys, time, urllib.request

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), '..', 'src')))
os.environ.setdefault('APP_SECRET', 'local-dev-secret-not-for-production')
from app.app import make_token  # noqa: E402

CHROME = r"C:\Program Files\Google\Chrome\Application\chrome.exe"
PORT = 9399
BASE = 'http://127.0.0.1:8100'
TK = make_token('zwt')
P = []


def ok(c, m, d=''):
    P.append(bool(c))
    print(('PASS ' if c else 'FAIL ') + m + ((' | ' + str(d)[:180]) if d else ''), flush=True)


async def main():
    profile = os.path.join(os.environ.get('TEMP', '.'), 'cdp_profile_d%d' % PORT)
    shutil.rmtree(profile, ignore_errors=True)
    subprocess.Popen([CHROME, '--headless=new', '--disable-gpu', '--no-first-run',
                      '--remote-debugging-port=%d' % PORT, '--user-data-dir=' + profile, 'about:blank'],
                     stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    for _ in range(60):
        try:
            urllib.request.urlopen('http://127.0.0.1:%d/json/version' % PORT, timeout=2); break
        except Exception:
            time.sleep(0.5)
    import websockets
    t = json.loads(urllib.request.urlopen('http://127.0.0.1:%d/json' % PORT, timeout=5).read())
    wsu = [x['webSocketDebuggerUrl'] for x in t if x.get('type') == 'page'][0]
    try:
        async with websockets.connect(wsu, max_size=30 * 1024 * 1024) as ws:
            i = 0

            async def send(m, p=None):
                nonlocal i; i += 1; mid = i
                await ws.send(json.dumps({'id': mid, 'method': m, 'params': p or {}}))
                while True:
                    msg = json.loads(await asyncio.wait_for(ws.recv(), timeout=15))
                    if msg.get('id') == mid:
                        return msg.get('result', {})

            async def ev(e):
                r = await send('Runtime.evaluate', {'expression': e, 'returnByValue': True})
                if r.get('exceptionDetails'):
                    return {'__error__': json.dumps(r['exceptionDetails'].get('exception', {}), ensure_ascii=False)[:250]}
                return r.get('result', {}).get('value')

            await send('Page.enable'); await send('Runtime.enable')
            await send('Emulation.setDeviceMetricsOverride',
                       {'width': 1600, 'height': 900, 'deviceScaleFactor': 1, 'mobile': False})
            await send('Page.navigate', {'url': BASE + '/'})
            await asyncio.sleep(1)
            await ev("document.cookie=%s;location.href='/';" % json.dumps('tk=%s; path=/; Max-Age=86400' % TK))
            for _ in range(60):
                await asyncio.sleep(0.5)
                if await ev("typeof api==='function'&&typeof ME!=='undefined'&&!!ME"):
                    break
            await asyncio.sleep(1.5)
            await ev("window.__errs=[];window.addEventListener('error',function(e){window.__errs.push(String(e.message))})")
            await ev("pickBoard(ME.boards[0].board_id)")
            await asyncio.sleep(2)
            await ev("(function(){var el=document.querySelector('#boardContent .item-title');if(el)el.click();})()")
            for _ in range(20):
                await asyncio.sleep(0.5)
                if await ev("document.getElementById('detailModal')&&document.getElementById('detailModal').style.display==='flex'"):
                    break
            await asyncio.sleep(1.5)
            # 聚焦输入框 + 敲 @
            r0 = await ev("(function(){var inp=document.getElementById('d_new_comment');var r=inp.getBoundingClientRect();return {x:Math.round(r.left+10),y:Math.round(r.top+10)}})()")
            await send('Input.dispatchMouseEvent', {'type': 'mousePressed', 'x': r0['x'], 'y': r0['y'], 'button': 'left', 'clickCount': 1})
            await send('Input.dispatchMouseEvent', {'type': 'mouseReleased', 'x': r0['x'], 'y': r0['y'], 'button': 'left', 'clickCount': 1})
            await asyncio.sleep(0.3)
            await send('Input.dispatchKeyEvent', {'type': 'keyDown', 'text': '@', 'key': '@', 'unmodifiedText': '@'})
            await send('Input.dispatchKeyEvent', {'type': 'keyUp', 'key': '@', 'unmodifiedText': '@'})
            await asyncio.sleep(0.5)
            r1 = await ev("(function(){var d=document.getElementById('d_mention_drop');var r=d.getBoundingClientRect();return {open:!d.hidden,top:Math.round(r.top),bottom:Math.round(r.bottom),cx:Math.round(r.left+60),cy:Math.round(r.top+40)}})()")
            ok(r1.get('open'), '① 候选下拉打开', r1)
            # ② 候选列表自身滚动事件（滚轮翻成员列表的等价物）→ 不收起（T-267g2 守卫）
            r2 = await ev("""(function(){
              var d=document.getElementById('d_mention_drop');
              d.scrollTop=100;
              d.dispatchEvent(new Event('scroll'));   // 捕获监听器收到 target=drop
              return {open:!d.hidden, st:d.scrollTop};
            })()""")
            ok(r2.get('open') is True and (r2.get('st') or 0) > 0,
               '② 候选列表自身滚动不收起且可滚动（st=%s）' % r2.get('st'), r2)
            # ③ 列表继续滚动（模拟滚到底再滚）→ 仍不收起
            r3 = await ev("""(function(){
              var d=document.getElementById('d_mention_drop');
              d.scrollTop=d.scrollHeight;
              d.dispatchEvent(new Event('scroll'));
              return !d.hidden;
            })()""")
            ok(r3 is True, '③ 列表滚动到底继续滚仍不收起', r3)
            # ④ 容器滚动（内容区）→ 重新锚定而非关闭
            await ev("document.querySelector('#detailModal .dg-main').scrollTop+=200")
            await asyncio.sleep(0.5)
            r4 = await ev("""(function(){
              var d=document.getElementById('d_mention_drop');
              var inp=document.getElementById('d_new_comment');
              if(d.hidden)return {open:false};
              var rd=d.getBoundingClientRect(), ri=inp.getBoundingClientRect();
              return {open:true, gap:Math.round(ri.top-rd.bottom)};   // 上翻态：输入框应在候选下方
            })()""")
            ok(r4.get('open') is True, '④ 容器滚动后候选重新锚定（未关闭）', r4)
            # ⑤ 点击选人仍生效
            r5 = await ev("(function(){var d=document.getElementById('d_mention_drop');var r=d.getBoundingClientRect();return {x:Math.round(r.left+60),y:Math.round(r.top+20)}})()")
            await send('Input.dispatchMouseEvent', {'type': 'mousePressed', 'x': r5['x'], 'y': r5['y'], 'button': 'left', 'clickCount': 1})
            await send('Input.dispatchMouseEvent', {'type': 'mouseReleased', 'x': r5['x'], 'y': r5['y'], 'button': 'left', 'clickCount': 1})
            await asyncio.sleep(0.4)
            r6 = await ev("document.getElementById('d_mention_bar').innerHTML.indexOf('mention-chip')>=0")
            ok(r6 is True, '⑤ 滚动后点击候选选人正常', r6)
            errs = await ev('window.__errs')
            ok(not errs, '⑥ 无 JS 报错', errs)
            print('结果: PASS=%d/%d' % (sum(P), len(P)))
    finally:
        out = subprocess.run(['wmic', 'process', 'where', "name='chrome.exe'", 'get', 'ProcessId,CommandLine',
                              '/FORMAT:CSV'], capture_output=True, text=True).stdout
        for line in out.splitlines():
            if 'cdp_profile_d%d' % PORT in line:
                pid = line.strip().split(',')[-1].strip()
                if pid.isdigit():
                    subprocess.run(['taskkill', '/PID', pid, '/F'], capture_output=True)


asyncio.run(main())
