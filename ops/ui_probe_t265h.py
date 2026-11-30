# -*- coding: utf-8 -*-
"""T-265h 探针（一次性验收）：列宽字段级全局联动。夹具：zwt 草稿 75 只读回填。"""
import asyncio, json, os, shutil, subprocess, sys, time, urllib.request

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), '..', 'src')))
os.environ.setdefault('APP_SECRET', 'local-dev-secret-not-for-production')
from app.app import make_token  # noqa: E402

CHROME = r"C:\Program Files\Google\Chrome\Application\chrome.exe"
PORT = 9371
BASE = 'http://127.0.0.1:8100'
TK = make_token('zwt')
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
            await ev("wkEditDraft(75)")
            for _ in range(25):
                await asyncio.sleep(0.5)
                if await ev("WK_VIEW==='int'&&!!document.querySelector('#wkRows table.colrs')"):
                    break
            await asyncio.sleep(1)

            # 注入第二个类别（WK_CATS[1]）的行 → 该类别表出现数据行
            await ev("WK.rows.push({category:WK_CATS[1],board:'B2',item:'事项B',progress:'P2',src_card:'',src_name:''});wkRefreshRows();")
            await asyncio.sleep(0.6)
            r0 = await ev("document.querySelectorAll('#wkRows table[data-wkcat]').length")
            ok(r0 == 5, '类别表数量=5', r0)

            # ① 拖第一张表（年度重点工作）board 列 +70
            await ev("""(function(){
              var t=document.querySelector('#wkRows table[data-wkcat]');
              var th=t.querySelector('tr:first-child th[data-fld="board"]');
              var h=th.querySelector('.col-rs'), r=h.getBoundingClientRect();
              var x=r.right-2, y=r.top+r.height/2;
              function fire(el,type,px,py){el.dispatchEvent(new MouseEvent(type,{bubbles:true,cancelable:true,clientX:px,clientY:py}));}
              fire(h,'mousedown',x,y);
              document.dispatchEvent(new MouseEvent('mousemove',{bubbles:true,clientX:x+70,clientY:y}));
              document.dispatchEvent(new MouseEvent('mouseup',{bubbles:true,clientX:x+70,clientY:y}));
            })()""")
            await asyncio.sleep(0.4)
            r1 = await ev("""(function(){
              var a=document.querySelector('#wkRows table[data-wkcat] th[data-fld="board"]');
              var b=document.querySelectorAll('#wkRows table[data-wkcat]')[1].querySelector('th[data-fld="board"]');
              var g=JSON.parse(localStorage.getItem('wkColWGlobal')||'{}');
              return {wa:Math.round(a.getBoundingClientRect().width), wb:Math.round(b.getBoundingClientRect().width), gb:g.board||0};
            })()""")
            ok((r1.get('wa') or 0) > 100 and abs((r1.get('wa') or 0) - (r1.get('wb') or 0)) <= 2,
               '① 同字段跨表实时同步', r1)
            ok((r1.get('gb') or 0) >= 100, '① 全局映射已持久化', r1)

            # ② 不相关字段不动
            r2 = await ev("""(function(){
              var t2=document.querySelectorAll('#wkRows table[data-wkcat]')[1];
              var pa=t2.querySelector('th[data-fld="progress"]').getBoundingClientRect().width;
              var dl=t2.querySelector('th[data-fld="del"]').getBoundingClientRect().width;
              return {pa:Math.round(pa), dl:Math.round(dl)};
            })()""")
            ok((r2.get('pa') or 0) > 300 and (r2.get('dl') or 0) <= 60, '② 不相关字段保持不变', r2)

            # 边界 clamp
            await ev("""(function(){
              var t=document.querySelector('#wkRows table[data-wkcat]');
              var th=t.querySelector('tr:first-child th[data-fld="board"]');
              var h=th.querySelector('.col-rs'), r=h.getBoundingClientRect();
              var x=r.right-2, y=r.top+r.height/2;
              function fire(el,type,px,py){el.dispatchEvent(new MouseEvent(type,{bubbles:true,cancelable:true,clientX:px,clientY:py}));}
              fire(h,'mousedown',x,y);
              document.dispatchEvent(new MouseEvent('mousemove',{bubbles:true,clientX:x-800,clientY:y}));
              document.dispatchEvent(new MouseEvent('mouseup',{bubbles:true,clientX:x-800,clientY:y}));
            })()""")
            await asyncio.sleep(0.3)
            r2b = await ev("(function(){var g=JSON.parse(localStorage.getItem('wkColWGlobal')||'{}');return g.board||0})()")
            ok(r2b == 46, '② 列宽边界 clamp≥46', r2b)
            await ev("""(function(){
              var t=document.querySelector('#wkRows table[data-wkcat]');
              var th=t.querySelector('tr:first-child th[data-fld="board"]');
              var h=th.querySelector('.col-rs'), r=h.getBoundingClientRect();
              var x=r.right-2, y=r.top+r.height/2;
              function fire(el,type,px,py){el.dispatchEvent(new MouseEvent(type,{bubbles:true,cancelable:true,clientX:px,clientY:py}));}
              fire(h,'mousedown',x,y);
              document.dispatchEvent(new MouseEvent('mousemove',{bubbles:true,clientX:x+150,clientY:y}));
              document.dispatchEvent(new MouseEvent('mouseup',{bubbles:true,clientX:x+150,clientY:y}));
            })()""")
            await asyncio.sleep(0.3)

            # ③ 跨界面：历史查看表 board 列 = 全局值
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
              if(!t)return {has:false};
              var th=t.querySelector('th[data-fld="board"]');
              var g=JSON.parse(localStorage.getItem('wkColWGlobal')||'{}');
              return {has:true, w:Math.round(th.getBoundingClientRect().width), g:g.board||0};
            })()""")
            ok(r3.get('has') and abs((r3.get('w') or 0) - (r3.get('g') or 0)) <= 2, '③ 跨界面联动（历史表板块列=全局宽度）', r3)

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
