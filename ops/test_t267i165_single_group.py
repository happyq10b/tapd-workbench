# -*- coding: utf-8 -*-
"""T-267i165 一人只隶属一个常规小组（专项小组不限；骨干/文书豁免）。

用户口径（2026-12-05）：每个用户只能隶属一个**常规小组**，可隶属多个**专项小组**；
骨干、文书不在限制范围内。

覆盖：
  ① 普通成员跨两个常规组 → 400（文案）
  ② 骨干（中心骨干）跨两个常规组 → 200
  ③ 文书（部门文书）跨两个常规组 → 200
  ④ 普通成员可同时隶属多个专项小组 → 200
  ⑤ 组长同样受「一个常规组」限制 → 400
  ⑥ 调整任命（move）移到另一个常规组 → 200（排除自身）
运行：项目根；夹具前缀 __t165_，try/finally 清理 + 零残留自查。
"""
import json
import os
import sqlite3
import sys
import urllib.error
import urllib.request

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), '..', 'src')))
os.environ.setdefault('APP_SECRET', 'local-dev-secret-not-for-production')
from app.app import make_token  # noqa: E402

BASE = 'http://127.0.0.1:8100'
P = '__t165_'
DB = os.path.abspath(os.path.join(os.path.dirname(__file__), '..', 'src', 'app.db'))
MSG = '只能隶属一个常规小组'

PASS = FAIL = 0


def ok(cond, label, detail=None):
    global PASS, FAIL
    print(('  PASS ' if cond else '  FAIL ') + label + ('' if cond else ('  ← ' + str(detail)[:240])))
    if cond:
        PASS += 1
    else:
        FAIL += 1


def req(tok, path, method='GET', body=None):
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


def db(sql, args=()):
    c = sqlite3.connect(DB, timeout=20)
    c.execute('PRAGMA busy_timeout=20000')
    c.row_factory = sqlite3.Row
    rows = [dict(r) for r in c.execute(sql, args).fetchall()]
    c.close()
    return rows


def db_exec(sql, args=()):
    c = sqlite3.connect(DB, timeout=20)
    c.execute('PRAGMA busy_timeout=20000')
    c.execute(sql, args)
    c.commit()
    c.close()


def cleanup():
    for sql, a in [
        ("DELETE FROM org_appointments WHERE member_id IN (SELECT id FROM team_members WHERE account LIKE ?)", (P + '%',)),
        ("DELETE FROM org_appointments WHERE node_id IN (SELECT id FROM org_nodes WHERE name LIKE ?)", (P + '%',)),
        ("DELETE FROM org_nodes WHERE name LIKE ?", (P + '%',)),
        ("DELETE FROM team_members WHERE account LIKE ?", (P + '%',)),
        ("DELETE FROM users WHERE username LIKE ?", (P + '%',)),
    ]:
        try:
            db_exec(sql, a)
        except sqlite3.OperationalError as ex:
            print('  清理跳过:', ex)
    left = 0
    for t, col in [('org_nodes', 'name'), ('team_members', 'account'), ('users', 'username')]:
        left += db('SELECT COUNT(*) AS c FROM %s WHERE %s LIKE ?' % (t, col), (P + '%',))[0]['c']
    left += db('SELECT COUNT(*) AS c FROM org_appointments WHERE member_id IN '
               '(SELECT id FROM team_members WHERE account LIKE ?)', (P + '%',))[0]['c']
    print('零残留自查: %s（%d 条）' % ('PASS' if left == 0 else 'FAIL', left))
    return left == 0


