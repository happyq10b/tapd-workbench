# -*- coding: utf-8 -*-
"""T-248 回归：**不同人邀请的方案都要保留**（2026-11-26 用户需求）。

现象（用户）：glh 与 admin 同时邀请 wwn 的财务中心方案，最后只剩一个。
根因：保存配置原来是「DELETE + 重建」方案 → scheme_id 漂移，其他发起人邀请来的成员
     接收行（syn_scheme_member）/邀请（syn_config_invite）指向已删方案 → 选择弹窗里消失。
修法：保存按 `id` 原地 UPDATE（无 id 才 INSERT，未出现的才 DELETE）。

覆盖：
  A. 两位发起人各自邀请同一成员 → 成员清单两条都保留
  B. 发起人改名方案（带 id）→ 方案 id 不变、成员清单仍两条
  C. 发起人改板块（带 id）→ 仍两条
  D. 发起人删掉自己的方案 → 只少它那一条（不影响别人的）
  E. 旧前端（不带 id、同名）→ 接收态按名重挂，不丢
"""
import json, os, sqlite3, sys, urllib.error, urllib.request

sys.path.insert(0, r'E:/WB缓存/2026-10-26-15-55-08/src')
os.environ.setdefault('APP_SECRET', 'local-dev-secret-not-for-production')
from app.app import make_token

BASE = 'http://127.0.0.1:8100'
DB = r'E:/WB缓存/2026-10-26-15-55-08/src/app.db'
P = '__t248_'
A, B, U = P + 'a', P + 'b', P + 'u'
RES = []
c = sqlite3.connect(DB, timeout=15)
c.execute('PRAGMA busy_timeout=15000')


def ok(cond, name, dbg=None):
    RES.append(bool(cond))
    print(('PASS ' if cond else 'FAIL ') + name
          + (('  ← ' + json.dumps(dbg, ensure_ascii=False)[:260]) if (dbg is not None and not cond) else ''))


def req(tok, path, method='GET', body=None):
    r = urllib.request.Request(BASE + path, method=method,
                               data=json.dumps(body).encode() if body is not None else None,
                               headers={'Content-Type': 'application/json',
                                        'Authorization': 'Bearer ' + tok})
    try:
        return json.loads(urllib.request.urlopen(r, timeout=20).read() or '{}')
    except urllib.error.HTTPError as e:
        return {'__http__': e.code, 'detail': (e.read().decode() or '')[:300]}


def clean():
    nids = [r[0] for r in c.execute("SELECT id FROM org_nodes WHERE name LIKE ?", (P + '%',))]
    for nid in nids:
        for t in ('syn_scheme', 'syn_scheme_member', 'syn_config_member', 'syn_config_invite',
                  'syn_board_config'):
            c.execute('DELETE FROM %s WHERE dept_node_id=?' % t, (nid,))
    c.execute("DELETE FROM org_appointments WHERE node_id IN (SELECT id FROM org_nodes WHERE name LIKE ?)", (P + '%',))
    c.execute("DELETE FROM org_nodes WHERE name LIKE ?", (P + '%',))
    for a in (A, B, U):
        c.execute('DELETE FROM team_members WHERE account=?', (a,))
        c.execute('DELETE FROM users WHERE username=?', (a,))
        c.execute('DELETE FROM messages WHERE receiver=? OR sender=?', (a, a))
    c.commit()


def my(tok):
    d = req(tok, '/api/syn-my-schemes?dept_node_id=%d' % CN)
    return [(s['id'], s['owner'], s['name'], s['status']) for s in d.get('schemes', [])]


def save(tok, schemes):
    return req(tok, '/api/syn-config/%d' % CN, 'PUT', {'schemes': schemes})


def sid_of(owner):
    r = c.execute('SELECT id FROM syn_scheme WHERE dept_node_id=? AND owner=?', (CN, owner)).fetchall()
    return [x[0] for x in r]


clean()
CN = c.execute("INSERT INTO org_nodes(name,node_type,parent_id,sort) VALUES(?,'center',0,699)", (P + 'C',)).lastrowid
for acc, role, nm in ((A, 'admin', P + '甲'), (B, 'admin', P + '乙'), (U, 'editor', P + '丙')):
    c.execute("INSERT INTO users(username,password_hash,role,active_seq) VALUES(?,'x',?,1)", (acc, role))
    c.execute("INSERT INTO team_members(name,account,created_at,status) VALUES(?,?,datetime('now'),'active')", (nm, acc))
c.commit()
TA, TB, TU = make_token(A), make_token(B), make_token(U)

