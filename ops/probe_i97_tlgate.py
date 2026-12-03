# -*- coding: utf-8 -*-
"""T-267i97：真实页面端到端验证 —— 【字数限制】能否进得去 + admin 徽标是否显示【超级管理员】。

走真实服务端页面 + 真实 cookie 鉴权 + 真实 API，**不做任何 DOM mock**
（用户报的正是「点了进不去」的真实故障，mock 会掩盖）。
"""
import asyncio, base64, json, os, shutil, subprocess, sys, time, urllib.request, urllib.error

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'src'))
os.environ.setdefault('APP_SECRET', 'local-dev-secret-not-for-production')
from app.app import make_token   # noqa: E402

BASE = 'http://127.0.0.1:8100'
OPS = os.path.dirname(os.path.abspath(__file__))
CHROME = r"C:\Program Files\Google\Chrome\Application\chrome.exe"
PORT = 9457
ACC = 'admin'
TOK = make_token(ACC)
COOKIE = 'tk=' + TOK

out = []


def ok(cond, msg, detail=None):
    out.append({'ok': bool(cond), 'msg': msg, 'detail': detail})
    return bool(cond)


async def main():
    prof = os.path.join(os.environ.get('TEMP', '.'), 'cdp_i97%d' % PORT)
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

        async def ev(expr):
            r = await send('Runtime.evaluate', {'expression': expr, 'returnByValue': True})
            if r.get('exceptionDetails'):
                return None
            return r.get('result', {}).get('value')

        await send('Page.enable')
        await send('Network.enable')
        await send('Network.setCookie', {'name': 'tk', 'value': TOK, 'domain': '127.0.0.1', 'path': '/'})
        await send('Emulation.setDeviceMetricsOverride',
                   {'width': 1500, 'height': 900, 'deviceScaleFactor': 1, 'mobile': False})
        await send('Page.navigate', {'url': BASE + '/'})
        await asyncio.sleep(5.0)

        # ── ① ME 状态：is_super 应为 true，且 window.ME 恒为 undefined（顶层 let 不挂 window）
        me = await ev("JSON.stringify({me_super:(typeof ME!=='undefined'&&ME)?!!ME.is_super:null,"
                      "win_me:(typeof window.ME==='undefined')?'undefined':(window.ME?1:'null'),"
                      "role:(typeof ME!=='undefined'&&ME)?ME.role:null,"
                      "name:(typeof ME!=='undefined'&&ME)?ME.username:null})")
        d = json.loads(me or '{}')
        ok(d.get('me_super') is True, '① admin 的 ME.is_super=true', d)
        ok(d.get('win_me') == 'undefined',
           '①b 复现根因：window.ME 为 undefined（顶层 let 不挂 window）', d)

        # ── ② 徽标显示【超级管理员】
        tag = await ev("(function(){var t=document.getElementById('roleTag');"
                       "return t?JSON.stringify({txt:t.textContent,cls:t.className,title:t.title}):null;})()")
        td = json.loads(tag or '{}')
        ok(td.get('txt') == '超级管理员', '② 顶栏徽标显示【超级管理员】', td)
        ok('role-super' in (td.get('cls') or ''), '②b 徽标使用 role-super 样式类', td)

        # ── ③ 菜单里【字数限制】可见（超管）
        btn = await ev("(function(){var b=document.getElementById('tlBtn');"
                        "if(!b)return JSON.stringify({exists:false});"
                        "var cs=getComputedStyle(b);"
                        "return JSON.stringify({exists:true,display:cs.display,vis:cs.visibility});})()")
        bd = json.loads(btn or '{}')
        ok(bd.get('exists') and bd.get('display') != 'none',
           '③ 【字数限制】菜单项对超管可见', bd)

        # ── ④ 真实点击 → 配置页应打开（这是用户报的核心故障）
        r4 = await ev("(function(){try{openTextLimitsPage();}catch(e){return 'ERR:'+String(e&&e.stack||e);}return 'ok';})()")
        ok(r4 == 'ok', '④ 调用 openTextLimitsPage 无异常', {'ret': r4})
        await asyncio.sleep(1.6)
        page = await ev("(function(){var p=document.getElementById('tlPage');"
                        "if(!p)return JSON.stringify({exists:false});"
                        "var cs=getComputedStyle(p);"
                        "var cards=p.querySelectorAll('.tl-card').length;"
                        "var rows=p.querySelectorAll('tbody tr[data-key]').length;"
                        "var toastVisible=!!document.querySelector('.toast,.wx-toast,#toast');"
                        "var tt=(document.querySelector('.toast,#toast')||{}).textContent||'';"
                        "return JSON.stringify({exists:true,display:cs.display,htmlLen:(p.innerHTML||'').length,"
                        "cards:cards,rows:rows,toastTxt:tt.slice(0,60)});})()")
        pd = json.loads(page or '{}')
        ok(pd.get('display') != 'none',
           '④b 点击后配置页已打开（display!=none）', pd)
        ok((pd.get('htmlLen') or 0) > 500,
           '④c 配置页已渲染出内容（htmlLen>500）', pd)
        ok((pd.get('rows') or 0) > 0,
           '④d 配置页渲染出字段行（rows>0）', pd)
        ok('仅超级管理员' not in (pd.get('toastTxt') or ''),
           '④e 未弹出「仅超级管理员」拦截提示', pd)

        # ── ⑤ 非超管（dsy）应被拦（回归确认权限收束未失效）
        await ev("(function(){try{openTextLimitsPage();}catch(e){return 'ERR';}return 'ok';})()")
        # 直接测 require_super 的后端口径（前端判定已由单测覆盖）
        try:
            r = urllib.request.Request(BASE + '/api/settings/text_limits',
                                       headers={'Authorization': 'Bearer ' + make_token('dsy')})
            urllib.request.urlopen(r, timeout=15)
            st = 200
        except urllib.error.HTTPError as e:
            st = e.code
        ok(st == 403, '⑤ 普通管理员 dsy 调后端接口仍被拒（403）', {'status': st})

        # ── 截图：顶栏徽标 + 配置页
        clip = await ev("(function(){var t=document.getElementById('roleTag');"
                        "var p=document.getElementById('tlPage');"
                        "if(!t)return null;var b=t.getBoundingClientRect();"
                        "return JSON.stringify({x:Math.max(0,b.left-40),y:Math.max(0,b.top-14),"
                        "w:300,h:b.height+28});})()")
        cd = json.loads(clip or '{}')
        if cd.get('h', 0) > 5:
            sh = await send('Page.captureScreenshot', {'format': 'png', 'captureBeyondViewport': True,
                                                       'clip': {'x': cd['x'], 'y': cd['y'],
                                                                'width': cd['w'], 'height': cd['h'],
                                                                'scale': 2}})
            p1 = os.path.join(OPS, '.shots', 'i97_tag.png')
            open(p1, 'wb').write(base64.b64decode(sh['data']))
            print('shot:', p1)

        pclip = await ev("(function(){var p=document.getElementById('tlPage');"
                         "if(!p)return null;var b=p.getBoundingClientRect();"
                         "return JSON.stringify({x:Math.max(0,b.left),y:Math.max(0,b.top),"
                         "w:Math.min(1500,b.width),h:Math.min(760,b.height)});})()")
        pc = json.loads(pclip or '{}')
        if pc.get('h', 0) > 20:
            sh = await send('Page.captureScreenshot', {'format': 'png', 'captureBeyondViewport': True,
                                                       'clip': {'x': pc['x'], 'y': pc['y'],
                                                                'width': pc['w'], 'height': pc['h'],
                                                                'scale': 1}})
            p2 = os.path.join(OPS, '.shots', 'i97_page.png')
            open(p2, 'wb').write(base64.b64decode(sh['data']))
            print('shot:', p2)

        await send('Browser.close')


try:
    asyncio.run(main())
except Exception as e:
    import traceback
    traceback.print_exc()

npass = sum(1 for x in out if x.get('ok'))
for x in out:
    print(('  PASS ' if x.get('ok') else '  FAIL ') + str(x.get('msg'))
          + ('  → ' + json.dumps(x.get('detail'), ensure_ascii=False)[:220] if x.get('detail') is not None else ''))
print('\n%d/%d 通过' % (npass, len(out)))
sys.exit(0 if npass == len(out) else 1)
