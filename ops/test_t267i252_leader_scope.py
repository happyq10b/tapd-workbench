"""T-267i252 组长阶段只拉/集成「本组看板」的事项

用户 2026-12-09：「当我作为组长时，仅仅集成我自己小组的事项！其他小组的事项要切换组员的身份继续提交」。

夹具造一个**跨组挂靠**的看板：B2 绑定 G2，但看板负责人写成 G1 的组长 l1（历史遗留/手工改绑）。
断言：
  ① l1（G1 组长）拉取 → 不含 B2 的事项
  ② l2（G2 组长）拉取 → 含 B2 的事项
  ③ 本组看板（B1 绑 G1）仍正常出现在 l1 的拉取里
夹具 __t252s_ 前缀 + 清理。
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
P = '__t252s_'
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
    for u in ('l1', 'l2', 'm1', 'm2', 'dh'):
        c.execute("INSERT INTO users(username,password_hash,role,active_seq) VALUES(?,'x','editor',1)", (P + u,))
        c.execute("INSERT INTO team_members(name,account,created_at,status) VALUES(?,?,datetime('now'),'active')", (P + u, P + u))
    mid = {u: c.execute('SELECT id FROM team_members WHERE name=?', (P + u,)).fetchone()[0] for u in ('l1', 'l2', 'm1', 'm2', 'dh')}
    did = c.execute("INSERT INTO org_nodes(name,node_type,parent_id,sort) VALUES(?,'dept',0,999)", (P + 'D',)).lastrowid
    g1 = c.execute("INSERT INTO org_nodes(name,node_type,parent_id,sort) VALUES(?,'group',?,1000)", (P + 'G1', did)).lastrowid
    g2 = c.execute("INSERT INTO org_nodes(name,node_type,parent_id,sort) VALUES(?,'group',?,1001)", (P + 'G2', did)).lastrowid
    for rk, u, nid in (('dept_head', 'dh', did), ('group_leader', 'l1', g1), ('group_leader', 'l2', g2),
                       ('member', 'm1', g1), ('member', 'm2', g2)):
        c.execute("INSERT INTO org_appointments(node_id,member_id,role_key,is_primary,created_at) VALUES(?,?,?,1,datetime('now'))",
                  (nid, mid[u], rk))
    for _nid, _nm, _par, _bd in ((did, P + 'D', 0, ''), (g1, P + 'G1', did, P + 'B1'),
                                 (g2, P + 'G2', did, P + 'B2,' + P + 'B3')):
        _wid = c.execute("INSERT INTO workgroups(name,parent_id,leader,function,boards,created_at) "
                         "VALUES(?,?,?,?,?,datetime('now'))", (_nm, _par, '', '', _bd)).lastrowid
        c.execute('UPDATE org_nodes SET wg_id=? WHERE id=?', (_wid, _nid))
    # B1 归 G1（负责人 l1）；B2 归 G2 但负责人写成 l1（跨组挂靠，模拟历史数据）
    for _b, _o in ((P + 'B1', P + 'l1'), (P + 'B2', P + 'l1'), (P + 'B3', P + 'l2')):
        c.execute("INSERT INTO boards(board_id,board_name,owner,participants,creator,archived,created_at,sort) "
                  "VALUES(?,'x',?,'','admin',0,datetime('now'),0)", (_b, _o))
    for _b, _card, _own in ((P + 'B1', P + 'c1', P + 'm1'), (P + 'B2', P + 'c2', P + 'm2'),
                            (P + 'B3', P + 'c3', P + 'm2')):
        c.execute("INSERT INTO board_columns(col_key,column_id,board_id,column_name,created_at,creator,category,year,"
                  "completion,nature,owner) VALUES(?,?,?,?,datetime('now'),'admin','年度重点工作','2026','open','日常',?)",
                  (_b + '::col1', _b + '::COL1', _b, 'col1', _own))
        c.execute("INSERT INTO cards(card_id,board_id,board_name,column_id,column_name,card_name,owner,cc,creator,status,"
                  "week_no,deleted,created,description) VALUES(?,?,?,?,?,?,?,?,?, 'open', ?, 0, datetime('now'), '')",
                  (_card, _b, 'x', _b + '::COL1', 'col1', '事项' + _card[-1], _own, '', 'admin', WEEK))
    c.commit()
    c.close()

    q = urllib.request.quote(WEEK)
    st, b = req(make_token(P + 'l1'), '/api/weekly/pull?week=%s&role=group_leader' % q)
    bids1 = {r.get('board_name') for r in (b.get('rows') or [])}
    ids1 = {r.get('src_card') for r in (b.get('rows') or [])}
    ok(st == 200 and P + 'c2' not in ids1, '① G1 组长不拉他组看板(B2)的事项', sorted(ids1))
    ok(P + 'c1' in ids1, '③ G1 组长照常拉本组看板(B1)的事项', sorted(ids1))

    st, b = req(make_token(P + 'l2'), '/api/weekly/pull?week=%s&role=group_leader' % q)
    print('DEBUG l2 http=', st, json.dumps(b, ensure_ascii=False)[:400])
    ids2 = {r.get('src_card') for r in (b.get('rows') or [])}
    ok(st == 200 and P + 'c2' in ids2, '② G2 组长拉得到 B2 的事项（看板归属以绑定小组为准，不看负责人）', sorted(ids2))
    ok(st == 200 and P + 'c3' in ids2, '④ G2 组长拉得到自己负责的 B3 的事项', sorted(ids2))

    print('---- 汇总: PASS %d / FAIL %d' % (total - fails, fails))
    return fails


if __name__ == '__main__':
    try:
        rc = main()
    finally:
        cleanup()
        print('清理完成')
    sys.exit(1 if rc else 0)
