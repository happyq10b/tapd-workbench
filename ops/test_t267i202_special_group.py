# -*- coding: utf-8 -*-
"""T-267i202 专项小组：人员归属部门 + 允许跨组兼职（后端规则）

用户口径（2026-12-07）：部门追加专项小组，人员选择也要在归属部门下（与常规小组一致），
但**允许人员跨组兼职** —— 常规组的组长/组员可以同时进专项小组，反之亦然。

覆盖：
  ① 建专项小组节点 → 落库 node_type=special
  ② a（常规组组长）任 S1 组员 → 200（跨组兼职）
  ③ b（常规组组员）任 S1 组长 → 200（跨角色兼职）
  ④ c（部门长）任 S1 组员 → 400（i175 部门长不得兼任组长/组员）
  ⑤ b（已是 S1 组长）再进 G2 当组员 → 400（一人一个常规小组仍生效）
  ⑥ d 任 S2 组长 → 再任 G2 组员 → 200（专项组任职不阻塞常规组任职）
  ⑦ 启动迁移：init_db() 重跑后所有专项小组仍是 special（不被回退成常规小组）
运行：项目根；夹具前缀 __t202_，try/finally 清理 + 零残留自查。
"""
import json
import os
import shutil
import sqlite3
import sys
import tempfile
import urllib.error
import urllib.request

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), '..', 'src')))
os.environ.setdefault('APP_SECRET', 'local-dev-secret-not-for-production')
from app.app import make_token  # noqa: E402

BASE = 'http://127.0.0.1:8100'
P = '__t202_'
DB = os.path.abspath(os.path.join(os.path.dirname(__file__), '..', 'src', 'app.db'))

PASS = FAIL = 0


def ok(cond, label, detail=None):
    global PASS, FAIL
    print(('  PASS ' if cond else '  FAIL ') + label + ('' if cond else ('  ← ' + str(detail)[:240])))
    if cond:
        PASS += 1
    else:
        FAIL += 1


def req(tok, path, method='GET', body=None):
    r = urllib.request.Request(
        BASE + path, method=method,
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
        ("DELETE FROM workgroups WHERE name LIKE ?", (P + '%',)),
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
    users = ('a', 'b', 'c', 'd')
    for u in users:
        c.execute("INSERT INTO users(username,password_hash,role,active_seq) VALUES(?,'x','editor',1)", (P + u,))
        c.execute("INSERT INTO team_members(name,account,created_at,status) VALUES(?,?,datetime('now'),'active')",
                  (P + u, P + u))
    mid = {u: c.execute('SELECT id FROM team_members WHERE account=?', (P + u,)).fetchone()[0] for u in users}
    ctr = c.execute("INSERT INTO org_nodes(name,node_type,parent_id,sort) VALUES(?,'center',0,990)", (P + 'C',)).lastrowid
    d1 = c.execute("INSERT INTO org_nodes(name,node_type,parent_id,sort) VALUES(?,'dept',?,991)", (P + 'D1', ctr)).lastrowid
    g1 = c.execute("INSERT INTO org_nodes(name,node_type,parent_id,sort) VALUES(?,'group',?,992)", (P + 'G1', d1)).lastrowid
    g2 = c.execute("INSERT INTO org_nodes(name,node_type,parent_id,sort) VALUES(?,'group',?,993)", (P + 'G2', d1)).lastrowid
    c.commit()
    c.close()

    tk = make_token('admin')

    def appoint(node, mem, role):
        return req(tk, '/api/org/appointments', 'POST',
                   {'node_id': node, 'member_id': mid[mem], 'role_key': role})

    # ① 专项小组节点
    st, b = req(tk, '/api/org/nodes', 'POST',
                {'name': P + 'S1', 'node_type': 'special', 'parent_id': d1, 'function': ''})
    s1 = b.get('id')
    ok(st == 200 and bool(s1), '① 建专项小组 S1 → 200', b)
    st, b = req(tk, '/api/org/nodes', 'POST',
                {'name': P + 'S2', 'node_type': 'special', 'parent_id': d1, 'function': ''})
    s2 = b.get('id')
    row = db('SELECT node_type FROM org_nodes WHERE id=?', (s1,))
    ok(bool(row) and row[0]['node_type'] == 'special', '①b 节点类型落库=special', row)

    # 基础任职：a=G1 组长，b=G1 组员，c=D1 部门长
    st, b = appoint(g1, 'a', 'group_leader')
    ok(st == 200, '①c a 任 G1 组长', b)
    st, b = appoint(g1, 'b', 'member')
    ok(st == 200, '①d b 任 G1 组员', b)
    st, b = appoint(d1, 'c', 'dept_head')
    ok(st == 200, '①e c 任 D1 部门长', b)

    # ② 常规组组长 → 专项组组员（跨组兼职）
    st, b = appoint(s1, 'a', 'member')
    ok(st == 200, '② 常规组组长 a → S1 组员 200（跨组兼职）', b)

    # ③ 常规组组员 → 专项组组长（跨角色兼职）
    st, b = appoint(s1, 'b', 'group_leader')
    ok(st == 200, '③ 常规组组员 b → S1 组长 200（跨角色兼职）', b)

    # ④ 部门长拦截（i175 不受影响）
    st, b = appoint(s1, 'c', 'member')
    ok(st == 400 and '部门长' in str(b.get('detail', '')), '④ 部门长 c → S1 组员 400（i175）', b)

    # ⑤ 一人一个常规小组仍生效（b 已是 S1 组长）
    st, b = appoint(g2, 'b', 'member')
    ok(st == 400 and '常规小组' in str(b.get('detail', '')), '⑤ b 再进 G2 → 400（常规组唯一性）', b)

    # ⑥ 专项组任职不阻塞常规组（反向兼职）
    st, b = appoint(s2, 'd', 'group_leader')
    ok(st == 200, '⑥ d 任 S2 组长 → 200', b)
    st, b = appoint(g2, 'd', 'member')
    ok(st == 200, '⑥b d 再由专项组组长转任 G2 组员 → 200（反向兼职放行）', b)

    # ⑦ 启动迁移不把 special 回退成 group（copy 库上跑 init_db）
    tmpdir = tempfile.mkdtemp(prefix='t202_mig_')
    try:
        tmpdb = os.path.join(tmpdir, 'app.db')
        src = sqlite3.connect(DB); dst = sqlite3.connect(tmpdb)
        with dst:
            src.backup(dst)
        src.close(); dst.close()
        import app.init_db as init_db
        old_path = init_db.DB_FILE
        init_db.DB_FILE = tmpdb
        try:
            init_db.init_db()
        finally:
            init_db.DB_FILE = old_path
        c2 = sqlite3.connect(tmpdb); c2.row_factory = sqlite3.Row
        rows = [dict(r) for r in c2.execute(
            "SELECT name,node_type FROM org_nodes WHERE node_type='special' AND IFNULL(deleted,0)=0")]
        c2.close()
        names = {r['name'] for r in rows}
        ok((P + 'S1') in names and (P + 'S2') in names,
           '⑦ init_db 重跑后夹具专项小组仍为 special', sorted(names)[:8])
        ok('统筹' in names, '⑦b 存量「统筹（专项小组）」保持 special', sorted(names)[:8])
    finally:
        shutil.rmtree(tmpdir, ignore_errors=True)

    return cleanup()


if __name__ == '__main__':
    try:
        okc = main()
    except Exception:
        import traceback
        traceback.print_exc()
        okc = cleanup()
    print('---- 汇总: PASS %d / FAIL %d' % (PASS, FAIL))
    sys.exit(0 if (FAIL == 0 and okc) else 1)
