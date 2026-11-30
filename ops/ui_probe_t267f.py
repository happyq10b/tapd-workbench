# -*- coding: utf-8 -*-
"""T-267f 探针：列宽/行高联动 —— 手动标记 / 未手动时内容变化重自适应 / 拖拽后行高重适配 / 垂直居中 / 编辑-历史一致。"""
import asyncio, json, os, shutil, subprocess, sys, time, urllib.request

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), '..', 'src')))
os.environ.setdefault('APP_SECRET', 'local-dev-secret-not-for-production')
from app.app import make_token  # noqa: E402

CHROME = r"C:\Program Files\Google\Chrome\Application\chrome.exe"
PORT = 9390
BASE = 'http://127.0.0.1:8100'
TK = make_token('zwt')
PASSED = []


def ok(c, m, d=''):
    PASSED.append(bool(c))
    print(('PASS ' if c else 'FAIL ') + m + ((' | ' + str(d)[:200]) if d else ''), flush=True)


def api(path, body=None, method='GET'):
    r = urllib.request.Request(BASE + path, method=method,
                               headers={'Authorization': 'Bearer ' + TK, 'Content-Type': 'application/json'},
                               data=json.dumps(body).encode() if body is not None else None)
    return json.loads(urllib.request.urlopen(r, timeout=15).read() or b'{}')


