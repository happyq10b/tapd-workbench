# -*- coding: utf-8 -*-
"""T-266 探针：UI 改版交互层 —— wxConfirm 对话框 / ⋯ 行尾菜单 / 撤销删除 / 步骤条渲染。"""
import asyncio, json, os, shutil, sqlite3, subprocess, sys, time, urllib.request, urllib.error
from datetime import date

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), '..', 'src')))
os.environ.setdefault('APP_SECRET', 'local-dev-secret-not-for-production')
from app.app import make_token  # noqa: E402

CHROME = r"C:\Program Files\Google\Chrome\Application\chrome.exe"
PORT = 9380
BASE = 'http://127.0.0.1:8100'
DB = 'src/app.db'
P = '__t266_'
D = date.today().isocalendar()
WEEK = '%d年第%d周' % (D[0], D[1])
PASSED = []


def ok(c, m, d=''):
    PASSED.append(bool(c))
    print(('PASS ' if c else 'FAIL ') + m + ((' | ' + str(d)[:200]) if d else ''), flush=True)


def api(tok, path, body=None, method='GET'):
    r = urllib.request.Request(BASE + path, method=method,
                               headers={'Authorization': 'Bearer ' + tok, 'Content-Type': 'application/json'},
                               data=json.dumps(body).encode() if body is not None else None)
    try:
        resp = urllib.request.urlopen(r, timeout=20)
        return resp.status, json.loads(resp.read() or b'{}')
    except urllib.error.HTTPError as e:
        return e.code, {}


def cleanup():
    c = sqlite3.connect(DB, timeout=15); c.execute('PRAGMA busy_timeout=15000')
    for q, a in [
        ("DELETE FROM weekly_report_items WHERE report_id IN (SELECT id FROM weekly_reports WHERE username LIKE ? ESCAPE '~')", (P + '%',)),
        ("DELETE FROM weekly_report_flows WHERE report_id IN (SELECT id FROM weekly_reports WHERE username LIKE ? ESCAPE '~')", (P + '%',)),
        ("DELETE FROM weekly_reports WHERE username LIKE ? ESCAPE '~'", (P + '%',)),
        ("DELETE FROM messages WHERE (receiver LIKE ? ESCAPE '~') OR (sender LIKE ? ESCAPE '~')", (P + '%', P + '%')),
        ("DELETE FROM audit_logs WHERE detail LIKE ? ESCAPE '~'", ('%' + P + '%',)),
        ("DELETE FROM org_appointments WHERE node_id IN (SELECT id FROM org_nodes WHERE name LIKE ? ESCAPE '~')", (P + '%',)),
        ("DELETE FROM org_appointments WHERE member_id IN (SELECT id FROM team_members WHERE name LIKE ? ESCAPE '~')", (P + '%',)),
        ("DELETE FROM org_nodes WHERE name LIKE ? ESCAPE '~'", (P + '%',)),
        ("DELETE FROM team_members WHERE name LIKE ? ESCAPE '~'", (P + '%',)),
        ("DELETE FROM users WHERE username LIKE ? ESCAPE '~'", (P + '%',)),
    ]:
        try:
            c.execute(q, a)
        except Exception as ex:
            print('skip', ex)
    c.commit(); c.close()


