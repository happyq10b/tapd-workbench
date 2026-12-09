"""T-267i259 同名小组必须按「部门+组」整条架构链判定，不能只看组名

用户 2026-12-09：zss 的税务组属于**管理部**，核算部也有一个同名「税务组」——
组长集成列表把核算部税务组的人（林园园/曾玉梅/何巧娴/吴海霞）串进来了。

断言：
  ① 管理部税务组组长的下级 = 只有管理部税务组的绑定成员
  ② 核算部税务组的绑定成员不出现在其列表
  ③ 无任命、仅按「部门+组」绑定的成员，其周报上下文落在**本部门的同名组**（不是另一个部门的同名组）
夹具 __t259s_ 前缀 + 清理。
"""
import json
import os
import sqlite3
import sys
import urllib.error
import urllib.request
from datetime import date

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), '..', 'src')))
os.environ.setdefault('APP_SECRET', 'local-dev-secret-not-for-production')
from app.app import make_token  # noqa: E402

BASE = 'http://127.0.0.1:8100'
P = '__t259s_'
DB = os.path.abspath(os.path.join(os.path.dirname(__file__), '..', 'src', 'app.db'))
PAT = P.replace('_', '~_') + '%'
WEEK = '%d年第%d周' % date.today().isocalendar()[:2]
fails = 0
total = 0


def ok(cond, label, detail=''):
    global fails, total
    total += 1
    print(('PASS ' if cond else 'FAIL ') + label + ((' | ' + str(detail)[:180]) if detail else ''))
    if not cond:
        fails += 1


def req(tok, path):
    r = urllib.request.Request(BASE + path, headers={'Authorization': 'Bearer ' + tok})
    try:
        resp = urllib.request.urlopen(r, timeout=20)
        return resp.status, json.loads(resp.read() or b'{}')
    except urllib.error.HTTPError as e:
        return e.code, {}


def cleanup():
    c = sqlite3.connect(DB, timeout=15)
    c.execute('PRAGMA busy_timeout=15000')
    for q, a in [
        ("DELETE FROM org_appointments WHERE node_id IN (SELECT id FROM org_nodes WHERE name LIKE ? ESCAPE '~')", (PAT,)),
        ("DELETE FROM org_appointments WHERE member_id IN (SELECT id FROM team_members WHERE name LIKE ? ESCAPE '~')", (PAT,)),
        ("DELETE FROM boards WHERE board_id LIKE ? ESCAPE '~'", (PAT,)),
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
    # 两个同名组：管理部/税务组、核算部/税务组；成员只按「部门+组」绑定，不做任命
    for u in ('l1', 'm1', 'm2'):
        c.execute("INSERT INTO users(username,password_hash,role,active_seq) VALUES(?,'x','editor',1)", (P + u,))
    # 组名都叫 税务组（测试前缀只加在部门名上，组名故意同名）
    c.execute("INSERT INTO team_members(name,account,departments,workgroups,created_at,status) "
              "VALUES(?,?,?,?,datetime('now'),'active')", (P + 'm1', P + 'm1', P + 'D1', '税务组'))
    c.execute("INSERT INTO team_members(name,account,departments,workgroups,created_at,status) "
              "VALUES(?,?,?,?,datetime('now'),'active')", (P + 'm2', P + 'm2', P + 'D2', '税务组'))
    c.execute("INSERT INTO team_members(name,account,departments,workgroups,created_at,status) "
              "VALUES(?,?,?,?,datetime('now'),'active')", (P + 'l1', P + 'l1', P + 'D1', '税务组'))
    mid = {u: c.execute('SELECT id FROM team_members WHERE account=?', (P + u,)).fetchone()[0] for u in ('l1', 'm1', 'm2')}
    d1 = c.execute("INSERT INTO org_nodes(name,node_type,parent_id,sort) VALUES(?,'dept',0,1002)", (P + 'D1',)).lastrowid
    d2 = c.execute("INSERT INTO org_nodes(name,node_type,parent_id,sort) VALUES(?,'dept',0,1003)", (P + 'D2',)).lastrowid
    g1 = c.execute("INSERT INTO org_nodes(name,node_type,parent_id,sort) VALUES('税务组','group',?,1004)", (d1,)).lastrowid
    g2 = c.execute("INSERT INTO org_nodes(name,node_type,parent_id,sort) VALUES('税务组','group',?,1005)", (d2,)).lastrowid
    for _nid, _nm, _par in ((d1, P + 'D1', 0), (d2, P + 'D2', 0), (g1, P + 'D1/税务组', d1), (g2, P + 'D2/税务组', d2)):
        _wid = c.execute("INSERT INTO workgroups(name,parent_id,leader,function,boards,created_at) "
                         "VALUES(?,?,?,?,?,datetime('now'))", (_nm, _par, '', '', '')).lastrowid
        c.execute('UPDATE org_nodes SET wg_id=? WHERE id=?', (_wid, _nid))
    c.execute("INSERT INTO org_appointments(node_id,member_id,role_key,is_primary,created_at) "
              "VALUES(?,?,'group_leader',1,datetime('now'))", (g1, mid['l1']))
    # 让 l1 成为有效组长（名下有看板）
    bid = P + 'B1'
    c.execute("INSERT INTO boards(board_id,board_name,owner,participants,creator,archived,created_at,sort) "
              "VALUES(?,'x',?,'','admin',0,datetime('now'),0)", (bid, P + 'l1'))
    c.commit()
    c.close()

    st, info = req(make_token(P + 'l1'), '/api/weekly/info?role=group_leader&week=' + urllib.request.quote(WEEK))
    kids = info.get('children') or []
    accs = {k['account'] for k in kids}
    ok(st == 200 and P + 'm1' in accs, '① 管理部税务组组长能看到本部门同组成员', sorted(accs))
    ok(P + 'm2' not in accs, '② 核算部同名组成员不串进管理部组长列表', sorted(accs))

    st, i2 = req(make_token(P + 'm2'), '/api/weekly/info?week=' + urllib.request.quote(WEEK))
    ctx2 = (i2.get('ctx') or {})
    ok(st == 200 and int(ctx2.get('node_id') or 0) == g2, '③ 绑定成员的上下文落在本部门的同名组', ctx2.get('node_id'))

    st, i1 = req(make_token(P + 'm1'), '/api/weekly/info?week=' + urllib.request.quote(WEEK))
    ctx1 = (i1.get('ctx') or {})
    ok(st == 200 and int(ctx1.get('node_id') or 0) == g1, '③b 另一个成员落在自己的同名组', ctx1.get('node_id'))

    print('---- 汇总: PASS %d / FAIL %d' % (total - fails, fails))
    return fails


if __name__ == '__main__':
    try:
        rc = main()
    finally:
        cleanup()
        print('清理完成')
    sys.exit(1 if rc else 0)
