# -*- coding: utf-8 -*-
"""T-267i159 岗位约束：部门长不可担任板块负责人（组长/组员可）。

用户口径（2026-12-04）：板块的负责人不能是部门长。
覆盖：
  ① 新建板块指定部门长 → 400（文案）
  ② 改派板块负责人到部门长 → 400（PUT /api/columns）
  ③ 板块 ACL 端点指定部门长 → 400（PUT /api/columns/{key}/acl）
  ④ 同组组员/组长指定 → 200（不误伤）
  ⑤ 复制板块：部门长负责人不复制（group_removed）
  ⑥ 读侧：部门长作为板块负责人（存量脏数据）不参与拉取
  ⑦ /api/team 下发 is_dept_head 标记（前端候选池过滤依据）
运行约定：项目根运行；夹具前缀 __t159_，try/finally 清理 + 零残留自查。
"""
import json
import os
import sqlite3
import sys
import urllib.error
import urllib.parse
import urllib.request
from datetime import date

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), '..', 'src')))
os.environ.setdefault('APP_SECRET', 'local-dev-secret-not-for-production')
from app.app import make_token  # noqa: E402

BASE = 'http://127.0.0.1:8100'
P = '__t159_'
DB = os.path.abspath(os.path.join(os.path.dirname(__file__), '..', 'src', 'app.db'))
WEEK = '%d年第%d周' % date.today().isocalendar()[:2]
MSG = '部门长不能担任自己管辖架构下看板下的板块负责人'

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
        ("DELETE FROM card_week_progress WHERE card_id LIKE ?", (P + '%',)),
        ("DELETE FROM cards WHERE board_id LIKE ?", (P + '%',)),
        ("DELETE FROM board_columns WHERE board_id LIKE ?", (P + '%',)),
        ("DELETE FROM board_config WHERE board_id LIKE ?", (P + '%',)),
        ("DELETE FROM boards WHERE board_id LIKE ?", (P + '%',)),
        ("DELETE FROM org_appointments WHERE member_id IN (SELECT id FROM team_members WHERE account LIKE ?)", (P + '%',)),
        ("DELETE FROM org_nodes WHERE name LIKE ?", (P + '%',)),
        ("DELETE FROM team_members WHERE account LIKE ?", (P + '%',)),
        ("DELETE FROM users WHERE username LIKE ?", (P + '%',)),
    ]:
        try:
            db_exec(sql, a)
        except sqlite3.OperationalError as ex:
            print('  清理跳过:', ex)
    left = 0
    for tbl, col in [('boards', 'board_id'), ('board_columns', 'board_id'), ('team_members', 'account'),
                     ('users', 'username'), ('org_nodes', 'name')]:
        left += db('SELECT COUNT(*) AS c FROM %s WHERE %s LIKE ?' % (tbl, col), (P + '%',))[0]['c']
    print('零残留自查: %s（%d 条）' % ('PASS' if left == 0 else 'FAIL', left))
    return left == 0


