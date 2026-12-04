# -*- coding: utf-8 -*-
"""T-267i154 周报拉取口径改造 + 板块负责人同组校验（2026-12-04 用户需求）。

覆盖场景：
  ① 板块负责人 → 拉取其负责板块下**全部事项**（不按事项负责人过滤）；
  ② 非板块负责人 → 拉取结果为空（即使自己是若干事项的负责人）；
  ③ 板块负责人与看板负责人**不同组** → 读侧不参与拉取；
  ④ 板块负责人与看板负责人**同组** → 正常拉取；
  ⑤ 写入校验：新建/改派板块负责人时不同组 → 400；同组 → 200；
     看板未设负责人（无法比对）→ 放行；存量跨组配置仅改其他字段不阻塞；
  ⑥ 事项负责人不受「与看板负责人同组」限制（跨组指派事项负责人 200）；
  ⑦ 追加拉取（scope=board）仍按已保存事项去重；
  ⑧ 组归属函数：架构任命 + 文本绑定双口径、同名组按部门消歧。

运行约定：从项目根运行（DB 相对路径 src/app.db）；依赖 127.0.0.1:8100 服务。
夹具前缀 __t154_，try/finally 自清理 + 零残留自查。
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
P = '__t154_'
DB = os.path.abspath(os.path.join(os.path.dirname(__file__), '..', 'src', 'app.db'))
WEEK = '%d年第%d周' % date.today().isocalendar()[:2]

PASS = 0
FAIL = 0
GROUP_MSG = '板块负责人必须与看板负责人属于同一小组'


def ok(cond, label, detail=None):
    global PASS, FAIL
    print(('  PASS ' if cond else '  FAIL ') + label +
          ('' if cond else ('  ← ' + str(detail)[:220])))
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


def db_read(sql, args=()):
    c = sqlite3.connect(DB, timeout=15)
    c.execute('PRAGMA busy_timeout=15000')
    c.row_factory = sqlite3.Row
    rows = c.execute(sql, args).fetchall()
    c.close()
    return [dict(r) for r in rows]


def db_exec(sql, args=()):
    c = sqlite3.connect(DB, timeout=15)
    c.execute('PRAGMA busy_timeout=15000')
    c.execute(sql, args)
    c.commit()
    c.close()


CLEAN = [
    # 复制看板产生的副本（board_id 前缀是 BCP，靠 copy_from 溯源）
    ("DELETE FROM card_week_progress WHERE card_id IN "
     "(SELECT card_id FROM cards WHERE board_id IN "
     "(SELECT board_id FROM boards WHERE copy_from LIKE ?))", ('__t154_%',)),
    ("DELETE FROM cards WHERE board_id IN (SELECT board_id FROM boards WHERE copy_from LIKE ?)",
     ('__t154_%',)),
    ("DELETE FROM board_columns WHERE board_id IN (SELECT board_id FROM boards WHERE copy_from LIKE ?)",
     ('__t154_%',)),
    ("DELETE FROM board_config WHERE board_id IN (SELECT board_id FROM boards WHERE copy_from LIKE ?)",
     ('__t154_%',)),
    ("DELETE FROM boards WHERE copy_from LIKE ?", ('__t154_%',)),
    ("DELETE FROM weekly_report_items WHERE report_id IN "
     "(SELECT id FROM weekly_reports WHERE username LIKE ?)", ('__t154_%',)),
    ("DELETE FROM weekly_reports WHERE username LIKE ?", ('__t154_%',)),
    ("DELETE FROM card_week_progress WHERE card_id LIKE ?", ('__t154_%',)),
    ("DELETE FROM actions WHERE card_id LIKE ?", ('__t154_%',)),
    ("DELETE FROM cards WHERE board_id LIKE ?", ('__t154_%',)),
    ("DELETE FROM board_columns WHERE board_id LIKE ?", ('__t154_%',)),
    ("DELETE FROM board_config WHERE board_id LIKE ?", ('__t154_%',)),
    ("DELETE FROM boards WHERE board_id LIKE ?", ('__t154_%',)),
    ("DELETE FROM org_appointments WHERE member_id IN "
     "(SELECT id FROM team_members WHERE account LIKE ?)", ('__t154_%',)),
    ("DELETE FROM org_nodes WHERE name LIKE ?", ('__t154_%',)),
    ("DELETE FROM team_members WHERE account LIKE ?", ('__t154_%',)),
    ("DELETE FROM users WHERE username LIKE ?", ('__t154_%',)),
]


def cleanup():
    for q, a in CLEAN:
        try:
            db_exec(q, a)
        except sqlite3.OperationalError as ex:
            print('  清理跳过:', ex)
    left = 0
    for tbl, col in [('cards', 'board_id'), ('board_columns', 'board_id'), ('boards', 'board_id'),
                     ('team_members', 'account'), ('users', 'username'), ('org_nodes', 'name')]:
        left += db_read('SELECT COUNT(*) AS c FROM %s WHERE %s LIKE ?' % (tbl, col), (P + '%',))[0]['c']
    print('零残留自查: %s（%d 条）' % ('PASS' if left == 0 else 'FAIL', left))
    return left == 0


def uid(acc):
    return P + acc


def main():
    cleanup()
    c = sqlite3.connect(DB, timeout=15)
    c.execute('PRAGMA busy_timeout=15000')
    accs = ['gl', 'gl2', 'm1', 'm2', 'x1', 'other']
    for a in accs:
        c.execute("INSERT INTO users(username,password_hash,role,active_seq) VALUES(?,'x','editor',1)", (uid(a),))
        c.execute("INSERT INTO team_members(name,account,created_at,status) VALUES(?,?,datetime('now'),'active')",
                  (uid(a), uid(a)))
    mid = {a: c.execute('SELECT id FROM team_members WHERE account=?', (uid(a),)).fetchone()[0] for a in accs}
    cid = c.execute("INSERT INTO org_nodes(name,node_type,parent_id,sort) VALUES(?,'center',0,990)", (P + 'C',)).lastrowid
    d1 = c.execute("INSERT INTO org_nodes(name,node_type,parent_id,sort) VALUES(?,'dept',?,991)", (P + 'D1', cid)).lastrowid
    d2 = c.execute("INSERT INTO org_nodes(name,node_type,parent_id,sort) VALUES(?,'dept',?,992)", (P + 'D2', cid)).lastrowid
    g1 = c.execute("INSERT INTO org_nodes(name,node_type,parent_id,sort) VALUES(?,'group',?,993)", (P + 'G1', d1)).lastrowid
    g2 = c.execute("INSERT INTO org_nodes(name,node_type,parent_id,sort) VALUES(?,'group',?,994)", (P + 'G2', d1)).lastrowid
    g3 = c.execute("INSERT INTO org_nodes(name,node_type,parent_id,sort) VALUES(?,'group',?,995)", (P + 'G3', d2)).lastrowid
    for rk, a, nid in [('group_leader', 'gl', g1), ('member', 'm1', g1), ('member', 'other', g1),
                       ('group_leader', 'gl2', g2), ('member', 'm2', g2), ('member', 'x1', g3)]:
        c.execute('INSERT INTO org_appointments(node_id,member_id,role_key,is_primary,created_at)'
                  " VALUES(?,?,?,1,datetime('now'))", (nid, mid[a], rk))

    boards = {
        'B1': dict(owner=uid('gl'), participants=','.join([uid('m1'), uid('m2'), uid('x1')]), archived=0),
        'B2': dict(owner='', participants=','.join([uid('m1'), uid('x1')]), archived=0),
        'B3': dict(owner=uid('gl2'), participants=','.join([uid('m2'), uid('x1')]), archived=0),
        'B4': dict(owner=uid('gl'), participants=uid('m1'), archived=1),
    }
    for k, v in boards.items():
        c.execute('INSERT INTO boards(board_id,board_name,owner,participants,creator,archived,created_at,sort)'
                  " VALUES(?,?,?,?,'admin',?,datetime('now'),0)",
                  (P + k, P + k, v['owner'], v['participants'], v['archived']))

    cols = [
        # (board, column_id, name, owner, participants)
        ('B1', 'COL1', 'C1-同组板块', uid('m1'), uid('m1') + ',' + uid('x1')),
        ('B1', 'COL2', 'C2-跨组板块', uid('m2'), uid('m2')),
        ('B2', 'COL3', 'C3-无主看板板块', uid('m1'), uid('m1') + ',' + uid('x1')),
        ('B3', 'COL4', 'C4-同组板块', uid('m2'), uid('m2') + ',' + uid('x1')),
        ('B4', 'COL5', 'C5-封存看板板块', uid('m1'), uid('m1')),
    ]
    for b, cid_, nm, ow, parts in cols:
        c.execute('INSERT INTO board_columns(col_key,column_id,board_id,column_name,created_at,creator,'
                  "category,year,completion,nature,owner,participants,begin_date,due_date,week_no)"
                  " VALUES(?,?,?,?,datetime('now'),'admin','年度重点工作','2026','open','日常',?,?,"
                  "datetime('now'),datetime('now'),?)", (P + b + '::' + nm, P + b + '::' + cid_, P + b, nm, ow, parts, WEEK))

    cards = [
        # (card_id, board, column_id, 板块名, 事项名, owner)
        ('kA', 'B1', 'COL1', 'C1-同组板块', 'A-本人事项', uid('m1')),
        ('kB', 'B1', 'COL1', 'C1-同组板块', 'B-他人事项', uid('other')),
        ('kC', 'B1', 'COL2', 'C2-跨组板块', 'C-跨组板块事项', uid('m1')),
        ('kC2', 'B1', 'COL2', 'C2-跨组板块', 'C2-跨组板块他人事项', uid('other')),
        ('kD', 'B2', 'COL3', 'C3-无主看板板块', 'D-无主看板板块事项', uid('x1')),
        ('kE', 'B3', 'COL4', 'C4-同组板块', 'E-跨组事项负责人', uid('x1')),
        ('kF', 'B4', 'COL5', 'C5-封存看板板块', 'F-封存看板事项', uid('other')),
    ]
    for k, b, cid_, colname, nm, ow in cards:
        c.execute('INSERT INTO cards(card_id,board_id,board_name,column_id,column_name,card_name,owner,cc,'
                  "creator,status,week_no,deleted,created,description) VALUES(?,?,?,?,?,?,?,'','admin',"
                  "'open',?,0,datetime('now'),'')",
                  (P + k, P + b, P + b, P + b + '::' + cid_, colname, nm, ow, WEEK))
    c.execute('INSERT INTO card_week_progress(card_id,week,content,updated_by) VALUES(?,?,?,?)',
              (P + 'kA', WEEK, 'A 本周进展', 'admin'))
    c.execute('INSERT INTO card_week_progress(card_id,week,content,updated_by) VALUES(?,?,?,?)',
              (P + 'kB', WEEK, 'B 本周进展', 'admin'))
    c.commit()
    c.close()

    tk = {a: make_token(uid(a)) for a in accs}
    tk_adm = make_token('admin')

    # ---------- ① 板块负责人拉全部事项 ----------
    st, b = req(tk['m1'], '/api/weekly/pull?week=' + urllib.request.quote(WEEK))
    items = {r['item'] for r in (b.get('rows') or [])}
    ok(st == 200 and b.get('is_column_owner') is True, '① 板块负责人 m1 拉取 200', b)
    ok(items == {'A-本人事项', 'B-他人事项', 'D-无主看板板块事项'},
       '① m1 拉到自己负责板块下全部事项（含他人负责的事项）', items)
    ok('C-跨组板块事项' not in items, '① 跨组板块（C2）不参与拉取', items)
    ok('F-封存看板事项' not in items, '① 封存看板（B4）不参与拉取', items)
    pr = {r['item']: r.get('progress') for r in (b.get('rows') or [])}
    ok(pr.get('A-本人事项') == 'A 本周进展' and pr.get('B-他人事项') == 'B 本周进展',
       '① 本周进展按 card_week_progress 带入', pr)

    # ---------- ② 非板块负责人 → 空 ----------
    st, b = req(tk['other'], '/api/weekly/pull?week=' + urllib.request.quote(WEEK))
    ok(st == 200 and b.get('rows') == [] and b.get('is_column_owner') is False,
       '② 非板块负责人（other）拉取为空', b)
    st, b = req(tk['x1'], '/api/weekly/pull?week=' + urllib.request.quote(WEEK))
    ok(st == 200 and b.get('rows') == [] and b.get('is_column_owner') is False,
       '② 仅事项负责人（x1）、非板块负责人 → 拉取为空', b)

    # ---------- ③/④ 同组 / 跨组 ----------
    st, b = req(tk['m2'], '/api/weekly/pull?week=' + urllib.request.quote(WEEK))
    items2 = {r['item'] for r in (b.get('rows') or [])}
    ok(items2 == {'E-跨组事项负责人'},
       '③ 同组板块（C4）拉全部事项；跨组板块（C2）被读侧过滤', items2)

    # ---------- ④ 手工链接候选与拉取范围同源 ----------
    st, b = req(tk['m1'], '/api/weekly/link_cards?week=' + urllib.request.quote(WEEK))
    names = {c['card_name'] for c in (b.get('cards') or [])}
    ok(st == 200 and {'A-本人事项', 'B-他人事项'} <= names,
       '④ 板块负责人手工链接可选本板块下他人负责的事项（与拉取同源）', names)
    ok('C2-跨组板块他人事项' not in names,
       '④ 跨组板块不因「板块负责人口径」放行他人事项', names)
    ok('F-封存看板事项' not in names, '④ 封存看板事项不因板块负责人口径进候选', names)
    st, b = req(tk['x1'], '/api/weekly/link_cards?week=' + urllib.request.quote(WEEK))
    names2 = {c['card_name'] for c in (b.get('cards') or [])}
    ok(st == 200 and {'D-无主看板板块事项', 'E-跨组事项负责人'} <= names2,
       '④ 非板块负责人仍可按事项负责人手工链接（不受同组限制）', names2)

    # ---------- ⑤ 写入校验 ----------
    base_col = {'board_id': P + 'B1', 'created_at': date.today().isoformat(),
                'begin_date': date.today().isoformat(), 'due_date': date.today().isoformat(),
                'nature': '日常', 'category': '年度重点工作', 'year': '2026'}
    st, b = req(tk_adm, '/api/columns', 'POST', dict(base_col, column_name=P + 'NEW-X', owner=uid('x1')))
    ok(st == 400 and GROUP_MSG in str(b.get('detail', '')), '⑤ 新建板块指定跨组负责人 → 400', b)
    st, b = req(tk_adm, '/api/columns', 'POST', dict(base_col, column_name=P + 'NEW-M2', owner=uid('m2')))
    ok(st == 400 and GROUP_MSG in str(b.get('detail', '')), '⑤ 新建板块指定他组负责人 → 400', b)
    st, b = req(tk_adm, '/api/columns', 'POST', dict(base_col, column_name=P + 'NEW-M1', owner=uid('m1')))
    ok(st == 200 and b.get('owner') == uid('m1'), '⑤ 新建板块指定同组负责人 → 200', b)
    # 看板未设负责人 → 无法比对，放行
    st, b = req(tk_adm, '/api/columns', 'POST', dict(base_col, board_id=P + 'B2',
                                                    column_name=P + 'NEW-NOOWNER', owner=uid('x1')))
    ok(st == 200 and b.get('owner') == uid('x1'), '⑤ 看板未设负责人 → 放行（无法比对）', b)

    col2_key = P + 'B1::' + 'C2-跨组板块'
    # 存量跨组配置：只改其他字段（owner 传原值）不阻塞
    st, b = req(tk_adm, '/api/columns', 'PUT', {'col_key': col2_key, 'board_id': P + 'B1',
                                                'column_name': 'C2-跨组板块',
                                                'created_at': date.today().isoformat(),
                                                'begin_date': date.today().isoformat(),
                                                'due_date': date.today().isoformat(),
                                                'nature': '日常', 'category': '年度重点工作',
                                                'year': '2026', 'owner': uid('m2')})
    ok(st == 200, '⑤ 存量跨组板块改其他字段（owner 未变）不阻塞', b)
    # 显式改派到跨组 → 400
    st, b = req(tk_adm, '/api/columns', 'PUT', {'col_key': col2_key, 'board_id': P + 'B1',
                                                'column_name': 'C2-跨组板块',
                                                'created_at': date.today().isoformat(),
                                                'begin_date': date.today().isoformat(),
                                                'due_date': date.today().isoformat(),
                                                'nature': '日常', 'category': '年度重点工作',
                                                'year': '2026', 'owner': uid('x1')})
    ok(st == 400 and GROUP_MSG in str(b.get('detail', '')), '⑤ 改派到跨组负责人 → 400', b)
    # 改派到同组 → 200
    st, b = req(tk_adm, '/api/columns', 'PUT', {'col_key': col2_key, 'board_id': P + 'B1',
                                                'column_name': 'C2-跨组板块',
                                                'created_at': date.today().isoformat(),
                                                'begin_date': date.today().isoformat(),
                                                'due_date': date.today().isoformat(),
                                                'nature': '日常', 'category': '年度重点工作',
                                                'year': '2026', 'owner': uid('m1')})
    ok(st == 200 and b.get('owner') == uid('m1'), '⑤ 改派到同组负责人 → 200', b)

    # ---------- ⑥ 事项负责人不受同组限制 ----------
    st, b = req(tk_adm, '/api/cards', 'POST', {
        'board_id': P + 'B1', 'column_id': P + 'B1::COL1',
        'card_name': P + '跨组事项负责人', 'week_no': WEEK,
        'fields': {'owner': uid('x1'), 'column_name': 'C1-同组板块'}})
    ok(st == 200, '⑥ 跨组人员可当事项负责人（不被同组规则拦截）', b)

    # ---------- ⑦ 追加拉取去重 ----------
    c = sqlite3.connect(DB, timeout=15)
    c.execute('PRAGMA busy_timeout=15000')
    cur = c.execute("INSERT INTO weekly_reports(week,username,name,level,role_key,node_id,status,title)"
                    " VALUES(?,?,?,1,'member',?,'draft',?)",
                    (WEEK, uid('m1'), uid('m1'), g1, WEEK + '-草稿'))
    rid = cur.lastrowid
    c.execute("INSERT INTO weekly_report_items(report_id,seq,category,board,item,progress,src_card,src_name,src_grp)"
              " VALUES(?,0,'年度重点工作','C1-同组板块','A-本人事项','x',?,'x','p2')", (rid, P + 'kA'))
    c.commit()
    c.close()
    st, b = req(tk['m1'], '/api/weekly/pull?week=' + urllib.request.quote(WEEK) + '&scope=board')
    items3 = {r['item'] for r in (b.get('rows') or [])}
    ok(st == 200 and 'A-本人事项' not in items3 and {'B-他人事项', 'D-无主看板板块事项'} <= items3,
       '⑦ 追加拉取（scope=board）按已保存事项去重', items3)

    # ---------- ⑦b 复制板块：跨组负责人不复制（规则一致） ----------
    st, b = req(tk_adm, '/api/columns/copy', 'POST', {
        'col_key': P + 'B1::C1-同组板块', 'board_id': P + 'B3',
        'column_name': P + 'COPY-X', 'created_at': date.today().isoformat(),
        'nature': '日常', 'year': '2026'})
    row = db_read('SELECT owner FROM board_columns WHERE col_key=?', (P + 'B3::' + P + 'COPY-X',))
    ok(st == 200 and b.get('group_removed') and row and row[0]['owner'] == '',
       '⑦b 复制到跨组看板：负责人不复制（group_removed 提示）', (st, b, row))
    st, b = req(tk_adm, '/api/columns/copy', 'POST', {
        'col_key': P + 'B1::C1-同组板块', 'board_id': P + 'B1',
        'column_name': P + 'COPY-Y', 'created_at': date.today().isoformat(),
        'nature': '日常', 'year': '2026'})
    row = db_read('SELECT owner FROM board_columns WHERE col_key=?', (P + 'B1::' + P + 'COPY-Y',))
    ok(st == 200 and not b.get('group_removed') and row and row[0]['owner'] == uid('m1'),
       '⑦b 复制到同组看板：负责人照常复制', (st, b, row))

    # ---------- ⑦c 复制看板（deep）：跨组负责人不复制 ----------
    db_exec('INSERT INTO board_columns(col_key,column_id,board_id,column_name,created_at,creator,'
            "category,year,completion,nature,owner,participants) VALUES(?,?,?,?,datetime('now'),"
            "'admin','年度重点工作','2026','open','日常',?,?)",
            (P + 'B1::C7-跨组板块', P + 'B1::COL7', P + 'B1', 'C7-跨组板块', uid('m2'), uid('m2')))
    st, b = req(tk['gl'], '/api/boards/' + P + 'B1' + '/copy', 'POST',
                {'board_name': P + 'B1-副本', 'dept': P + 'D1', 'dept_node_id': d1,
                 'attr': '日常', 'status': '启用', 'deep': True})
    new_bid = b.get('board_id') or ''
    c7 = db_read('SELECT owner FROM board_columns WHERE board_id=? AND column_name=?',
                 (new_bid, 'C7-跨组板块')) if new_bid else []
    c1 = db_read('SELECT owner FROM board_columns WHERE board_id=? AND column_name=?',
                 (new_bid, 'C1-同组板块')) if new_bid else []
    ok(st == 200 and b.get('group_removed') and c7 and c7[0]['owner'] == ''
       and c1 and c1[0]['owner'] == uid('m1'),
       '⑦c 深复制看板：跨组负责人不复制、同组负责人保留', (st, b.get('group_removed'), c7, c1))

    # ---------- ⑧ 组归属函数口径 ----------
    from app.app import _member_group_ids, _column_owner_group_error  # noqa: E402
    ok(_member_group_ids(uid('m1')) == {g1}, '⑧ 架构任命口径：m1 → G1', _member_group_ids(uid('m1')))
    ok(_member_group_ids(uid('x1')) == {g3}, '⑧ 架构任命口径：x1 → G3', _member_group_ids(uid('x1')))
    # 文本绑定（无任命）：workgroups 写组名
    db_exec("INSERT INTO users(username,password_hash,role,active_seq) VALUES(?,'x','editor',1)", (uid('txt'),))
    db_exec("INSERT INTO team_members(name,account,departments,workgroups,created_at,status)"
            " VALUES(?,?,?,?,datetime('now'),'active')", (uid('txt'), uid('txt'), P + 'D1', P + 'G1'))
    ok(_member_group_ids(uid('txt')) == {g1}, '⑧ 文本绑定口径：departments+workgroups → G1',
       _member_group_ids(uid('txt')))
    ok(_column_owner_group_error(P + 'B1', uid('m1')) == '', '⑧ 同组校验：m1 vs 看板 gl → 通过')
    ok(_column_owner_group_error(P + 'B1', uid('m2')) != '', '⑧ 同组校验：m2 vs 看板 gl → 冲突')
    ok(_column_owner_group_error(P + 'B1', '') == '', '⑧ 同组校验：未设板块负责人 → 通过')
    ok(_column_owner_group_error(P + 'B2', uid('x1')) == '', '⑧ 同组校验：看板无负责人 → 通过')

    print('\n汇总：PASS %d / FAIL %d' % (PASS, FAIL))
    return FAIL == 0


if __name__ == '__main__':
    try:
        success = main()
    finally:
        cleanup()
    sys.exit(0 if success else 1)
