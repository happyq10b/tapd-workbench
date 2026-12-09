# -*- coding: utf-8 -*-
"""T-261 周报多角色视角隔离实测（用户 2026-11-30 立规）：
背景：部门文书兼任组长的用户（zwt 案例），切换到「部门文书」视角时，
旧逻辑 is_chain 只比对账号 → 自己组内的组员（其审核人是"我以组长身份"）
混入部门文书视角，造成跨角色数据串用。

覆盖：
  ① 部门文书视角：只见各组长 + 无组长的直报组员（绑定部门者），不见自己组的组员
  ② 组长视角：只见本组组员；其他组组员/组长不可见
  ③ 视角切换数据互斥：两个视角的 children 集合无交集
  ④ 催促/越权隔离：部门文书视角无法催促自己组的组员（组长视角专属）
  ⑤ 审核链不变：组长仍可查看/催促本组组员
夹具 __t261_ 前缀 + try/finally 清理。运行约定：从项目根运行。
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
P = '__t261_'
DB = os.path.abspath(os.path.join(os.path.dirname(__file__), '..', 'src', 'app.db'))
PAT = P.replace('_', '~_') + '%'
WEEK = '%d年第%d周' % date.today().isocalendar()[:2]

_results = []


def ok(cond, label, detail=''):
    _results.append(bool(cond))
    print(('PASS ' if cond else 'FAIL ') + label + ((' | ' + str(detail)[:160]) if detail else ''))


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


def cleanup():
    c = sqlite3.connect(DB, timeout=15)
    c.execute('PRAGMA busy_timeout=15000')
    for q, a in [
        ("DELETE FROM weekly_report_items WHERE report_id IN (SELECT id FROM weekly_reports WHERE username LIKE ? ESCAPE '~')", (PAT,)),
        ("DELETE FROM weekly_report_flows WHERE report_id IN (SELECT id FROM weekly_reports WHERE username LIKE ? ESCAPE '~')", (PAT,)),
        ("DELETE FROM weekly_reports WHERE username LIKE ? ESCAPE '~'", (PAT,)),
        ("DELETE FROM weekly_report_reminds WHERE target LIKE ? ESCAPE '~'", (PAT,)),
        ("DELETE FROM messages WHERE receiver LIKE ? ESCAPE '~'", (PAT,)),
        ("DELETE FROM org_appointments WHERE node_id IN (SELECT id FROM org_nodes WHERE name LIKE ? ESCAPE '~')", (PAT,)),
        ("DELETE FROM org_appointments WHERE member_id IN (SELECT id FROM team_members WHERE name LIKE ? ESCAPE '~')", (PAT,)),
        ("DELETE FROM cards WHERE board_id LIKE ? ESCAPE '~'", (PAT,)),
        ("DELETE FROM board_columns WHERE board_id LIKE ? ESCAPE '~'", (PAT,)),
        ("DELETE FROM boards WHERE board_id LIKE ? ESCAPE '~'", (PAT,)),
        ("DELETE FROM workgroups WHERE name LIKE ? ESCAPE '~'", (PAT,)),
        ("DELETE FROM org_nodes WHERE name LIKE ? ESCAPE '~'", (PAT,)),
        ("DELETE FROM team_members WHERE name LIKE ? ESCAPE '~'", (PAT,)),
        ("DELETE FROM users WHERE username LIKE ? ESCAPE '~'", (PAT,)),
    ]:
        try:
            c.execute(q, a)
        except sqlite3.OperationalError as ex:
            print('  清理跳过:', ex)
    c.commit()
    c.close()


def main():
    cleanup()
    c = sqlite3.connect(DB, timeout=15)
    c.execute('PRAGMA busy_timeout=15000')
    # X=部门文书(兼任G1组长) / Y=G2组长 / m1=G1组员 / m2=G2组员 / m3=绑定部门直报组员
    users = {}
    for u in ('x', 'y', 'm1', 'm2', 'm3'):
        c.execute("INSERT INTO users(username,password_hash,role,active_seq) VALUES(?,'x','editor',1)", (P + u,))
        c.execute("INSERT INTO team_members(name,account,departments,workgroups,created_at,status) VALUES(?,?,?,'',datetime('now'),'active')",
                  (P + u, P + u, P + 'D' if u == 'm3' else ''))
        users[u] = P + u
    mid = {u: c.execute('SELECT id FROM team_members WHERE name=?', (P + u,)).fetchone()[0] for u in users}
    did = c.execute("INSERT INTO org_nodes(name,node_type,parent_id,sort) VALUES(?,'dept',0,995)", (P + 'D',)).lastrowid
    g1 = c.execute("INSERT INTO org_nodes(name,node_type,parent_id,sort) VALUES(?,'group',?,996)", (P + 'G1', did)).lastrowid
    g2 = c.execute("INSERT INTO org_nodes(name,node_type,parent_id,sort) VALUES(?,'group',?,997)", (P + 'G2', did)).lastrowid
    for rk, u, nid in [('dept_clerk', 'x', did), ('group_leader', 'x', g1), ('member', 'm1', g1),
                       ('group_leader', 'y', g2), ('member', 'm2', g2)]:
        c.execute("INSERT INTO org_appointments(node_id,member_id,role_key,is_primary,created_at) VALUES(?,?,?,1,datetime('now'))",
                  (nid, mid[u], rk))
    # T-267i248-fix：workgroups 锚点 + 看板绑定（T-267i238）+ 组长名下看板（T-267i234）
    #   + 事项夹具（提交校验要求每行带「事项链接」）
    for _nid, _nm, _par, _bd in ((did, P + 'D', 0, ''), (g1, P + 'G1', did, P + 'B1'),
                                 (g2, P + 'G2', did, P + 'B2')):
        _wid = c.execute("INSERT INTO workgroups(name,parent_id,leader,function,boards,created_at) "
                         "VALUES(?,?,?,?,?,datetime('now'))", (_nm, _par, '', '', _bd)).lastrowid
        c.execute('UPDATE org_nodes SET wg_id=? WHERE id=?', (_wid, _nid))
    for _b, _o in ((P + 'B1', P + 'x'), (P + 'B2', P + 'y')):
        c.execute("INSERT INTO boards(board_id,board_name,owner,participants,creator,archived,created_at,sort) "
                  "VALUES(?,'x',?,'','admin',0,datetime('now'),0)", (_b, _o))
    for _b, _card, _own in ((P + 'B1', P + 'c1', P + 'm1'), (P + 'B2', P + 'c2', P + 'm2')):
        c.execute("INSERT INTO board_columns(col_key,column_id,board_id,column_name,created_at,creator,category,year,"
                  "completion,nature,owner) VALUES(?,?,?,?,datetime('now'),'admin','年度重点工作','2026','open','日常',?)",
                  (_b + '::col1', _b + '::COL1', _b, 'col1', _own))
        c.execute("INSERT INTO cards(card_id,board_id,board_name,column_id,column_name,card_name,owner,cc,creator,status,"
                  "week_no,deleted,created,description) VALUES(?,?,?,?,?,?,?,?,?, 'open', ?, 0, datetime('now'), '')",
                  (_card, _b, 'x', _b + '::COL1', 'col1', '测试事项', _own, '', 'admin', WEEK))
    c.commit()
    c.close()

    tk = {u: make_token(P + u) for u in users}
    qx = urllib.request.quote

    # ① 部门文书视角：只见 G2 组长 Y + 直报组员 m3；不见 G1 组员 m1（其审核边=我×组长）
    st, b = req(tk['x'], '/api/weekly/info?role=dept_clerk')
    ch = b.get('children') or []
    accs = {c_['account'] for c_ in ch}
    ok(st == 200 and b['ctx']['role_key'] == 'dept_clerk', '① 文书视角上下文', b.get('ctx', {}).get('role_key'))
    # T-267i41：本人其他角色（组长·x）作为第三人行出现；仍不含自己组组员 m1
    ok(accs == {P + 'x', P + 'y', P + 'm3'}, '① 文书视角={自己组长行,G2组长,直报组员}，不含自己组组员', sorted(accs))
    ok(all(c_['is_chain'] == 1 for c_ in ch), '① 返回全部为链上直连（is_chain=1）', ch)

    # ② 组长视角：只见本组组员 m1；G2 组长/组员不可见
    st, b = req(tk['x'], '/api/weekly/info?role=group_leader')
    ch2 = b.get('children') or []
    accs2 = {c_['account'] for c_ in ch2}
    ok(st == 200 and b['ctx']['role_key'] == 'group_leader', '② 组长视角上下文', b.get('ctx', {}).get('role_key'))
    ok(accs2 == {P + 'm1'}, '② 组长视角={本组组员}，不含 G2 人员', sorted(accs2))

    # ③ 两视角互斥
    ok(not (accs & accs2), '③ 视角切换数据互斥（交集为空）', accs & accs2)

    # ④ 催促隔离：文书视角不可催自己组组员（remind 走默认最高岗位=文书）
    st, b = req(tk['x'], '/api/weekly/remind', 'POST', {'week': WEEK, 'targets': [P + 'm1']})
    ok(st == 200 and b.get('sent') == [] and b.get('skipped'), '④ 文书视角催促本组组员被拒', b)
    st, b = req(tk['x'], '/api/weekly/remind', 'POST', {'week': WEEK, 'targets': [P + 'y']})
    ok(st == 200 and len(b.get('sent', [])) == 1, '④ 文书视角催促 G2 组长放行', b)

    # ⑤ 审核链不变：组长（默认最高=文书，须以组长角色提交时解锁）——m1 提交后 y 查看/审核正常
    st, b = req(tk['m1'], '/api/weekly/submit', 'POST', {'week': WEEK, 'content': [{'category': '年度重点工作', 'board': 'B', 'src_card': P + 'c1', 'item': 'I', 'progress': 'P'}], 'extras': ''})
    ok(st == 200, '⑤ G1 组员提交 200', b)
    st, b = req(tk['y'], '/api/weekly/submit', 'POST', {'week': WEEK, 'content': [{'category': '年度重点工作', 'board': 'B', 'src_card': P + 'c2', 'item': 'I', 'progress': 'P'}], 'extras': ''})
    ok(st == 200, '⑤ G2 组长提交 200（T-267i38 起下级未提交不拦截）', b)
    st, b = req(tk['x'], '/api/weekly/view?week=' + qx(WEEK) + '&target=' + qx(P + 'm1'))
    ok(st == 200 and b['report']['username'] == P + 'm1', '⑤ 组长查看本组组员周报 200', b.get('report', {}).get('username'))
    st, b = req(tk['m2'], '/api/weekly/submit', 'POST', {'week': WEEK, 'content': [{'category': '年度重点工作', 'board': 'B', 'src_card': P + 'c2', 'item': 'I', 'progress': 'P'}], 'extras': ''})
    ok(st == 200, '⑤ G2 组员提交 200（供越权查看用）', b)
    st, b = req(tk['x'], '/api/weekly/view?week=' + qx(WEEK) + '&target=' + qx(P + 'm2'))
    ok(st == 403, '⑤ 跨组查看他人组员周报 403', st)

    n_pass = sum(1 for x in _results if x)
    print('结果: PASS=%d/%d' % (n_pass, len(_results)))
    cleanup()
    print('清理完成')


if __name__ == '__main__':
    try:
        main()
    finally:
        cleanup()