def setup():
    cleanup()
    c = sqlite3.connect(DB, timeout=15); c.execute('PRAGMA busy_timeout=15000')
    for u in ('x', 'm1'):
        c.execute("INSERT INTO users(username,password_hash,role,active_seq) VALUES(?,'x','editor',1)", (P + u,))
        c.execute("INSERT INTO team_members(name,account,created_at,status) VALUES(?,?,datetime('now'),'active')", (P + u, P + u))
    mid = {u: c.execute('SELECT id FROM team_members WHERE name=?', (P + u,)).fetchone()[0] for u in ('x', 'm1')}
    did = c.execute("INSERT INTO org_nodes(name,node_type,parent_id,sort) VALUES(?,'dept',0,986)", (P + 'D',)).lastrowid
    g1 = c.execute("INSERT INTO org_nodes(name,node_type,parent_id,sort) VALUES(?,'group',?,987)", (P + 'G1', did)).lastrowid
    for rk, u, n in [('group_leader', 'x', g1), ('member', 'm1', g1)]:
        c.execute("INSERT INTO org_appointments(node_id,member_id,role_key,is_primary,created_at) VALUES(?,?,?,1,datetime('now'))", (n, mid[u], rk))
    c.commit(); c.close()
    tk = {u: make_token(P + u) for u in ('x', 'm1')}
    rows = [{'category': '年度重点工作', 'board': 'B', 'item': 'I', 'progress': 'P'}]
    # m1 提交（走两段式后端语义：save→submit）
    st, b = api(tk['m1'], '/api/weekly/save', {'week': WEEK, 'content': rows, 'extras': '组员备注X'}, 'POST')
    api(tk['m1'], '/api/weekly/submit', {'week': WEEK, 'content': rows, 'extras': '组员备注X', 'report_id': b.get('report_id')}, 'POST')
    # x 自建草稿（撤销删除用）
    st, b = api(tk['x'], '/api/weekly/save?role=group_leader', {'week': WEEK, 'content': rows, 'extras': ''}, 'POST')
    global RID
    RID = b.get('report_id')
    print('夹具就绪 m1 已提交 / x 草稿 id=%s' % RID, flush=True)
    return tk


RID = 0


