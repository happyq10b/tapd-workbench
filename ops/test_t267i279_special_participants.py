"""T-267i279 专项看板：参与人锁定为小组成员

用户 2026-12-10：「优化看板管理，若为专项，则参与人锁定小组成员。」

夹具：专项小组 SP（组员 m1、m2，组长 l1）+ 看板 B1 绑定 SP。
断言：
  ① 传入任意参与人（含组外账号）→ 实际写入 = 全组组员（剔除负责人）
  ② 传空 → 仍然写回全组组员（不允许清空）
  ③ 常规小组的看板不受影响（仍按传入名单过滤）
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
P = '__t279p_'
DB = os.path.abspath(os.path.join(os.path.dirname(__file__), '..', 'src', 'app.db'))
PAT = P.replace('_', '~_') + '%'
fails = 0
total = 0


def ok(cond, label, detail=''):
    global fails, total
    total += 1
    print(('PASS ' if cond else 'FAIL ') + label + ((' | ' + str(detail)[:200]) if detail else ''))
    if not cond:
        fails += 1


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


def cleanup():
    c = sqlite3.connect(DB, timeout=15)
    c.execute('PRAGMA busy_timeout=15000')
    for q, a in [
        ("DELETE FROM board_config WHERE board_id LIKE ? ESCAPE '~'", (PAT,)),
        ("DELETE FROM boards WHERE board_id LIKE ? ESCAPE '~'", (PAT,)),
        ("DELETE FROM org_appointments WHERE node_id IN (SELECT id FROM org_nodes WHERE name LIKE ? ESCAPE '~')", (PAT,)),
        ("DELETE FROM org_appointments WHERE member_id IN (SELECT id FROM team_members WHERE name LIKE ? ESCAPE '~')", (PAT,)),
        ("DELETE FROM workgroups WHERE name LIKE ? ESCAPE '~'", (PAT,)),
        ("DELETE FROM org_nodes WHERE name LIKE ? ESCAPE '~'", (PAT,)),
        ("DELETE FROM team_members WHERE name LIKE ? ESCAPE '~'", (PAT,)),
        ("DELETE FROM users WHERE username LIKE ? ESCAPE '~'", (PAT,)),
    ]:
        try:
            c.execute(q, a)
        except sqlite3.OperationalError:
            pass
    c.commit()
    c.close()


def main():
    cleanup()
    c = sqlite3.connect(DB, timeout=15)
    c.execute('PRAGMA busy_timeout=15000')
    for u in ('l1', 'm1', 'm2', 'x1'):
        c.execute("INSERT INTO users(username,password_hash,role,active_seq) VALUES(?,'x','editor',1)", (P + u,))
        c.execute("INSERT INTO team_members(name,account,created_at,status) VALUES(?,?,datetime('now'),'active')", (P + u, P + u))
    mid = {u: c.execute('SELECT id FROM team_members WHERE name=?', (P + u,)).fetchone()[0] for u in ('l1', 'm1', 'm2', 'x1')}
    # 专项组 SP（special）+ 常规组 NG
    sp = c.execute("INSERT INTO org_nodes(name,node_type,parent_id,sort) VALUES(?,'special',0,1020)", (P + 'SP',)).lastrowid
    ng = c.execute("INSERT INTO org_nodes(name,node_type,parent_id,sort) VALUES(?,'group',0,1021)", (P + 'NG',)).lastrowid
    for rk, u, nid in (('group_leader', 'l1', sp), ('member', 'm1', sp), ('member', 'm2', sp),
                       ('group_leader', 'l1', ng), ('member', 'm1', ng)):
        c.execute("INSERT INTO org_appointments(node_id,member_id,role_key,is_primary,created_at) VALUES(?,?,?,1,datetime('now'))",
                  (nid, mid[u], rk))
    for _nid, _nm, _par, _bd in ((sp, P + 'SP', 0, P + 'B1'), (ng, P + 'NG', 0, P + 'B2')):
        _wid = c.execute("INSERT INTO workgroups(name,parent_id,leader,function,boards,created_at) "
                         "VALUES(?,?,?,?,?,datetime('now'))", (_nm, _par, '', '', _bd)).lastrowid
        c.execute('UPDATE org_nodes SET wg_id=? WHERE id=?', (_wid, _nid))
    for _b, _o in ((P + 'B1', P + 'l1'), (P + 'B2', P + 'l1')):
        c.execute("INSERT INTO boards(board_id,board_name,owner,participants,creator,archived,created_at,sort) "
                  "VALUES(?,'x',?,'','admin',0,datetime('now'),0)", (_b, _o))
        c.execute("INSERT INTO board_config(board_id,dept_node_id,attr) VALUES(?,0,'日常')", (_b,))
    c.commit()
    c.close()

    tk = make_token('admin')
    st, r = req(tk, '/api/boards/%s/participants' % (P + 'B1'), 'PUT',
                {'participants': '%s,%s' % (P + 'm1', P + 'x1')})   # 含组外账号
    got = set((r.get('participants') or '').split(','))
    ok(st == 200 and got == {P + 'm1', P + 'm2'}, '① 专项看板：写入=全组组员（组外账号被忽略、其余组员自动补齐）', sorted(got))

    st, r = req(tk, '/api/boards/%s/participants' % (P + 'B1'), 'PUT', {'participants': ''})
    got = set((r.get('participants') or '').split(','))
    ok(st == 200 and got == {P + 'm1', P + 'm2'}, '② 专项看板：传空也不能清空，仍为全组组员', sorted(got))

    st, r = req(tk, '/api/boards/%s/participants' % (P + 'B2'), 'PUT', {'participants': '%s,%s' % (P + 'm1', P + 'x1')})
    got = set((r.get('participants') or '').split(','))
    ok(st == 200 and got == {P + 'm1'}, '③ 常规看板不受影响（仍按传入名单过滤组外账号）', sorted(got))

    print('---- 汇总: PASS %d / FAIL %d' % (total - fails, fails))
    return fails


if __name__ == '__main__':
    try:
        rc = main()
    finally:
        cleanup()
        print('清理完成')
    sys.exit(1 if rc else 0)