try:
    # ── A. 两位发起人各自邀请同一成员 ──
    ok(save(TA, [{'name': '甲方案', 'columns': '', 'extra_members': U}]).get('invited') == 1, 'A1 A 邀请 U')
    iv = [x for x in req(TU, '/api/syn-invites').get('invites', []) if x['owner'] == A]
    req(TU, '/api/syn-invites/%d/decide' % iv[0]['id'], 'POST', {'accept': True})
    ok(save(TB, [{'name': '乙方案', 'columns': '', 'extra_members': U}]).get('invited') == 1, 'A2 B 邀请 U')
    iv2 = [x for x in req(TU, '/api/syn-invites').get('invites', []) if x['owner'] == B]
    req(TU, '/api/syn-invites/%d/decide' % iv2[0]['id'], 'POST', {'accept': True})
    lst = my(TU)
    ok(len(lst) == 2 and {x[1] for x in lst} == {A, B},
       'A3 两位发起人的方案都在（%s）' % lst)
    _m = {r[0]: r[1] for r in c.execute('SELECT owner, extra_members FROM syn_scheme WHERE dept_node_id=?', (CN,))}
    ok(all(U in (v or '') for v in _m.values()), 'A4 两位发起人的方案都保留该成员（%s）' % _m)

    # ── B. 发起人改名（带 id）→ 方案 id 不变、两条都在 ──
    a_sid = sid_of(A)[0]
    ok(save(TA, [{'id': a_sid, 'name': '甲方案v2', 'columns': '', 'extra_members': U}]).get('ok') is True,
       'B1 A 改名保存成功')
    ok(sid_of(A) == [a_sid], 'B2 方案 id 不漂移（%s → %s）' % (a_sid, sid_of(A)))
    lst = my(TU)
    ok(len(lst) == 2 and any(x[2] == '甲方案v2' for x in lst), 'B3 改名后两条仍在（%s）' % lst)

    # ── C. 发起人改板块（带 id）──
    save(TA, [{'id': a_sid, 'name': '甲方案v2', 'columns': '', 'extra_members': U}])
    ok(len(my(TU)) == 2, 'C1 改板块后两条仍在')

    # ── D. 发起人删掉自己的方案 → 只少它那一条 ──
    save(TA, [{'name': '新方案', 'columns': '', 'extra_members': ''}])
    lst = my(TU)
    ok(len(lst) == 1 and lst[0][1] == B, 'D1 删方案只影响自己的（%s）' % lst)
    left = c.execute('SELECT COUNT(*) FROM syn_scheme_member WHERE dept_node_id=? AND scheme_id=?',
                     (CN, a_sid)).fetchone()[0]
    ok(left == 0, 'D2 被删方案的接收行已清理')

    # ── E. 旧前端（不带 id、同名）→ 按名重挂，不丢 ──
    save(TB, [{'name': '乙方案', 'columns': '', 'extra_members': U}])   # 无 id
    lst = my(TU)
    ok(any(x[1] == B for x in lst), 'E1 旧前端保存（不带 id）后接收态仍保留（%s）' % lst)

    # ── G. 历史数据自愈：接收行丢了（旧版重建方案导致），只要「已确认邀请 + 方案含我」
    #       → 选择弹窗仍列出该方案（只读补回，不写库）──
    b_sid = sid_of(B)[0]
    c.execute('DELETE FROM syn_scheme_member WHERE dept_node_id=? AND username=? AND scheme_id=?',
              (CN, U, b_sid))
    c.commit()
    lst = my(TU)
    ok(any(x[1] == B for x in lst), 'G1 接收行缺失仍按已确认邀请补回清单（%s）' % lst)
    ok(c.execute('SELECT COUNT(*) FROM syn_scheme_member WHERE dept_node_id=? AND username=? AND scheme_id=?',
                 (CN, U, b_sid)).fetchone()[0] == 0, 'G2 自愈是只读的（不偷偷写库）')

    # ── F. 未被删方案的追加人员记录仍在 ──
    mems = {r[0]: r[1] for r in c.execute(
        'SELECT owner, extra_members FROM syn_scheme WHERE dept_node_id=?', (CN,))}
    ok(U in (mems.get(B) or ''), 'F1 未删除的方案仍保留追加人员（%s）' % mems)
finally:
    clean()
    left = 0
    left += c.execute("SELECT COUNT(*) FROM org_nodes WHERE name LIKE ?", (P + '%',)).fetchone()[0]
    left += c.execute("SELECT COUNT(*) FROM syn_scheme WHERE dept_node_id=?", (CN,)).fetchone()[0]
    left += c.execute("SELECT COUNT(*) FROM syn_scheme_member WHERE dept_node_id=?", (CN,)).fetchone()[0]
    for a in (A, B, U):
        left += c.execute('SELECT COUNT(*) FROM users WHERE username=?', (a,)).fetchone()[0]
        left += c.execute('SELECT COUNT(*) FROM team_members WHERE account=?', (a,)).fetchone()[0]
    ok(left == 0, '零残留自查（剩余 %d）' % left)
    c.close()

print('结果: %d PASS / %d FAIL' % (sum(1 for x in RES if x), sum(1 for x in RES if not x)))
sys.exit(0 if all(RES) else 1)
