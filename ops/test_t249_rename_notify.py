# -*- coding: utf-8 -*-
"""T-249 回归：方案改名 → 单向通知追加人员（2026-11-26 用户需求）。

规则：
  ① 改名（带 id 原地更新）→ 给**改名之前**就在该方案里的追加人员发一条站内消息；
  ② 消息里带旧名与新名、说明"无需操作"，且**不产生邀请/待确认**（单向）；
  ③ 没改名（原样保存）→ 不发；
  ④ 同一次保存里"改名 + 新加人" → 新人只收邀请，不收改名通知。
"""
import json, os, sqlite3, sys, urllib.error, urllib.request

sys.path.insert(0, r'E:/WB缓存/2026-10-26-15-55-08/src')
os.environ.setdefault('APP_SECRET', 'local-dev-secret-not-for-production')
from app.app import make_token

BASE = 'http://127.0.0.1:8100'
DB = r'E:/WB缓存/2026-10-26-15-55-08/src/app.db'
P = '__t249_'
A, U, W = P + 'a', P + 'u', P + 'w'
RES = []
c = sqlite3.connect(DB, timeout=15)
c.execute('PRAGMA busy_timeout=15000')


def ok(cond, name, dbg=None):
    RES.append(bool(cond))
    print(('PASS ' if cond else 'FAIL ') + name
          + (('  ← ' + json.dumps(dbg, ensure_ascii=False)[:280]) if (dbg is not None and not cond) else ''))


def req(tok, path, method='GET', body=None):
    r = urllib.request.Request(BASE + path, method=method,
                               data=json.dumps(body).encode() if body is not None else None,
                               headers={'Content-Type': 'application/json',
                                        'Authorization': 'Bearer ' + tok})
    try:
        return json.loads(urllib.request.urlopen(r, timeout=20).read() or '{}')
    except urllib.error.HTTPError as e:
        return {'__http__': e.code, 'detail': (e.read().decode() or '')[:300]}


def msgs(acc, like=''):
    return [r[0] for r in c.execute(
        'SELECT content FROM messages WHERE receiver=? AND content LIKE ?', (acc, '%' + like + '%'))]


def save(tok, schemes):
    return req(tok, '/api/syn-config/%d' % CN, 'PUT', {'schemes': schemes})


def clean():
    nids = [r[0] for r in c.execute("SELECT id FROM org_nodes WHERE name LIKE ?", (P + '%',))]
    for nid in nids:
        for t in ('syn_scheme', 'syn_scheme_member', 'syn_config_member', 'syn_config_invite',
                  'syn_board_config'):
            c.execute('DELETE FROM %s WHERE dept_node_id=?' % t, (nid,))
    c.execute("DELETE FROM org_appointments WHERE node_id IN (SELECT id FROM org_nodes WHERE name LIKE ?)", (P + '%',))
    c.execute("DELETE FROM org_nodes WHERE name LIKE ?", (P + '%',))
    for a in (A, U, W):
        c.execute('DELETE FROM team_members WHERE account=?', (a,))
        c.execute('DELETE FROM users WHERE username=?', (a,))
        c.execute('DELETE FROM messages WHERE receiver=? OR sender=?', (a, a))
    c.commit()


clean()
CN = c.execute("INSERT INTO org_nodes(name,node_type,parent_id,sort) VALUES(?,'center',0,698)", (P + 'C',)).lastrowid
for acc, role, nm in ((A, 'admin', P + '甲'), (U, 'editor', P + '乙'), (W, 'editor', P + '丙')):
    c.execute("INSERT INTO users(username,password_hash,role,active_seq) VALUES(?,'x',?,1)", (acc, role))
    c.execute("INSERT INTO team_members(name,account,created_at,status) VALUES(?,?,datetime('now'),'active')", (nm, acc))
c.commit()
TA, TU, TW = make_token(A), make_token(U), make_token(W)

