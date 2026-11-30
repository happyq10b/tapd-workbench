# -*- coding: utf-8 -*-
"""T-263c 探针（一次性验收）：备注 label/旧提示删除/下级备注展示（换行）。"""
import asyncio, json, os, shutil, sqlite3, subprocess, sys, time, urllib.request, urllib.error
from datetime import date
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), '..', 'src')))
os.environ.setdefault('APP_SECRET', 'local-dev-secret-not-for-production')
from app.app import make_token  # noqa: E402

CHROME = r"C:\Program Files\Google\Chrome\Application\chrome.exe"
PORT = 9363
BASE = 'http://127.0.0.1:8100'
DB = os.path.abspath(os.path.join(os.path.dirname(__file__), '..', 'src', 'app.db'))
P = '__t263c_'
WEEK = '%d年第%d周' % date.today().isocalendar()[:2]
PASSED = []
REMARK = '测试备注：风险协调事项，内容较长时应当自动换行展示\n第二行备注'


def ok(c, m, d=''):
    PASSED.append(bool(c))
    print(('PASS ' if c else 'FAIL ') + m + ((' | ' + str(d)[:160]) if d else ''), flush=True)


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
        except Exception as ex:
            print('skip', ex)
    c.commit()
    c.close()


def setup():
    cleanup()
    c = sqlite3.connect(DB, timeout=15)
    c.execute('PRAGMA busy_timeout=15000')
    for u in ('x', 'm1'):
        c.execute("INSERT INTO users(username,password_hash,role,active_seq) VALUES(?,'x','editor',1)", (P + u,))
        c.execute("INSERT INTO team_members(name,account,created_at,status) VALUES(?,?,datetime('now'),'active')", (P + u, P + u))
    mid = {u: c.execute('SELECT id FROM team_members WHERE name=?', (P + u,)).fetchone()[0] for u in ('x', 'm1')}
    did = c.execute("INSERT INTO org_nodes(name,node_type,parent_id,sort) VALUES(?,'dept',0,991)", (P + 'D',)).lastrowid
    g1 = c.execute("INSERT INTO org_nodes(name,node_type,parent_id,sort) VALUES(?,'group',?,992)", (P + 'G1', did)).lastrowid
    for rk, u, n in [('group_leader', 'x', g1), ('member', 'm1', g1)]:
        c.execute("INSERT INTO org_appointments(node_id,member_id,role_key,is_primary,created_at) VALUES(?,?,?,1,datetime('now'))", (n, mid[u], rk))
    c.commit()
    c.close()
    tk = {u: make_token(P + u) for u in ('x', 'm1')}
    api(tk['m1'], '/api/weekly/save', {'week': WEEK, 'content': [], 'extras': REMARK}, 'POST')
    st, b = api(tk['m1'], '/api/weekly/history')
    rid = [r['id'] for r in b['own'] if r['status'] == 'draft'][0]
    api(tk['m1'], '/api/weekly/submit', {'week': WEEK, 'content': [], 'extras': REMARK, 'report_id': rid}, 'POST')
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
            await login(tk['x'])
            await ev("window.__errs=[];window.addEventListener('error',function(e){window.__errs.push(String(e.message))})")
            await ev("switchPage('weekly')")
            for _ in range(30):
                await asyncio.sleep(0.5)
                if await ev("!!document.getElementById('wkExtras')"):
                    break
            await asyncio.sleep(1)
            r1 = await ev("""(function(){
              var lab=document.getElementById('wkFillSec').textContent.indexOf('备注')>=0;
              var old=document.getElementById('wkBody').textContent.indexOf('提交后进入')>=0;
              var rm=document.querySelector('#wkChildrenBrief .wk-remark');
              var cs=rm?getComputedStyle(rm).whiteSpace:null;
              return {lab:lab,old:old,remark:!!rm,text:rm?rm.textContent.slice(0,40):'',ws:cs,second:rm?rm.textContent.indexOf('第二行')>=0:false};
            })()""")
            ok(r1.get('lab') and not r1.get('old'), '① 备注 label 已改、旧提示已删', r1)
            ok(r1.get('remark') and r1.get('second') and r1.get('ws') == 'pre-wrap', '② 下级备注在周报集成卡展示且支持换行', r1)
            errs = await ev('window.__errs')
            ok(not errs, '③ 无 JS 报错', errs)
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
