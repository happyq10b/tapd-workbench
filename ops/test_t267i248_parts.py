"""T-267i248-bis 组员跨组拆分：混有已提交小组时的二次确认 / 仅提交未提交分片

用户 2026-12-09 极端操作：lym 先提交了预算组（组长 hfc）的周报，再提交「预算组 + 税务组」的周报，
系统静默只提了税务组 → 暴露两个问题：
  ① 已提交的小组不能静默跳过，必须让用户选择（返回修改 / 仅提交未提交小组）；
  ② 历史行「当前节点」的负责人要按**本行小组**取（税务组=张珊珊，不能显示预算组的贺凡成）。

断言：
  ① 首次提交（仅 G1 事项）→ 200，1 个分片
  ② 再提交「G1+G2」未带 only_unsubmitted → 409，提示含两个小组名，不落库
  ③ 带 only_unsubmitted=1 → 200，只提交 G2 分片；G1 分片 submitted_at 不变
  ④ 全部已提交后再提交 → 409（提交后不能修改）
  ⑤ 历史行 node_person 按行：G1 行=l1 姓名、G2 行=l2 姓名
夹具 __t248p_ 前缀 + try/finally 清理（含 workgroups/boards/cards）。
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
P = '__t248p_'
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
    did = c.execute("INSERT INTO org_nodes(name,node_type,parent_id,sort) VALUES(?,'dept',0,993)", (P + 'D',)).lastrowid
    g1 = c.execute("INSERT INTO org_nodes(name,node_type,parent_id,sort) VALUES(?,'group',?,994)", (P + 'G1', did)).lastrowid
    g2 = c.execute("INSERT INTO org_nodes(name,node_type,parent_id,sort) VALUES(?,'group',?,995)", (P + 'G2', did)).lastrowid
    g3 = c.execute("INSERT INTO org_nodes(name,node_type,parent_id,sort) VALUES(?,'group',?,996)", (P + 'G3', did)).lastrowid
    for rk, u, nid in (('dept_head', 'dh', did), ('group_leader', 'l1', g1), ('group_leader', 'l2', g2),
                       ('group_leader', 'l2', g3), ('member', 'm1', g1), ('member', 'm1', g2),
                       ('member', 'm1', g3)):
        c.execute("INSERT INTO org_appointments(node_id,member_id,role_key,is_primary,created_at) VALUES(?,?,?,1,datetime('now'))",
                  (nid, mid[u], rk))
    for _nid, _nm, _par, _bd in ((did, P + 'D', 0, ''), (g1, P + 'G1', did, P + 'B1'),
                                 (g2, P + 'G2', did, P + 'B2'), (g3, P + 'G3', did, P + 'B3')):
        _wid = c.execute("INSERT INTO workgroups(name,parent_id,leader,function,boards,created_at) "
                         "VALUES(?,?,?,?,?,datetime('now'))", (_nm, _par, '', '', _bd)).lastrowid
        c.execute('UPDATE org_nodes SET wg_id=? WHERE id=?', (_wid, _nid))
    for _b, _o in ((P + 'B1', P + 'l1'), (P + 'B2', P + 'l2'), (P + 'B3', P + 'l2')):
        c.execute("INSERT INTO boards(board_id,board_name,owner,participants,creator,archived,created_at,sort) "
                  "VALUES(?,'x',?,'','admin',0,datetime('now'),0)", (_b, _o))
    for _b, _card, _own in ((P + 'B1', P + 'c1', P + 'm1'), (P + 'B2', P + 'c2', P + 'm1'),
                            (P + 'B3', P + 'c3', P + 'm1')):
        c.execute("INSERT INTO board_columns(col_key,column_id,board_id,column_name,created_at,creator,category,year,"
                  "completion,nature,owner) VALUES(?,?,?,?,datetime('now'),'admin','年度重点工作','2026','open','日常',?)",
                  (_b + '::col1', _b + '::COL1', _b, 'col1', P + 'm1'))
        c.execute("INSERT INTO cards(card_id,board_id,board_name,column_id,column_name,card_name,owner,cc,creator,status,"
                  "week_no,deleted,created,description) VALUES(?,?,?,?,?,?,?,?,?, 'open', ?, 0, datetime('now'), '')",
                  (_card, _b, 'x', _b + '::COL1', 'col1', '测试事项' + _card[-1], _own, '', 'admin', WEEK))
    c.commit()
    c.close()

    tk = make_token(P + 'm1')

    def row(card, item):
        return {'category': '年度重点工作', 'board': 'B', 'src_card': card, 'item': item, 'progress': 'P'}

    # ① 只提 G1
    st, b = req(tk, '/api/weekly/submit', 'POST', {'week': WEEK, 'content': [row(P + 'c1', 'G1事项')], 'extras': ''})
    ok(st == 200 and len(b.get('parts') or []) == 1, '① 首次提交仅 G1 → 200/1 分片', b)
    g1_snap = db_read("SELECT id, submitted_at, status FROM weekly_reports WHERE username=? AND node_id=?",
                      (P + 'm1', g1))

    # ② G1+G2 未带 only_unsubmitted → 409（提示两个小组名，不落库）
    st, b = req(tk, '/api/weekly/submit', 'POST',
                {'week': WEEK, 'content': [row(P + 'c1', 'G1事项'), row(P + 'c2', 'G2事项')], 'extras': ''})
    msg = str(b.get('detail') or '')
    ok(st == 409 and ('可提交：' in msg) and ('重复提交：' in msg), '② 混有已提交小组 → 409 且提示可提交/重复提交', b)
    ok(db_read("SELECT COUNT(*) n FROM weekly_reports WHERE username=? AND node_id=?", (P + 'm1', g2))[0]['n'] == 0,
       '②b 409 时未写入 G2 分片', db_read("SELECT COUNT(*) n FROM weekly_reports WHERE username=? AND node_id=?", (P + 'm1', g2)))

    # ③ 带 only_unsubmitted=1 → 只提 G2
    st, b = req(tk, '/api/weekly/submit', 'POST',
                {'week': WEEK, 'content': [row(P + 'c1', 'G1事项'), row(P + 'c2', 'G2事项')],
                 'extras': '', 'only_unsubmitted': 1})
    ok(st == 200 and len(b.get('parts') or []) == 1 and int((b['parts'][0] or {}).get('node_id') or 0) == g2,
       '③ 仅提交未提交的 G2 分片', b)
    g1_now = db_read("SELECT id, submitted_at, status FROM weekly_reports WHERE username=? AND node_id=?",
                     (P + 'm1', g1))
    ok(g1_now == g1_snap, '③b G1 分片未被覆盖（submitted_at 不变）', (g1_snap, g1_now))

    # ④ 全部已提交 → 409
    st, b = req(tk, '/api/weekly/submit', 'POST',
                {'week': WEEK, 'content': [row(P + 'c1', 'G1事项'), row(P + 'c2', 'G2事项')], 'extras': ''})
    ok(st == 409, '④ 全部分片已提交 → 409', b)

    # ⑥ T-267i256：只提交**新组**（G3）→ 不被已提交的 G1/G2 拦住，直接 200
    st, b = req(tk, '/api/weekly/submit', 'POST',
                {'week': WEEK, 'content': [row(P + 'c3', 'G3事项')], 'extras': ''})
    ok(st == 200 and len(b.get('parts') or []) == 1 and int((b['parts'][0] or {}).get('node_id') or 0) == g3,
       '⑥ 只提交新组不被别组已提交拦住（逐个小组校对）', b)

    # ⑤ 历史行 node_person 按行取
    st, h = req(tk, '/api/weekly/history')
    own = {int(r.get('node_id') or 0): r for r in (h.get('own') or [])}
    ok(st == 200 and own.get(g1, {}).get('node_person') == P + 'l1', '⑤ G1 行负责人=l1', own.get(g1))
    ok(st == 200 and own.get(g2, {}).get('node_person') == P + 'l2', '⑤ G2 行负责人=l2', own.get(g2))

    print('---- 汇总: PASS %d / FAIL %d' % (total - fails, fails))
    return fails


if __name__ == '__main__':
    try:
        rc = main()
    finally:
        cleanup()
        print('清理完成')
    sys.exit(1 if rc else 0)
