#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""T-262 UI 探针（一次性验收，随功能停止迭代而退役）：
① 周数筛选=下拉勾选（按钮计数/面板开合/勾选即时生效且面板不闪关）
② admin 历史行有 🗑 删除、非 admin 无；点击删除走 confirm → 行消失（防误删守卫：仅删除本轮新建的探针行）
③ 查看内容表 = 固定布局 + 列宽拖拽手柄，拖宽持久化 localStorage、重开保留
④ 全程无 JS 报错
夹具 __t262_ 前缀 + finally 清理（探针行按 id 精确删除）。
"""
import asyncio, json, os, shutil, sqlite3, subprocess, sys, time, urllib.request
from datetime import date

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), '..', 'src')))
os.environ.setdefault('APP_SECRET', 'local-dev-secret-not-for-production')
from app.app import make_token  # noqa: E402

CHROME = r"C:\Program Files\Google\Chrome\Application\chrome.exe"
PORT = 9353
BASE = 'http://127.0.0.1:8100'
DB = os.path.abspath(os.path.join(os.path.dirname(__file__), '..', 'src', 'app.db'))
P = '__t262_'
WEEK = '%d年第%d周' % date.today().isocalendar()[:2]
TK_ADM = make_token('admin')
TK_U = make_token(P + 'u')
PASSED = []


def ok(cond, msg, detail=''):
    PASSED.append(bool(cond))
    print(('PASS ' if cond else 'FAIL ') + msg + ((' | ' + str(detail)[:200]) if detail else ''), flush=True)


def db_exec(sql, args=()):
    c = sqlite3.connect(DB, timeout=15)
    c.execute('PRAGMA busy_timeout=15000')
    c.execute(sql, args)
    c.commit()
    c.close()


def setup():
    """夹具：admin 挂到探针组（组员级）；非 admin 用户提交一条周报。返回探针行 id（或 None）。"""
    c = sqlite3.connect(DB, timeout=15)
    c.execute('PRAGMA busy_timeout=15000')
    c.execute("INSERT OR IGNORE INTO users(username,password_hash,role,active_seq) VALUES(?,'x','editor',1)", (P + 'u',))
    c.execute("INSERT OR IGNORE INTO team_members(name,account,created_at,status) VALUES(?,?,datetime('now'),'active')",
              (P + 'u', P + 'u'))
    uid = c.execute('SELECT id FROM team_members WHERE name=?', (P + 'u',)).fetchone()[0]
    gid = c.execute("INSERT INTO org_nodes(name,node_type,parent_id,sort) VALUES(?,'group',0,999)", (P + 'G',)).lastrowid
    c.execute("INSERT INTO org_appointments(node_id,member_id,role_key,is_primary,created_at) VALUES(?,?,?,1,datetime('now'))",
              (gid, uid, 'member'))
    # admin 无 team_members 身份行 → 探针临时建行并挂为探针组组员（finally 自清，防误删守卫见下）
    c.execute("INSERT OR IGNORE INTO team_members(name,account,created_at,status) VALUES('admin','admin',datetime('now'),'active')")
    aid = c.execute("SELECT id FROM team_members WHERE account='admin'").fetchone()[0]
    c.execute("INSERT INTO org_appointments(node_id,member_id,role_key,is_primary,created_at) VALUES(?,?,?,1,datetime('now'))",
              (gid, aid, 'member'))
    c.commit()
    c.close()
    # admin 本周组员级周报是否已存在（存在则绝不触碰真实数据，跳过 UI 删除点击）
    c = sqlite3.connect(DB, timeout=15)
    c.row_factory = sqlite3.Row
    exist = c.execute("SELECT id FROM weekly_reports WHERE username='admin' AND week=? AND level=1", (WEEK,)).fetchall()
    c.close()
    rid = None
    if not exist:
        req_admin_report()
        c = sqlite3.connect(DB, timeout=15)
        c.row_factory = sqlite3.Row
        row = c.execute("SELECT id FROM weekly_reports WHERE username='admin' AND week=? AND level=1", (WEEK,)).fetchone()
        c.close()
        rid = row['id'] if row else None
    return rid


def req_admin_report():
    import urllib.error
    body = json.dumps({'week': WEEK, 'content': [{'category': '年度重点工作', 'board': 'T-262探针板块',
                                                  'item': '探针事项', 'progress': '探针进展'}], 'extras': 'T-262 探针临时行'}).encode()
    r = urllib.request.Request(BASE + '/api/weekly/submit', method='POST', data=body,
                               headers={'Authorization': 'Bearer ' + TK_ADM, 'Content-Type': 'application/json'})
    try:
        urllib.request.urlopen(r, timeout=20)
    except Exception as e:
        print('探针行创建失败:', e)


def cleanup(rid):
    if rid:
        db_exec('DELETE FROM weekly_report_items WHERE report_id=?', (rid,))
        db_exec('DELETE FROM weekly_report_flows WHERE report_id=?', (rid,))
        db_exec('DELETE FROM weekly_reports WHERE id=?', (rid,))
        db_exec("DELETE FROM audit_logs WHERE action='weekly_hist_delete' AND detail LIKE ?", ('%id=' + str(rid) + '（%',))
    db_exec("DELETE FROM audit_logs WHERE action='weekly_submit' AND detail LIKE ?", ('%' + P + '%',))
    db_exec("DELETE FROM org_appointments WHERE node_id IN (SELECT id FROM org_nodes WHERE name=?)", (P + 'G',))
    db_exec("DELETE FROM org_appointments WHERE member_id IN (SELECT id FROM team_members WHERE name IN (?, 'admin'))", (P + 'u',))
    db_exec("DELETE FROM weekly_report_items WHERE report_id IN (SELECT id FROM weekly_reports WHERE username=?)", (P + 'u',))
    db_exec("DELETE FROM weekly_report_flows WHERE report_id IN (SELECT id FROM weekly_reports WHERE username=?)", (P + 'u',))
    db_exec("DELETE FROM weekly_reports WHERE username=?", (P + 'u',))
    db_exec("DELETE FROM org_nodes WHERE name=?", (P + 'G',))
    db_exec("DELETE FROM team_members WHERE name=?", (P + 'u',))
    db_exec("DELETE FROM team_members WHERE account='admin' AND name='admin'", ())   # 探针临时身份行（自清）
    db_exec("DELETE FROM users WHERE username=?", (P + 'u',))


async def main():
    rid = setup()
    print('探针行 id =', rid, flush=True)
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
                while True:
                    msg = json.loads(await ws.recv())
                    if msg.get('id') == mid:
                        return msg.get('result', {})

            async def ev(e, aw=False):
                r = await send('Runtime.evaluate', {'expression': e, 'returnByValue': True, 'awaitPromise': aw})
                if r.get('exceptionDetails'):
                    return {'__error__': json.dumps(r['exceptionDetails'].get('exception', {}), ensure_ascii=False)}
                return r.get('result', {}).get('value')

            async def login(tk):
                await send('Page.navigate', {'url': BASE + '/'})
                await asyncio.sleep(1)
                await ev("document.cookie=%s;location.href='/';" % json.dumps('tk=%s; path=/; Max-Age=86400' % tk))
                for _ in range(60):
                    await asyncio.sleep(0.5)
                    if await ev("typeof api==='function'&&typeof ME!=='undefined'&&!!ME"):
                        break
                await asyncio.sleep(1.5)

            await send('Page.enable'); await send('Runtime.enable')
            await send('Emulation.setDeviceMetricsOverride',
                       {'width': 1600, 'height': 1000, 'deviceScaleFactor': 1, 'mobile': False})
            await login(TK_ADM)
            await ev("window.__errs=[];window.addEventListener('error',function(e){window.__errs.push(String(e.message))})")
            await ev("window.confirm=function(){return true}")
            await ev("localStorage.removeItem('wkHistColW')")
            await ev("switchPage('weekly');wkShow('his')")
            for _ in range(30):
                await asyncio.sleep(0.5)
                if await ev("!!document.getElementById('hkDDBtn')"):
                    break
            await asyncio.sleep(1)

            # ① 下拉勾选
            r1 = await ev("""(function(){
              var b=document.getElementById('hkDDBtn'), p=document.getElementById('hkDDPanel');
              var out={btn:b?b.textContent.replace(/\\s+/g,''):'', hidden:!p||p.style.display==='none',
                       n:p?p.querySelectorAll('input[type=checkbox]').length:0};
              return out;
            })()""")
            ok(r1.get('n', 0) > 0 and '已选' in r1.get('btn', ''), '① 下拉按钮+候选周数勾选项渲染', r1)
            await ev("hkDDToggle({stopPropagation:function(){}})")
            r2 = await ev("document.getElementById('hkDDPanel').style.display")
            ok(r2 == 'block', '① 点击按钮面板展开', r2)
            # 勾选当前周 → 取消 → 行集变化、面板不闪关
            cur = await ev("(function(){var c=[].slice.call(document.querySelectorAll('#hkDDPanel input[type=checkbox]'));var ck=c.filter(function(x){return x.checked}).length;return {total:c.length,ck:ck}})()")
            await ev("(function(){var c=[].slice.call(document.querySelectorAll('#hkDDPanel input[type=checkbox]'));var t=c.find(function(x){return x.checked});if(t)t.click();})()")
            await asyncio.sleep(0.4)
            r3 = await ev("""(function(){
              var p=document.getElementById('hkDDPanel'), cnt=document.getElementById('hkDDCnt');
              return {open:!!p&&p.style.display!=='none', cnt:cnt?cnt.textContent:'', vis:document.getElementById('histBody').textContent.length};
            })()""")
            ok(r3.get('open') and int(r3.get('cnt') or 0) == int(cur.get('ck') or 0) - 1,
               '① 取消勾选：面板保持打开 + 计数-1', r3)
            await ev("(function(){var c=[].slice.call(document.querySelectorAll('#hkDDPanel input[type=checkbox]'));var t=c.find(function(x){return !x.checked});if(t)t.click();})()")
            await asyncio.sleep(0.4)
            r4 = await ev("(document.getElementById('hkDDCnt')||{textContent:0}).textContent")
            ok(int(r4 or 0) == int(cur.get('ck') or 0), '① 重新勾选恢复计数', r4)
            await ev("document.body.click()")
            r5 = await ev("document.getElementById('hkDDPanel').style.display")
            ok(r5 == 'none', '① 点面板外关闭', r5)

            # ② admin 删除按钮 + 删除点击（仅探针行）
            r6 = await ev("""(function(){
              var del=[].slice.call(document.querySelectorAll('#histBody .wk-btn.d[data-rid]'));
              return {delN:del.length, sample:del.slice(0,2).map(function(b){return b.getAttribute('data-rid')})};
            })()""")
            ok(r6.get('delN', 0) > 0, '② admin 历史行有 🗑 删除按钮', r6)

            # ③ 列宽拖拽 + 持久化（先测，删除后无行可展开——点真实「查看内容」按钮取容器 id）
            r7a = await ev("""(function(){
              var btn=[].slice.call(document.querySelectorAll('#histBody button')).find(function(b){return b.textContent.indexOf('查看内容')>=0;});
              if(!btn)return {gid:null};
              var m=btn.getAttribute('onclick').match(/hkView\('([^']+)'/);
              btn.click();
              return {gid:m?m[1]:null};
            })()""")
            await asyncio.sleep(1)
            gid = r7a.get('gid') if isinstance(r7a, dict) else None
            ok(bool(gid), '③ 展开第一条「查看内容」', r7a)
            r7 = await ev("""(function(){
              var t=document.querySelector('#%s table');
              if(!t)return {has:false};
              var th=t.querySelector('tr:first-child th');
              return {has:true, colrs:t.classList.contains('colrs'), w0:Math.round(th.getBoundingClientRect().width)};
            })()""" % gid)
            ok(r7.get('has') and r7.get('colrs'), '③ 查看内容表启用固定布局+拖拽手柄', r7)
            await ev("""(function(){
              var th=document.querySelector('#%s table tr:first-child th');
              var h=th.querySelector('.col-rs'), r=h.getBoundingClientRect();
              var x=r.right-2, y=r.top+r.height/2;
              function fire(t,type){t.dispatchEvent(new MouseEvent(type,{bubbles:true,cancelable:true,clientX:x,clientY:y}));}
              fire(h,'mousedown');
              document.dispatchEvent(new MouseEvent('mousemove',{bubbles:true,clientX:x+70,clientY:y}));
              document.dispatchEvent(new MouseEvent('mouseup',{bubbles:true,clientX:x+70,clientY:y}));
            })()""" % gid)
            await asyncio.sleep(0.3)
            r8 = await ev("""(function(){
              var th=document.querySelector('#%s table tr:first-child th');
              var sv=JSON.parse(localStorage.getItem('wkHistColW')||'[]');
              return {w1:Math.round(th.getBoundingClientRect().width), sv0:sv[0]||0};
            })()""" % gid)
            ok(r8.get('w1', 0) >= r7.get('w0', 0) + 50 and abs(r8.get('sv0', 0) - r8.get('w1', 0)) <= 2,
               '③ 拖宽 +70px 生效且 localStorage 持久化', r8)
            await ev("document.getElementById('%s').innerHTML='';hkView('%s','%s')" % (gid, gid, WEEK))
            await asyncio.sleep(1)
            r9 = await ev("(function(){var th=document.querySelector('#%s table tr:first-child th');return th?Math.round(th.getBoundingClientRect().width):0})()" % gid)
            ok(isinstance(r9, (int, float)) and abs(r9 - r8.get('w1', 0)) <= 2, '③ 折叠重开后列宽保留（localStorage 恢复）', r9)
            await ev("localStorage.removeItem('wkHistColW')")

            # ② 点击删除（confirm 接管）—— 列宽测完再删（删后无行可展开）
            if rid:
                await ev("document.querySelector('.wk-btn.d[data-rid=\"%d\"]').click()" % rid)
                for _ in range(20):
                    await asyncio.sleep(0.5)
                    if await ev("!document.querySelector('.wk-btn.d[data-rid=\"%d\"]')" % rid):
                        break
                c = sqlite3.connect(DB, timeout=15)
                gone = not c.execute('SELECT id FROM weekly_reports WHERE id=?', (rid,)).fetchone()
                c.close()
                ok(gone, '② 点击删除（confirm 接管）→ 探针行消失（UI+DB）', rid)
                rid = None          # 已删，清理时不再重复
            else:
                ok(True, '② 跳过 UI 删除点击（本周已有 admin 组员级真实周报，防误删守卫）')

            # ⑤ 非 admin 无删除按钮
            await login(TK_U)
            await ev("switchPage('weekly');wkShow('his')")
            for _ in range(30):
                await asyncio.sleep(0.5)
                if await ev("!!document.getElementById('hkDDBtn')"):
                    break
            await asyncio.sleep(1)
            r10 = await ev("document.querySelectorAll('#histBody .wk-btn.d[data-rid]').length")
            ok(r10 == 0, '⑤ 非 admin 历史行无删除按钮', r10)

            errs = await ev('window.__errs')
            ok(not errs, '⑥ 全程无 JS 报错', errs)
            print('结果: PASS=%d/%d' % (sum(PASSED), len(PASSED)))
    finally:
        try:
            cleanup(rid)
        except NameError:
            pass
        out = subprocess.run(['wmic', 'process', 'where', "name='chrome.exe'", 'get', 'ProcessId,CommandLine',
                              '/FORMAT:CSV'], capture_output=True, text=True).stdout
        for line in out.splitlines():
            if 'cdp_profile_d%d' % PORT in line:
                pid = line.strip().split(',')[-1].strip()
                if pid.isdigit():
                    subprocess.run(['taskkill', '/PID', pid, '/F'], capture_output=True)


if __name__ == '__main__':
    rid_holder = {}
    asyncio.run(main())
