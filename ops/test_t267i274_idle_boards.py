"""T-267i274 闲置看板（未绑定小组）不进周报拉取 / 集成

用户 2026-12-09：「闲置的看板，不列入周报集成或者拉取的范围！」

夹具：B1 绑定 G1（正常看板）；B2 未绑定任何小组（闲置）；两块都有当周事项、板块负责人都是 m1。
断言：
  ① m1（组员）拉取 → 只有 B1 的事项
  ② l1（组长）拉取 → 只有 B1 的事项
  ③ 组员「我的小组」条数只统计 B1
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
P = '__t274i_'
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
    for u in ('m1', 'l1', 'dh'):
        c.execute("INSERT INTO users(username,password_hash,role,active_seq) VALUES(?,'x','editor',1)", (P + u,))
        c.execute("INSERT INTO team_members(name,account,created_at,status) VALUES(?,?,datetime('now'),'active')", (P + u, P + u))
    mid = {u: c.execute('SELECT id FROM team_members WHERE name=?', (P + u,)).fetchone()[0] for u in ('m1', 'l1', 'dh')}
    did = c.execute("INSERT INTO org_nodes(name,node_type,parent_id,sort) VALUES(?,'dept',0,1013)", (P + 'D',)).lastrowid
    g1 = c.execute("INSERT INTO org_nodes(name,node_type,parent_id,sort) VALUES(?,'group',?,1014)", (P + 'G1', did)).lastrowid
    for rk, u, nid in (('dept_head', 'dh', did), ('group_leader', 'l1', g1), ('member', 'm1', g1)):
        c.execute("INSERT INTO org_appointments(node_id,member_id,role_key,is_primary,created_at) VALUES(?,?,?,1,datetime('now'))",
                  (nid, mid[u], rk))
    for _nid, _nm, _par, _bd in ((did, P + 'D', 0, ''), (g1, P + 'G1', did, P + 'B1')):   # 只绑 B1，B2 不绑 → 闲置
        _wid = c.execute("INSERT INTO workgroups(name,parent_id,leader,function,boards,created_at) "
                         "VALUES(?,?,?,?,?,datetime('now'))", (_nm, _par, '', '', _bd)).lastrowid
        c.execute('UPDATE org_nodes SET wg_id=? WHERE id=?', (_wid, _nid))
    for _b in (P + 'B1', P + 'B2'):
        c.execute("INSERT INTO boards(board_id,board_name,owner,participants,creator,archived,created_at,sort) "
                  "VALUES(?,'x',?,'','admin',0,datetime('now'),0)", (_b, P + 'l1'))
    for _b, _card in ((P + 'B1', P + 'c1'), (P + 'B2', P + 'c2')):
        c.execute("INSERT INTO board_columns(col_key,column_id,board_id,column_name,created_at,creator,category,year,"
                  "completion,nature,owner) VALUES(?,?,?,?,datetime('now'),'admin','年度重点工作','2026','open','日常',?)",
                  (_b + '::col1', _b + '::COL1', _b, 'col1', P + 'm1'))
        c.execute("INSERT INTO cards(card_id,board_id,board_name,column_id,column_name,card_name,owner,cc,creator,status,"
                  "week_no,deleted,created,description) VALUES(?,?,?,?,?,?,?,?,?, 'open', ?, 0, datetime('now'), '')",
                  (_card, _b, 'x', _b + '::COL1', 'col1', '事项' + _card[-1], P + 'm1', '', 'admin', WEEK))
    c.commit()
    c.close()

    q = urllib.request.quote(WEEK)
    st, b = req(make_token(P + 'm1'), '/api/weekly/pull?week=%s&role=member' % q)
    cards = {r['src_card'] for r in (b.get('rows') or [])}
    ok(st == 200 and cards == {P + 'c1'}, '① 组员拉取不含闲置看板事项', sorted(cards))

    st, b = req(make_token(P + 'l1'), '/api/weekly/pull?week=%s&role=group_leader' % q)
    cards = {r['src_card'] for r in (b.get('rows') or [])}
    ok(st == 200 and cards == {P + 'c1'}, '② 组长拉取不含闲置看板事项', sorted(cards))

    st, g = req(make_token(P + 'm1'), '/api/weekly/my_groups?week=' + q)
    gs = {x['name']: x for x in (g.get('groups') or [])}
    ok(st == 200 and gs.get(P + 'G1', {}).get('count') == 1, '③ 我的小组条数只统计正常看板', gs.get(P + 'G1'))

    print('---- 汇总: PASS %d / FAIL %d' % (total - fails, fails))
    return fails


if __name__ == '__main__':
    try:
        rc = main()
    finally:
        cleanup()
        print('清理完成')
    sys.exit(1 if rc else 0)
