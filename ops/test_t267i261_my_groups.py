"""T-267i261 组员按勾选小组拉取（我的小组清单 + 空组提示）

用户 2026-12-09：「参考组长勾选成员集成，请在组员界面列出自己涉及的小组，根据勾选拉取事项；
该小组当周无事项，则提示【该组当周无汇报事项】」。

夹具：m1 是 G1 的组员（B1 板块负责人），同时是 G2 看板的跨组协同人（B2 板块负责人），G3 无任何事项。
断言：
  ① /api/weekly/my_groups 列出 G1(own)/G2(collab)，各 1 条
  ② pull?groups=G1 → 只有 B1 的事项
  ③ pull?groups=G1,G2 → 两个组的事项都在
  ④ pull?groups=G3 → rows 空 + empty_groups 含 G3（前端提示「当周无汇报事项」）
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
P = '__t261g_'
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
    for u in ('m1', 'l1', 'l2', 'dh'):
        c.execute("INSERT INTO users(username,password_hash,role,active_seq) VALUES(?,'x','editor',1)", (P + u,))
        c.execute("INSERT INTO team_members(name,account,created_at,status) VALUES(?,?,datetime('now'),'active')", (P + u, P + u))
    mid = {u: c.execute('SELECT id FROM team_members WHERE name=?', (P + u,)).fetchone()[0] for u in ('m1', 'l1', 'l2', 'dh')}
    did = c.execute("INSERT INTO org_nodes(name,node_type,parent_id,sort) VALUES(?,'dept',0,1006)", (P + 'D',)).lastrowid
    g1 = c.execute("INSERT INTO org_nodes(name,node_type,parent_id,sort) VALUES(?,'group',?,1007)", (P + 'G1', did)).lastrowid
    g2 = c.execute("INSERT INTO org_nodes(name,node_type,parent_id,sort) VALUES(?,'group',?,1008)", (P + 'G2', did)).lastrowid
    g3 = c.execute("INSERT INTO org_nodes(name,node_type,parent_id,sort) VALUES(?,'group',?,1009)", (P + 'G3', did)).lastrowid
    for rk, u, nid in (('dept_head', 'dh', did), ('group_leader', 'l1', g1), ('group_leader', 'l2', g2),
                       ('group_leader', 'l2', g3), ('member', 'm1', g1)):
        c.execute("INSERT INTO org_appointments(node_id,member_id,role_key,is_primary,created_at) VALUES(?,?,?,1,datetime('now'))",
                  (nid, mid[u], rk))
    for _nid, _nm, _par, _bd in ((did, P + 'D', 0, ''), (g1, P + 'G1', did, P + 'B1'),
                                 (g2, P + 'G2', did, P + 'B2'), (g3, P + 'G3', did, '')):
        _wid = c.execute("INSERT INTO workgroups(name,parent_id,leader,function,boards,created_at) "
                         "VALUES(?,?,?,?,?,datetime('now'))", (_nm, _par, '', '', _bd)).lastrowid
        c.execute('UPDATE org_nodes SET wg_id=? WHERE id=?', (_wid, _nid))
    # B1 归 G1（看板负责人 l1）；B2 归 G2（负责人 l2，m1 为跨组协同人 + 板块负责人）
    for _b, _o in ((P + 'B1', P + 'l1'), (P + 'B2', P + 'l2')):
        c.execute("INSERT INTO boards(board_id,board_name,owner,participants,creator,archived,created_at,sort) "
                  "VALUES(?,'x',?,'','admin',0,datetime('now'),0)", (_b, _o))
    c.execute("UPDATE boards SET collab_accounts=? WHERE board_id=?", (P + 'm1', P + 'B2'))
    for _b, _card in ((P + 'B1', P + 'c1'), (P + 'B2', P + 'c2')):
        c.execute("INSERT INTO board_columns(col_key,column_id,board_id,column_name,created_at,creator,category,year,"
                  "completion,nature,owner) VALUES(?,?,?,?,datetime('now'),'admin','年度重点工作','2026','open','日常',?)",
                  (_b + '::col1', _b + '::COL1', _b, 'col1', P + 'm1'))
        c.execute("INSERT INTO cards(card_id,board_id,board_name,column_id,column_name,card_name,owner,cc,creator,status,"
                  "week_no,deleted,created,description) VALUES(?,?,?,?,?,?,?,?,?, 'open', ?, 0, datetime('now'), '')",
                  (_card, _b, 'x', _b + '::COL1', 'col1', '事项' + _card[-1], P + 'm1', '', 'admin', WEEK))
    c.commit()
    c.close()

    tk = make_token(P + 'm1')
    q = urllib.request.quote(WEEK)

    st, g = req(tk, '/api/weekly/my_groups?week=' + q)
    gs = {x['name']: x for x in (g.get('groups') or [])}
    ok(st == 200 and P + 'G1' in gs and gs[P + 'G1']['kind'] == 'own' and gs[P + 'G1']['count'] == 1,
       '① 我的小组含任命组 G1（常规，1 条）', gs.get(P + 'G1'))
    ok(P + 'G2' in gs and gs[P + 'G2']['kind'] == 'collab' and gs[P + 'G2']['count'] == 1,
       '①b 我的小组含协同组 G2（协同，1 条）', gs.get(P + 'G2'))

    st, b = req(tk, '/api/weekly/pull?week=%s&role=member&groups=%d' % (q, g1))
    cards = {r['src_card'] for r in (b.get('rows') or [])}
    ok(st == 200 and cards == {P + 'c1'}, '② 只勾 G1 → 只有 G1 的事项', sorted(cards))

    st, b = req(tk, '/api/weekly/pull?week=%s&role=member&groups=%d,%d' % (q, g1, g2))
    cards = {r['src_card'] for r in (b.get('rows') or [])}
    ok(cards == {P + 'c1', P + 'c2'}, '③ 勾 G1+G2 → 两组事项都在', sorted(cards))

    st, b = req(tk, '/api/weekly/pull?week=%s&role=member&groups=%d' % (q, g3))
    ok(st == 200 and not (b.get('rows') or []) and (b.get('empty_groups') or []) == [P + 'G3'],
       '④ 勾无事项的 G3 → rows 空 + empty_groups 提示', b.get('empty_groups'))

    print('---- 汇总: PASS %d / FAIL %d' % (total - fails, fails))
    return fails


if __name__ == '__main__':
    try:
        rc = main()
    finally:
        cleanup()
        print('清理完成')
    sys.exit(1 if rc else 0)
