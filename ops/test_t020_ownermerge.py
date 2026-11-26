# -*- coding: utf-8 -*-
"""#228 T-020（2026-11-26）：架构负责人口径合并回归 —— app._org_leader_nodes
补来源 A（org_nodes.owner 显式配置），与 perm._arch_leader_nodes 同口径。

合并前：owner-only 配置者在 perm 层是架构负责人（LV_ARCH_OWNER、可新建看板），
但负责范围看板（_leader_scope_boards）与协作部门授权（_collab_dept_boards）
只认任命 → 「能过权限检查却看不到负责范围数据」。
合并后：四条消费链路（可见性 1143 / 协作授权 1397 / 管理范围 1432 / 诊断 507）
与 perm 层口径一致。

断言（API 层，经 /api/me 下发可见看板）：
  ① owner-only 用户可见其 owner 节点绑定的看板（合并生效，合并前 FAIL）
  ② owner-only 用户经协作部门授权可见中心看板（合并生效）
  ③ 任命路径回归：任命部门长仍正常可见（不受合并影响）
  ④ 撤销 owner → owner-only 用户失去两个来源（任命用户不受影响）

夹具纪律 §3.3：前缀 __t020_ + try/finally 自清理 + 零残留自查（含 org_nodes）。
坑规避：token 在插 users 之后签发（坑5）；LIKE 前缀含 _ 用 ESCAPE（坑9 同族）。
"""
import os
import sqlite3
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'src'))
os.environ.setdefault('APP_SECRET', 'local-dev-secret-not-for-production')
from app.app import make_token  # noqa: E402

BASE = 'http://127.0.0.1:8100'
DB = os.path.join(os.path.dirname(__file__), '..', 'src', 'app.db')
P = '__t020_'
PAT = P.replace('_', '~_') + '%'   # LIKE 转义：_ 是通配符，用 ~ 作 ESCAPE 字符
BS = '~'
PASSED = []


def ok(cond, msg):
    PASSED.append(bool(cond))
    print(('PASS ' if cond else 'FAIL ') + msg, flush=True)


def api(path, token):
    req = __import__('urllib.request', fromlist=['x']).Request(BASE + path)
    req.add_header('Authorization', 'Bearer ' + token)
    try:
        with __import__('urllib.request', fromlist=['x']).urlopen(req, timeout=15) as r:
            return r.status, __import__('json').loads(r.read().decode())
    except __import__('urllib.error', fromlist=['x']).HTTPError as e:
        return e.code, {}


def board_ids(token):
    st, d = api('/api/me', token)
    return st, {b['board_id'] for b in (d.get('boards') or [])}


def cleanup():
    c = sqlite3.connect(DB, timeout=15)
    c.execute('PRAGMA busy_timeout=15000')
    for q, args in (
        ("DELETE FROM cards WHERE board_id LIKE ? ESCAPE '~'", (PAT,)),
        ("DELETE FROM board_columns WHERE board_id LIKE ? ESCAPE '~'", (PAT,)),
        ("DELETE FROM board_config WHERE dept LIKE ? ESCAPE '~' OR board_id LIKE ? ESCAPE '~'", (PAT, PAT)),
        ("DELETE FROM boards WHERE board_id LIKE ? ESCAPE '~'", (PAT,)),
        ("DELETE FROM org_appointments WHERE node_id IN (SELECT id FROM org_nodes WHERE name LIKE ? ESCAPE '~')", (PAT,)),
        ("DELETE FROM org_nodes WHERE name LIKE ? ESCAPE '~'", (PAT,)),
        ("DELETE FROM team_members WHERE name LIKE ? ESCAPE '~' OR account LIKE ? ESCAPE '~'", (PAT, PAT)),
        ("DELETE FROM users WHERE username LIKE ? ESCAPE '~'", (PAT,)),
    ):
        c.execute(q, args)
    c.commit()
    res = {}
    for t, col in (('boards', 'board_id'), ('board_config', 'board_id'),
                   ('org_nodes', 'name'), ('team_members', 'name'), ('users', 'username')):
        esc = " ESCAPE '~'" if '_' in P else ''
        res[t] = c.execute(f"SELECT COUNT(*) FROM {t} WHERE {col} LIKE ?{esc}", (PAT,)).fetchone()[0]
    c.close()
    print('零残留自查:', res, flush=True)
    return res