def main():
    cleanup()
    c = sqlite3.connect(DB, timeout=20)
    c.execute('PRAGMA busy_timeout=20000')
    for u in ('m1', 'm2', 'm3', 'bk', 'ck'):
        c.execute("INSERT INTO users(username,password_hash,role,active_seq) VALUES(?,'x','editor',1)", (P + u,))
        c.execute("INSERT INTO team_members(name,account,created_at,status) VALUES(?,?,datetime('now'),'active')",
                  (P + u, P + u))
    mid = {u: c.execute('SELECT id FROM team_members WHERE account=?', (P + u,)).fetchone()[0]
           for u in ('m1', 'm2', 'm3', 'bk', 'ck')}
    ctr = c.execute("INSERT INTO org_nodes(name,node_type,parent_id,sort) VALUES(?,'center',0,950)", (P + 'C',)).lastrowid
    d1 = c.execute("INSERT INTO org_nodes(name,node_type,parent_id,sort) VALUES(?,'dept',?,951)", (P + 'D1', ctr)).lastrowid
    g1 = c.execute("INSERT INTO org_nodes(name,node_type,parent_id,sort) VALUES(?,'group',?,952)", (P + 'G1', d1)).lastrowid
    g2 = c.execute("INSERT INTO org_nodes(name,node_type,parent_id,sort) VALUES(?,'group',?,953)", (P + 'G2', d1)).lastrowid
    s1 = c.execute("INSERT INTO org_nodes(name,node_type,parent_id,sort) VALUES(?,'special',?,954)", (P + 'S1', d1)).lastrowid
    s2 = c.execute("INSERT INTO org_nodes(name,node_type,parent_id,sort) VALUES(?,'special',?,955)", (P + 'S2', d1)).lastrowid
    # 骨干/文书身份（直接落库，模拟架构管理里的既有任命）
    c.execute("INSERT INTO org_appointments(node_id,member_id,role_key,is_primary,created_at)"
              " VALUES(?,?,'center_backbone',1,datetime('now'))", (ctr, mid['bk']))
    c.execute("INSERT INTO org_appointments(node_id,member_id,role_key,is_primary,created_at)"
              " VALUES(?,?,'dept_clerk',1,datetime('now'))", (d1, mid['ck']))
    c.commit()
    c.close()

    tk = make_token('admin')

    def appoint(node, mem, role='member'):
        return req(tk, '/api/org/appointments', 'POST',
                   {'node_id': node, 'member_id': mid[mem], 'role_key': role})

    # ① 普通成员：G1 通过，G2 拒绝
    st, b = appoint(g1, 'm1')
    ok(st == 200, '① m1 加入常规组 G1 → 200', b)
    st, b = appoint(g2, 'm1')
    ok(st == 400 and MSG in str(b.get('detail', '')), '① m1 再加入常规组 G2 → 400（一个常规组）', b)

    # ② 骨干：岗位本身不占小组名额，但**身兼骨干不代表可跨常规组**（T-267i174 收窄）
    st, b = appoint(g1, 'bk')
    ok(st == 200, '② 骨干加入 G1 → 200', b)
    st, b = appoint(g2, 'bk')
    ok(st == 400 and MSG in str(b.get('detail', '')),
       '② 骨干再加入常规组 G2 → 400（骨干不豁免跨组）', b)

    # ③ 文书：同口径
    st, b = appoint(g1, 'ck')
    ok(st == 200, '③ 文书加入 G1 → 200', b)
    st, b = appoint(g2, 'ck')
    ok(st == 400 and MSG in str(b.get('detail', '')),
       '③ 文书再加入常规组 G2 → 400（文书不豁免跨组）', b)

    # ④ 专项小组不限
    st, b = appoint(s1, 'm1')
    ok(st == 200, '④ m1 加入专项组 S1 → 200', b)
    st, b = appoint(s2, 'm1')
    ok(st == 200, '④ m1 再加入专项组 S2 → 200（专项组不限）', b)

    # ⑤ 组长同样受限
    st, b = appoint(g1, 'm2', 'group_leader')
    ok(st == 200, '⑤ m2 任 G1 组长 → 200', b)
    st, b = appoint(g2, 'm2', 'group_leader')
    ok(st == 400 and MSG in str(b.get('detail', '')), '⑤ m2 再任 G2 组长 → 400（组长同样受限）', b)

    # ⑥ move：把 m1 的 G1 任命移到专项组 S1（不受限）→ 200
    row = db("SELECT a.id FROM org_appointments a JOIN org_nodes n ON n.id=a.node_id "
             "WHERE a.member_id=? AND n.id=? AND a.role_key='member'", (mid['m1'], g1))
    if row:
        st, b = req(tk, '/api/org/appointments/move', 'POST',
                    {'appt_id': row[0]['id'], 'node_id': g2, 'role_key': 'member'})
        ok(st == 200, '⑥ 调整任命 G1 → G2（换常规组，排除自身）→ 200', b)
    else:
        ok(False, '⑥ 调整任命（未找到 m1@G1 任命）')

    # ⑦ 同组组长/组员互斥（T-267i166）：当选组长自动从组员除名；再设组员静默忽略
    st, b = appoint(g2, 'm3')
    ok(st == 200, '⑦ m3 加入 G2 组员 → 200', b)
    st, b = appoint(g2, 'm3', 'group_leader')
    row = db("SELECT a.role_key AS rk FROM org_appointments a JOIN org_nodes n ON n.id=a.node_id "
             "WHERE a.member_id=? AND n.id=? AND a.role_key IN ('member','group_leader')",
             (mid['m3'], g2))
    ok(st == 200 and len(row) == 1 and row[0]['rk'] == 'group_leader',
       '⑦ m3 任组长 → 同组组员任命自动删除', row)
    st, b = appoint(g2, 'm3')
    row2 = db("SELECT a.role_key AS rk FROM org_appointments a JOIN org_nodes n ON n.id=a.node_id "
              "WHERE a.member_id=? AND n.id=? AND a.role_key IN ('member','group_leader')",
              (mid['m3'], g2))
    ok(st == 200 and len(row2) == 1 and row2[0]['rk'] == 'group_leader',
       '⑦ 已是组长再加组员 → 静默忽略（不新增）', (st, b, row2))

    print('\n汇总：PASS %d / FAIL %d' % (PASS, FAIL))
    return FAIL == 0


if __name__ == '__main__':
    try:
        success = main()
    finally:
        cleanup()
    sys.exit(0 if success else 1)