try:
    # ① A 建方案「甲方案」并邀请 U，U 确认
    save(TA, [{'name': '甲方案', 'columns': '', 'extra_members': U}])
    iv = [x for x in req(TU, '/api/syn-invites').get('invites', []) if x['owner'] == A]
    req(TU, '/api/syn-invites/%d/decide' % iv[0]['id'], 'POST', {'accept': True})
    base = len(msgs(U))
    sid = c.execute('SELECT id FROM syn_scheme WHERE dept_node_id=? AND owner=?', (CN, A)).fetchone()[0]

    # ② 改名 → U 收到一条改名通知
    r = save(TA, [{'id': sid, 'name': '甲方案v2', 'columns': '', 'extra_members': U}])
    ok(r.get('renamed') == 1 and r.get('renamed_notified') == 1,
       'A1 改名事件被识别并通知 1 人（%s）' % {k: r.get(k) for k in ('renamed', 'renamed_notified')})
    new = msgs(U, '改名')[len([m for m in msgs(U, '改名')]) - 1:]
    got = [m for m in msgs(U)][base:]
    ok(len(got) == 1 and '甲方案' in got[0] and '甲方案v2' in got[0] and '无需操作' in got[0],
       'A2 通知内容含旧名/新名/无需操作（%s）' % got)
    ok(c.execute("SELECT COUNT(*) FROM syn_config_invite WHERE dept_node_id=? AND member=? AND status='pending'",
                 (CN, U)).fetchone()[0] == 0, 'A3 单向：不产生待确认邀请')

    # ③ 原样保存（不改名）→ 不再发
    n0 = len(msgs(U))
    save(TA, [{'id': sid, 'name': '甲方案v2', 'columns': '', 'extra_members': U}])
    ok(len(msgs(U)) == n0, 'A4 未改名不发通知')

    # ④ 同一保存：改名 + 新加 W → U 收改名通知，W 只收邀请
    n1, w0 = len(msgs(U)), len(msgs(W))
    r2 = save(TA, [{'id': sid, 'name': '甲方案v3', 'columns': '', 'extra_members': U + ',' + W}])
    ok(r2.get('renamed_notified') == 1, 'A5 只通知老成员（renamed_notified=%s）' % r2.get('renamed_notified'))
    ok(len(msgs(U)) == n1 + 1 and '甲方案v3' in msgs(U)[-1], 'A6 老成员收到改名通知（%s）' % msgs(U)[-1][:80])
    wmsg = msgs(W)
    ok(len(wmsg) == w0 + 1 and '邀请' in wmsg[-1] and '改名' not in wmsg[-1],
       'A7 新成员只收邀请通知（%s）' % (wmsg[-1][:80] if wmsg else None))
    ok(c.execute("SELECT COUNT(*) FROM syn_config_invite WHERE dept_node_id=? AND member=? AND status='pending'",
                 (CN, W)).fetchone()[0] == 1, 'A8 新成员拿到待确认邀请（单向通知不拦邀请流程）')

    # ⑤ 通知只发给"仍在该方案里的人"：把 U 移出后改名 → U 不再收
    n2 = len(msgs(U))
    save(TA, [{'id': sid, 'name': '甲方案v4', 'columns': '', 'extra_members': W}])
    ok(len(msgs(U)) == n2, 'A9 已被移出的成员不再收改名通知')
finally:
    clean()
    left = c.execute("SELECT COUNT(*) FROM org_nodes WHERE name LIKE ?", (P + '%',)).fetchone()[0]
    left += c.execute("SELECT COUNT(*) FROM syn_scheme WHERE dept_node_id=?", (CN,)).fetchone()[0]
    for a in (A, U, W):
        left += c.execute('SELECT COUNT(*) FROM users WHERE username=?', (a,)).fetchone()[0]
        left += c.execute('SELECT COUNT(*) FROM messages WHERE receiver=? OR sender=?', (a, a)).fetchone()[0]
    ok(left == 0, '零残留自查（剩余 %d）' % left)
    c.close()

print('结果: %d PASS / %d FAIL' % (sum(1 for x in RES if x), sum(1 for x in RES if not x)))
sys.exit(0 if all(RES) else 1)
