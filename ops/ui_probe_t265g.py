# -*- coding: utf-8 -*-
"""T-265g 探针：周报集成卡下级备注行内化（省略+点击展开）。夹具 __t265g_。"""
import asyncio, json, os, shutil, sqlite3, subprocess, sys, time, urllib.request, urllib.error
from datetime import date

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), '..', 'src')))
os.environ.setdefault('APP_SECRET', 'local-dev-secret-not-for-production')
from app.app import make_token  # noqa: E402

CHROME = r"C:\Program Files\Google\Chrome\Application\chrome.exe"
PORT = 9369
BASE = 'http://127.0.0.1:8100'
DB = os.path.abspath(os.path.join(os.path.dirname(__file__), '..', 'src', 'app.db'))
P = '__t265g_'
WEEK = '%d年第%d周' % date.today().isocalendar()[:2]
REMARK = '集成卡探针备注：内容较长用于验证溢出省略与点击展开的交互行为测试测试测试测试测试'
PASSED = []


def ok(c, m, d=''):
    PASSED.append(bool(c))
    print(('PASS ' if c else 'FAIL ') + m + ((' | ' + str(d)[:180]) if d else ''), flush=True)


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
    for u in ('x', 'm1'):
        c.execute("INSERT INTO users(username,password_hash,role,active_seq) VALUES(?,'x','editor',1)", (P + u,))
        c.execute("INSERT INTO team_members(name,account,created_at,status) VALUES(?,?,datetime('now'),'active')", (P + u, P + u))
    mid = {u: c.execute('SELECT id FROM team_members WHERE name=?', (P + u,)).fetchone()[0] for u in ('x', 'm1')}
    did = c.execute("INSERT INTO org_nodes(name,node_type,parent_id,sort) VALUES(?,'dept',0,985)", (P + 'D',)).lastrowid
    g1 = c.execute("INSERT INTO org_nodes(name,node_type,parent_id,sort) VALUES(?,'group',?,986)", (P + 'G1', did)).lastrowid
    for rk, u, n in [('group_leader', 'x', g1), ('member', 'm1', g1)]:
        c.execute("INSERT INTO org_appointments(node_id,member_id,role_key,is_primary,created_at) VALUES(?,?,?,1,datetime('now'))", (n, mid[u], rk))
    c.commit()
    c.close()
    tk = {u: make_token(P + u) for u in ('x', 'm1')}
    rows = [{'category': '年度重点工作', 'board': 'B1', 'item': '事项A', 'progress': 'P1'}]
    tk_m1 = tk['m1']
    body = json.dumps({'week': WEEK, 'content': rows, 'extras': REMARK}).encode()
    r = urllib.request.Request(BASE + '/api/weekly/submit', method='POST', data=body,
                               headers={'Authorization': 'Bearer ' + tk_m1, 'Content-Type': 'application/json'})
    urllib.request.urlopen(r, timeout=15)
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
                if await ev("!!document.getElementById('wkChildrenBrief')"):
                    break
            await asyncio.sleep(1.2)
            r1 = await ev("""(function(){
              var rm=document.querySelector('#wkChildrenBrief .wk-remark-inline');
              if(!rm)return {has:false, old:document.querySelector('#wkChildrenBrief .wk-remark')?1:0};
              var ws1=getComputedStyle(rm).whiteSpace;
              rm.click();
              var open=rm.classList.contains('open'), ws2=getComputedStyle(rm).whiteSpace;
              rm.click();
              var ws3=getComputedStyle(rm).whiteSpace;
              return {has:true, old:0, ws1:ws1, open:open, ws2:ws2, ws3:ws3};
            })()""")
            ok(r1.get('has') and not r1.get('old'), '① 集成卡下级备注为行内样式（无独立块）', r1)
            ok(r1.get('ws1') == 'nowrap' and r1.get('open') and r1.get('ws2') == 'pre-wrap' and r1.get('ws3') == 'nowrap',
               '① 省略→点击展开→再点收起', r1)
            errs = await ev('window.__errs')
            ok(not errs, '② 无 JS 报错', errs)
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
