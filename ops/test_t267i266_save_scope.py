"""T-267i266 保存/提交某个小组的分片，不能删掉其他小组的打回件

用户 2026-12-09：「lym 进入编辑后提交了税务组的部分，预算组的打回应该还在！不能一并提交消失」。

根因：`_wk_save_member_split` 把「本次内容里没出现的草稿/打回行」一律删除；
从历史进入某个分片编辑时，内容只含该组 → 其他组的打回件被误删。

断言：
  ① 两组都打回后，只保存 G1 的内容 → G1 打回件被更新，G2 打回件**仍在**
  ② 只提交 G1 → G2 打回件仍在（且状态仍为 rejected）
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
P = '__t266s_'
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


def db_read(sql, args=()):
    c = sqlite3.connect(DB, timeout=15)
    c.execute('PRAGMA busy_timeout=15000')
    c.row_factory = sqlite3.Row
    rows = c.execute(sql, args).fetchall()
    c.close()
    return [dict(r) for r in rows]


def cleanup():
    c = sqlite3.connect(DB, timeout=15)
    c.execute('PRAGMA busy_timeout=15000')
    for q, a in [
        ("DELETE FROM weekly_report_items WHERE report_id IN (SELECT id FROM weekly_reports WHERE username LIKE ? ESCAPE '~')", (PAT,)),
        ("DELETE FROM weekly_report_flows WHERE report_id IN (SELECT id FROM weekly_reports WHERE username LIKE ? ESCAPE '~')", (PAT,)),
        ("DELETE FROM weekly_reports WHERE username LIKE ? ESCAPE '~'", (PAT,)),
        ("DELETE FROM messages WHERE receiver LIKE ? ESCAPE '~'", (PAT,)),
        ("DELETE FROM messages WHERE sender LIKE ? ESCAPE '~'", (PAT,)),
        ("DELETE FROM cards WHERE board_id LIKE ? ESCAPE '~'", (PAT,)),
        ("DELETE FROM board_columns WHERE board_id LIKE ? ESCAPE '~'", (PAT,)),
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
    for u in ('m1', 'l1', 'l2', 'dh'):
        c.execute("INSERT INTO users(username,password_hash,role,active_seq) VALUES(?,'x','editor',1)", (P + u,))
        c.execute("INSERT INTO team_members(name,account,created_at,status) VALUES(?,?,datetime('now'),'active')", (P + u, P + u))
    mid = {u: c.execute('SELECT id FROM team_members WHERE name=?', (P + u,)).fetchone()[0] for u in ('m1', 'l1', 'l2', 'dh')}
    did = c.execute("INSERT INTO org_nodes(name,node_type,parent_id,sort) VALUES(?,'dept',0,1010)", (P + 'D',)).lastrowid
    g1 = c.execute("INSERT INTO org_nodes(name,node_type,parent_id,sort) VALUES(?,'group',?,1011)", (P + 'G1', did)).lastrowid
    g2 = c.execute("INSERT INTO org_nodes(name,node_type,parent_id,sort) VALUES(?,'group',?,1012)", (P + 'G2', did)).lastrowid
    for rk, u, nid in (('dept_head', 'dh', did), ('group_leader', 'l1', g1), ('group_leader', 'l2', g2),
                       ('member', 'm1', g1), ('member', 'm1', g2)):
        c.execute("INSERT INTO org_appointments(node_id,member_id,role_key,is_primary,created_at) VALUES(?,?,?,1,datetime('now'))",
                  (nid, mid[u], rk))
    for _nid, _nm, _par, _bd in ((did, P + 'D', 0, ''), (g1, P + 'G1', did, P + 'B1'), (g2, P + 'G2', did, P + 'B2')):
        _wid = c.execute("INSERT INTO workgroups(name,parent_id,leader,function,boards,created_at) "
                         "VALUES(?,?,?,?,?,datetime('now'))", (_nm, _par, '', '', _bd)).lastrowid
        c.execute('UPDATE org_nodes SET wg_id=? WHERE id=?', (_wid, _nid))
    for _b, _o in ((P + 'B1', P + 'l1'), (P + 'B2', P + 'l2')):
        c.execute("INSERT INTO boards(board_id,board_name,owner,participants,creator,archived,created_at,sort) "
                  "VALUES(?,'x',?,'','admin',0,datetime('now'),0)", (_b, _o))
    for _b, _card, _own in ((P + 'B1', P + 'c1', P + 'm1'), (P + 'B2', P + 'c2', P + 'm1')):
        c.execute("INSERT INTO board_columns(col_key,column_id,board_id,column_name,created_at,creator,category,year,"
                  "completion,nature,owner) VALUES(?,?,?,?,datetime('now'),'admin','年度重点工作','2026','open','日常',?)",
                  (_b + '::col1', _b + '::COL1', _b, 'col1', P + 'm1'))
        c.execute("INSERT INTO cards(card_id,board_id,board_name,column_id,column_name,card_name,owner,cc,creator,status,"
                  "week_no,deleted,created,description) VALUES(?,?,?,?,?,?,?,?,?, 'open', ?, 0, datetime('now'), '')",
                  (_card, _b, 'x', _b + '::COL1', 'col1', '事项' + _card[-1], _own, '', 'admin', WEEK))
    c.commit()
    c.close()

    tk = make_token(P + 'm1')

    def row(card, item):
        return {'category': '年度重点工作', 'board': 'B', 'src_card': card, 'item': item, 'progress': 'P'}

    # 两组都提交 → 两个组长分别打回
    req(tk, '/api/weekly/submit', 'POST', {'week': WEEK, 'content': [row(P + 'c1', 'G1事项')], 'extras': ''})
    req(tk, '/api/weekly/submit', 'POST', {'week': WEEK, 'content': [row(P + 'c2', 'G2事项')], 'extras': ''})
    req(make_token(P + 'l1'), '/api/weekly/review', 'POST',
        {'week': WEEK, 'target': P + 'm1', 'action': 'reject', 'comment': 'G1 改一下', 'level': 1, 'node': g1})
    req(make_token(P + 'l2'), '/api/weekly/review', 'POST',
        {'week': WEEK, 'target': P + 'm1', 'action': 'reject', 'comment': 'G2 改一下', 'level': 1, 'node': g2})
    before = db_read("SELECT id, node_id, status FROM weekly_reports WHERE username=? ORDER BY node_id", (P + 'm1',))
    ok(len(before) == 2 and all(r['status'] == 'rejected' for r in before), '前置：两组都已打回', before)

    # ① 只保存 G1 的内容（模拟从历史进入 G1 打回件编辑后保存）
    st, b = req(tk, '/api/weekly/save', 'POST', {'week': WEEK, 'content': [row(P + 'c1', 'G1事项-改')], 'extras': ''})
    after = db_read("SELECT id, node_id, status FROM weekly_reports WHERE username=? ORDER BY node_id", (P + 'm1',))
    ok(st == 200 and len(after) == 2, '① 只保存 G1 → 两个分片都还在', after)
    g2row = [r for r in after if r['node_id'] == g2]
    ok(g2row and g2row[0]['status'] == 'rejected', '①b G2 打回件状态未被改动', g2row)

    # ② 只提交 G1 → G2 打回件仍在
    st, b = req(tk, '/api/weekly/submit', 'POST', {'week': WEEK, 'content': [row(P + 'c1', 'G1事项-改')], 'extras': ''})
    after2 = db_read("SELECT id, node_id, status FROM weekly_reports WHERE username=? ORDER BY node_id", (P + 'm1',))
    g2row2 = [r for r in after2 if r['node_id'] == g2]
    ok(st == 200 and g2row2 and g2row2[0]['status'] == 'rejected', '② 只提交 G1 → G2 打回件仍在', after2)

    print('---- 汇总: PASS %d / FAIL %d' % (total - fails, fails))
    return fails


if __name__ == '__main__':
    try:
        rc = main()
    finally:
        cleanup()
        print('清理完成')
    sys.exit(1 if rc else 0)
