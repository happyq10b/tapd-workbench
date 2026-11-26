# -*- coding: utf-8 -*-
"""T-246 验证（2026-11-26 用户需求）：方案选择弹窗的「谁给你的方案」显示。

规则：
  ① 自己的方案 → 「我提交」；
  ② 别人邀请来的方案 → 显示**邀请人姓名**（不是账号）；内置超管 admin 无成员档案 → 「管理员」；
  ③ 两个弹窗（方案选择 / 追加邀请）label 统一为「邀请人」，「发起人」不再出现。

覆盖：API（payload owner_name）+ CDP（真实 DOM 文本）。
夹具纪律 §3.3：前缀 __t246_ + try/finally 自清理 + 零残留自查。
"""
import asyncio, json, os, shutil, sqlite3, subprocess, sys, time, urllib.error, urllib.request

sys.path.insert(0, r'E:/WB缓存/2026-10-26-15-55-08/src')
os.environ.setdefault('APP_SECRET', 'local-dev-secret-not-for-production')
from app.app import make_token

BASE = 'http://127.0.0.1:8100'
DB = r'E:/WB缓存/2026-10-26-15-55-08/src/app.db'
P = '__t246_'
RES = []


def ok(cond, name, dbg=None):
    RES.append(bool(cond))
    print(('PASS ' if cond else 'FAIL ') + name
          + (('  ← ' + json.dumps(dbg, ensure_ascii=False)[:240]) if (dbg is not None and not cond) else ''))


def req(tok, path, method='GET', body=None):
    r = urllib.request.Request(BASE + path, method=method,
                               data=json.dumps(body).encode() if body is not None else None,
                               headers={'Content-Type': 'application/json',
                                        'Authorization': 'Bearer ' + tok})
    try:
        return json.loads(urllib.request.urlopen(r, timeout=20).read() or '{}')
    except urllib.error.HTTPError as e:
        return {'__http__': e.code, 'detail': (e.read().decode() or '')[:240]}


# ---------------- 夹具 ----------------
_c = sqlite3.connect(DB, timeout=15)
_c.execute('PRAGMA busy_timeout=15000')
SYN_TABLES = ('syn_scheme', 'syn_scheme_member', 'syn_config_member',
              'syn_config_invite', 'syn_board_config')
ACC_A, ACC_B, ACC_C = P + 'a', P + 'b', P + 'c'
NAME_A, NAME_B, NAME_C = '测试甲', '测试乙', '测试丙'
FIX_IDS = []


def _clean():
    ids = [r[0] for r in _c.execute("SELECT id FROM org_nodes WHERE name LIKE ?", (P + '%',))] + FIX_IDS
    for nid in set(ids):
        for t in SYN_TABLES:
            _c.execute('DELETE FROM %s WHERE dept_node_id=?' % t, (nid,))
    _c.execute("DELETE FROM org_appointments WHERE node_id IN "
               "(SELECT id FROM org_nodes WHERE name LIKE ?)", (P + '%',))
    for acc in (ACC_A, ACC_B, ACC_C):
        _c.execute("DELETE FROM team_members WHERE account=?", (acc,))
        _c.execute("DELETE FROM users WHERE username=?", (acc,))
        _c.execute("DELETE FROM messages WHERE receiver=? OR sender=?", (acc, acc))
        _c.execute("DELETE FROM messages WHERE receiver IN (?,?) OR sender IN (?,?)", (NAME_A, NAME_B, NAME_A, NAME_B))
    _c.execute("DELETE FROM org_nodes WHERE name LIKE ?", (P + '%',))


_clean()
for acc, nm, role in ((ACC_A, NAME_A, 'editor'), (ACC_B, NAME_B, 'editor'), (ACC_C, NAME_C, 'admin')):
    _c.execute("INSERT INTO users(username,password_hash,role,active_seq) VALUES(?,'x',?,1)", (acc, role))
    _c.execute("INSERT INTO team_members(name,account,created_at,status) "
               "VALUES(?,?,datetime('now'),'active')", (nm, acc))
_mid_a = _c.execute("SELECT id FROM team_members WHERE account=?", (ACC_A,)).fetchone()[0]
_mid_c = _c.execute("SELECT id FROM team_members WHERE account=?", (ACC_C,)).fetchone()[0]
_cn = _c.execute("SELECT id FROM org_nodes WHERE node_type='center' ORDER BY sort,id LIMIT 1").fetchone()[0]
DN = _c.execute("INSERT INTO org_nodes(name,node_type,parent_id,sort) VALUES(?,'dept',?,900)",
                (P + 'D', _cn)).lastrowid
