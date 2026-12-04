# -*- coding: utf-8 -*-
"""T-267i163 负责人自动从参与人除名（互斥不变量，静默无提示）。

用户口径（2026-12-05）：成为负责人即自动从参与人除名；所有负责人/参与人统一组件。
覆盖：
  ① 新建板块 owner+participants 重叠 → 参与人自动除名
  ② 改派板块负责人 → 原参与人中的新负责人被剔除
  ③ 板块 ACL 端点指定负责人 → 参与人剔除
  ④ 看板 ACL：负责人变更 / 参与人写入均互斥
  ⑤ 新建事项 owner 与 cc 重叠 → cc 剔除
  ⑥ 更新事项 cc 含负责人 → 剔除
  ⑦ 事项参与人端点 → 剔除负责人
  ⑧ 复制板块/事项 → 副本不重叠
  ⑨ 响应不产生提示性 removed（静默）
运行：项目根；夹具前缀 __t163_，try/finally 清理。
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
P = '__t163_'
DB = os.path.abspath(os.path.join(os.path.dirname(__file__), '..', 'src', 'app.db'))
WEEK = '%d年第%d周' % date.today().isocalendar()[:2]

PASS = FAIL = 0


def ok(cond, label, detail=None):
    global PASS, FAIL
    print(('  PASS ' if cond else '  FAIL ') + label + ('' if cond else ('  ← ' + str(detail)[:220])))
    if cond:
        PASS += 1
    else:
        FAIL += 1


def req(tok, path, method='GET', body=None):
    path = urllib.parse.quote(path, safe='/:?=&%')   # 路径含中文板块名 → URL 编码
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
    for t, col in [('boards', 'board_id'), ('board_columns', 'board_id'), ('cards', 'board_id'),
                   ('team_members', 'account'), ('users', 'username')]:
        left += db('SELECT COUNT(*) AS c FROM %s WHERE %s LIKE ?' % (t, col), (P + '%',))[0]['c']
    print('零残留自查: %s（%d 条）' % ('PASS' if left == 0 else 'FAIL', left))
    return left == 0


def main():
    cleanup()
    c = sqlite3.connect(DB, timeout=20)
    c.execute('PRAGMA busy_timeout=20000')
    for u in ('gl', 'm1', 'm2'):
        c.execute("INSERT INTO users(username,password_hash,role,active_seq) VALUES(?,'x','editor',1)", (P + u,))
        c.execute("INSERT INTO team_members(name,account,created_at,status) VALUES(?,?,datetime('now'),'active')",
                  (P + u, P + u))
    mids = {u: c.execute('SELECT id FROM team_members WHERE account=?', (P + u,)).fetchone()[0]
            for u in ('gl', 'm1', 'm2')}
    cid = c.execute("INSERT INTO org_nodes(name,node_type,parent_id,sort) VALUES(?,'center',0,960)", (P + 'C',)).lastrowid
    did = c.execute("INSERT INTO org_nodes(name,node_type,parent_id,sort) VALUES(?,'dept',?,961)", (P + 'D', cid)).lastrowid
    gid = c.execute("INSERT INTO org_nodes(name,node_type,parent_id,sort) VALUES(?,'group',?,962)", (P + 'G', did)).lastrowid
    for rk, u in [('group_leader', 'gl'), ('member', 'm1'), ('member', 'm2')]:
        c.execute('INSERT INTO org_appointments(node_id,member_id,role_key,is_primary,created_at)'
                  " VALUES(?,?,?,1,datetime('now'))", (gid, mids[u], rk))
    bid = P + 'B'
    c.execute('INSERT INTO boards(board_id,board_name,owner,participants,creator,archived,created_at,sort)'
              " VALUES(?,'x',?,'','admin',0,datetime('now'),0)", (bid, P + 'gl'))
    c.execute("INSERT INTO board_columns(col_key,column_id,board_id,column_name,created_at,creator,"
              "category,year,completion,nature,owner,participants,begin_date,due_date,week_no)"
              " VALUES(?,?,?,'板块甲',datetime('now'),'admin','年度重点工作','2026','open','日常',?,?,"
              "datetime('now'),datetime('now'),?)",
              (bid + '::板块甲', bid + '::COL1', bid, P + 'm1', P + 'm2', WEEK))
    c.commit()
    c.close()

    tk = make_token('admin')
    base = {'board_id': bid, 'created_at': date.today().isoformat(),
            'begin_date': date.today().isoformat(), 'due_date': date.today().isoformat(),
            'nature': '日常', 'category': '年度重点工作', 'year': '2026'}

    # ① 新建板块：owner 出现在 participants → 自动除名
    st, b = req(tk, '/api/columns', 'POST', dict(base, column_name=P + '新板块',
                                                 owner=P + 'm1', participants=P + 'm1,' + P + 'm2'))
    row = db('SELECT participants FROM board_columns WHERE col_key=?', (bid + '::' + P + '新板块',))
    ok(st == 200 and b.get('participants') == P + 'm2' and row and row[0]['participants'] == P + 'm2',
       '① 新建板块 owner 自动从参与人除名', (st, b, row))

    # ② 改派板块负责人：参与人里的新负责人被剔除（先让 gl 进入参与人）
    key = bid + '::板块甲'
    put = {'col_key': key, 'board_id': bid, 'column_name': '板块甲',
           'created_at': date.today().isoformat(), 'begin_date': date.today().isoformat(),
           'due_date': date.today().isoformat(), 'nature': '日常',
           'category': '年度重点工作', 'year': '2026'}
    st, _ = req(tk, '/api/columns', 'PUT', dict(put, owner=P + 'm1', participants=P + 'gl,' + P + 'm2'))
    st, b = req(tk, '/api/columns', 'PUT', dict(put, owner=P + 'gl', participants=P + 'gl,' + P + 'm2'))
    row = db('SELECT owner, participants FROM board_columns WHERE col_key=?', (key,))
    ok(st == 200 and row and row[0]['owner'] == P + 'gl' and 'gl' not in (row[0]['participants'] or ''),
       '② 改派负责人 → 参与人自动除名', (st, row))

    # ③ 板块 ACL 端点
    st, b = req(tk, '/api/columns/' + key + '/acl', 'PUT', {'owner': P + 'gl', 'participants': []})
    row = db('SELECT owner, participants FROM board_columns WHERE col_key=?', (key,))
    ok(st == 200 and 'gl' not in (row[0]['participants'] or ''), '③ 板块 ACL 指定负责人 → 参与人剔除', row)

    # ④ 看板 ACL：负责人/参与人互斥
    st, _ = req(tk, '/api/boards/' + bid + '/participants', 'PUT', {'participants': [P + 'gl', P + 'm1']})
    st, b = req(tk, '/api/boards/' + bid + '/acl', 'PUT', {'owner': P + 'gl', 'participants': [P + 'gl', P + 'm1']})
    row = db('SELECT owner, participants FROM boards WHERE board_id=?', (bid,))
    ok(st == 200 and 'gl' not in (row[0]['participants'] or ''), '④ 看板 ACL 负责人 → 参与人剔除', row)
    st, _ = req(tk, '/api/boards/' + bid + '/participants', 'PUT', {'participants': [P + 'gl', P + 'm2']})
    row = db('SELECT participants FROM boards WHERE board_id=?', (bid,))
    ok(st == 200 and 'gl' not in (row[0]['participants'] or ''), '④ 看板参与人写入 → 剔除负责人', row)

    # ⑤ 新建事项：owner 与 cc 重叠
    st, b = req(tk, '/api/cards', 'POST', {'board_id': bid, 'column_id': bid + '::COL1',
                                           'card_name': P + '卡1', 'week_no': WEEK,
                                           'fields': {'owner': P + 'm1', 'cc': P + 'm1;' + P + 'm2',
                                                      'column_name': '板块甲'}})
    card = db("SELECT card_id, owner, cc FROM cards WHERE card_name=?", (P + '卡1',))
    ok(st == 200 and card and card[0]['cc'] == P + 'm2',
       '⑤ 新建事项 cc 自动剔除负责人', card)

    # ⑥ 更新事项 cc 含负责人
    if card:
        cid_ = card[0]['card_id']
        st, b = req(tk, '/api/cards/' + cid_, 'PUT', {'fields': {'cc': P + 'm1;' + P + 'm2'}})
        row = db('SELECT owner, cc FROM cards WHERE card_id=?', (cid_,))
        ok(st == 200 and row and row[0]['cc'] == P + 'm2', '⑥ 更新 cc 自动剔除负责人', row)

    # ⑦ 事项参与人端点
    if card:
        cid_ = card[0]['card_id']
        st, b = req(tk, '/api/cards/' + cid_ + '/participants', 'PUT', {'participants': [P + 'm1', P + 'm2']})
        row = db('SELECT owner, cc FROM cards WHERE card_id=?', (cid_,))
        ok(st == 200 and row and 'm1' not in (row[0]['cc'] or ''), '⑦ 事项参与人端点剔除负责人', row)

    # ⑧ 复制板块 / 事项
    st, b = req(tk, '/api/columns/copy', 'POST', {'col_key': key, 'board_id': bid,
                                                  'column_name': P + '副本',
                                                  'created_at': date.today().isoformat(),
                                                  'nature': '日常', 'year': '2026'})
    row = db('SELECT owner, participants FROM board_columns WHERE col_key=?', (bid + '::' + P + '副本',))
    ok(st == 200 and row and 'gl' not in (row[0]['participants'] or ''), '⑧ 复制板块负责人/参与人互斥', row)
    if card:
        st, b = req(tk, '/api/cards/copy', 'POST', {'card_id': card[0]['card_id'], 'board_id': bid,
                                                    'column_id': bid + '::COL1', 'column_name': '板块甲',
                                                    'card_name': P + '卡副本', 'week_no': WEEK})
        cp = db("SELECT owner, cc FROM cards WHERE card_name=?", (P + '卡副本',))
        _ov = set((cp[0]['owner'] or '').split(';')) & set((cp[0]['cc'] or '').split(';')) if cp else {'?'}
        _ov.discard('')
        ok(st == 200 and cp and not _ov, '⑧ 复制事项负责人/参与人互斥', cp)

    # ⑨ 静默：响应 removed 不含「负责人被从参与人剔除」这类提示
    st, b = req(tk, '/api/columns', 'POST', dict(base, column_name=P + '静默板块',
                                                 owner=P + 'm1', participants=P + 'm1'))
    ok(st == 200 and not (b.get('removed') or []), '⑨ 除名静默（响应无 removed 提示）', b.get('removed'))

    print('\n汇总：PASS %d / FAIL %d' % (PASS, FAIL))
    return FAIL == 0


if __name__ == '__main__':
    try:
        success = main()
    finally:
        cleanup()
    sys.exit(0 if success else 1)
