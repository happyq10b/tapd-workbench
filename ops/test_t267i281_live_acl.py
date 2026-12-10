"""T-267i281 架构→看板→板块 的负责人/参与人实时联动（不靠同步）

用户 2026-12-10：「架构-看板-板块-事项，对应所有的负责人、参与人、协同人，都要实时，不能只做同步」。

断言（全程**不做任何同步/保存动作**）：
  ① 看板负责人 = 绑定小组组长（实时）—— 库里存的旧 owner 不生效
  ② 换组长 → 看板负责人立刻变（无需 _sync_board_owner）
  ③ 专项看板：新增组员 → 板块选人池立刻包含该人
  ④ 解绑小组 → 回退到存量 owner（历史兼容）
"""
import json
import os
import sqlite3
import sys

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), '..', 'src')))
os.environ.setdefault('APP_SECRET', 'local-dev-secret-not-for-production')
import app.app as A  # noqa: E402

DB = os.path.abspath(os.path.join(os.path.dirname(__file__), '..', 'src', 'app.db'))
P = '__t281l_'
PAT = P.replace('_', '~_') + '%'
fails = 0
total = 0


def ok(cond, label, detail=''):
    global fails, total
    total += 1
    print(('PASS ' if cond else 'FAIL ') + label + ((' | ' + str(detail)[:200]) if detail else ''))
    if not cond:
        fails += 1


def conn():
    c = sqlite3.connect(DB, timeout=15)
    c.execute('PRAGMA busy_timeout=15000')
    return c


def cleanup():
    c = conn()
    for q, a in [
        ("DELETE FROM board_columns WHERE board_id LIKE ? ESCAPE '~'", (PAT,)),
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
    c = conn()
    for u in ('l1', 'l2', 'm1', 'm2'):
        c.execute("INSERT INTO users(username,password_hash,role,active_seq) VALUES(?,'x','editor',1)", (P + u,))
        c.execute("INSERT INTO team_members(name,account,created_at,status) VALUES(?,?,datetime('now'),'active')", (P + u, P + u))
    mid = {u: c.execute('SELECT id FROM team_members WHERE name=?', (P + u,)).fetchone()[0] for u in ('l1', 'l2', 'm1', 'm2')}
    g = c.execute("INSERT INTO org_nodes(name,node_type,parent_id,sort) VALUES(?,'special',0,1030)", (P + 'G',)).lastrowid
    c.execute("INSERT INTO org_appointments(node_id,member_id,role_key,is_primary,created_at) VALUES(?,?,'group_leader',1,datetime('now'))",
              (g, mid['l1']))
    for u in ('m1', 'm2'):
        c.execute("INSERT INTO org_appointments(node_id,member_id,role_key,is_primary,created_at) VALUES(?,?,'member',1,datetime('now'))",
                  (g, mid[u]))
    wid = c.execute("INSERT INTO workgroups(name,parent_id,leader,function,boards,created_at) "
                    "VALUES(?,0,'','',?,datetime('now'))", (P + 'G', P + 'B1')).lastrowid
    c.execute('UPDATE org_nodes SET wg_id=? WHERE id=?', (wid, g))
    # 库里故意存一个**过期的**负责人 stale
    c.execute("INSERT INTO boards(board_id,board_name,owner,participants,creator,archived,created_at,sort) "
              "VALUES(?,'x',?,'','admin',0,datetime('now'),0)", (P + 'B1', P + 'stale'))
    c.execute("INSERT INTO board_config(board_id,dept_node_id,attr) VALUES(?,0,'日常')", (P + 'B1',))
    c.commit()
    c.close()

    ok(A.board_owner(P + 'B1') == P + 'l1', '① 负责人=绑定小组组长（忽略库里存的 stale）', A.board_owner(P + 'B1'))

    # ② 换组长：删 l1 任命 → 加 l2（不做任何同步）
    c = conn()
    c.execute("DELETE FROM org_appointments WHERE node_id=? AND role_key='group_leader'", (g,))
    c.execute("INSERT INTO org_appointments(node_id,member_id,role_key,is_primary,created_at) VALUES(?,?,'group_leader',1,datetime('now'))",
              (g, mid['l2']))
    c.commit()
    c.close()
    ok(A.board_owner(P + 'B1') == P + 'l2', '② 换组长后负责人立刻变（无同步动作）', A.board_owner(P + 'B1'))

    # ③ 专项看板：新增组员 → 板块选人池立刻包含
    pool1 = A._column_allowed_accounts(P + 'B1', 'admin')   # admin 返回 None
    c = conn()
    c.execute("INSERT INTO team_members(name,account,created_at,status) VALUES(?,?,datetime('now'),'active')", (P + 'm3', P + 'm3'))
    m3 = c.execute('SELECT id FROM team_members WHERE account=?', (P + 'm3',)).fetchone()[0]
    c.execute("INSERT INTO org_appointments(node_id,member_id,role_key,is_primary,created_at) VALUES(?,?,'member',1,datetime('now'))", (g, m3))
    c.commit()
    c.close()
    pool2 = A._column_allowed_accounts(P + 'B1', P + 'l2')   # 以组长身份看池
    ok(pool2 is not None and P + 'm3' in pool2, '③ 新增组员后板块选人池立刻包含（无需保存看板）', sorted(pool2 or []))

    # ④ 解绑 → 回退存量 owner
    c = conn()
    c.execute("UPDATE workgroups SET boards='' WHERE id=?", (wid,))
    c.commit()
    c.close()
    ok(A.board_owner(P + 'B1') == P + 'stale', '④ 解绑小组 → 回退到存量负责人（历史兼容）', A.board_owner(P + 'B1'))

    # ⑤ 事项池实时校验：板块里挂着、但已不在看板池的人 → 立刻从可指派名单剔除
    c = conn()
    c.execute("UPDATE workgroups SET boards=? WHERE id=?", (P + 'B1', wid))   # 重新绑定
    c.execute("INSERT INTO board_columns(col_key,column_id,board_id,column_name,created_at,creator,owner,participants) "
              "VALUES(?,?,?,'col1',datetime('now'),'admin',?,?)",
              (P + 'B1::col1', P + 'COL1', P + 'B1', P + 'outsider', P + 'm1'))
    c.commit()
    c.close()
    pool = A._card_allowed_accounts(P + 'B1', P + 'COL1', P + 'l2', 'col1')
    ok(pool is not None and P + 'outsider' not in pool and P + 'm1' in pool,
       '⑤ 事项池剔除已不在看板池的板块负责人（实时）', sorted(pool or []))

    print('---- 汇总: PASS %d / FAIL %d' % (total - fails, fails))
    return fails


if __name__ == '__main__':
    try:
        rc = main()
    finally:
        cleanup()
        print('清理完成')
    sys.exit(1 if rc else 0)
