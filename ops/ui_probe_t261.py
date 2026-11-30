#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""T-261 UI 探针（一次性验收，随功能停止迭代而退役）：
① zwt（部门文书 兼任 费用组组长）切到「部门文书」视角 → 周报集成名单只显示 4 组长，无组员
② 周报编辑标题行按钮顺序 = 保存草稿 → 提交周报 → 撤回 → 前进（同一行）
"""
import asyncio, json, os, shutil, subprocess, sys, time, urllib.request

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), '..', 'src')))
os.environ.setdefault('APP_SECRET', 'local-dev-secret-not-for-production')
from app.app import make_token  # noqa: E402

CHROME = r"C:\Program Files\Google\Chrome\Application\chrome.exe"
PORT = 9352
BASE = 'http://127.0.0.1:8100'
TK = make_token('zwt')


async def main():
    profile = os.path.join(os.environ.get('TEMP', '.'), 'cdp_profile_d%d' % PORT)
    shutil.rmtree(profile, ignore_errors=True)
    subprocess.Popen([CHROME, '--headless=new', '--disable-gpu', '--no-first-run',
                      '--remote-debugging-port=%d' % PORT, '--user-data-dir=' + profile, 'about:blank'],
                     stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    for _ in range(60):
        try:
            with urllib.request.urlopen('http://127.0.0.1:%d/json/version' % PORT, timeout=2) as r:
                json.loads(r.read()); break
        except Exception:
            time.sleep(0.5)
    import websockets
    targets = json.loads(urllib.request.urlopen('http://127.0.0.1:%d/json' % PORT, timeout=5).read())
    ws_url = [t['webSocketDebuggerUrl'] for t in targets if t.get('type') == 'page'][0]
    try:
        async with websockets.connect(ws_url, max_size=30 * 1024 * 1024) as ws:
            i = 0

            async def send(m, p=None):
                nonlocal i
                i += 1; mid = i
                await ws.send(json.dumps({'id': mid, 'method': m, 'params': p or {}}))
                while True:
                    msg = json.loads(await ws.recv())
                    if msg.get('id') == mid:
                        return msg.get('result', {})

            async def ev(e, aw=False):
                r = await send('Runtime.evaluate', {'expression': e, 'returnByValue': True, 'awaitPromise': aw})
                if r.get('exceptionDetails'):
                    return {'__error__': json.dumps(r['exceptionDetails'].get('exception', {}), ensure_ascii=False)}
                return r.get('result', {}).get('value')

            await send('Page.enable'); await send('Runtime.enable')
            await send('Emulation.setDeviceMetricsOverride',
                       {'width': 1600, 'height': 1000, 'deviceScaleFactor': 1, 'mobile': False})
            cookie = 'tk=%s; path=/; Max-Age=86400' % TK
            await send('Page.navigate', {'url': BASE + '/'})
            await asyncio.sleep(1)
            await ev("document.cookie=%s;location.href='/';" % json.dumps(cookie))
            for _ in range(60):
                await asyncio.sleep(0.5)
                if await ev("typeof api==='function'&&typeof ME!=='undefined'&&!!ME&&ME.username==='zwt'"):
                    break
            await asyncio.sleep(2)
            await ev("window.__errs=[];window.addEventListener('error',function(e){window.__errs.push(String(e.message))})")
            await ev("window.confirm=function(){return true}")
            await ev("openWeekly()")
            for _ in range(30):
                await asyncio.sleep(0.5)
                if await ev("!!document.getElementById('wkChildrenBrief')"):
                    break
            await asyncio.sleep(1.5)

            PASSED = []

            def ok(cond, msg, detail=''):
                PASSED.append(bool(cond))
                print(('PASS ' if cond else 'FAIL ') + msg + ((' | ' + str(detail)[:200]) if detail else ''), flush=True)

            # ① 默认（最高岗位=部门文书）视角的集成名单
            r1 = await ev("""(function(){
              var rows=[].slice.call(document.querySelectorAll('#wkChildrenBrief .wk-child'));
              return rows.map(function(r){return r.textContent.replace(/\\s+/g,' ').trim().slice(0,40)});
            })()""")
            names = [x for x in r1 if x]
            has_member = any(('组员' in x) for x in names)
            leader_cnt = sum(1 for x in names if '组长' in x)
            ok(not has_member and leader_cnt == 4, '① 部门文书视角=4 组长、0 组员（吴春梅/柳丽琴/黄玉梅不混入）',
               names)

            # ② 切到组长视角再切回，确认互斥 + 按钮行
            await ev("wkSetRole('group_leader')")
            await asyncio.sleep(1.2)
            r2 = await ev("""(function(){
              var rows=[].slice.call(document.querySelectorAll('#wkChildrenBrief .wk-child'));
              return rows.map(function(r){return r.textContent.replace(/\\s+/g,' ').trim().slice(0,40)});
            })()""")
            ok(len(r2) >= 1 and all('组员' in x for x in r2), '② 组长视角=本组组员', r2)
            await ev("wkSetRole('dept_clerk')")
            await asyncio.sleep(1.2)
            r3 = await ev("""(function(){
              var rows=[].slice.call(document.querySelectorAll('#wkChildrenBrief .wk-child'));
              return rows.map(function(r){return r.textContent.replace(/\\s+/g,' ').trim().slice(0,40)});
            })()""")
            ok(not any('组员' in x for x in r3), '② 切回文书视角：组员仍不出现', r3)

            # ③ 周报编辑标题行按钮顺序
            r4 = await ev("""(function(){
              var h=document.querySelector('#wkFillSec h4');
              var btns=[].slice.call(h.querySelectorAll('button')).map(function(b){
                var r=b.getBoundingClientRect();
                return {t:b.textContent.replace(/\\s+/g,'').replace(/[^\u4e00-\u9fa5A-Za-z0-9]/g,''), x:Math.round(r.x), y:Math.round(r.y)};
              });
              return {btns:btns, sameRow:btns.length&&btns.every(function(b){return Math.abs(b.y-btns[0].y)<3})};
            })()""")
            seq = [b['t'] for b in r4['btns']]
            ok(seq == ['保存草稿', '提交周报', '撤回', '前进'], '③ 标题行按钮顺序=保存草稿→提交周报→撤回→前进', seq)
            ok(r4['sameRow'], '③ 四个按钮同一行', r4['sameRow'])

            errs = await ev('window.__errs')
            ok(not errs, '④ 无 JS 报错', errs)
            print('结果: PASS=%d/%d' % (sum(PASSED), len(PASSED)))
    finally:
        out = subprocess.run(['wmic', 'process', 'where', "name='chrome.exe'", 'get', 'ProcessId,CommandLine',
                              '/FORMAT:CSV'], capture_output=True, text=True).stdout
        for line in out.splitlines():
            if 'cdp_profile_d%d' % PORT in line:
                pid = line.strip().split(',')[-1].strip()
                if pid.isdigit():
                    subprocess.run(['taskkill', '/PID', pid, '/F'], capture_output=True)


if __name__ == '__main__':
    asyncio.run(main())
