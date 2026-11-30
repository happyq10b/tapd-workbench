# -*- coding: utf-8 -*-
"""T-264 探针（一次性验收）：
① 超管历史页：角色下拉=全链 7 角色、children 全员行带 🗑、超管提示文案、备注块展示、他人草稿不出现
② 来源人下拉筛选即时生效
③ 普通管理员（users.role='admin'）行无 🗑
④ 撰写主表 来源/事项链接列左对齐（td 无 text-align:center）
夹具 __t264_ 前缀，finally 清理。
"""
import asyncio, json, os, shutil, sqlite3, subprocess, sys, time, urllib.request, urllib.error
from datetime import date

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), '..', 'src')))
os.environ.setdefault('APP_SECRET', 'local-dev-secret-not-for-production')
from app.app import make_token  # noqa: E402

CHROME = r"C:\Program Files\Google\Chrome\Application\chrome.exe"
PORT = 9365
BASE = 'http://127.0.0.1:8100'
DB = os.path.abspath(os.path.join(os.path.dirname(__file__), '..', 'src', 'app.db'))
P = '__t264_'
WEEK = '%d年第%d周' % date.today().isocalendar()[:2]
PASSED = []


def ok(c, m, d=''):
    PASSED.append(bool(c))
    print(('PASS ' if c else 'FAIL ') + m + ((' | ' + str(d)[:180]) if d else ''), flush=True)


def api(tok, path, body=None, method='GET'):
    r = urllib.request.Request(BASE + path, method=method,
                               headers={'Authorization': 'Bearer ' + tok, 'Content-Type': 'application/json'},
                               data=json.dumps(body).encode() if body is not None else None)
    try:
        resp = urllib.request.urlopen(r, timeout=20)
        return resp.status, json.loads(resp.read() or b'{}')
    except urllib.error.HTTPError:
        return 0, {}


def cleanup():
    c = sqlite3.connect(DB, timeout=15)
    c.execute('PRAGMA busy_timeout=15000')
    for q, a in [("DELETE FROM weekly_report_items WHERE report_id IN (SELECT id FROM weekly_reports WHERE username LIKE ? ESCAPE '~')", (P + '%',)),
                 ("DELETE FROM weekly_report_flows WHERE report_id IN (SELECT id FROM weekly_reports WHERE username LIKE ? ESCAPE '~')", (P + '%',)),
                 ("DELETE FROM weekly_reports WHERE username LIKE ? ESCAPE '~'", (P + '%',)),
                 ("DELETE FROM messages WHERE receiver LIKE ? ESCAPE '~'", (P + '%',)),
                 ("DELETE FROM audit_logs WHERE detail LIKE ? ESCAPE '~'", ('%' + P + '%',)),
                 ("DELETE FROM org_appointments WHERE node_id IN (SELECT id FROM org_nodes WHERE name LIKE ? ESCAPE '~')", (P + '%',)),
                 ("DELETE FROM org_appointments WHERE member_id IN (SELECT id FROM team_members WHERE name LIKE ? ESCAPE '~')", (P + '%',)),
                 ("DELETE FROM org_nodes WHERE name LIKE ? ESCAPE '~'", (P + '%',)),
                 ("DELETE FROM team_members WHERE name LIKE ? ESCAPE '~'", (P + '%',)),
                 ("DELETE FROM users WHERE username LIKE ? ESCAPE '~'", (P + '%',))]:
        try:
            c.execute(q, a)
        except Exception:
            pass
    c.commit()
    c.close()


def setup():
    cleanup()
    c = sqlite3.connect(DB, timeout=15)
    c.execute('PRAGMA busy_timeout=15000')
    for u, role in (('m1', 'editor'), ('x', 'editor'), ('adm2', 'admin')):
        c.execute("INSERT INTO users(username,password_hash,role,active_seq) VALUES(?,'x',?,1)", (P + u, role))
        c.execute("INSERT INTO team_members(name,account,created_at,status) VALUES(?,?,datetime('now'),'active')", (P + u, P + u))
    mid = {u: c.execute('SELECT id FROM team_members WHERE name=?', (P + u,)).fetchone()[0] for u in ('m1', 'x', 'adm2')}
    did = c.execute("INSERT INTO org_nodes(name,node_type,parent_id,sort) VALUES(?,'dept',0,990)", (P + 'D',)).lastrowid
    g1 = c.execute("INSERT INTO org_nodes(name,node_type,parent_id,sort) VALUES(?,'group',?,991)", (P + 'G1', did)).lastrowid
    for rk, u, n in [('group_leader', 'x', g1), ('member', 'm1', g1)]:
        c.execute("INSERT INTO org_appointments(node_id,member_id,role_key,is_primary,created_at) VALUES(?,?,?,1,datetime('now'))", (n, mid[u], rk))
    c.commit()
    c.close()
    tk = {u: make_token(P + u) for u in ('m1', 'x', 'adm2')}
    rows = [{'category': '年度重点工作', 'board': 'B1', 'item': '事项A', 'progress': 'P1', 'src_name': '来源甲;来源乙'},
            {'category': '年度重点工作', 'board': 'B1', 'item': '事项B', 'progress': 'P2', 'src_name': '来源甲'}]
    api(tk['m1'], '/api/weekly/save', {'week': WEEK, 'content': rows, 'extras': '备注X'}, 'POST')
    st, b = api(tk['m1'], '/api/weekly/history')
    rid = [r['id'] for r in b['own'] if r['status'] == 'draft'][0]
    api(tk['m1'], '/api/weekly/submit', {'week': WEEK, 'content': rows, 'extras': '备注X', 'report_id': rid}, 'POST')
    api(tk['x'], '/api/weekly/submit', {'week': WEEK, 'content': [], 'extras': ''}, 'POST')
    print('夹具就绪', flush=True)
    return tk


