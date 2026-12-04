# -*- coding: utf-8 -*-
"""T-264 周报超管视角/删除权限/来源人筛选 实测：
① 超管(admin) history?role=X：children=该角色下全部人员非草稿周报（草稿不可见）、own 仅本人、super_view=True、srcs 聚合
② 普通管理员（users.role='admin'）删除周报 403；超管删除 200
③ 普通用户 super_view=False
夹具 __t264_ 前缀 + try/finally 清理。运行约定：从项目根运行。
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
P = '__t264_'
DB = os.path.abspath(os.path.join(os.path.dirname(__file__), '..', 'src', 'app.db'))
PAT = P.replace('_', '~_') + '%'
WEEK = '%d年第%d周' % date.today().isocalendar()[:2]

_results = []


def ok(cond, label, detail=''):
    _results.append(bool(cond))
    print(('PASS ' if cond else 'FAIL ') + label + ((' | ' + str(detail)[:180]) if detail else ''))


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
        ("DELETE FROM audit_logs WHERE detail LIKE ? ESCAPE '~'", ('%' + P + '%',)),
        ("DELETE FROM org_appointments WHERE node_id IN (SELECT id FROM org_nodes WHERE name LIKE ? ESCAPE '~')", (PAT,)),
        ("DELETE FROM org_appointments WHERE member_id IN (SELECT id FROM team_members WHERE name LIKE ? ESCAPE '~')", (PAT,)),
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
    # adm2=普通管理员（users.role='admin'，非内置 admin）
    for u, role in (('m1', 'editor'), ('x', 'editor'), ('adm2', 'admin')):
        c.execute("INSERT INTO users(username,password_hash,role,active_seq) VALUES(?,'x',?,1)", (P + u, role))
        c.execute("INSERT INTO team_members(name,account,created_at,status) VALUES(?,?,datetime('now'),'active')", (P + u, P + u))
    mid = {u: c.execute('SELECT id FROM team_members WHERE name=?', (P + u,)).fetchone()[0] for u in ('m1', 'x', 'adm2')}
    did = c.execute("INSERT INTO org_nodes(name,node_type,parent_id,sort) VALUES(?,'dept',0,990)", (P + 'D',)).lastrowid
    g1 = c.execute("INSERT INTO org_nodes(name,node_type,parent_id,sort) VALUES(?,'group',?,991)", (P + 'G1', did)).lastrowid
    for rk, u, n in [('group_leader', 'x', g1), ('member', 'm1', g1)]:
        c.execute("INSERT INTO org_appointments(node_id,member_id,role_key,is_primary,created_at) VALUES(?,?,?,1,datetime('now'))", (n, mid[u], rk))
    c.commit()
    c.close()

    tk = {u: make_token(P + u) for u in ('m1', 'x', 'adm2')}
    tk_super = make_token('admin')

    # 夹具：m1 提交（带两行来源标注）；再存一份草稿（不应出现在任何他人列表）
    rows = [{'category': '年度重点工作', 'board': 'B1', 'item': '事项A', 'progress': 'P1', 'src_name': '来源甲;来源乙', 'src_card': 'TCARD'},
            {'category': '年度重点工作', 'board': 'B1', 'item': '事项B', 'progress': 'P2', 'src_name': '来源甲', 'src_card': 'TCARD'}]
    st, b = req(tk['m1'], '/api/weekly/save', 'POST', {'week': WEEK, 'content': rows, 'extras': '备注X'})
    rid_draft = b.get('report_id', 0)
    st, b = req(tk['m1'], '/api/weekly/submit', 'POST', {'week': WEEK, 'content': rows, 'extras': '备注X'})
    ok(st == 200, '夹具 m1 提交 200', b)
    rid_off = b.get('report_id', 0)
    st, b = req(tk['m1'], '/api/weekly/save', 'POST', {'week': WEEK, 'content': [{'category': '年度重点工作', 'board': 'B', 'item': 'I', 'progress': 'P', 'src_card': 'TCARD'}], 'extras': ''})
    ok(st == 200 and b.get('status') == 'draft', '夹具 m1 再存草稿', b)
    st, b = req(tk['x'], '/api/weekly/submit', 'POST', {'week': WEEK, 'content': [{'category': '年度重点工作', 'board': 'B', 'item': 'I', 'progress': 'P', 'src_card': 'TCARD'}], 'extras': ''})
    ok(st == 200, '夹具 x(组长) 提交 200', b)

    # ① 超管视角：role=group_leader → children=x 的非草稿件；own 仅本人
    st, h = req(tk_super, '/api/weekly/history?role=group_leader')
    ok(st == 200 and h.get('super_view') is True, '① 超管 super_view=True', h.get('super_view'))
    ok((h.get('ctx') or {}).get('role_key') == 'group_leader', '① 切到组长角色', h.get('ctx', {}).get('role_key'))
    cbs = {(r['username'], r['status']) for r in h.get('children', [])}
    ok((P + 'x', 'submitted') in cbs, '① children 含该角色下人员非草稿件', cbs)
    ok(not any(r['username'] == P + 'm1' for r in h.get('children', [])), '① 组长角色不含组员行', cbs)
    ok(not any(r['status'] == 'draft' for r in h.get('children', [])), '① 任何人的草稿均不出现', h.get('children'))
    ok(all(r['username'].startswith(P) is False or r['username'] == P + 'admin' for r in h.get('own', [])),
       '① own 仅超管本人（通常为空）', h.get('own'))
    roles = [r['role_key'] for r in (h.get('ctx') or {}).get('my_roles', [])]
    # T-267i92：审核链 5 级（组员→组长→部门文书→部门长→中心文书；中心文书=链末）
    ok(roles == ['member', 'group_leader', 'dept_clerk', 'dept_head', 'center_clerk'],
       '① 角色下拉=全部链角色（5 级链）', roles)

    # ② 超管切 member 视角 → children 含 m1 的正式件（备注X），不含其草稿
    st, h2 = req(tk_super, '/api/weekly/history?role=member')
    m1rows = [r for r in h2.get('children', []) if r['username'] == P + 'm1']
    ok(len(m1rows) == 1 and m1rows[0]['status'] == 'submitted' and m1rows[0].get('extras') == '备注X',
       '② member 视角：m1 正式件（含备注）1 条，草稿不可见', m1rows)
    srcs = h2.get('srcs', {})
    ok(srcs.get(str(rid_off)) and '来源甲' in srcs[str(rid_off)] and '来源乙' in srcs[str(rid_off)],
       '② srcs 聚合来源人（JSON 键为字符串）', srcs)
    # ②-2 普通管理员可切角色看全员非草稿（T-265b：在 ③ 删除前断言）
    st, h4 = req(tk['adm2'], '/api/weekly/history?role=member')
    ok(st == 200 and h4.get('super_view') is True, '②-2 普通管理员 member 视角 super_view=True', h4.get('super_view'))
    ok(any(r['username'] == P + 'm1' and r['status'] == 'submitted' for r in h4.get('children', [])),
       '②-2 普通管理员可见全员非草稿件（m1 正式件）', [r['username'] for r in h4.get('children', [])])

    # ③ 删除权限：普通管理员 403；超管 200；归档外周报
    st, b = req(tk['adm2'], '/api/weekly/history/delete', 'POST', {'report_id': rid_off})
    ok(st == 403 and '超级管理员' in str(b), '③ 普通管理员删除 403', b)
    st, b = req(tk['m1'], '/api/weekly/history/delete', 'POST', {'report_id': rid_off})
    ok(st == 403, '③ 普通用户删除 403', st)
    st, b = req(tk_super, '/api/weekly/history/delete', 'POST', {'report_id': rid_draft})
    ok(st == 403, '③ 超管也不可删他人草稿（权限 403）', st)
    st, b = req(tk_super, '/api/weekly/history/delete', 'POST', {'report_id': rid_off})
    ok(st == 200 and b.get('ok'), '③ 超管删除正式件 200', b)
    ok(not db_read('SELECT id FROM weekly_reports WHERE id=?', (rid_off,)), '③ 删除落库')

    # ④ 普通用户 super_view=False；普通管理员可切角色看全员非草稿（T-265b），但删除 403
    st, h3 = req(tk['x'], '/api/weekly/history')
    ok(h3.get('super_view') is False, '④ 普通用户 super_view=False', h3.get('super_view'))

    n_pass = sum(1 for x in _results if x)
    print('结果: PASS=%d/%d' % (n_pass, len(_results)))
    cleanup()
    print('清理完成')


if __name__ == '__main__':
    try:
        main()
    finally:
        cleanup()
