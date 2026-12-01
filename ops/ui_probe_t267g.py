# -*- coding: utf-8 -*-
"""T-267g 探针：评论 @ 候选下拉——真实键盘输入、视口内可见可点击、Enter 选人、双上下文一致。"""
import asyncio, json, os, shutil, subprocess, sys, time, urllib.request

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), '..', 'src')))
os.environ.setdefault('APP_SECRET', 'local-dev-secret-not-for-production')
from app.app import make_token  # noqa: E402

CHROME = r"C:\Program Files\Google\Chrome\Application\chrome.exe"
PORT = 9398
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

            async def keyEvents(chars):
                for ch in chars:
                    await send('Input.dispatchKeyEvent', {'type': 'keyDown', 'text': ch, 'key': ch, 'unmodifiedText': ch})
                    await send('Input.dispatchKeyEvent', {'type': 'keyUp', 'key': ch, 'unmodifiedText': ch})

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
            # ① 事项详情：点击输入框 → 真实敲 @ → 下拉可见 + 命中测试
            r0 = await ev("(function(){var inp=document.getElementById('d_new_comment');var r=inp.getBoundingClientRect();return {x:Math.round(r.left+10),y:Math.round(r.top+10)}})()")
            await send('Input.dispatchMouseEvent', {'type': 'mousePressed', 'x': r0['x'], 'y': r0['y'], 'button': 'left', 'clickCount': 1})
            await send('Input.dispatchMouseEvent', {'type': 'mouseReleased', 'x': r0['x'], 'y': r0['y'], 'button': 'left', 'clickCount': 1})
            await asyncio.sleep(0.3)
            await keyEvents('@')
            await asyncio.sleep(0.6)
            r1 = await ev("""(function(){
              var drop=document.getElementById('d_mention_drop');
              var rect=drop.getBoundingClientRect();
              var cy=rect.top+Math.min(rect.height,40)/2, cx=rect.left+60;
              var hit=document.elementFromPoint(cx,cy);
              return {hidden:drop.hidden, opts:drop.querySelectorAll('.mention-opt').length,
                      t:Math.round(rect.top), b:Math.round(rect.bottom), vh:window.innerHeight,
                      hitInDrop:hit&&!!hit.closest('.mention-drop'), pos:drop.style.position};
            })()""")
            ok(r1.get('hidden') is False and (r1.get('opts') or 0) > 0, '① 事项详情：真实敲 @ 候选出现', r1)
            ok(r1.get('b') <= r1.get('vh') and r1.get('hitInDrop'),
               '① 下拉在视口内且可点击（%s→%s，vh=%s）' % (r1.get('t'), r1.get('b'), r1.get('vh')), r1)
            ok(r1.get('pos') == 'fixed', '① 视口固定定位生效', r1.get('pos'))
            # ② Enter 选人 → chip
            await send('Input.dispatchKeyEvent', {'type': 'keyDown', 'key': 'Enter', 'code': 'Enter', 'windowsVirtualKeyCode': 13})
            await send('Input.dispatchKeyEvent', {'type': 'keyUp', 'key': 'Enter', 'code': 'Enter', 'windowsVirtualKeyCode': 13})
            await asyncio.sleep(0.3)
            r2 = await ev("document.getElementById('d_mention_bar').innerHTML.slice(0,80)")
            ok('mention-chip' in str(r2), '② Enter 选中候选插入 chip', r2)
            # ③ 板块预览上下文
            await ev("closeModal('detailModal')")
            await asyncio.sleep(0.5)
            await ev("(function(){var el=document.querySelector('#boardContent .week-title.edit');if(el)el.click();})()")
            for _ in range(20):
                await asyncio.sleep(0.5)
                if await ev("document.getElementById('columnDetailModal')&&document.getElementById('columnDetailModal').style.display==='flex'"):
                    break
            await asyncio.sleep(1)
            r3 = await ev("(function(){var inp=document.getElementById('cd_new_comment');var r=inp.getBoundingClientRect();return {x:Math.round(r.left+10),y:Math.round(r.top+10)}})()")
            await send('Input.dispatchMouseEvent', {'type': 'mousePressed', 'x': r3['x'], 'y': r3['y'], 'button': 'left', 'clickCount': 1})
            await send('Input.dispatchMouseEvent', {'type': 'mouseReleased', 'x': r3['x'], 'y': r3['y'], 'button': 'left', 'clickCount': 1})
            await asyncio.sleep(0.3)
            await keyEvents('@')
            await asyncio.sleep(0.6)
            r4 = await ev("""(function(){
              var drop=document.getElementById('cd_mention_drop');
              var rect=drop.getBoundingClientRect();
              var cy=rect.top+Math.min(rect.height,40)/2, cx=rect.left+60;
              var hit=document.elementFromPoint(cx,cy);
              return {hidden:drop.hidden, opts:drop.querySelectorAll('.mention-opt').length,
                      t:Math.round(rect.top), b:Math.round(rect.bottom), vh:window.innerHeight,
                      hitInDrop:hit&&!!hit.closest('.mention-drop')};
            })()""")
            ok(r4.get('hidden') is False and (r4.get('opts') or 0) > 0 and r4.get('b') <= r4.get('vh') and r4.get('hitInDrop'),
               '③ 板块预览：@ 候选出现且在视口内可点击', r4)
            # ④ 点击候选项真实生效
            await ev("(function(){var o=document.querySelector('#cd_mention_drop .mention-opt');if(o)o.click();})()")
            await asyncio.sleep(0.3)
            r6 = await ev("document.getElementById('cd_mention_bar').innerHTML.slice(0,60)")
            ok('mention-chip' in str(r6), '④ 板块评论选人 chip 插入', r6)
            errs = await ev('window.__errs')
            ok(not errs, '⑤ 无 JS 报错', errs)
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
