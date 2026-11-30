#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""T-263 UI 探针（一次性验收，随功能停止迭代而退役）：
① 组员撰写页进入为空白（不自动关联历史草稿）
③ 历史页三筛选（周数/角色/状态）+ 状态多选即时生效
④ 草稿「编辑」回填撰写页（横幅+行集+editRid；组员无附加说明字段为既有设计）
② 组长未保存退出提示（switchPage 拦截 + confirm；确认后丢弃）
⑤ 上级历史页 children 查看/审核展开（通过/打回按钮）
⑥ 中心文书撰写页出现「📦 一键归档」
夹具 __t263u_ 前缀 + finally 清理。
"""
import asyncio, json, os, shutil, sqlite3, subprocess, sys, time, urllib.request, urllib.error
from datetime import date

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), '..', 'src')))
os.environ.setdefault('APP_SECRET', 'local-dev-secret-not-for-production')
from app.app import make_token  # noqa: E402

CHROME = r"C:\Program Files\Google\Chrome\Application\chrome.exe"
PORT = 9360
BASE = 'http://127.0.0.1:8100'
DB = os.path.abspath(os.path.join(os.path.dirname(__file__), '..', 'src', 'app.db'))
P = '__t263u_'
WEEK = '%d年第%d周' % date.today().isocalendar()[:2]
PASSED = []


def ok(cond, msg, detail=''):
    PASSED.append(bool(cond))
    print(('PASS ' if cond else 'FAIL ') + msg + ((' | ' + str(detail)[:200]) if detail else ''), flush=True)


def api(tok, path, body=None, method='GET'):
    r = urllib.request.Request(BASE + path, method=method,
                               headers={'Authorization': 'Bearer ' + tok, 'Content-Type': 'application/json'},
                               data=json.dumps(body).encode() if body is not None else None)
    try:
        resp = urllib.request.urlopen(r, timeout=20)
        return resp.status, json.loads(resp.read() or b'{}')
    except urllib.error.HTTPError as e:
        try:
            return e.code, json.loads(e.read().decode())
        except Exception:
            return e.code, {}


def cleanup():
    c = sqlite3.connect(DB, timeout=15)
    c.execute('PRAGMA busy_timeout=15000')
    for q, a in [
        ("DELETE FROM weekly_report_items WHERE report_id IN (SELECT id FROM weekly_reports WHERE username LIKE ? ESCAPE '~')", (P + '%',)),
        ("DELETE FROM weekly_report_flows WHERE report_id IN (SELECT id FROM weekly_reports WHERE username LIKE ? ESCAPE '~')", (P + '%',)),
        ("DELETE FROM weekly_reports WHERE username LIKE ? ESCAPE '~'", (P + '%',)),
        ("DELETE FROM messages WHERE receiver LIKE ? ESCAPE '~'", (P + '%',)),
        ("DELETE FROM audit_logs WHERE detail LIKE ? ESCAPE '~'", ('%' + P + '%',)),
        ("DELETE FROM org_appointments WHERE node_id IN (SELECT id FROM org_nodes WHERE name LIKE ? ESCAPE '~')", (P + '%',)),
        ("DELETE FROM org_appointments WHERE member_id IN (SELECT id FROM team_members WHERE name LIKE ? ESCAPE '~')", (P + '%',)),
        ("DELETE FROM org_nodes WHERE name LIKE ? ESCAPE '~'", (P + '%',)),
        ("DELETE FROM team_members WHERE name LIKE ? ESCAPE '~'", (P + '%',)),
        ("DELETE FROM users WHERE username LIKE ? ESCAPE '~'", (P + '%',)),
    ]:
        try:
            c.execute(q, a)
        except sqlite3.OperationalError as ex:
            print('  清理跳过:', ex)
    c.commit()
    c.close()


def setup():
    cleanup()          # 上次异常退出可能残留夹具（users UNIQUE 冲突），先清场
    c = sqlite3.connect(DB, timeout=15)
    c.execute('PRAGMA busy_timeout=15000')
    for u in ('m1', 'x', 'cc'):
        c.execute("INSERT INTO users(username,password_hash,role,active_seq) VALUES(?,'x','editor',1)", (P + u,))
        c.execute("INSERT INTO team_members(name,account,created_at,status) VALUES(?,?,datetime('now'),'active')", (P + u, P + u))
    mid = {u: c.execute('SELECT id FROM team_members WHERE name=?', (P + u,)).fetchone()[0] for u in ('m1', 'x', 'cc')}
    cid = c.execute("INSERT INTO org_nodes(name,node_type,parent_id,sort) VALUES(?,'center',0,992)", (P + 'C',)).lastrowid
    did = c.execute("INSERT INTO org_nodes(name,node_type,parent_id,sort) VALUES(?,'dept',?,993)", (P + 'D', cid)).lastrowid
    g1 = c.execute("INSERT INTO org_nodes(name,node_type,parent_id,sort) VALUES(?,'group',?,994)", (P + 'G1', did)).lastrowid
    for rk, u, nid in [('group_leader', 'x', g1), ('member', 'm1', g1), ('center_clerk', 'cc', cid)]:
        c.execute("INSERT INTO org_appointments(node_id,member_id,role_key,is_primary,created_at) VALUES(?,?,?,1,datetime('now'))",
                  (nid, mid[u], rk))
    c.commit()
    c.close()
    tk = {u: make_token(P + u) for u in ('m1', 'x', 'cc')}
    rows = [{'category': '年度重点工作', 'board': '探针板块', 'item': '探针事项', 'progress': 'P'}]
    api(tk['m1'], '/api/weekly/save', {'week': WEEK, 'content': rows, 'extras': '草稿1附加'}, 'POST')
    st, b = api(tk['m1'], '/api/weekly/save', {'week': WEEK, 'content': rows, 'extras': ''}, 'POST')
    api(tk['m1'], '/api/weekly/submit', {'week': WEEK, 'content': rows, 'extras': '', 'report_id': b.get('report_id')}, 'POST')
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
            with urllib.request.urlopen('http://127.0.0.1:%d/json/version' % PORT, timeout=2) as r:
                json.loads(r.read()); break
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
                misses = 0
                while True:
                    try:
                        msg = await asyncio.wait_for(ws.recv(), timeout=20)
                    except asyncio.TimeoutError:
                        misses += 1
                        if misses >= 3:
                            raise RuntimeError('CDP evaluate 无响应（页面上下文丢失/被阻塞）')
                        continue
                    msg = json.loads(msg)
                    if msg.get('id') == mid:
                        return msg.get('result', {})

            async def ev(e, aw=False):
                r = await send('Runtime.evaluate', {'expression': e, 'returnByValue': True, 'awaitPromise': aw})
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

            async def open_weekly_int():
                await ev("switchPage('weekly')")
                for _ in range(30):
                    await asyncio.sleep(0.5)
                    if await ev("!!document.getElementById('wkBody')&&document.getElementById('wkBody').textContent.indexOf('加载中')<0"):
                        break
                await asyncio.sleep(1)

            await send('Page.enable'); await send('Runtime.enable')
            await send('Emulation.setDeviceMetricsOverride',
                       {'width': 1600, 'height': 1000, 'deviceScaleFactor': 1, 'mobile': False})
            await login(tk['m1'])
            await ev("window.__errs=[];window.addEventListener('error',function(e){window.__errs.push(String(e.message))})")
            await ev("window.__confirms=[];window.confirm=function(m){window.__confirms.push(String(m));return window.__confirmVal!==false;}")
            await open_weekly_int()

            # ① 组员撰写页空白（不自动关联）
            r1 = await ev("document.querySelectorAll('#wkRows input').length")
            ok(r1 == 0, '① 撰写页进入为空白（草稿不自动关联）', r1)

            # ③ 历史页筛选
            await ev("wkShow('his')")
            for _ in range(30):
                await asyncio.sleep(0.5)
                if await ev("!!document.getElementById('hkRoleSel')"):
                    break
            await asyncio.sleep(1)
            r5 = await ev("""(function(){
              return {role:!!document.getElementById('hkRoleSel'), st:!!document.getElementById('hkStBtn'), wk:!!document.getElementById('hkDDBtn'),
                      rows:[].slice.call(document.querySelectorAll('#histBody .wk-child')).map(function(x){return x.textContent.replace(/\\s+/g,'').slice(0,30)})};
            })()""")
            ok(r5.get('role') and r5.get('st') and r5.get('wk'), '③ 历史页三筛选控件齐全', {k: r5[k] for k in ('role', 'st', 'wk')})
            ok(any('草稿1' in x for x in r5.get('rows', [])) and any('已提交' in x for x in r5.get('rows', [])),
               '③ own 行=草稿1+正式件', r5.get('rows'))
            await ev("hkStCheck('draft',false)")
            await asyncio.sleep(0.4)
            r6 = await ev("document.getElementById('histBody').textContent")
            ok('草稿1' not in r6 and '已提交' in r6, '③ 状态筛选即时生效（草稿隐藏）', str(r6)[:80])
            await ev("hkStCheck('draft',true)")
            await asyncio.sleep(0.4)

            # ④ 草稿编辑回填
            rid_draft1 = await ev("(function(){var own=WK_H.own;var d=own.find(function(x){return x.status==='draft';});return d?d.id:0})()")
            await ev("wkEditDraft(%s)" % rid_draft1)
            for _ in range(20):
                await asyncio.sleep(0.5)
                if await ev("WK_VIEW==='int'&&!!document.querySelector('#wkRows input')"):
                    break
            await asyncio.sleep(0.6)
            r7 = await ev("""(function(){
              return {banner:document.getElementById('wkBody').textContent.indexOf('正在编辑草稿')>=0,
                      n:document.querySelectorAll('#wkRows input').length,rid:WK.editRid};
            })()""")
            ok(r7.get('banner') and r7.get('n', 0) > 0 and r7.get('rid') == rid_draft1,
               '④ 草稿回填撰写页（横幅/行集/editRid）', r7)

            # ② 组长未保存退出提示（组长撰写页有附加说明字段）
            await login(tk['x'])
            # 页面已重载 → 必须重新安装 confirm 覆盖，否则 switchPage 弹真窗阻塞渲染进程
            await ev("window.__confirms=[];window.__confirmVal=undefined;"
                     "window.confirm=function(m){window.__confirms.push(String(m));return window.__confirmVal!==false;}")
            await open_weekly_int()
            await ev("var ex=document.getElementById('wkExtras');ex.value='未保存内容';ex.dispatchEvent(new Event('input'))")
            await ev("window.__confirmVal=false;switchPage('workbench')")
            await asyncio.sleep(0.8)
            r2 = await ev("(function(){return {cur:CUR_PAGE,asks:window.__confirms.length,txt:(window.__confirms[0]||'')}})()")
            ok(r2.get('cur') == 'weekly' and '未保存' in r2.get('txt', ''), '② 未保存退出被 confirm 拦截（留在周报页）', r2)
            await ev("window.__confirmVal=true;switchPage('workbench')")
            await asyncio.sleep(0.8)
            r3 = await ev('CUR_PAGE')
            ok(r3 == 'workbench', '② 确认后允许退出', r3)
            await ev("switchPage('weekly')")
            for _ in range(30):
                await asyncio.sleep(0.5)
                if await ev("!!document.getElementById('wkExtras')&&document.getElementById('wkBody').textContent.indexOf('加载中')<0"):
                    break
            await asyncio.sleep(1)
            r4 = await ev("document.getElementById('wkExtras').value")
            ok(r4 == '', '② 再次进入：未保存内容已丢弃', r4)

            # ⑤ 上级历史页 children 审核
            await ev("wkShow('his')")
            for _ in range(30):
                await asyncio.sleep(0.5)
                if await ev("!!document.getElementById('hkRoleSel')"):
                    break
            await asyncio.sleep(1)
            r8 = await ev("""(function(){
              var btn=[].slice.call(document.querySelectorAll('#histBody button')).find(function(b){return b.textContent.indexOf('查看/审核')>=0;});
              if(!btn)return {has:false};
              btn.click();
              return {has:true};
            })()""")
            ok(r8.get('has'), '⑤ children 行有 查看/审核', r8)
            await asyncio.sleep(1.2)
            r9 = await ev("""(function(){
              return {table:!!document.querySelector('#histBody .wk-view'),
                      approve:[].slice.call(document.querySelectorAll('#histBody button')).some(function(b){return b.textContent.indexOf('通过')>=0;}),
                      reject:[].slice.call(document.querySelectorAll('#histBody button')).some(function(b){return b.textContent.indexOf('打回')>=0;})};
            })()""")
            ok(r9.get('table') and r9.get('approve') and r9.get('reject'), '⑤ 展开下级周报带 通过/打回', r9)

            # ⑥ 中心文书归档按钮
            await login(tk['cc'])
            await open_weekly_int()
            r10 = await ev("(function(){var b=[].slice.call(document.querySelectorAll('#wkFillSec button')).find(function(x){return x.textContent.indexOf('一键归档')>=0;});return !!b})()")
            ok(r10, '⑥ 中心文书撰写页有 📦 一键归档', r10)

            errs = await ev('window.__errs')
            ok(not errs, '⑦ 全程无 JS 报错', errs)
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
