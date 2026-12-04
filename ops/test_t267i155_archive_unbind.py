# -*- coding: utf-8 -*-
"""T-267i155 封存看板解除架构挂靠（2026-12-04 用户反馈）。

现象：费用工作事项已封存，但【架构管理】费用组行仍显示「看板：费用工作事项」。
口径：封存 = 不对外展示 + **解除全部 workgroups 挂靠**；启用后需重新勾选绑定。
覆盖：
  ① 封存 → 服务端解绑（unbound 计数）且 workgroups.boards 落库清空；
  ② 封存后 /api/workgroups、/api/org/tree 均不再出现该看板（显示 + 候选池）；
  ③ 启用不自动恢复绑定（需重新选择）；
  ④ 读侧防御：存量脏绑定（封存看板仍在 workgroups.boards）不展示。
运行约定：从项目根运行；夹具前缀 __t155_，try/finally 自清理 + 零残留自查。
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
P = '__t155_'
DB = os.path.abspath(os.path.join(os.path.dirname(__file__), '..', 'src', 'app.db'))

PASS = FAIL = 0


def ok(cond, label, detail=None):
    global PASS, FAIL
    print(('  PASS ' if cond else '  FAIL ') + label + ('' if cond else ('  ← ' + str(detail)[:220])))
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
        ("DELETE FROM org_appointments WHERE node_id IN (SELECT id FROM org_nodes WHERE name LIKE ?)", (P + '%',)),
        ("DELETE FROM org_nodes WHERE name LIKE ?", (P + '%',)),
        ("DELETE FROM workgroups WHERE name LIKE ?", (P + '%',)),
        ("DELETE FROM cards WHERE board_id LIKE ?", (P + '%',)),
        ("DELETE FROM board_columns WHERE board_id LIKE ?", (P + '%',)),
        ("DELETE FROM board_config WHERE board_id LIKE ?", (P + '%',)),
        ("DELETE FROM boards WHERE board_id LIKE ?", (P + '%',)),
    ]:
        try:
            db_exec(sql, a)
        except sqlite3.OperationalError as ex:
            print('  清理跳过:', ex)
    left = 0
    for tbl, col in [('boards', 'board_id'), ('workgroups', 'name'), ('org_nodes', 'name')]:
        left += db('SELECT COUNT(*) AS c FROM %s WHERE %s LIKE ?' % (tbl, col), (P + '%',))[0]['c']
    print('零残留自查: %s（%d 条）' % ('PASS' if left == 0 else 'FAIL', left))
    return left == 0


def find_node(nodes, name):
    for n in nodes or []:
        if n.get('name') == name:
            return n
        r = find_node(n.get('children'), name)
        if r:
            return r
    return None


def main():
    cleanup()
    c = sqlite3.connect(DB, timeout=20)
    c.execute('PRAGMA busy_timeout=20000')
    cid = c.execute("INSERT INTO org_nodes(name,node_type,parent_id,sort) VALUES(?,'center',0,980)", (P + 'C',)).lastrowid
    wd = c.execute("INSERT INTO workgroups(name,parent_id,leader,function,boards) VALUES(?,0,'','','')",
                   (P + 'WD',)).lastrowid
    did = c.execute("INSERT INTO org_nodes(name,node_type,parent_id,wg_id,sort) VALUES(?,'dept',?,?,981)",
                    (P + 'D', cid, wd)).lastrowid
    bid = P + 'B'
    wg = c.execute("INSERT INTO workgroups(name,parent_id,leader,function,boards) VALUES(?,?,?,'',?)",
                   (P + 'G', wd, '', bid)).lastrowid
    gid = c.execute("INSERT INTO org_nodes(name,node_type,parent_id,wg_id,sort) VALUES(?,'group',?,?,982)",
                    (P + 'G', did, wg)).lastrowid
    c.execute('INSERT INTO boards(board_id,board_name,owner,participants,creator,archived,created_at,sort)'
              " VALUES(?,'封存测试看板','','','admin',0,datetime('now'),0)", (bid,))
    c.execute("INSERT INTO board_columns(col_key,column_id,board_id,column_name,created_at,creator,"
              "category,year,completion,nature) VALUES(?,?,?,'col1',datetime('now'),'admin',"
              "'年度重点工作','2026','open','日常')", (bid + '::col1', bid + '::COL1', bid))
    c.commit()
    c.close()

    tk = make_token('admin')

    # ① 封存前：架构管理可见绑定
    st, b = req(tk, '/api/workgroups')
    g = find_node(b.get('groups'), P + 'G') or {}
    ok(st == 200 and bid in (g.get('boards') or ''), '① 封存前：组绑定含该看板', g.get('boards'))

    # ② 封存 → 解绑
    st, b = req(tk, '/api/boards/' + bid + '/archive', 'POST', {'archived': True})
    row = db('SELECT boards FROM workgroups WHERE id=?', (wg,))
    ok(st == 200 and b.get('unbound') == 1 and row and row[0]['boards'] == '',
       '② 封存 → unbound=1 且挂靠落库清空', (b, row))

    # ③ 封存后：架构管理不再显示、候选池不含
    st, b = req(tk, '/api/workgroups')
    g = find_node(b.get('groups'), P + 'G') or {}
    ids = {x['board_id'] for x in (b.get('all_boards') or [])}
    ok(st == 200 and (g.get('boards') or '') == '' and bid not in ids,
       '③ 封存后：组绑定为空、绑定候选池不含该看板', (g.get('boards'), bid in ids))
    st, b = req(tk, '/api/org/tree')
    node = find_node(b.get('nodes'), P + 'G') or {}
    ok(st == 200 and bid not in (node.get('bindable_boards') or []),
       '③ 封存后：架构树节点候选池不含该看板', node.get('bindable_boards'))

    # ④ 启用不自动恢复绑定
    st, b = req(tk, '/api/boards/' + bid + '/archive', 'POST', {'archived': False})
    row = db('SELECT boards FROM workgroups WHERE id=?', (wg,))
    ok(st == 200 and b.get('unbound') == 0 and row and row[0]['boards'] == '',
       '④ 启用：不自动恢复挂靠（需重新选择绑定）', (b, row))

    # ⑤ 读侧防御：存量脏绑定（封存看板仍在 workgroups.boards）不展示
    req(tk, '/api/boards/' + bid + '/archive', 'POST', {'archived': True})
    db_exec('UPDATE workgroups SET boards=? WHERE id=?', (bid, wg))   # 模拟历史残留
    st, b = req(tk, '/api/workgroups')
    g = find_node(b.get('groups'), P + 'G') or {}
    ok(st == 200 and (g.get('boards') or '') == '',
       '⑤ 存量脏绑定：读侧过滤后仍不显示', g.get('boards'))

    print('\n汇总：PASS %d / FAIL %d' % (PASS, FAIL))
    return FAIL == 0


if __name__ == '__main__':
    try:
        success = main()
    finally:
        cleanup()
    sys.exit(0 if success else 1)
