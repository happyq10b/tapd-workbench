# -*- coding: utf-8 -*-
"""T-267 探针：事项工作台 UI 改版 —— 筛选折行 / ⋯ 操作钮 / 类别徽章 / 详情侧栏 tab / 统计卡。"""
import asyncio, json, os, shutil, subprocess, sys, time, urllib.request

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), '..', 'src')))
os.environ.setdefault('APP_SECRET', 'local-dev-secret-not-for-production')
from app.app import make_token  # noqa: E402

CHROME = r"C:\Program Files\Google\Chrome\Application\chrome.exe"
PORT = 9381
BASE = 'http://127.0.0.1:8100'
TK = make_token('admin')
PASSED = []


def ok(c, m, d=''):
    PASSED.append(bool(c))
    print(('PASS ' if c else 'FAIL ') + m + ((' | ' + str(d)[:200]) if d else ''), flush=True)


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
    targets = json.loads(urllib.request.urlopen('http://127.0.0.1:%d/json' % PORT, timeout=5).read())
    ws_url = [t['webSocketDebuggerUrl'] for t in targets if t.get('type') == 'page'][0]
    try:
        async with websockets.connect(ws_url, max_size=30 * 1024 * 1024) as ws:
            i = 0

            async def send(m, p=None):
                nonlocal i; i += 1; mid = i
                await ws.send(json.dumps({'id': mid, 'method': m, 'params': p or {}}))
                miss = 0
                while True:
                    try:
                        msg = json.loads(await asyncio.wait_for(ws.recv(), timeout=15))
                    except asyncio.TimeoutError:
                        miss += 1
                        if miss >= 3:
                            raise RuntimeError('CDP no response')
                        continue
                    if msg.get('id') == mid:
                        return msg.get('result', {})

            async def ev(e):
                r = await send('Runtime.evaluate', {'expression': e, 'returnByValue': True})
                if r.get('exceptionDetails'):
                    return {'__error__': json.dumps(r['exceptionDetails'].get('exception', {}), ensure_ascii=False)[:200]}
                return r.get('result', {}).get('value')

            await send('Page.enable'); await send('Runtime.enable')
            await send('Emulation.setDeviceMetricsOverride',
                       {'width': 1600, 'height': 1000, 'deviceScaleFactor': 1, 'mobile': False})
            await send('Page.navigate', {'url': BASE + '/'})
            await asyncio.sleep(1)
            await ev("document.cookie=%s;location.href='/';" % json.dumps('tk=%s; path=/; Max-Age=86400' % TK))
            for _ in range(60):
                await asyncio.sleep(0.5)
                if await ev("typeof api==='function'&&typeof ME!=='undefined'&&!!ME"):
                    break
            await asyncio.sleep(1.5)
            await ev("window.__errs=[];window.addEventListener('error',function(e){window.__errs.push(String(e.message))})")
            # 默认进入事项工作台（未选看板 → 选第一块可见看板）
            await ev("pickBoard(ME.boards[0].board_id)")
            for _ in range(40):
                await asyncio.sleep(0.5)
                if await ev("!!document.querySelector('#boardContent .week-group')||!!document.querySelector('#boardContent .item-card')||!!document.querySelector('#boardContent .empty')"):
                    break
            await asyncio.sleep(2)
            # ① 筛选行两段折行（负责人前有 toolbar-break）
            r1 = await ev("""(function(){
              var tl=document.querySelector('.toolbar-left');
              var tops=[].slice.call(tl.children).map(function(x){return x.getBoundingClientRect().top;}).sort(function(a,b){return a-b;});
              var lines=1;for(var k=1;k<tops.length;k++){if(tops[k]-tops[k-1]>3)lines++;}
              var ops=[].slice.call(document.querySelectorAll('#toolbarOpsBtn')).map(function(b){return b.textContent.trim();});
              var ph=document.getElementById('searchInput')?document.getElementById('searchInput').placeholder:'';
              var lbls=[].slice.call(document.querySelectorAll('.cf-label')).map(function(x){return x.textContent.trim();});
              var sw=Math.round(document.querySelector('.search-group').getBoundingClientRect().width);
              return {lines:lines, ops:ops, ph:ph, lbls:lbls, sw:sw, over:tl.scrollWidth>tl.clientWidth+1};
            })()""")
            ok(r1.get('lines') == 1 and not r1.get('over'), '① 全部筛选控件单行排布且无溢出', r1)
            ok((r1.get('sw') or 0) <= 260, '① 搜索框压缩（≤260px）', r1.get('sw'))
            ok(r1.get('ops') == ['⋯'], '① 工具栏操作钮 ⋯ 化', r1.get('ops'))
            ok(r1.get('ph') == '搜索事项 / 板块…' and '🚦' not in str(r1.get('lbls')) and r1.get('lbls', []).count('状态') >= 1,
               '① 搜索占位与筛选标签纯文字', {'ph': r1.get('ph'), 'lbls': r1.get('lbls')})
            # ② 板块/事项行 ⋯ 按钮 + 类别徽章降饱和（无描边）
            r2 = await ev("""(function(){
              var ops=[].slice.call(document.querySelectorAll('#boardContent .ops-btn')).map(function(b){return b.textContent.trim();});
              var badge=document.querySelector('#boardContent .cat-badge');
              var bd=badge?getComputedStyle(badge).borderStyle:null;
              var rows=document.querySelectorAll('#boardContent .week-group').length;
              return {opsN:ops.length, opSamples:[...new Set(ops)].slice(0,3), bd:bd, rows:rows};
            })()""")
            ok(r2.get('rows', 0) > 0 and r2.get('opsN', 0) > 0 and set(r2.get('opSamples') or []) <= {'⋯'},
               '② 行操作钮全部 ⋯ 化', r2)
            ok(r2.get('bd') in ('none', None), '② 类别徽章去描边', r2.get('bd'))
            # ③ 统计卡字号
            r3 = await ev("""(function(){
              var lab=document.querySelector('.tb-stat-band .stat-label');
              var val=document.querySelector('.tb-stat-band .stat-value');
              return {lab:lab?getComputedStyle(lab).fontSize:null, val:val?getComputedStyle(val).fontSize:null};
            })()""")
            ok(r3.get('lab') == '11.5px' and r3.get('val') == '16px', '③ 统计卡 label 11.5 / value 16', r3)
            # ④ 详情侧栏 tab：打开任一事项 → 默认评论 tab，切记录 tab 生效
            await ev("(function(){var t=document.querySelector('#boardContent .item-title, #boardContent .sub-node, .col-card .week-header');var el=document.querySelector('#boardContent .item-title');if(el)el.click();})()")
            for _ in range(20):
                await asyncio.sleep(0.5)
                if await ev("document.getElementById('detailModal')&&document.getElementById('detailModal').style.display==='flex'"):
                    break
            await asyncio.sleep(1)
            r4 = await ev("""(function(){
              var tabs=[].slice.call(document.querySelectorAll('#dgTabs .dg-tab')).map(function(b){return b.textContent;});
              var on=document.querySelector('#dgTabs .dg-tab.on');
              var cm=document.querySelector('.dg-side .dg-pane[data-pane=comments]');
              var ac=document.querySelector('.dg-side .dg-pane[data-pane=actions]');
              return {tabs:tabs, on:on?on.getAttribute('data-t'):null,
                      cmShow:cm?cm.style.display:'', acShow:ac?ac.style.display:'none'};
            })()""")
            ok(r4.get('tabs') == ['待办', '评论', '记录'] and r4.get('on') == 'comments',
               '④ 详情侧栏三 tab、默认评论', r4)
            ok(r4.get('cmShow') == '' and r4.get('acShow') == 'none', '④ 评论面板显示/记录面板隐藏', r4)
            await ev("dSideTab('actions')")
            await asyncio.sleep(0.3)
            r5 = await ev("""(function(){
              var on=document.querySelector('#dgTabs .dg-tab.on');
              var cm=document.querySelector('.dg-side .dg-pane[data-pane=comments]');
              var ac=document.querySelector('.dg-side .dg-pane[data-pane=actions]');
              return {on:on?on.getAttribute('data-t'):null, cm:cm?cm.style.display:'', ac:ac?ac.style.display:''};
            })()""")
            ok(r5.get('on') == 'actions' and r5.get('ac') == '' and r5.get('cm') == 'none', '④ 切记录 tab 生效', r5)
            await ev("closeModal('detailModal')")
            await asyncio.sleep(0.5)
            errs = await ev('window.__errs')
            ok(not errs, '⑤ 无 JS 报错', errs)
            print('结果: PASS=%d/%d' % (sum(PASSED), len(PASSED)))
    finally:
        out = subprocess.run(['wmic', 'process', 'where', "name='chrome.exe'", 'get', 'ProcessId,CommandLine',
                              '/FORMAT:CSV'], capture_output=True, text=True).stdout
        for line in out.splitlines():
            if 'cdp_profile_d%d' % PORT in line:
                pid = line.strip().split(',')[-1].strip()
                if pid.isdigit():
                    subprocess.run(['taskkill', '/PID', pid, '/F'], capture_output=True)


asyncio.run(main())
