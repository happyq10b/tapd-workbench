# -*- coding: utf-8 -*-
"""T-241 验证（CDP）：【普通看板】移入方案选择弹窗 + 方案列表 5 行限高。

① 综合模式进行中按钮文案恒为【综合看板】（不再变【普通看板】），蓝底 .on 激活
② 弹窗内有【普通看板】按钮；点击 → 退出综合模式并恢复进入前看板选择
③ 未在综合模式时点【普通看板】= 等同取消（不退出、不报错）
④ 方案列表 > 5 条时只露 5 行、可滚动（overflow-y:auto）
⑤ 方案 ≤ 5 条时无滚动条
⑥ 模式中再点【综合看板】= 重开方案选择弹窗（不退出）

全部用页面内 stub，不写库、不起夹具；跑完关浏览器。
"""
import asyncio, json, os, shutil, subprocess, sys, time, urllib.request

sys.path.insert(0, r'E:/WB缓存/2026-10-26-15-55-08/src')
sys.path.insert(0, r'E:/WB缓存/2026-10-26-15-55-08/ops')
os.environ.setdefault('APP_SECRET', 'local-dev-secret-not-for-production')
from app.app import make_token

TOK = make_token('admin')
BASE = 'http://127.0.0.1:8100'

OK = []
def ok(cond, label):
    OK.append(bool(cond))
    print(('PASS ' if cond else 'FAIL ') + label)


def schemes(n, tag):
    """生成 n 条 stub 方案（id 从 9001 起，避免撞真实 id 语义）。"""
    out = []
    for i in range(n):
        out.append({'id': 9001 + i, 'name': '%s方案%d' % (tag, i + 1), 'owner': 'admin',
                    'owner_name': '管理员', 'cols_count': 9 + i, 'status': 'active' if i == 0 else 'exited',
                    'self': True})
    return out