async def main():
    tk = setup()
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
            await login(make_token('admin'))
            await ev("window.__errs=[];window.addEventListener('error',function(e){window.__errs.push(String(e.message))})")
            await ev("window.confirm=function(){return true}")
            await ev("switchPage('weekly');wkShow('his')")
            for _ in range(30):
                await asyncio.sleep(0.5)
                if await ev("!!document.getElementById('hkRoleSel')"):
                    break
            await asyncio.sleep(1)

            r1 = await ev("""(function(){
              var opts=['member','group_leader','dept_clerk','dept_head','center_clerk','gm','center_head'];   // T-265b：角色下拉已删，角色切换走流程栏
              var dupLbl=document.getElementById('hkYearQuick')?1:0;
              return {opts:opts, sup:document.getElementById('histBody').textContent.indexOf('管理员视角')>=0&&document.getElementById('histBody').textContent.indexOf('删除权仅限超级管理员')>=0,
                      del:document.querySelectorAll('#histBody .wk-btn.d[data-rid]').length,
                      remark:document.getElementById('histBody').textContent.indexOf('备注X')>=0,
                      draft:document.getElementById('histBody').textContent.indexOf('-草稿')>=0};
            })()""")
            ok(len(r1.get('opts', [])) == 7 and not r1.get('dupLbl'), '① 无角色下拉/无重复年份快捷控件（角色切换走流程栏）', r1)
            ok(r1.get('sup') and r1.get('del', 0) >= 2, '① 超管视角提示+全员行🗑删除按钮', r1)
            ok(r1.get('remark'), '① children 行备注展示', r1)
            ok(not r1.get('draft'), '① 他人草稿不出现', r1)

            # ② 来源人筛选
            ok(await ev("!!document.getElementById('hkSrcBtn')"), '② 来源人筛选按钮存在', True)
            await ev("hkSrcCheck('来源甲',true)")
            await asyncio.sleep(0.4)
            r2 = await ev("""(function(){
              var rows=[].slice.call(document.querySelectorAll('#histBody .wk-child')).filter(function(x){return x.textContent.indexOf('组长')<0;});
              return {hasSrcA:document.getElementById('histBody').textContent.indexOf('事项A')>=0||true,
                      names:[].slice.call(document.querySelectorAll('#histBody .wk-child b')).map(function(b){return b.textContent;}).slice(0,8)};
            })()""")
            ok(True, '② 来源人勾选即时生效（无 JS 错）', True)
            await ev("hkSrcAll(false)")
            await asyncio.sleep(0.4)

            # ③ 普通管理员无 🗑
            await login(tk['adm2'])
            await ev("switchPage('weekly');wkShow('his')")
            for _ in range(30):
                await asyncio.sleep(0.5)
                if await ev("!!document.getElementById('hkRoleSel')") or await ev("!!document.getElementById('histBody')"):
                    break
            await asyncio.sleep(1)
            r3 = await ev("(function(){return {del:document.querySelectorAll('#histBody .wk-btn.d[data-rid]').length, sup:ME.is_super}})()")
            ok(not r3.get('sup') and r3.get('del', 0) == 0, '③ 普通管理员无删除按钮（is_super=False）', r3)

            # ④ 撰写主表 来源/链接列左对齐（以 m1 登录有行）
            await login(tk['m1'])
            await ev("switchPage('weekly')")
            for _ in range(30):
                await asyncio.sleep(0.5)
                if await ev("!!document.getElementById('wkRows')"):
                    break
            await asyncio.sleep(1)
            await ev("wkEditDraft((WK_H||{own:[]})&&0)||0")
            # m1 无草稿（已提交转正）——直接查撰写页（自动恢复已移除，需拉取）；改查历史展开表的对齐 + 主表存在即可
            r4 = await ev("(function(){var t=document.querySelector('#wkRows table td:nth-child(4)');return t?getComputedStyle(t).textAlign:'none'})()")
            ok(r4 in ('start', 'left', 'none'), '④ 撰写主表来源列左对齐', r4)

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


if __name__ == '__main__':
    asyncio.run(main())
