# -*- coding: utf-8 -*-
"""T-267c 测试：/api/workgroups 的 all_boards 必须覆盖节点绑定/部门归属引用的全部看板
（架构树「板块：名称」映射池），即使该看板超出当前用户可见集。"""
import sys, os, json, sqlite3, urllib.request, urllib.error

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'src'))
os.environ.setdefault('APP_SECRET', 'local-dev-secret-not-for-production')
from app.app import make_token  # noqa: E402

BASE = 'http://127.0.0.1:8100'
DB = os.path.join(os.path.dirname(__file__), '..', 'src', 'app.db')
P = '__t267c_'
PASSED = []


def ok(c, m, d=''):
    PASSED.append(bool(c))
    print(('PASS ' if c else 'FAIL ') + m + ((' | ' + str(d)[:180]) if d else ''), flush=True)


def api(tok, path):
    r = urllib.request.Request(BASE + path, headers={'Authorization': 'Bearer ' + tok})
    try:
        return urllib.request.urlopen(r, timeout=15).status, json.loads(urllib.request.urlopen(r, timeout=15).read() or b'{}')
    except urllib.error.HTTPError as e:
        return e.code, {}


def cleanup():
    c = sqlite3.connect(DB, timeout=15); c.execute('PRAGMA busy_timeout=15000')
    for q, a in [
        ("DELETE FROM board_config WHERE board_id LIKE ? ESCAPE '~'", (P + '%',)),
        ("DELETE FROM cards WHERE board_id LIKE ? ESCAPE '~'", (P + '%',)),
        ("DELETE FROM board_acl WHERE board_id LIKE ? ESCAPE '~'", (P + '%',)),
        ("DELETE FROM boards WHERE board_id LIKE ? ESCAPE '~'", (P + '%',)),
        ("UPDATE workgroups SET boards='' WHERE name LIKE ? ESCAPE '~'", (P + '%',)),
        ("DELETE FROM org_appointments WHERE node_id IN (SELECT id FROM org_nodes WHERE name LIKE ? ESCAPE '~')", (P + '%',)),
        ("DELETE FROM org_appointments WHERE member_id IN (SELECT id FROM team_members WHERE name LIKE ? ESCAPE '~')", (P + '%',)),
        ("DELETE FROM org_nodes WHERE name LIKE ? ESCAPE '~'", (P + '%',)),
        ("DELETE FROM team_members WHERE name LIKE ? ESCAPE '~'", (P + '%',)),
        ("DELETE FROM users WHERE username LIKE ? ESCAPE '~'", (P + '%',)),
        ("DELETE FROM audit_logs WHERE detail LIKE ? ESCAPE '~'", ('%' + P + '%',)),
    ]:
        try:
            c.execute(q, a)
        except Exception as ex:
            print('skip', ex)
    c.commit(); c.close()


def setup():
    cleanup()
    c = sqlite3.connect(DB, timeout=15); c.execute('PRAGMA busy_timeout=15000')
    # 用户 u1（editor，非管理员）+ 一个架构小组节点
    c.execute("INSERT INTO users(username,password_hash,role,active_seq) VALUES(?,'x','editor',1)", (P + 'u1',))
    c.execute("INSERT INTO team_members(name,account,created_at,status) VALUES(?,?,datetime('now'),'active')", (P + 'u1', P + 'u1'))
    mid = c.execute('SELECT id FROM team_members WHERE name=?', (P + 'u1',)).fetchone()[0]
    gid = c.execute("INSERT INTO org_nodes(name,node_type,parent_id,sort) VALUES(?,'group',0,985)", (P + 'G',)).lastrowid
    wgid = c.execute("INSERT INTO workgroups(name,parent_id,boards,created_at) VALUES(?,0,?,datetime('now'))", (P + 'G', P + 'boardX')).lastrowid
    c.execute("UPDATE org_nodes SET wg_id=? WHERE id=?", (wgid, gid))
    c.execute("INSERT INTO org_appointments(node_id,member_id,role_key,is_primary,created_at) VALUES(?,?,?,1,datetime('now'))", (gid, mid, 'member'))
    # 看板 X：u1 不可见（无 ACL / 非负责人参与人），并绑定到节点
    bid = P + 'boardX'
    c.execute("INSERT INTO boards(board_id,board_name,creator,created_at) VALUES(?,?,?,datetime('now'))", (bid, P + '隐藏看板', 'admin'))
    # 看板 Y：部门归属（board_config.dept = 部门名；u1 不可见）
    bid2 = P + 'boardY'
    c.execute("INSERT INTO boards(board_id,board_name,creator,created_at) VALUES(?,?,?,datetime('now'))", (bid2, P + '归属看板', 'admin'))
    # board_config.dept 是归属部门名 → 用节点名不可靠（_dept_node_of_board 按名回退），直接挂节点名
    c.execute("INSERT INTO board_config(board_id,dept,dept_node_id,attr) VALUES(?,?,?,'日常')", (bid2, P + 'G', gid))
    c.commit(); c.close()
    return make_token(P + 'u1'), bid, bid2


def main():
    tk, bid, bid2 = setup()
    try:
        st, d = api(tk, '/api/workgroups')
        ab = {b['board_id']: b['board_name'] for b in d.get('all_boards', [])}
        ok(st == 200, '接口 200', st)
        ok(bid in ab and ab.get(bid) == P + '隐藏看板', '① 节点绑定看板（超可见集）在映射池且有名称', {bid: ab.get(bid)})
        ok(bid2 in ab and ab.get(bid2) == P + '归属看板', '② 部门归属看板在映射池且有名称', {bid2: ab.get(bid2)})
        ok(d.get('bindable_board_ids') is not None and bid not in (d.get('bindable_board_ids') or []),
           '③ 绑定勾选池口径不变（隐藏看板不进 bindable）', d.get('bindable_board_ids'))
        print('结果: PASS=%d/%d' % (sum(PASSED), len(PASSED)))
    finally:
        cleanup()


main()