import datetime
_d = datetime.date.today().isocalendar()
WK_LBL = '%d年第%d周' % (_d[0], _d[1])
RID = api('/api/weekly/save?role=group_leader', {'week': WK_LBL, 'content': [
    {'category': '年度重点工作', 'board': '板块甲', 'item': '事项甲', 'progress': '进展内容'}], 'extras': ''}, 'POST')['report_id']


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
            await ev("window.confirm=function(){return true};localStorage.removeItem('wkColWManual');localStorage.removeItem('wkColWGlobal')")
            await ev("WK.role='group_leader';switchPage('weekly')")
            await asyncio.sleep(1.5)
            await ev("wkEditDraft(%d)" % RID)
            for _ in range(25):
                await asyncio.sleep(0.5)
                if await ev("WK_VIEW==='int'&&!!document.querySelector('#wkRows table.colrs')"):
                    break
            await asyncio.sleep(1)
            # ① 初始自适应：board 列随内容 ≥ 标题宽（非 56 起步）
            r1 = await ev("Math.round(document.querySelector('#wkRows table th[data-fld=\"board\"]').getBoundingClientRect().width)")
            ok(isinstance(r1, int) and r1 >= 60, '① 初始自适应随内容（board 列 %spx）' % r1, r1)
            # ② 未手动时内容变化 → 重自适应（拉取/集成同路径 wkRefreshRows）
            await ev("WK.rows[0].board='板块甲更长更长的板块名称文本超出自适应初值';wkRefreshRows()")
            await asyncio.sleep(0.8)
            r2 = await ev("Math.round(document.querySelector('#wkRows table th[data-fld=\"board\"]').getBoundingClientRect().width)")
            ok(isinstance(r2, int) and r2 > r1 + 40, '② 未手动时内容加长 → 列宽自动重适配（%s → %s）' % (r1, r2), r2)
            # ③ 拖拽 → 手动标记 + 行高重适配（无截断）
            drag_js = """(function(){
              var th=document.querySelector('#wkRows table th[data-fld="board"]');
              var h=th.querySelector('.col-rs'), r=h.getBoundingClientRect();
              var x=r.right-2, y=r.top+r.height/2;
              function fire(el,type,px,py){el.dispatchEvent(new MouseEvent(type,{bubbles:true,cancelable:true,clientX:px,clientY:py}));}
              fire(h,'mousedown',x,y);
              document.dispatchEvent(new MouseEvent('mousemove',{bubbles:true,clientX:x-40,clientY:y}));
              document.dispatchEvent(new MouseEvent('mouseup',{bubbles:true,clientX:x-40,clientY:y}));
            })()"""
            await ev(drag_js)
            await asyncio.sleep(0.5)
            r3 = await ev("""(function(){
              var m=JSON.parse(localStorage.getItem('wkColWManual')||'{}');
              var ta=[].slice.call(document.querySelectorAll('#wkRows textarea'))[0];
              var fit=ta?((ta.scrollHeight-ta.clientHeight)<=3):null;
              var td=document.querySelector('#wkRows table td');
              return {manualBoard:m['board']===true, fit:fit, va:td?getComputedStyle(td).verticalAlign:null};
            })()""")
            ok(r3.get('manualBoard'), '③ 拖拽后 board 字段记入手动标记', r3)
            ok(r3.get('fit') is True, '③ 拖拽后行高随内容重适配（无截断）', r3)
            ok(r3.get('va') == 'middle', '③ 单元格文字垂直居中', r3.get('va'))
            # ④ 手动后再变内容：board 固定，未拖过的 item 重适配
            w_board_before = await ev("Math.round(document.querySelector('#wkRows table th[data-fld=\"board\"]').getBoundingClientRect().width)")
            await ev("WK.rows[0].board='拖拽后内容又变化但应保持手动宽度';WK.rows[0].src_name='来源标注甲;来源标注乙加长名称';wkRefreshRows()")
            await asyncio.sleep(0.8)
            r4 = await ev("""(function(){
              var wb=Math.round(document.querySelector('#wkRows table th[data-fld="board"]').getBoundingClientRect().width);
              var ws=Math.round(document.querySelector('#wkRows table th[data-fld="src"]').getBoundingClientRect().width);
              var g=JSON.parse(localStorage.getItem('wkColWGlobal')||'{}');
              return {wb:wb, ws:ws, gs:g['src']||0};
            })()""")
            ok(r4.get('wb') == w_board_before, '④ 手动字段宽度固定（%s → %s）' % (w_board_before, r4.get('wb')), r4)
            ok((r4.get('ws') or 0) >= 90 and abs((r4.get('ws') or 0) - (r4.get('gs') or 0)) <= 2,
               '④ 非相邻未手动字段重自适应且全局一致', r4)
            # ⑤ 历史-编辑一致：打开预览 → 历史 th board 宽 = 全局值（手动）
            await ev("wkShow('his')")
            for _ in range(30):
                await asyncio.sleep(0.5)
                if await ev("!!document.querySelector('#histBody button')"):
                    break
            await asyncio.sleep(0.8)
            await ev("(function(){var b=[].slice.call(document.querySelectorAll('#histBody button')).find(function(x){return x.textContent.indexOf('查看内容')>=0;});if(b)b.click();})()")
            for _ in range(20):
                await asyncio.sleep(0.5)
                if await ev("!!document.querySelector('#histBody table')"):
                    break
            await asyncio.sleep(0.6)
            r5 = await ev("""(function(){
              var th=document.querySelector('#histBody table th[data-fld="board"]');
              var g=JSON.parse(localStorage.getItem('wkColWGlobal')||'{}');
              var td=document.querySelector('#histBody table td');
              return {w:th?Math.round(th.getBoundingClientRect().width()):0, g:g['board']||0, va:td?getComputedStyle(td).verticalAlign:null};
            })()""")
            r5 = await ev("""(function(){
              var th=document.querySelector('#histBody table th[data-fld="board"]');
              var g=JSON.parse(localStorage.getItem('wkColWGlobal')||'{}');
              var td=document.querySelector('#histBody table td');
              return {w:th?Math.round(th.getBoundingClientRect().width):0, g:g['board']||0, va:td?getComputedStyle(td).verticalAlign:null};
            })()""")
            ok(r5.get('w', 0) > 0 and abs((r5.get('w') or 0) - (r5.get('g') or 0)) <= 2,
               '⑤ 历史预览同字段=全局宽度（编辑-历史一致）', r5)
            ok(r5.get('va') == 'middle', '⑤ 历史表垂直居中', r5.get('va'))
            errs = await ev('window.__errs')
            ok(not errs, '⑥ 无 JS 报错', errs)
            print('结果: PASS=%d/%d' % (sum(PASSED), len(PASSED)))
    finally:
        try:
            api('/api/weekly/draft/delete', {'report_id': RID}, 'POST')
        except Exception as ex:
            print('夹具清理失败(需手工核查):', ex)
        out = subprocess.run(['wmic', 'process', 'where', "name='chrome.exe'", 'get', 'ProcessId,CommandLine',
                              '/FORMAT:CSV'], capture_output=True, text=True).stdout
        for line in out.splitlines():
            if 'cdp_profile_d%d' % PORT in line:
                pid = line.strip().split(',')[-1].strip()
                if pid.isdigit():
                    subprocess.run(['taskkill', '/PID', pid, '/F'], capture_output=True)


asyncio.run(main())
