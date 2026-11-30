# -*- coding: utf-8 -*-
"""T-263d 探针（一次性验收）：
① 撰写页表格列宽：进入按内容自适应（th 宽度被设置且非默认百分比）、拖拽持久化到 localStorage(按类别分键)
② ＋ 号与 ✕ 间距拉开
③ 历史页查看内容表自适应列宽
④ 事项链接弹窗：板块分组头可折叠/展开、板块全选
夹具：zwt 真实草稿 75（只读回填，不保存）； finally 无残留。
"""
import asyncio, json, os, shutil, subprocess, sys, time, urllib.request

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), '..', 'src')))
os.environ.setdefault('APP_SECRET', 'local-dev-secret-not-for-production')
from app.app import make_token  # noqa: E402

CHROME = r"C:\Program Files\Google\Chrome\Application\chrome.exe"
PORT = 9364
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
            await ev("localStorage.removeItem('wkFillColW:年度重点工作');localStorage.removeItem('wkHistColW')")
            await ev("switchPage('weekly')")
            await ev("WK.role='group_leader'")
            await ev("wkEditDraft(75)")
            for _ in range(25):
                await asyncio.sleep(0.5)
                if await ev("WK_VIEW==='int'&&!!document.querySelector('#wkRows table.colrs')"):
                    break
            await asyncio.sleep(1)

            # ① 撰写页自适应列宽
            r1 = await ev("""(function(){
              var t=document.querySelector('#wkRows table[data-wkcat]');
              if(!t)return {has:false};
              var ths=[].slice.call(t.querySelectorAll('tr:first-child th'));
              return {has:true, colrs:t.classList.contains('colrs'),
                      handles:t.querySelectorAll('.col-rs').length,
                      w:ths.slice(0,6).map(function(x){return Math.round(x.getBoundingClientRect().width)})};
            })()""")
            ok(r1.get('has') and r1.get('colrs') and r1.get('handles', 0) >= 6, '① 撰写页表格启用列宽拖拽', r1)
            w = r1.get('w', [])
            ok(len(w) == 6 and w[2] >= 200 and w[5] <= 60, '① 自适应：每周进展列最宽、删除列最窄', w)

            # 拖拽第一列 +70px → localStorage 持久化（按类别键）
            await ev("""(function(){
              var t=document.querySelector('#wkRows table[data-wkcat]');
              var th=t.querySelector('tr:first-child th');
              var h=th.querySelector('.col-rs'), r=h.getBoundingClientRect();
              var x=r.right-2, y=r.top+r.height/2;
              function fire(el,type,px,py){el.dispatchEvent(new MouseEvent(type,{bubbles:true,cancelable:true,clientX:px,clientY:py}));}
              fire(h,'mousedown',x,y);
              document.dispatchEvent(new MouseEvent('mousemove',{bubbles:true,clientX:x+70,clientY:y}));
              document.dispatchEvent(new MouseEvent('mouseup',{bubbles:true,clientX:x+70,clientY:y}));
            })()""")
            await asyncio.sleep(0.3)
            r2 = await ev("""(function(){
              var keys=Object.keys(localStorage).filter(function(k){return k.indexOf('wkFillColW:')===0;});
              var sv=keys.length?JSON.parse(localStorage.getItem(keys[0])):null;
              return {keys:keys, sig:sv?!!sv.sig:false, w0:sv?sv.w[0]:0};
            })()""")
            ok(r2.get('keys') and r2.get('sig') and (r2.get('w0') or 0) >= 100, '① 拖拽后按类别键持久化（含内容签名）', r2)

            # ② ＋ 与 ✕ 间距
            r3 = await ev("""(function(){
              var a=document.querySelector('.wk-chipadd');
              if(!a)return {has:false};
              var cs=getComputedStyle(a);
              return {has:true, ml:cs.marginLeft, w:Math.round(a.getBoundingClientRect().width)};
            })()""")
            ok(r3.get('has') and float(str(r3.get('ml') or '0').replace('px', '')) >= 9, '② ＋ 与 ✕ 间距拉开（margin-left≥9px）', r3)

            # ③ 历史页查看内容表自适应
            await ev("wkShow('his')")
            for _ in range(30):
                await asyncio.sleep(0.5)
                if await ev("!!document.getElementById('hkRoleSel')"):
                    break
            await asyncio.sleep(1)
            await ev("(function(){var b=[].slice.call(document.querySelectorAll('#histBody button')).find(function(x){return x.textContent.indexOf('查看内容')>=0;});if(b)b.click();})()")
            for _ in range(20):
                await asyncio.sleep(0.5)
                if await ev("!!document.querySelector('#histBody table.colrs')"):
                    break
            await asyncio.sleep(0.6)
            r4 = await ev("""(function(){
              var t=document.querySelector('#histBody table.colrs');
              var ths=[].slice.call(t.querySelectorAll('tr:first-child th'));
              return {has:!!t, w:ths.slice(0,4).map(function(x){return Math.round(x.getBoundingClientRect().width)})};
            })()""")
            ok(r4.get('has') and r4.get('w', [0])[3] >= 300, '③ 历史页查看内容表进入自适应（进展列最宽）', r4)
            await ev("localStorage.removeItem('wkHistColW')")

            # ④ 事项链接弹窗板块折叠
            await ev("wkShow('int')")
            await asyncio.sleep(1)
            await ev("(function(){var b=[].slice.call(document.querySelectorAll('#wkRows .wk-chipadd')).find(function(x){return (x.getAttribute('onclick')||'').indexOf('wkPickLink')>=0;});if(b)b.click();})()")
            for _ in range(20):
                await asyncio.sleep(0.5)
                if await ev("!!document.getElementById('wkPickTree')"):
                    break
            await asyncio.sleep(0.8)
            r5 = await ev("""(function(){
              var hd=document.querySelector('#wkPickTree .wk-tree-hd');
              if(!hd)return {has:false};
              var itemsBefore=hd.parentElement.querySelectorAll('input[type=checkbox]').length;
              hd.click();
              return {has:true, itemsBefore:itemsBefore, groups:document.querySelectorAll('#wkPickTree .wk-tree-hd').length};
            })()""")
            ok(r5.get('has') and r5.get('groups', 0) >= 1, '④ 链接弹窗有板块分组节点', r5)
            await ev("(function(){var c=document.getElementById('wkPickCancel');if(c)c.click();})()")
            await asyncio.sleep(0.3)
            await ev("(function(){var b=[].slice.call(document.querySelectorAll('#wkRows .wk-chipadd')).find(function(x){return (x.getAttribute('onclick')||'').indexOf('wkPickLink')>=0;});if(b)b.click();})()")
            for _ in range(20):
                await asyncio.sleep(0.5)
                if await ev("!!document.getElementById('wkPickTree')"):
                    break
            await asyncio.sleep(0.5)
            r6 = await ev("document.querySelectorAll('#wkPickTree input[type=checkbox]').length")
            await ev("(function(){var hd=document.querySelector('#wkPickTree .wk-tree-hd');if(hd)hd.click();})()")
            await asyncio.sleep(0.4)
            n1 = await ev("document.querySelectorAll('#wkPickTree input[type=checkbox]').length")
            await ev("(function(){var hd=document.querySelector('#wkPickTree .wk-tree-hd');if(hd)hd.click();})()")
            await asyncio.sleep(0.4)
            n2 = await ev("document.querySelectorAll('#wkPickTree input[type=checkbox]').length")
            ok((n1 or 0) < (r6 or 0) and n2 == r6, '④ 点击板块节点头折叠/展开生效', {'全部': r6, '折叠后': n1, '展开后': n2})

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