async def main():
    profile = os.path.join(os.environ.get('TEMP', '.'), 'cdp_t241')
    shutil.rmtree(profile, ignore_errors=True)
    proc = subprocess.Popen([r'C:\Program Files\Google\Chrome\Application\chrome.exe', '--headless=new',
                             '--disable-gpu', '--no-first-run', '--window-size=1440,900',
                             '--remote-debugging-port=9711', '--user-data-dir=' + profile, 'about:blank'],
                            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    w = None
    try:
        for _ in range(60):
            try:
                urllib.request.urlopen('http://127.0.0.1:9711/json/version', timeout=2)
                break
            except Exception:
                time.sleep(0.5)
        import websockets
        targets = json.loads(urllib.request.urlopen('http://127.0.0.1:9711/json', timeout=5).read())
        ws = [t['webSocketDebuggerUrl'] for t in targets if t.get('type') == 'page'][0]
        w = await websockets.connect(ws, max_size=50 * 1024 * 1024)
        pending, seq = {}, [0]

        async def reader():
            try:
                while True:
                    m = json.loads(await w.recv())
                    if m.get('id') is not None and m['id'] in pending:
                        f = pending.pop(m['id'])
                        if f and not f.done():
                            f.set_result(m)
            except Exception:
                pass  # 浏览器关闭/连接结束时静默退出

        async def send(mm, p=None):
            seq[0] += 1
            f = asyncio.get_event_loop().create_future()
            pending[seq[0]] = f
            await w.send(json.dumps({'id': seq[0], 'method': mm, 'params': p or {}}))
            return (await asyncio.wait_for(f, timeout=30)).get('result', {})

        async def ev(e, aw=False):
            r = await send('Runtime.evaluate', {'expression': e, 'returnByValue': True, 'awaitPromise': aw})
            if r.get('exceptionDetails'):
                return {'__error__': json.dumps(r['exceptionDetails'].get('exception', {}), ensure_ascii=False)[:300]}
            return r.get('result', {}).get('value')

        asyncio.get_event_loop().create_task(reader())
        await send('Page.enable')
        await send('Runtime.enable')
        await send('Page.navigate', {'url': BASE + '/'})
        await asyncio.sleep(1)
        await ev("document.cookie=%s;location.href='/'" % json.dumps('tk=%s; path=/; Max-Age=86400' % TOK))
        for _ in range(90):
            await asyncio.sleep(0.5)
            if await ev("typeof ME!=='undefined'&&!!ME") is True:
                break
        await asyncio.sleep(2)

        # ── ① 模式中按钮文案恒为【综合看板】+ 激活态 ──
        r1 = await ev("""(function(){
          SYN_MODE={name:'核算部',names:['核算部'],nodeIds:[4]};
          applySynBtn();
          const b=document.getElementById('bandSynBtn');
          return {text:b.textContent.trim(), on:b.classList.contains('on'), title:b.title};
        })()""")
        ok(isinstance(r1, dict) and r1.get('text') == '综合看板' and r1.get('on') is True,
           '① 综合模式中按钮文案=综合看板 + 蓝底激活（%s）' % r1)

        # ── ② 弹窗内【普通看板】按钮存在，点击退出并恢复进入前看板 ──
        r2 = await ev("""(function(){
          SYN_PREV_BOARDS=new Set(['PREV_BOARD_A','PREV_BOARD_B']);
          curBoards=new Set(['SYN_BOARD_X']);
          applySynBtn();
          openModal('synMyModal');
          const btn=document.getElementById('synMyNormalBtn');
          return {exists:!!btn, visible:btn?btn.offsetParent!==null:false, text:btn?btn.textContent.trim():''};
        })()""")
        ok(isinstance(r2, dict) and r2.get('exists') and r2.get('visible') and r2.get('text') == '普通看板',
           '② 方案弹窗内出现【普通看板】按钮（%s）' % r2)
        r2b = await ev("""(async function(){
          document.getElementById('synMyNormalBtn').click();
          await new Promise(function(r){setTimeout(r,300);});
          return {syn:SYN_MODE, cur:[...(curBoards||[])].sort(),
                  modal:getComputedStyle(document.getElementById('synMyModal')).display,
                  text:document.getElementById('bandSynBtn').textContent.trim(),
                  on:document.getElementById('bandSynBtn').classList.contains('on')};
        })()""", aw=True)
        ok(isinstance(r2b, dict) and r2b.get('syn') is None and r2b.get('modal') == 'none'
           and r2b.get('cur') == ['PREV_BOARD_A', 'PREV_BOARD_B'] and r2b.get('on') is False,
           '② 点【普通看板】→ 退出综合模式、恢复进入前看板、弹窗关闭（%s）' % r2b)

        # ── ③ 未在综合模式时点【普通看板】= 等同取消 ──
        r3 = await ev("""(async function(){
          openModal('synMyModal');
          document.getElementById('synMyNormalBtn').click();
          await new Promise(function(r){setTimeout(r,200);});
          return {syn:SYN_MODE, modal:getComputedStyle(document.getElementById('synMyModal')).display,
                  cur:[...(curBoards||[])].sort()};
        })()""", aw=True)
        ok(isinstance(r3, dict) and r3.get('syn') is None and r3.get('modal') == 'none'
           and r3.get('cur') == ['PREV_BOARD_A', 'PREV_BOARD_B'],
           '③ 普通模式下点【普通看板】= 仅关闭弹窗、看板不变（%s）' % r3)

        # ── ④ 6 条方案 → 只露 5 行 + 可滚动 ──
        stub6 = json.dumps([{'nid': 4, 'dept_name': '核算部', 'schemes': schemes(6, 'S')}], ensure_ascii=False)
        expr4 = ("(async function(){"
                 "SYN_MY={names:['核算部'],nids:[4],items:" + stub6 + ",pick:{}};"
                 "SYN_MY.items[0].schemes.forEach(function(s){SYN_MY.pick[s.id]=(s.status==='active');});"
                 "openModal('synMyModal');synPaintMy();"
                 "await new Promise(function(r){setTimeout(r,150);});"
                 "var box=document.getElementById('synMyList');"
                 "var rows=[].slice.call(box.querySelectorAll('.syn-my-row'));"
                 "var bb=box.getBoundingClientRect();"
                 "var visible=rows.filter(function(x){var r=x.getBoundingClientRect();return r.bottom<=bb.bottom+1&&r.top>=bb.top-1;}).length;"
                 "return {n:rows.length,visible:visible,ch:Math.round(box.clientHeight),sh:box.scrollHeight,"
                 "ov:getComputedStyle(box).overflowY,rowH:Math.round(rows[0].getBoundingClientRect().height)};"
                 "})()")
        r4 = await ev(expr4, aw=True)
        ok(isinstance(r4, dict) and r4.get('n') == 6 and r4.get('visible') == 5
           and r4.get('sh', 0) > r4.get('ch', 0) and r4.get('ov') == 'auto',
           '④ 6 条方案只露 5 行 + overflow-y:auto + 可滚动（%s）' % r4)

        # ── ⑤ 5 条方案 → 无滚动 ──
        stub5 = json.dumps([{'nid': 4, 'dept_name': '核算部', 'schemes': schemes(5, 'F')}], ensure_ascii=False)
        expr5 = ("(async function(){"
                 "SYN_MY={names:['核算部'],nids:[4],items:" + stub5 + ",pick:{}};"
                 "SYN_MY.items[0].schemes.forEach(function(s){SYN_MY.pick[s.id]=(s.status==='active');});"
                 "synPaintMy();"
                 "await new Promise(function(r){setTimeout(r,150);});"
                 "var box=document.getElementById('synMyList');"
                 "return {n:box.querySelectorAll('.syn-my-row').length,ch:Math.round(box.clientHeight),"
                 "sh:box.scrollHeight,ov:getComputedStyle(box).overflowY,maxH:box.style.maxHeight};"
                 "})()")
        r5 = await ev(expr5, aw=True)
        ok(isinstance(r5, dict) and r5.get('n') == 5 and r5.get('sh') == r5.get('ch')
           and r5.get('ov') != 'auto',
           '⑤ 5 条方案无滚动条（%s）' % r5)

        # ── ⑥ 模式中再点【综合看板】= 重开弹窗，不退出 ──
        r6 = await ev("""(async function(){
          closeModal('synMyModal');
          SYN_MODE={name:'核算部',names:['核算部'],nodeIds:[4]};
          applySynBtn();
          const bak=window.synPickAndEnter;
          let called=0,got='none';
          window.synPickAndEnter=async function(nds){called++;got=nds;};
          await toggleSynMode();
          window.synPickAndEnter=bak;
          const out={syn:!!SYN_MODE, called:called, got:(got===undefined?'undefined':got)};
          SYN_MODE=null; applySynBtn();
          return out;
        })()""", aw=True)
        ok(isinstance(r6, dict) and r6.get('syn') is True and r6.get('called') == 1
           and r6.get('got') == 'undefined',
           '⑥ 模式中再点【综合看板】→ 调起方案弹窗（不再传架构参数）、不退出（%s）' % r6)

    finally:
        try:
            if w:
                await w.close()
        except Exception:
            pass
        proc.terminate()
        try:
            proc.wait(timeout=10)
        except Exception:
            proc.kill()


if __name__ == '__main__':
    asyncio.run(main())
    print('结果: %d PASS / %d FAIL' % (sum(1 for x in OK if x), sum(1 for x in OK if not x)))
    sys.exit(0 if all(OK) else 1)
