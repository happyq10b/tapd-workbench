"""T-267i295【文书版面】配置项：互斥 + 权限并集同步

用户 2026-12-10：
  · 为文书新增特殊配置项【文书版面】，与其他配置方案互斥；
  · 部门文书启用 → 部门长全量可见；中心文书启用 → 总经理全量可见；
  · 同步权限时不得覆盖、降低或移除原有权限。

断言：
  ① 部门文书启用 → 部门长、文书本人可见看板数**只增不减**（新增=该架构看板）
  ② 关闭 → 双方恢复原状（无残留）
  ③ 启用时同架构普通方案自动退出（互斥）；再选普通方案 → 文书版面自动关闭（反向互斥）
  ④ 非本架构文书调用 → 403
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
P = '__t295c_'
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
        ("DELETE FROM syn_clerk_view WHERE clerk LIKE ? ESCAPE '~'", (PAT,)),
        ("DELETE FROM syn_scheme_member WHERE username LIKE ? ESCAPE '~'", (PAT,)),
        ("DELETE FROM syn_scheme WHERE owner LIKE ? ESCAPE '~'", (PAT,)),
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


def boards_of(u):
    st, d = req(make_token(u), '/api/me')
    return {b['board_id'] for b in (d.get('boards') or [])}


def main():
    cleanup()
    c = sqlite3.connect(DB, timeout=15)
    c.execute('PRAGMA busy_timeout=15000')
    for u in ('cl', 'dh', 'x'):
        c.execute("INSERT INTO users(username,password_hash,role,active_seq) VALUES(?,'x','editor',1)", (P + u,))
        c.execute("INSERT INTO team_members(name,account,created_at,status) VALUES(?,?,datetime('now'),'active')", (P + u, P + u))
    mid = {u: c.execute('SELECT id FROM team_members WHERE name=?', (P + u,)).fetchone()[0] for u in ('cl', 'dh', 'x')}
    did = c.execute("INSERT INTO org_nodes(name,node_type,parent_id,sort) VALUES(?,'dept',0,1060)", (P + 'D',)).lastrowid
    g = c.execute("INSERT INTO org_nodes(name,node_type,parent_id,sort) VALUES(?,'group',?,1061)", (P + 'G', did)).lastrowid
    for rk, u, nid in (('dept_clerk', 'cl', did), ('dept_head', 'dh', did), ('member', 'x', g)):
        c.execute("INSERT INTO org_appointments(node_id,member_id,role_key,is_primary,created_at) VALUES(?,?,?,1,datetime('now'))",
                  (nid, mid[u], rk))
    for _nid, _nm, _par, _bd in ((did, P + 'D', 0, P + 'B1'), (g, P + 'G', did, P + 'B2')):
        _wid = c.execute("INSERT INTO workgroups(name,parent_id,leader,function,boards,created_at) "
                         "VALUES(?,?,?,?,?,datetime('now'))", (_nm, _par, '', '', _bd)).lastrowid
        c.execute('UPDATE org_nodes SET wg_id=? WHERE id=?', (_wid, _nid))
    for _b in (P + 'B1', P + 'B2'):
        c.execute("INSERT INTO boards(board_id,board_name,owner,participants,creator,archived,created_at,sort) "
                  "VALUES(?,'x','','','admin',0,datetime('now'),0)", (_b,))
        c.execute("INSERT INTO board_config(board_id,dept_node_id,attr) VALUES(?,?,'日常')", (_b, did))
    # 给文书一个普通方案（用于互斥验证）
    sid = c.execute("INSERT INTO syn_scheme(dept_node_id,owner,name,columns,extra_members,is_display,updated_at) "
                    "VALUES(?,?,?,?,'',0,datetime('now'))", (did, P + 'dh', P + '方案', P + 'B1::col')).lastrowid
    c.execute("INSERT INTO syn_scheme_member(dept_node_id,username,scheme_id,status,updated_at) "
              "VALUES(?,?,?,'active',datetime('now'))", (did, P + 'cl', sid))
    c.commit()
    c.close()

    b0_cl, b0_dh = boards_of(P + 'cl'), boards_of(P + 'dh')
    st, r = req(make_token(P + 'cl'), '/api/syn/clerk-view', 'POST', {'dept_node_id': did, 'enabled': 1})
    ok(st == 200, '① 文书启用成功', st)
    b1_cl, b1_dh = boards_of(P + 'cl'), boards_of(P + 'dh')
    # T-267i300：文书本人的全量可见**收束到综合看板**（普通工作台不放大）
    ok(b1_cl == b0_cl, '① 文书本人普通视图不放大（收束到综合看板）', sorted(b1_cl))
    ok(b0_dh <= b1_dh and P + 'B1' in b1_dh, '① 部门长同步全量可见（原权限保留）', sorted(b1_dh))
    st, sb = req(make_token(P + 'cl'), '/api/syn-boards?dept_node_ids=%d' % did)
    ids = {b['board_id'] for b in (sb.get('boards') or [])} if isinstance(sb, dict) else set()
    ok(st == 200 and {P + 'B1', P + 'B2'} <= ids, '① 文书在综合看板内全量可见', sorted(ids))

    # 互斥：启用后原方案 exited
    c = sqlite3.connect(DB, timeout=15)
    st_row = c.execute("SELECT status FROM syn_scheme_member WHERE dept_node_id=? AND username=?",
                       (did, P + 'cl')).fetchone()
    c.close()
    ok(st_row and st_row[0] == 'exited', '③ 启用文书版面 → 同架构方案自动退出', st_row)

    # 反向互斥：再选普通方案 → 文书版面关闭
    st, _ = req(make_token(P + 'cl'), '/api/syn-my-schemes/%d' % did, 'POST', {'scheme_ids': [sid]})
    c = sqlite3.connect(DB, timeout=15)
    cv = c.execute("SELECT 1 FROM syn_clerk_view WHERE dept_node_id=?", (did,)).fetchone()
    c.close()
    ok(st == 200 and not cv, '③ 选普通方案 → 文书版面自动关闭', cv)

    # 重新启用后关闭 → 恢复
    req(make_token(P + 'cl'), '/api/syn/clerk-view', 'POST', {'dept_node_id': did, 'enabled': 1})
    req(make_token(P + 'cl'), '/api/syn/clerk-view', 'POST', {'dept_node_id': did, 'enabled': 0})
    ok(boards_of(P + 'dh') == b0_dh and boards_of(P + 'cl') == b0_cl,
       '② 关闭后双方恢复原状', sorted(boards_of(P + 'dh')))

    st, _ = req(make_token(P + 'x'), '/api/syn/clerk-view', 'POST', {'dept_node_id': did, 'enabled': 1})
    ok(st == 403, '④ 非本架构文书不能启用', st)

    print('---- 汇总: PASS %d / FAIL %d' % (total - fails, fails))
    return fails


if __name__ == '__main__':
    try:
        rc = main()
    finally:
        cleanup()
        print('清理完成')
    sys.exit(1 if rc else 0)
