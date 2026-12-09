"""T-267i250 跨组协同组员的周报分片必须出现在协同组组长的列表里

用户 2026-12-09：「组员也要体现跨组协同的！通盘审核一下，不要哪里再漏了跨组协同」。

场景：m2 是 G2 的组员，同时是 G1 看板 B1 的**跨组协同人**（boards.collab_accounts）；
m2 在 B1 上负责的事项提交周报 → 分片送到 G1 组长 l1 审核。
若 l1 的下级列表里没有 m2，这份分片永远审不到（这是修复前的状态）。

断言：
  ① m2 提交（事项在 B1）→ 分片落到 G1
  ② l1 的 /api/weekly/info children 含 m2，且 is_collab=1、status=submitted
  ③ l1 的 /api/weekly/history children 含 m2
  ④ l1 可查看 m2 的分片（/api/weekly/view 200）
  ⑤ l1 的 children 里不重复出现 m2（本组成员 + 协同 不重复）
夹具 __t250c_ 前缀 + 清理。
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
P = '__t250c_'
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
    for u in ('m1', 'm2', 'l1', 'l2', 'dh'):
        c.execute("INSERT INTO users(username,password_hash,role,active_seq) VALUES(?,'x','editor',1)", (P + u,))
        c.execute("INSERT INTO team_members(name,account,created_at,status) VALUES(?,?,datetime('now'),'active')", (P + u, P + u))
    mid = {u: c.execute('SELECT id FROM team_members WHERE name=?', (P + u,)).fetchone()[0] for u in ('m1', 'm2', 'l1', 'l2', 'dh')}
    did = c.execute("INSERT INTO org_nodes(name,node_type,parent_id,sort) VALUES(?,'dept',0,996)", (P + 'D',)).lastrowid
    g1 = c.execute("INSERT INTO org_nodes(name,node_type,parent_id,sort) VALUES(?,'group',?,997)", (P + 'G1', did)).lastrowid
    g2 = c.execute("INSERT INTO org_nodes(name,node_type,parent_id,sort) VALUES(?,'group',?,998)", (P + 'G2', did)).lastrowid
    for rk, u, nid in (('dept_head', 'dh', did), ('group_leader', 'l1', g1), ('group_leader', 'l2', g2),
                       ('member', 'm1', g1), ('member', 'm2', g2)):
        c.execute("INSERT INTO org_appointments(node_id,member_id,role_key,is_primary,created_at) VALUES(?,?,?,1,datetime('now'))",
                  (nid, mid[u], rk))
    for _nid, _nm, _par, _bd in ((did, P + 'D', 0, ''), (g1, P + 'G1', did, P + 'B1'), (g2, P + 'G2', did, '')):
        _wid = c.execute("INSERT INTO workgroups(name,parent_id,leader,function,boards,created_at) "
                         "VALUES(?,?,?,?,?,datetime('now'))", (_nm, _par, '', '', _bd)).lastrowid
        c.execute('UPDATE org_nodes SET wg_id=? WHERE id=?', (_wid, _nid))
    # B1 归 G1；m2 是 B1 的**跨组协同人**
    c.execute("INSERT INTO boards(board_id,board_name,owner,participants,creator,archived,created_at,sort) "
              "VALUES(?,'x',?,'','admin',0,datetime('now'),0)", (P + 'B1', P + 'l1'))
    c.execute("UPDATE boards SET collab_accounts=? WHERE board_id=?", (P + 'm2', P + 'B1'))
    c.execute("INSERT INTO board_columns(col_key,column_id,board_id,column_name,created_at,creator,category,year,"
              "completion,nature,owner) VALUES(?,?,?,?,datetime('now'),'admin','年度重点工作','2026','open','日常',?)",
              (P + 'B1::col1', P + 'B1::COL1', P + 'B1', 'col1', P + 'l1'))
    c.execute("INSERT INTO cards(card_id,board_id,board_name,column_id,column_name,card_name,owner,cc,creator,status,"
              "week_no,deleted,created,description) VALUES(?,?,?,?,?,?,?,?,?, 'open', ?, 0, datetime('now'), '')",
              (P + 'c1', P + 'B1', 'x', P + 'B1::COL1', 'col1', '协同事项', P + 'm2', '', 'admin', WEEK))
    c.commit()
    c.close()

    # ① m2（G2 组员）提交 B1 事项 → 分片到 G1
    st, b = req(make_token(P + 'm2'), '/api/weekly/submit', 'POST',
                {'week': WEEK, 'content': [{'category': '年度重点工作', 'board': 'B', 'src_card': P + 'c1',
                                            'item': '协同事项', 'progress': 'P'}], 'extras': ''})
    parts = b.get('parts') or []
    ok(st == 200 and len(parts) == 1 and int(parts[0].get('node_id') or 0) == g1,
       '① 协同人的分片送到 G1', b)

    # ② l1 的集成列表含 m2（is_collab=1 / submitted）
    st, info = req(make_token(P + 'l1'), '/api/weekly/info?role=group_leader&week=' + urllib.request.quote(WEEK))
    kids = info.get('children') or []
    m2row = next((x for x in kids if x['account'] == P + 'm2'), None)
    ok(st == 200 and m2row and m2row.get('is_collab') and m2row.get('status') == 'submitted',
       '② 组长集成列表含协同人（标记+状态）', m2row)

    # ③ 历史列表同样含 m2
    st, h = req(make_token(P + 'l1'), '/api/weekly/history?role=group_leader')
    hkids = [x for x in (h.get('children') or []) if x.get('username') == P + 'm2']
    ok(st == 200 and len(hkids) == 1 and hkids[0].get('is_collab') is True,
       '③ 历史列表含协同人分片（is_collab 标记保留）', hkids[:1])

    # ④ 组长可查看该分片
    st, v = req(make_token(P + 'l1'),
                '/api/weekly/view?week=%s&target=%s&level=1&node=%d' % (urllib.request.quote(WEEK), P + 'm2', g1))
    ok(st == 200 and (v.get('report') or {}).get('username') == P + 'm2', '④ 组长可查看协同人分片', st)

    # ⑤ 不重复出现
    ok(len([x for x in kids if x['account'] == P + 'm2']) == 1, '⑤ 协同人不重复出现', len(kids))

    print('---- 汇总: PASS %d / FAIL %d' % (total - fails, fails))
    return fails


if __name__ == '__main__':
    try:
        rc = main()
    finally:
        cleanup()
        print('清理完成')
    sys.exit(1 if rc else 0)
