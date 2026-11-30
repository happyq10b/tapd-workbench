# -*- coding: utf-8 -*-
"""T-265i 探针 v2（夹具版，不依赖真实数据）：链接 chip 化限宽省略。夹具 __t265i_。"""
import asyncio, json, os, shutil, sqlite3, subprocess, sys, time, urllib.request, urllib.error

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), '..', 'src')))
os.environ.setdefault('APP_SECRET', 'local-dev-secret-not-for-production')
from app.app import make_token  # noqa: E402

CHROME = r"C:\Program Files\Google\Chrome\Application\chrome.exe"
PORT = 9376
BASE = 'http://127.0.0.1:8100'
DB = os.path.abspath(os.path.join(os.path.dirname(__file__), '..', 'src', 'app.db'))
P = '__t265i_'
PASSED = []


def ok(c, m, d=''):
    PASSED.append(bool(c))
    print(('PASS ' if c else 'FAIL ') + m + ((' | ' + str(d)[:200]) if d else ''), flush=True)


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
    c.execute("INSERT INTO users(username,password_hash,role,active_seq) VALUES(?,'x','editor',1)", (P + 'm1',))
    c.execute("INSERT INTO team_members(name,account,created_at,status) VALUES(?,?,datetime('now'),'active')", (P + 'm1', P + 'm1'))
    mid = c.execute('SELECT id FROM team_members WHERE name=?', (P + 'm1',)).fetchone()[0]
    g = c.execute("INSERT INTO org_nodes(name,node_type,parent_id,sort) VALUES(?,'group',0,984)", (P + 'G',)).lastrowid
    c.execute("INSERT INTO org_appointments(node_id,member_id,role_key,is_primary,created_at) VALUES(?,?,?,1,datetime('now'))", (g, mid, 'member'))
    c.commit()
    c.close()
    print('夹具就绪', flush=True)
    return make_token(P + 'm1')


async def main():
    TK = setup()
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
            await ev("switchPage('weekly')")
            for _ in range(30):
                await asyncio.sleep(0.5)
                if await ev("!!document.getElementById('wkRows')"):
                    break
            await asyncio.sleep(1)

            # 塞入带超长链接名的行 → 保存草稿 → 回填（走完整真实链路）
            await ev("WK.rows=[{category:'年度重点工作',board:'B1',item:'I',progress:'P',src_card:'XCARD1;XCARD2',src_name:''}];")
            await ev("wkSave()")
            for _ in range(20):
                await asyncio.sleep(0.5)
                if await ev("document.getElementById('toast').textContent.indexOf('已保存')>=0"):
                    break
            await asyncio.sleep(1)
            await ev("wkShow('his')")
            await asyncio.sleep(1)
            rid = await ev("(function(){var d=(WK_H.own||[]).find(function(x){return x.status==='draft';});return d?d.id:0})()")
            ok(rid > 0, '夹具草稿已建', rid)
            await ev("wkEditDraft(%s)" % rid)
            for _ in range(20):
                await asyncio.sleep(0.5)
                if await ev("WK_VIEW==='int'&&WK.editRid===%s" % rid):
                    break
            await asyncio.sleep(1)
            # 注入超长链接名（wkCardName 未收录 → 显示'事项'；直接改 DOM 文本模拟长名）
            await ev("document.querySelectorAll('#wkRows .wk-jump').forEach(function(x){x.textContent='2027年费用预算模板设计年度规划超长事项名称用于验证溢出截断';})")
            await asyncio.sleep(0.3)

            r1 = await ev("""(function(){
              var chip=document.querySelector('#wkRows .wk-linkchip');
              if(!chip)return {has:false};
              var cs=getComputedStyle(chip);
              var td=chip.closest('td');
              var delTh=chip.closest('table').querySelector('th[data-fld="del"]');
              var chipR=chip.getBoundingClientRect(), tdR=td.getBoundingClientRect(), delR=delTh.getBoundingClientRect();
              var ln=chip.querySelector('.wk-lname');
              return {has:true, bg:cs.backgroundColor, disp:cs.display,
                      insideTd:chipR.right<=tdR.right+1,
                      notIntoDel:chipR.right<=delR.left+1,
                      ell:ln?getComputedStyle(ln).textOverflow:null};
            })()""")
            ok(r1.get('has') and r1.get('bg') == 'rgb(238, 245, 255)' and r1.get('disp') == 'inline-flex',
               '① 链接 chip 化（底色与来源人一致，宽度随列收缩）', r1)
            ok(r1.get('insideTd') is True and r1.get('notIntoDel') is True, '① 不再溢出删除列', r1)
            ok(r1.get('ell') == 'ellipsis', '① 链接名超长省略', r1)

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