def main():
    cleanup()
    c = sqlite3.connect(DB, timeout=20)
    c.execute('PRAGMA busy_timeout=20000')
    users = ['off', 'gl', 'm1', 'dh']
    for u in users:
        c.execute("INSERT INTO users(username,password_hash,role,active_seq) VALUES(?,'x','editor',1)", (P + u,))
        c.execute("INSERT INTO team_members(name,account,created_at,status) VALUES(?,?,datetime('now'),'active')",
                  (P + u, P + u))
    mid = {u: c.execute('SELECT id FROM team_members WHERE account=?', (P + u,)).fetchone()[0] for u in users}
    cid = c.execute("INSERT INTO org_nodes(name,node_type,parent_id,sort) VALUES(?,'center',0,970)", (P + 'C',)).lastrowid
    did = c.execute("INSERT INTO org_nodes(name,node_type,parent_id,sort) VALUES(?,'dept',?,971)", (P + 'D', cid)).lastrowid
    did2 = c.execute("INSERT INTO org_nodes(name,node_type,parent_id,sort) VALUES(?,'dept',?,972)", (P + 'D2', cid)).lastrowid
    gid = c.execute("INSERT INTO org_nodes(name,node_type,parent_id,sort) VALUES(?,'group',?,973)", (P + 'G', did)).lastrowid
    for rk, u, nid in [('group_leader', 'gl', gid), ('member', 'm1', gid),
                       ('dept_head', 'dh', did), ('dept_head', 'off', did2)]:
        c.execute('INSERT INTO org_appointments(node_id,member_id,role_key,is_primary,created_at)'
                  " VALUES(?,?,?,1,datetime('now'))", (nid, mid[u], rk))
    bid = P + 'B'
    c.execute('INSERT INTO boards(board_id,board_name,owner,participants,creator,archived,created_at,sort)'
              " VALUES(?,'x',?,?,'admin',0,datetime('now'),0)", (bid, P + 'gl', P + 'm1,' + P + 'dh'))
    c.execute("INSERT INTO board_columns(col_key,column_id,board_id,column_name,created_at,creator,"
              "category,year,completion,nature,owner,participants,begin_date,due_date,week_no)"
              " VALUES(?,?,?,'col1',datetime('now'),'admin','年度重点工作','2026','open','日常',?,?,"
              "datetime('now'),datetime('now'),?)",
              (bid + '::col1', bid + '::COL1', bid, P + 'm1', P + 'm1', WEEK))
    c.execute('INSERT INTO cards(card_id,board_id,board_name,column_id,column_name,card_name,owner,cc,'
              "creator,status,week_no,deleted,created,description) VALUES(?,?,'x',?,'col1','卡1',?,'','admin',"
              "'open',?,0,datetime('now'),'')", (P + 'k1', bid, bid + '::COL1', P + 'm1', WEEK))
    # 存量脏数据：部门长 dh 是 col2 的负责人
    c.execute("INSERT INTO board_columns(col_key,column_id,board_id,column_name,created_at,creator,"
              "category,year,completion,nature,owner,participants,begin_date,due_date,week_no)"
              " VALUES(?,?,?,'col2',datetime('now'),'admin','年度重点工作','2026','open','日常',?,?,"
              "datetime('now'),datetime('now'),?)",
              (bid + '::col2', bid + '::COL2', bid, P + 'dh', P + 'dh', WEEK))
    c.execute('INSERT INTO cards(card_id,board_id,board_name,column_id,column_name,card_name,owner,cc,'
              "creator,status,week_no,deleted,created,description) VALUES(?,?,'x',?,'col2','卡2',?,'','admin',"
              "'open',?,0,datetime('now'),'')", (P + 'k2', bid, bid + '::COL2', P + 'dh', WEEK))
    # T-267i159b：B1 归属 D（dh 管辖 → 禁）；B2 归属 D2（dh 不管辖 → 允许跨部门担任）
    c.execute("INSERT INTO board_config(board_id,dept,dept_node_id,attr,status,remark,created_at)"
              " VALUES(?,'D',?,'日常','启用','',datetime('now'))", (bid, did))
    bid2 = P + 'B2'
    c.execute('INSERT INTO boards(board_id,board_name,owner,participants,creator,archived,created_at,sort)'
              " VALUES(?,'x2',?,?,'admin',0,datetime('now'),0)", (bid2, P + 'gl', P + 'dh'))
    c.execute("INSERT INTO board_config(board_id,dept,dept_node_id,attr,status,remark,created_at)"
              " VALUES(?,'D2',?,'日常','启用','',datetime('now'))", (bid2, did2))
    c.execute("INSERT INTO board_columns(col_key,column_id,board_id,column_name,created_at,creator,"
              "category,year,completion,nature,owner,participants,begin_date,due_date,week_no)"
              " VALUES(?,?,?,'colB2',datetime('now'),'admin','年度重点工作','2026','open','日常',?,?,"
              "datetime('now'),datetime('now'),?)",
              (bid2 + '::colB2', bid2 + '::COLB2', bid2, P + 'gl', '', WEEK))
    c.commit()
    c.close()

    tk_adm = make_token('admin')
    base = {'board_id': bid, 'created_at': date.today().isoformat(),
            'begin_date': date.today().isoformat(), 'due_date': date.today().isoformat(),
            'nature': '日常', 'category': '年度重点工作', 'year': '2026'}

    # ① 新建：部门长 → 400
    st, b = req(tk_adm, '/api/columns', 'POST', dict(base, column_name=P + 'NEW-DH', owner=P + 'dh'))
    ok(st == 400 and MSG in str(b.get('detail', '')), '① 新建板块指定部门长 → 400', b)
    # ④ 新建：组员 / 组长 → 200
    st, b = req(tk_adm, '/api/columns', 'POST', dict(base, column_name=P + 'NEW-M1', owner=P + 'm1'))
    ok(st == 200 and b.get('owner') == P + 'm1', '④ 新建板块指定组员 → 200', b)
    st, b = req(tk_adm, '/api/columns', 'POST', dict(base, column_name=P + 'NEW-GL', owner=P + 'gl'))
    ok(st == 200 and b.get('owner') == P + 'gl', '④ 新建板块指定组长 → 200', b)

    # ② 改派：部门长 → 400
    col1 = bid + '::col1'
    put = {'col_key': col1, 'board_id': bid, 'column_name': 'col1',
           'created_at': date.today().isoformat(), 'begin_date': date.today().isoformat(),
           'due_date': date.today().isoformat(), 'nature': '日常',
           'category': '年度重点工作', 'year': '2026'}
    st, b = req(tk_adm, '/api/columns', 'PUT', dict(put, owner=P + 'dh'))
    ok(st == 400 and MSG in str(b.get('detail', '')), '② 改派到部门长 → 400', b)
    st, b = req(tk_adm, '/api/columns', 'PUT', dict(put, owner=P + 'gl'))
    ok(st == 200 and b.get('owner') == P + 'gl', '④ 改派到组长 → 200', b)

    # ③ ACL 端点：部门长 → 400
    st, b = req(tk_adm, '/api/columns/' + col1 + '/acl', 'PUT', {'owner': P + 'dh', 'participants': []})
    ok(st == 400 and MSG in str(b.get('detail', '')), '③ 板块 ACL 指定部门长 → 400', b)
    st, b = req(tk_adm, '/api/columns/' + col1 + '/acl', 'PUT', {'owner': P + 'm1', 'participants': []})
    ok(st == 200 and b.get('owner') == P + 'm1', '④ 板块 ACL 指定组员 → 200', b)

    # ⑤ 复制板块：部门长负责人不复制
    st, b = req(tk_adm, '/api/columns/copy', 'POST', {
        'col_key': bid + '::col2', 'board_id': bid, 'column_name': P + 'COPY-DH',
        'created_at': date.today().isoformat(), 'nature': '日常', 'year': '2026'})
    row = db('SELECT owner FROM board_columns WHERE col_key=?', (bid + '::' + P + 'COPY-DH',))
    ok(st == 200 and b.get('group_removed') and row and row[0]['owner'] == '',
       '⑤ 复制板块：部门长负责人不复制（group_removed）', (b.get('group_removed'), row))

    # ⑥ 读侧：部门长（dh）作为板块负责人的存量板块不参与拉取
    tk_dh = make_token(P + 'dh')
    st, b = req(tk_dh, '/api/weekly/pull?week=' + urllib.parse.quote(WEEK))
    items = {r['item'] for r in (b.get('rows') or [])}
    ok(st == 200 and b.get('is_column_owner') is False and '卡2' not in items,
       '⑥ 部门长不参与板块拉取', b)

    # ⑧ 跨部门：部门长 dh 可担任**其他部门**（D2）看板下的板块负责人
    st, b = req(tk_adm, '/api/columns', 'POST', dict(base, board_id=bid2,
                                                     column_name=P + 'NEW-B2', owner=P + 'dh'))
    ok(st == 200 and b.get('owner') == P + 'dh',
       '⑧ 跨部门看板：部门长可担任板块负责人（仅禁止自己架构下）', b)

    # ⑦ /api/team 下发 is_dept_head + dept_head_scope（管辖节点含自身与后代）
    st, b = req(tk_adm, '/api/team')
    mm = {m['account']: m for m in (b.get('members') or [])}
    _sc = mm.get(P + 'dh', {}).get('dept_head_scope') or []
    ok(st == 200 and mm.get(P + 'dh', {}).get('is_dept_head') is True
       and mm.get(P + 'm1', {}).get('is_dept_head') is False
       and did in _sc and did2 not in _sc,
       '⑦ /api/team 下发 is_dept_head / dept_head_scope（含管辖节点、不含其他部门）',
       {P + 'dh': mm.get(P + 'dh', {}).get('is_dept_head'), 'scope': _sc})

    print('\n汇总：PASS %d / FAIL %d' % (PASS, FAIL))
    return FAIL == 0


if __name__ == '__main__':
    try:
        success = main()
    finally:
        cleanup()
    sys.exit(0 if success else 1)
