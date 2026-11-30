# -*- coding: utf-8 -*-
"""T-265j 探针：拖拽=本列±Δ、右邻列吸收、其余列严格不变；跨表同字段同步；边界 clamp。夹具：zwt 草稿回填+注入第二类别。"""
import asyncio, json, os, shutil, subprocess, sys, time, urllib.request

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), '..', 'src')))
os.environ.setdefault('APP_SECRET', 'local-dev-secret-not-for-production')
from app.app import make_token  # noqa: E402

CHROME = r"C:\Program Files\Google\Chrome\Application\chrome.exe"
PORT = 9377
BASE = 'http://127.0.0.1:8100'
TK = make_token('zwt')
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
                    return {'__error__': json.dumps(r['exceptionDetails'].get('exception', {}), ensure_ascii=False)[:300]}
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
            await ev("WK.rows.push({category:WK_CATS[1],board:'B2',item:'事项B',progress:'P2',src_card:'',src_name:''});wkRefreshRows();")
            await asyncio.sleep(0.6)

            # 记录初始宽度
            await ev("""window.__W={};(function(){
              var t=document.querySelectorAll('#wkRows table[data-wkcat]');
              [t[0],t[1]].forEach(function(tb,ti){
                ['board','item','progress','src','link','del'].forEach(function(f){
                  var th=tb.querySelector('th[data-fld="'+f+'"]');
                  window.__W[ti+':'+f]=Math.round(th.getBoundingClientRect().width);
                });
              });
            })()""")

            def drag(ti, fld, dx):
                return ev("""(function(){
                  var t=document.querySelectorAll('#wkRows table[data-wkcat]')[%d];
                  var th=t.querySelector('th[data-fld="%s"]');
                  var h=th.querySelector('.col-rs'), r=h.getBoundingClientRect();
                  var x=r.right-2, y=r.top+r.height/2;
                  function fire(el,type,px,py){el.dispatchEvent(new MouseEvent(type,{bubbles:true,cancelable:true,clientX:px,clientY:py}));}
                  fire(h,'mousedown',x,y);
                  document.dispatchEvent(new MouseEvent('mousemove',{bubbles:true,clientX:x+%d,clientY:y}));
                  document.dispatchEvent(new MouseEvent('mouseup',{bubbles:true,clientX:x+%d,clientY:y}));
                })()""" % (ti, fld, dx, dx))

            # ① 表0 board +60 → board+60、item-60；表1 board 同步+60、item 同步-60；progress/src/link/del 不变
            await drag(0, 'board', 60)
            await asyncio.sleep(0.4)
            r1 = await ev("""(function(){
              var t=document.querySelectorAll('#wkRows table[data-wkcat]');
              function w(ti,f){return Math.round(t[ti].querySelector('th[data-fld="'+f+'"]').getBoundingClientRect().width);}
              var d=function(k){return window.__W[k];};
              return {b0:w(0,'board')-d('0:board'), i0:w(0,'item')-d('0:item'),
                      b1:w(1,'board')-d('1:board'), i1:w(1,'item')-d('1:item'),
                      p0:w(0,'progress')-d('0:progress'), s0:w(0,'src')-d('0:src'),
                      l0:w(0,'link')-d('0:link'), d0:w(0,'del')-d('0:del'),
                      p1:w(1,'progress')-d('1:progress'), d1:w(1,'del')-d('1:del')};
            })()""")
            # 不变量断言：delta 受右邻列下限（56-30=26）约束；同字段跨表一致；其余列 0
            ok(abs(r1.get('b0', 0) - 26) <= 3 and abs(r1.get('i0', 0) + 26) <= 3, '① 表0：board+26（受 item 下限约束）/ item-26', r1)
            ok(abs(r1.get('b1', 0) - r1.get('b0', 0)) <= 3 and abs(r1.get('i1', 0) - r1.get('i0', 0)) <= 3,
               '① 表1：同字段同步且 delta 一致', r1)
            rest = [abs(r1.get(k, 0)) <= 3 for k in ('p0', 's0', 'l0', 'd0', 'p1', 'd1')]
            ok(all(rest), '① 其余列严格不变', r1)

            # ② 邻列到下限：board 大幅 +800 → item 停在 30、board 也被限
            await drag(0, 'board', 800)
            await asyncio.sleep(0.4)
            r2 = await ev("""(function(){
              var t=document.querySelectorAll('#wkRows table[data-wkcat]');
              function w(ti,f){return Math.round(t[ti].querySelector('th[data-fld="'+f+'"]').getBoundingClientRect().width);}
              return {i0:w(0,'item'), b0:w(0,'board')};
            })()""")
            ok(r2.get('i0', 0) <= 32 and r2.get('b0', 0) < 700, '② 右邻列下限=调整边界', r2)

            # ③ 左向拖：board -80 → board-80、item+80
            await drag(0, 'board', -80)
            await asyncio.sleep(0.4)
            r3 = await ev("""(function(){
              var t=document.querySelectorAll('#wkRows table[data-wkcat]');
              function w(ti,f){return Math.round(t[ti].querySelector('th[data-fld="'+f+'"]').getBoundingClientRect().width);}
              return {b0:w(0,'board'), i0:w(0,'item')};
            })()""")
            ok(r3.get('b0', 0) >= 46 and r3.get('i0', 0) >= 30, '③ 左向拖拽双向吸收', r3)

            # ④ 持久化：board/item 均入全局映射
            g = await ev("(function(){var g=JSON.parse(localStorage.getItem('wkColWGlobal')||'{}');return {b:g.board||0,i:g.item||0}})()")
            ok((g.get('b') or 0) >= 46 and (g.get('i') or 0) >= 30, '④ 本列+邻列宽度均已持久化', g)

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


if __name__ == '__main__':
    asyncio.run(main())