async def main():
    tk = setup()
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

            async def login(tk_):
                await send('Page.navigate', {'url': BASE + '/'})
                await asyncio.sleep(1)
                await ev("document.cookie=%s;location.href='/';" % json.dumps('tk=%s; path=/; Max-Age=86400' % tk_))
                for _ in range(60):
                    await asyncio.sleep(0.5)
                    if await ev("typeof api==='function'&&typeof ME!=='undefined'&&!!ME"):
                        break
                await asyncio.sleep(1.5)

            await send('Page.enable'); await send('Runtime.enable')
            await login(tk['x'])
            await ev("window.__errs=[];window.addEventListener('error',function(e){window.__errs.push(String(e.message))})")
            await ev("switchPage('weekly')")
            for _ in range(30):
                await asyncio.sleep(0.5)
                if await ev("!!document.querySelector('#wkChildrenBrief .wk-child')"):
                    break
            await asyncio.sleep(1)
            # ① 编辑区上部步骤条 + 集成卡下级状态行
            r1 = await ev("""(function(){
              var steps=document.querySelectorAll('#wkFillSec .wx-steps .wx-step');
              var now=[].slice.call(steps).some(function(s){return s.className.indexOf('now')>=0;});
              var end=[].slice.call(steps).some(function(s){return s.textContent.indexOf('归档')>=0;});
              var child=document.querySelector('#wkChildrenBrief .wk-child');
              return {n:steps.length, now:now, end:end,
                      childHas:!!child, badge:child?!!child.querySelector('.wx-badge'):false,
                      menuBtns:document.querySelectorAll('#wkChildrenBrief .wx-menu-btn').length};
            })()""")
            ok(r1.get('n', 0) == 8 and r1.get('now') and r1.get('end'), '① 编辑区上部步骤条（7 链节点+归档，当前节点高亮）', r1)
            # m1 已提交 → 行应有「审核」主按钮；先审核通过让其进入 reviewed 以出现 ⋯ 菜单
            ok(r1.get('childHas') and r1.get('badge'), '① 下级状态行：色点徽章渲染', r1)
            await ev("(function(){var b=[].slice.call(document.querySelectorAll('#wkChildrenBrief button')).find(function(x){return x.textContent.trim()==='审核';});if(b)b.click();})()")
            for _ in range(20):
                await asyncio.sleep(0.5)
                if await ev("!!document.querySelector('#wkChildrenBrief .wx-view table')"):
                    break
            await asyncio.sleep(0.5)
            await ev("(function(){var b=[].slice.call(document.querySelectorAll('#wkChildrenBrief button')).find(function(x){return x.textContent.trim()==='通过';});if(b)b.click();})()")
            await asyncio.sleep(1.5)
            r2 = await ev("document.querySelectorAll('#wkChildrenBrief .wx-menu-btn').length")
            ok(r2 >= 1, '② 审核通过后行尾出现 ⋯ 菜单', r2)
            # ③ 点 ⋯ → 菜单弹出含「反审核」→ 点击 → wxConfirm 对话框出现 → 确定后打回
            await ev("(function(){var b=document.querySelector('#wkChildrenBrief .wx-menu-btn');if(b)b.click();})()")
            await asyncio.sleep(0.3)
            r3 = await ev("(function(){var p=document.querySelector('#wkChildrenBrief .wx-menu-pop.open');return p?p.textContent:''})()")
            ok('反审核' in r3, '③ ⋯ 菜单弹出且含反审核', r3)
            await ev("(function(){var p=document.querySelector('#wkChildrenBrief .wx-menu-pop.open button.dg');if(p)p.click();})()")
            await asyncio.sleep(0.5)
            dlg = await ev("(function(){var m=document.querySelector('.wx-dialog-mask');return m?m.textContent:''})()")
            ok(isinstance(dlg, str) and '切换' not in dlg and dlg, '③ wxConfirm 对话框出现（替代原生 confirm）', dlg)
            await ev("(function(){var b=document.querySelector('.wx-dialog-mask [data-act=ok]');if(b)b.click();})()")
            await asyncio.sleep(1.5)
            st, h = api(tk['x'], '/api/weekly/history?role=group_leader')
            m1row = [c for c in h.get('children', []) if c['username'] == P + 'm1']
            ok(m1row and m1row[0]['status'] == 'rejected', '③ 反审核生效（m1 → 打回）', m1row)
            # ④ 历史页：own 草稿 ⋯ 菜单 → 删除草稿 → 撤销条出现 → 点撤销 → 草稿仍在
            await ev("wkShow('his')")
            for _ in range(30):
                await asyncio.sleep(0.5)
                if await ev("!!document.querySelector('#histBody .wx-menu-btn')"):
                    break
            await asyncio.sleep(0.8)
            await ev("(function(){var b=document.querySelector('#histBody .wx-menu-btn');if(b)b.click();})()")
            await asyncio.sleep(0.3)
            r4 = await ev("(function(){var p=document.querySelector('#histBody .wx-menu-pop.open');return p?p.textContent:''})()")
            ok('删除草稿' in r4, '④ 历史行 ⋯ 菜单含删除草稿', r4)
            await ev("(function(){var p=document.querySelector('#histBody .wx-menu-pop.open');if(p)p.querySelector('button').click();})()")
            await asyncio.sleep(0.6)
            undo = await ev("!!document.querySelector('.wx-undo')")
            ok(undo, '④ 撤销条出现（删除延迟 5 秒执行）', undo)
            await ev("(function(){var b=document.querySelector('.wx-undo button');if(b)b.click();})()")
            await asyncio.sleep(6)
            c = sqlite3.connect(DB)
            n = c.execute("SELECT count(*) FROM weekly_reports WHERE id=?", (RID,)).fetchone()[0]
            c.close()
            ok(n == 1, '④ 撤销后草稿未被删除（5 秒后仍在库）', RID)
            # ⑤ Esc 关闭菜单 / 无 JS 报错
            await ev("(function(){var b=document.querySelector('#histBody .wx-menu-btn');if(b)b.click();})()")
            await asyncio.sleep(0.3)
            await send('Runtime.evaluate', {'expression': "document.dispatchEvent(new KeyboardEvent('keydown',{key:'Escape',bubbles:true}))", 'returnByValue': True})
            await asyncio.sleep(0.3)
            openp = await ev("document.querySelectorAll('.wx-menu-pop.open').length")
            ok(openp == 0, '⑤ Esc 关闭 ⋯ 菜单', openp)
            errs = await ev('window.__errs')
            ok(not errs, '⑤ 无 JS 报错', errs)
            print('结果: PASS=%d/%d' % (sum(PASSED), len(PASSED)))
    finally:
        cleanup()
        out = subprocess.run(['wmic', 'process', 'where', "name='chrome.exe'", 'get', 'ProcessId,CommandLine',
                              '/FORMAT:CSV'], capture_output=True, text=True).stdout
        for line in out.splitlines():
            if 'cdp_profile_d%d' % PORT in line:
                pid = line.strip().split(',')[-1].strip()
                if pid.isdigit():
                    subprocess.run(['taskkill', '/PID', pid, '/F'], capture_output=True)


asyncio.run(main())
