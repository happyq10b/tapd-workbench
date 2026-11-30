# -*- coding: utf-8 -*-
"""T-265h2 探针：同字段恒等宽收敛（自适应结果写入全局映射，全界面同字段列宽一致）。"""
import asyncio, json, os, shutil, subprocess, sys, time, urllib.request

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), '..', 'src')))
os.environ.setdefault('APP_SECRET', 'local-dev-secret-not-for-production')
from app.app import make_token  # noqa: E402

CHROME = r"C:\Program Files\Google\Chrome\Application\chrome.exe"
PORT = 9372
BASE = 'http://127.0.0.1:8100'
TK = make_token('zwt')
import datetime
def _wklabel(d):
    d = d.isocalendar()
    return '%d年第%d周' % (d[0], d[1])
WK_LBL = _wklabel(datetime.date.today())
def _api(path, body=None, method='GET'):
    r = urllib.request.Request(BASE + path, method=method,
                               headers={'Authorization': 'Bearer ' + TK, 'Content-Type': 'application/json'},
                               data=json.dumps(body).encode() if body is not None else None)
    return json.loads(urllib.request.urlopen(r, timeout=15).read() or b'{}')
RID = _api('/api/weekly/save?role=group_leader', {'week': WK_LBL, 'content': [
    {'category': '年度重点工作', 'board': 'B', 'item': 'I', 'progress': 'P'}], 'extras': ''}, 'POST')['report_id']
PASSED = []


def ok(c, m, d=''):
    PASSED.append(bool(c))
    print(('PASS ' if c else 'FAIL ') + m + ((' | ' + str(d)[:220]) if d else ''), flush=True)


async def main():
    profile = os.path.join(os.environ.get('TEMP', '.'), 'cdp_profile_d%d' % PORT)
    shutil.rmtree(profile, ignore_errors=True)
    subprocess.Popen([CHROME, '--headless=new', '--disable-gpu', '--no-first-run',
                      '--remote-debugging-port=%d' % PORT, '--user-data-dir=' + profile, 'about:blank'],
                     stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    for _ in range(60):
        try:
            urllib.request.urlopen('http://127.0.0.1:%d/json/version' % PORT, timeout=2)
            break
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
            await ev("window.confirm=function(){return true}")
            await ev("localStorage.removeItem('wkColWGlobal')")
            await ev("switchPage('weekly')")
            await ev("WK.role='group_leader'")
            await ev("wkEditDraft(%d)" % RID)
            for _ in range(25):
                await asyncio.sleep(0.5)
                if await ev("WK_VIEW==='int'&&!!document.querySelector('#wkRows table.colrs')"):
                    break
            await asyncio.sleep(1)

            # ① 编辑页五张类别表：同字段列宽全部一致
            r1 = await ev("""(function(){
              var flds=['board','item','src','link','del'],out={};
              flds.forEach(function(f){
                var ws=[].slice.call(document.querySelectorAll('#wkRows table th[data-fld="'+f+'"]')).map(function(th){return Math.round(th.getBoundingClientRect().width);});
                out[f]={ws:ws, same:ws.every(function(w){return Math.abs(w-ws[0])<=2;})};
              });
              return out;
            })()""")
            allsame = all(v.get('same') for v in r1.values()) if isinstance(r1, dict) else False
            ok(allsame, '① 编辑页五张类别表同字段列宽一致', r1)

            # ② 拖一处 → 全部同步 + 持久化
            await ev("""(function(){
              var t=document.querySelector('#wkRows table[data-wkcat]');
              var th=t.querySelector('tr:first-child th[data-fld="item"]');
              var h=th.querySelector('.col-rs'), r=h.getBoundingClientRect();
              var x=r.right-2, y=r.top+r.height/2;
              function fire(el,type,px,py){el.dispatchEvent(new MouseEvent(type,{bubbles:true,cancelable:true,clientX:px,clientY:py}));}
              fire(h,'mousedown',x,y);
              document.dispatchEvent(new MouseEvent('mousemove',{bubbles:true,clientX:x+60,clientY:y}));
              document.dispatchEvent(new MouseEvent('mouseup',{bubbles:true,clientX:x+60,clientY:y}));
            })()""")
            await asyncio.sleep(0.4)
            r2 = await ev("""(function(){
              var ws=[].slice.call(document.querySelectorAll('#wkRows table th[data-fld="item"]')).map(function(th){return Math.round(th.getBoundingClientRect().width);});
              var g=JSON.parse(localStorage.getItem('wkColWGlobal')||'{}');
              return {ws:ws, same:ws.every(function(w){return Math.abs(w-ws[0])<=2;}), g:g.item||0, w0:ws[0]};
            })()""")
            ok(r2.get('same') and abs((r2.get('g') or 0) - (r2.get('w0') or 0)) <= 2, '② 拖拽后同字段同步+全局一致', r2)

            # ③ 跨界面：历史表同字段宽度一致
            await ev("wkShow('his')")
            for _ in range(30):
                await asyncio.sleep(0.5)
                if await ev("!!document.getElementById('histBody').textContent"):
                    break
            await asyncio.sleep(1)
            await ev("(function(){var b=[].slice.call(document.querySelectorAll('#histBody button')).find(function(x){return x.textContent.indexOf('查看内容')>=0;});if(b)b.click();})()")
            for _ in range(20):
                await asyncio.sleep(0.5)
                if await ev("!!document.querySelector('#histBody table')"):
                    break
            await asyncio.sleep(0.6)
            r3 = await ev("""(function(){
              var t=document.querySelector('#histBody table');
              var g=JSON.parse(localStorage.getItem('wkColWGlobal')||'{}');
              var res={};
              ['cat','board','item','src','link'].forEach(function(f){
                var th=t.querySelector('th[data-fld="'+f+'"]');
                res[f]={w:Math.round(th.getBoundingClientRect().width), g:g[f]||0};
              });
              return res;
            })()""")
            conv = all(abs(v['w'] - v['g']) <= 3 for v in r3.values()) if isinstance(r3, dict) and r3 and isinstance(list(r3.values())[0], dict) else False
            ok(conv, '③ 历史表同字段=全局宽度（类别列自适应也已收敛）', r3)

            errs = await ev('window.__errs')
            ok(not errs, '④ 无 JS 报错', errs)
            print('结果: PASS=%d/%d' % (sum(PASSED), len(PASSED)))
    finally:
        try:
            _api('/api/weekly/draft/delete', {'report_id': RID}, 'POST')
        except Exception as ex:
            print('夹具清理失败(需手工核查):', ex)
        out = subprocess.run(['wmic', 'process', 'where', "name='chrome.exe'", 'get', 'ProcessId,CommandLine',
                              '/FORMAT:CSV'], capture_output=True, text=True).stdout
        for line in out.splitlines():
            if 'cdp_profile_d%d' % PORT in line:
                pid = line.strip().split(',')[-1].strip()
                if pid.isdigit():
                    subprocess.run(['taskkill', '/PID', pid, '/F'], capture_output=True)


if __name__ == '__main__':
    asyncio.run(main())