FIX_IDS.append(DN)
_c.execute("INSERT INTO org_appointments(node_id,member_id,role_key,is_primary,created_at) "
           "VALUES(?,?, 'dept_head',1,datetime('now'))", (DN, _mid_a))
# C 用 admin 角色拿配置权限（dept_head 唯一槽已被 A 占）
_c.commit()
TKA, TKB, TKC, TKADM = make_token(ACC_A), make_token(ACC_B), make_token(ACC_C), make_token('admin')


async def main():
    # ── A. A（部门长，有成员档案）配置方案并邀请 B ──
    r = req(TKA, '/api/syn-config/%d' % DN, 'PUT', {'schemes': [
        {'name': '甲方案', 'columns': '', 'extra_members': ACC_B}]})
    ok(r.get('ok') is True and r.get('invited') == 1, 'A1 A 配置方案并邀请 B（%s）' % r)
    inv = [x for x in (req(TKB, '/api/syn-invites').get('invites') or []) if x['owner'] == ACC_A]
    ok(len(inv) == 1 and inv[0].get('owner_name') == NAME_A,
       'A2 邀请清单 owner_name = 成员姓名「%s」（%s）' % (NAME_A, (inv or [{}])[0].get('owner_name')))
    req(TKB, '/api/syn-invites/%d/decide' % inv[0]['id'], 'POST', {'accept': True})

    my = req(TKB, '/api/syn-my-schemes?dept_node_id=%d' % DN)
    schs = my.get('schemes') or []
    got = [(s['owner'], s.get('owner_name'), s['self']) for s in schs]
    ok(len(schs) == 1 and got[0] == (ACC_A, NAME_A, False),
       'A3 B 的清单：邀请人姓名而非账号（%s）' % got)

    # ── B. admin（无成员档案）配置方案邀请 B → 显示「管理员」──
    r = req(TKADM, '/api/syn-config/%d' % DN, 'PUT', {'schemes': [
        {'name': '管理员方案', 'columns': '', 'extra_members': ACC_B}]})
    inv2 = [x for x in (req(TKB, '/api/syn-invites').get('invites') or []) if x['owner'] == 'admin']
    ok(r.get('ok') is True and len(inv2) == 1 and inv2[0].get('owner_name') == '管理员',
       'B1 admin 的邀请显示「管理员」（%s）' % ((inv2 or [{}])[0].get('owner_name')))
    req(TKB, '/api/syn-invites/%d/decide' % inv2[0]['id'], 'POST', {'accept': True})
    my2 = req(TKB, '/api/syn-my-schemes?dept_node_id=%d' % DN)
    names = {(s['owner'], s.get('owner_name')) for s in (my2.get('schemes') or [])}
    ok((ACC_A, NAME_A) in names and ('admin', '管理员') in names,
       'B2 B 的清单同时含两位邀请人的显示名（%s）' % sorted(names))

    # ── C. 第三方 C 发起一个待确认邀请（检查邀请弹窗文案）──
    r = req(TKC, '/api/syn-config/%d' % DN, 'PUT', {'schemes': [
        {'name': '丙方案', 'columns': '', 'extra_members': ACC_B}]})
    ok(r.get('ok') is True and r.get('invited') == 1, 'C1 C 发起待确认邀请（%s）' % r)

    # ── D. CDP：真实 DOM 文本 ──
    profile = os.path.join(os.environ.get('TEMP', '.'), 'cdp_t246')
    shutil.rmtree(profile, ignore_errors=True)
    proc = subprocess.Popen([r'C:\Program Files\Google\Chrome\Application\chrome.exe', '--headless=new',
                             '--disable-gpu', '--no-first-run', '--window-size=1440,900',
                             '--remote-debugging-port=9721', '--user-data-dir=' + profile, 'about:blank'],
                            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    w = None
    try:
        for _ in range(60):
            try:
                urllib.request.urlopen('http://127.0.0.1:9721/json/version', timeout=2)
                break
            except Exception:
                time.sleep(0.5)
        import websockets
        targets = json.loads(urllib.request.urlopen('http://127.0.0.1:9721/json', timeout=5).read())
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
                pass

        async def send(mm, p=None):
            seq[0] += 1
            f = asyncio.get_event_loop().create_future()
            pending[seq[0]] = f
            await w.send(json.dumps({'id': seq[0], 'method': mm, 'params': p or {}}))
            return (await asyncio.wait_for(f, timeout=30)).get('result', {})

        async def ev(e, aw=False):
            r = await send('Runtime.evaluate', {'expression': e, 'returnByValue': True, 'awaitPromise': aw})
            if r.get('exceptionDetails'):
                return {'__error__': r['exceptionDetails'].get('text')}
            return r.get('result', {}).get('value')

        async def login(tk):
            await ev("document.cookie=%s;location.href='/'" % json.dumps('tk=%s; path=/; Max-Age=86400' % tk))
            for _ in range(90):
                await asyncio.sleep(0.5)
                if await ev("typeof ME!=='undefined'&&!!ME") is True:
                    break
            await asyncio.sleep(2)

        asyncio.get_event_loop().create_task(reader())
        await send('Page.enable')
        await send('Runtime.enable')
        await send('Page.navigate', {'url': BASE + '/'})
        await asyncio.sleep(1)

        # B 视角：邀请人行显示姓名
        await login(TKB)
        r1 = await ev("""(async function(){
          SYN_MODE=null; await synPickAndEnter();
          await new Promise(function(x){setTimeout(x,400);});
          var rows=[].slice.call(document.querySelectorAll('#synMyList .syn-my-row'));
          return {texts:rows.map(function(l){return l.textContent.replace(/\\s+/g,' ').trim();})};
        })()""", aw=True)
        texts = (r1 or {}).get('texts') or []
        ok(len(texts) == 2, 'D1 B 打开选择弹窗看到 2 行（%s）' % len(texts))
        ok(any('邀请人：' + NAME_A in t for t in texts),
           'D2 邀请人行显示姓名「%s」（%s）' % (NAME_A, texts))
        ok(any('邀请人：管理员' in t for t in texts),
           'D3 admin 的邀请显示「管理员」（%s）' % texts)
        ok(not any('我提交' in t for t in texts),
           'D4 别人邀请的方案不显示「我提交」（%s）' % texts)
        ok(not any('发起人' in t for t in texts), 'D5 label 已改为「邀请人」，无「发起人」残留')

        # A 视角：自己的方案显示「我提交」
        await login(TKA)
        r2 = await ev("""(async function(){
          SYN_MODE=null; await synPickAndEnter();
          await new Promise(function(x){setTimeout(x,400);});
          var rows=[].slice.call(document.querySelectorAll('#synMyList .syn-my-row'));
          return {texts:rows.map(function(l){return l.textContent.replace(/\\s+/g,' ').trim();})};
        })()""", aw=True)
        t2 = (r2 or {}).get('texts') or []
        ok(any('我提交' in t for t in t2), 'D6 自己的方案显示「我提交」（%s）' % t2)

        # 追加邀请弹窗（成员收到的邀请）也用「邀请人」+ 显示姓名
        await login(TKB)
        r3 = await ev("""(async function(){
          await openSynInviteModal();
          await new Promise(function(x){setTimeout(x,300);});
          var box=document.getElementById('syn_invite_list');
          return {txt:box?box.textContent.replace(/\\s+/g,' ').trim():''};
        })()""", aw=True)
        txt = (r3 or {}).get('txt') or ''
        ok('邀请人：' + NAME_C in txt and '发起人' not in txt,
           'C7 邀请弹窗显示「邀请人：%s」且无「发起人」字样（%s）' % (NAME_C, txt[:90]))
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
    try:
        asyncio.run(main())
    finally:
        try:
            _clean()
            _c.commit()
            left = 0
            left += _c.execute("SELECT COUNT(*) FROM org_nodes WHERE name LIKE ?", (P + '%',)).fetchone()[0]
            left += sum(_c.execute('SELECT COUNT(*) FROM users WHERE username=?', (a,)).fetchone()[0]
                        for a in (ACC_A, ACC_B))
            left += sum(_c.execute('SELECT COUNT(*) FROM team_members WHERE account=?', (a,)).fetchone()[0]
                        for a in (ACC_A, ACC_B))
            left += sum(_c.execute('SELECT COUNT(*) FROM messages WHERE receiver=? OR sender=?',
                                   (a, a)).fetchone()[0] for a in (ACC_A, ACC_B, NAME_A, NAME_B))
            for t in SYN_TABLES:
                left += sum(_c.execute('SELECT COUNT(*) FROM %s WHERE dept_node_id=?' % t,
                                       (i,)).fetchone()[0] for i in set(FIX_IDS))
            ok(left == 0, '零残留自查（剩余 %d）' % left)
        finally:
            _c.close()
    print('结果: %d PASS / %d FAIL' % (sum(1 for x in RES if x), sum(1 for x in RES if not x)))
    sys.exit(0 if all(RES) else 1)
