# -*- coding: utf-8 -*-
"""T-267i175 部门长不能兼任组长/组员。

用户口径（2026-12-07）：部门长不兼任组长和组员。

覆盖：
  ① dh 任部门长 D → 200
  ② dh（部门长）任常规组 G 组员 → 400（文案含「部门长」）
  ③ dh（部门长）任常规组 G 组长 → 400
  ④ dh（部门长）任专项组 S 组员 → 400（专项组同样禁止）
  ⑤ m1 先任 G 组员 → 200；再把 m1 设为另一个部门的部门长 → 200，
     且其组长/组员任命被**自动移除**（部门长优先，静默）
运行：项目根；夹具前缀 __t175_，try/finally 清理 + 零残留自查。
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
P = '__t175_'
DB = os.path.abspath(os.path.join(os.path.dirname(__file__), '..', 'src', 'app.db'))
MSG = '部门长'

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
    for u in ('dh', 'm1'):
        c.execute("INSERT INTO users(username,password_hash,role,active_seq) VALUES(?,'x','editor',1)", (P + u,))
        c.execute("INSERT INTO team_members(name,account,created_at,status) VALUES(?,?,datetime('now'),'active')",
                  (P + u, P + u))
    mid = {u: c.execute('SELECT id FROM team_members WHERE account=?', (P + u,)).fetchone()[0] for u in ('dh', 'm1')}
    ctr = c.execute("INSERT INTO org_nodes(name,node_type,parent_id,sort) VALUES(?,'center',0,960)", (P + 'C',)).lastrowid
    d1 = c.execute("INSERT INTO org_nodes(name,node_type,parent_id,sort) VALUES(?,'dept',?,961)", (P + 'D1', ctr)).lastrowid
    d2 = c.execute("INSERT INTO org_nodes(name,node_type,parent_id,sort) VALUES(?,'dept',?,962)", (P + 'D2', ctr)).lastrowid
    g1 = c.execute("INSERT INTO org_nodes(name,node_type,parent_id,sort) VALUES(?,'group',?,963)", (P + 'G1', d1)).lastrowid
    s1 = c.execute("INSERT INTO org_nodes(name,node_type,parent_id,sort) VALUES(?,'special',?,964)", (P + 'S1', d1)).lastrowid
    c.commit()
    c.close()

    tk = make_token('admin')

    def appoint(node, mem, role='member'):
        return req(tk, '/api/org/appointments', 'POST',
                   {'node_id': node, 'member_id': mid[mem], 'role_key': role})

    # ① dh 成为 D1 部门长
    st, b = appoint(d1, 'dh', 'dept_head')
    ok(st == 200, '① dh 任 D1 部门长 → 200', b)

    # ② / ③ 部门长任常规组组员 / 组长 → 400
    st, b = appoint(g1, 'dh', 'member')
    ok(st == 400 and MSG in str(b.get('detail', '')), '② 部门长任 G1 组员 → 400', b)
    st, b = appoint(g1, 'dh', 'group_leader')
    ok(st == 400 and MSG in str(b.get('detail', '')), '③ 部门长任 G1 组长 → 400', b)

    # ④ 专项组同样禁止
    st, b = appoint(s1, 'dh', 'member')
    ok(st == 400 and MSG in str(b.get('detail', '')), '④ 部门长任专项组组员 → 400', b)

    # ⑤ 普通成员先任组员，再当选部门长 → 组任命被自动移除
    st, b = appoint(g1, 'm1', 'member')
    ok(st == 200, '⑤ m1 任 G1 组员 → 200', b)
    st, b = appoint(d2, 'm1', 'dept_head')
    ok(st == 200, '⑤ m1 任 D2 部门长 → 200', b)
    rows = db("""SELECT a.role_key AS rk, n.name AS nn FROM org_appointments a
                 JOIN org_nodes n ON n.id=a.node_id
                 WHERE a.member_id=? AND n.node_type IN ('group','special')""", (mid['m1'],))
    ok(len(rows) == 0, '⑤ 当选部门长后，其组长/组员任命被自动移除', rows)
    st, b = appoint(g1, 'm1', 'member')
    ok(st == 400 and MSG in str(b.get('detail', '')), '⑤ 已是部门长再任组员 → 400', b)

    print('\n汇总：PASS %d / FAIL %d' % (PASS, FAIL))


if __name__ == '__main__':
    try:
        main()
    finally:
        cleanup()
    sys.exit(0 if FAIL == 0 else 1)
