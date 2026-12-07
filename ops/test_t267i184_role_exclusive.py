# -*- coding: utf-8 -*-
"""T-267i184 流程岗位互斥（文书除外）+ 部门长不得兼自己架构下看板负责人。

规则（用户 2026-12-07）：
  1) 除文书外，流程岗位（中心负责人/总经理/部门长/组长/组员）同一人只能有一个；
     例外：同组组长⇄组员自动切换（i166）、升任高岗自动卸组岗（i175）；
  2) 部门长不得兼任自己架构下看板/板块负责人（事项除外）。

覆盖：
  ① a 任 G1 组长 → 200
  ② a 再去 G2 当组员 → 400（跨组互斥）
  ③ a 再当 G1 组员 → 200 noop（同组组长优先，i166）
  ④ b 任 G1 组员 → 200
  ⑤ b 再任部门文书 → 200（文书类豁免）
  ⑥ b 再任 G2 组长 → 400（跨组互斥）
  ⑦ d 任 D2 部门长 → 200
  ⑧ 看板归属 D2 → d 当看板负责人 → 400；b 当 → 200
  ⑨ d 再任中心负责人 → 400（流程互斥文案）
  ⑩ e 任 G1 组员 → 再任 D1 部门长 → 200 且组员任命被自动移除（i175）
运行：项目根；夹具前缀 __t184_，try/finally 清理 + 零残留自查。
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
P = '__t184_'
DB = os.path.abspath(os.path.join(os.path.dirname(__file__), '..', 'src', 'app.db'))
MSG = '岗位不得兼任'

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
        ("DELETE FROM board_columns WHERE board_id IN (SELECT board_id FROM boards WHERE board_name LIKE ?)", (P + '%',)),
        ("DELETE FROM board_config WHERE board_id IN (SELECT board_id FROM boards WHERE board_name LIKE ?)", (P + '%',)),
        ("DELETE FROM boards WHERE board_name LIKE ?", (P + '%',)),
        ("DELETE FROM org_nodes WHERE name LIKE ?", (P + '%',)),
        ("DELETE FROM team_members WHERE account LIKE ?", (P + '%',)),
        ("DELETE FROM users WHERE username LIKE ?", (P + '%',)),
    ]:
        try:
            db_exec(sql, a)
        except sqlite3.OperationalError as ex:
            print('  清理跳过:', ex)
    left = 0
    for t, col in [('org_nodes', 'name'), ('team_members', 'account'), ('users', 'username'), ('boards', 'board_name')]:
        left += db('SELECT COUNT(*) AS c FROM %s WHERE %s LIKE ?' % (t, col), (P + '%',))[0]['c']
    left += db('SELECT COUNT(*) AS c FROM org_appointments WHERE member_id IN '
               '(SELECT id FROM team_members WHERE account LIKE ?)', (P + '%',))[0]['c']
    print('零残留自查: %s（%d 条）' % ('PASS' if left == 0 else 'FAIL', left))
    return left == 0


def main():
    cleanup()
    c = sqlite3.connect(DB, timeout=20)
    c.execute('PRAGMA busy_timeout=20000')
    users = ('a', 'b', 'd', 'e')
    for u in users:
        c.execute("INSERT INTO users(username,password_hash,role,active_seq) VALUES(?,'x','editor',1)", (P + u,))
        c.execute("INSERT INTO team_members(name,account,created_at,status) VALUES(?,?,datetime('now'),'active')",
                  (P + u, P + u))
    mid = {u: c.execute('SELECT id FROM team_members WHERE account=?', (P + u,)).fetchone()[0] for u in users}
    ctr = c.execute("INSERT INTO org_nodes(name,node_type,parent_id,sort) VALUES(?,'center',0,980)", (P + 'C',)).lastrowid
    d1 = c.execute("INSERT INTO org_nodes(name,node_type,parent_id,sort) VALUES(?,'dept',?,981)", (P + 'D1', ctr)).lastrowid
    d2 = c.execute("INSERT INTO org_nodes(name,node_type,parent_id,sort) VALUES(?,'dept',?,982)", (P + 'D2', ctr)).lastrowid
    g1 = c.execute("INSERT INTO org_nodes(name,node_type,parent_id,sort) VALUES(?,'group',?,983)", (P + 'G1', d1)).lastrowid
    g2 = c.execute("INSERT INTO org_nodes(name,node_type,parent_id,sort) VALUES(?,'group',?,984)", (P + 'G2', d1)).lastrowid
    bid = P + 'B1'
    c.execute("INSERT INTO boards(board_id,board_name,owner,sort,created_at,participants,archived,creator)"
              " VALUES(?,?,?,0,datetime('now'),'',0,?)", (bid, P + '看板', '', 'admin'))
    c.execute("INSERT INTO board_config(board_id,dept,dept_node_id,attr,status,remark,created_at)"
              " VALUES(?,?,?,?,?,?,datetime('now'))", (bid, P + 'D2', d2, '日常', '启用', ''))
    c.commit()
    c.close()

    tk = make_token('admin')

    def appoint(node, mem, role):
        return req(tk, '/api/org/appointments', 'POST',
                   {'node_id': node, 'member_id': mid[mem], 'role_key': role})

    st, b = appoint(g1, 'a', 'group_leader')
    ok(st == 200, '① a 任 G1 组长 → 200', b)
    st, b = appoint(g2, 'a', 'member')
    ok(st == 400, '② a 再去 G2 当组员 → 400（跨组互斥）', b)
    st, b = appoint(g1, 'a', 'member')
    ok(st == 200 and b.get('noop'), '③ a 再当 G1 组员 → 200 noop（同组组长优先，i166）', b)

    st, b = appoint(g1, 'b', 'member')
    ok(st == 200, '④ b 任 G1 组员 → 200', b)
    st, b = appoint(d1, 'b', 'dept_clerk')
    ok(st == 200, '⑤ b 再任部门文书 → 200（文书类豁免）', b)
    st, b = appoint(g2, 'b', 'group_leader')
    ok(st == 400, '⑥ b 再任 G2 组长 → 400（跨组互斥）', b)

    st, b = appoint(d2, 'd', 'dept_head')
    ok(st == 200, '⑦ d 任 D2 部门长 → 200', b)

    st, b = req(tk, '/api/boards/%s/acl' % bid, 'PUT', {'owner': P + 'd', 'participants': ''})
    ok(st == 400 and '部门长' in str(b.get('detail', '')), '⑧ 部门长当自己架构下看板负责人 → 400', b)
    st, b = req(tk, '/api/boards/%s/acl' % bid, 'PUT', {'owner': P + 'b', 'participants': ''})
    ok(st == 200, '⑧b 普通成员当看板负责人 → 200', b)

    st, b = appoint(ctr, 'd', 'center_head')
    ok(st == 400 and MSG in str(b.get('detail', '')), '⑨ 部门长再任中心负责人 → 400（流程互斥文案）', b)

    st, b = appoint(g1, 'e', 'member')
    ok(st == 200, '⑩ e 任 G1 组员 → 200', b)
    st, b = appoint(d1, 'e', 'dept_head')
    ok(st == 200, '⑩b e 再任 D1 部门长 → 200（高岗优先）', b)
    rows = db("""SELECT a.role_key AS rk FROM org_appointments a JOIN org_nodes n ON n.id=a.node_id
                 WHERE a.member_id=? AND n.node_type IN ('group','special')""", (mid['e'],))
    ok(len(rows) == 0, '⑩c 其组员任命被自动移除', rows)

    print('\n汇总：PASS %d / FAIL %d' % (PASS, FAIL))


if __name__ == '__main__':
    try:
        main()
    finally:
        cleanup()
    sys.exit(0 if FAIL == 0 else 1)