def main():
    cleanup()   # 幂等：清掉历史运行/探针残留再建夹具
    c = sqlite3.connect(DB, timeout=15)
    c.execute('PRAGMA busy_timeout=15000')
    # 用户先行（token 必须在其后签发——坑5）
    for u in (P + 'ow', P + 'dh'):
        c.execute("INSERT INTO users(username,password_hash,role,active_seq) VALUES(?,'x','editor',1)", (u,))
    for u in (P + 'ow', P + 'dh'):
        c.execute("INSERT INTO team_members(name,account,created_at,status) VALUES(?,?,datetime('now'),'active')", (u, u))
    # 架构：中心 C → 部门 D（D 的 owner 显式配置为 ow）
    cid = c.execute("INSERT INTO org_nodes(name,node_type,parent_id,sort) VALUES(?,'center',0,980)", (P + 'C',)).lastrowid
    did = c.execute("INSERT INTO org_nodes(name,node_type,parent_id,sort) VALUES(?,'dept',?,981)", (P + 'D', cid)).lastrowid
    c.execute("UPDATE org_nodes SET owner=? WHERE id=?", (P + 'ow', did))
    # 看板 BA：归属部门 D（负责范围层目标，无协作配置）；看板 BB：归属中心 C、
    # 协作部门=D（协作授权目标 —— ② 的可见性只能来自 collab 路径）
    for bid in (P + 'BA', P + 'BB'):
        c.execute("INSERT INTO boards(board_id,board_name,owner,participants,creator,archived,created_at,sort)"
                  " VALUES(?,'','','', 'admin',0,datetime('now'),0)", (bid,))
    c.execute("INSERT INTO board_config(board_id,dept,dept_node_id,attr,status,collab_depts) VALUES(?,?,?,?, '启用',?)",
              (P + 'BB', P + 'C', cid, '日常', str(did)))
    c.execute("INSERT INTO board_config(board_id,dept,dept_node_id,attr,status) VALUES(?,?,?,?, '启用')",
              (P + 'BA', P + 'D', did, '日常'))
    # dh 任命 D 部门长（任命路径回归组）
    mid_dh = c.execute('SELECT id FROM team_members WHERE account=?', (P + 'dh',)).fetchone()[0]
    c.execute("INSERT INTO org_appointments(node_id,member_id,role_key,is_primary,created_at) "
              "VALUES(?,?, 'dept_head',1,datetime('now'))", (did, mid_dh))
    c.commit()
    c.close()

    tok_ow = make_token(P + 'ow')
    tok_dh = make_token(P + 'dh')
    try:
        st, ids_ow = board_ids(tok_ow)
        ok(st == 200 and (P + 'BA') in ids_ow,
           '① owner-only 用户可见 owner 节点绑定的看板（合并生效；合并前此断言 FAIL）')
        ok(st == 200 and (P + 'BB') in ids_ow,
           '② owner-only 用户经协作部门授权可见中心看板（合并生效）')
        st, ids_dh = board_ids(tok_dh)
        ok(st == 200 and (P + 'BA') in ids_dh,
           '③ 任命路径回归：任命部门长仍可见（不受合并影响）')

        # ④ 撤销 owner → 两来源同时消失；任命用户不受影响
        c = sqlite3.connect(DB, timeout=15)
        c.execute('PRAGMA busy_timeout=15000')
        c.execute("UPDATE org_nodes SET owner='' WHERE id=?", (did,))
        c.commit()
        c.close()
        st, ids_ow2 = board_ids(tok_ow)
        ok(st == 200 and (P + 'BA') not in ids_ow2 and (P + 'BB') not in ids_ow2,
           '④ 撤销 owner → owner-only 用户失去负责范围与协作授权（来源可撤销）')
        st, ids_dh2 = board_ids(tok_dh)
        ok(st == 200 and (P + 'BA') in ids_dh2,
           '④-b 任命用户不受 owner 撤销影响')
    finally:
        res = cleanup()
        assert all(v == 0 for v in res.values()), '夹具残留 %s' % res

    npass = sum(1 for x in PASSED if x)
    print('结果: PASS=%d FAIL=%d' % (npass, len(PASSED) - npass))
    sys.exit(0 if npass == len(PASSED) else 1)


if __name__ == '__main__':
    main()
