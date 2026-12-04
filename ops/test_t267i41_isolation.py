# -*- coding: utf-8 -*-
"""T-267i41 角色严格隔离 实测：
① 文书视角的下级列表包含**自己兼任的组长角色**（第三人呈现，status=其组长层行状态）
② info.my 仅取当前编辑层级——文书视角 my=None（组长层提交状态不泄漏）；组长视角 my.level=2
③ 文书视角可查看/审核自己组长层提交（level 定位）→ reviewed；反审核 → rejected
④ 组长视角下级不含自己；跨视角数据互不串
夹具 __t41_ 前缀 + try/finally 清理。运行约定：从项目根运行。
"""
import json
import os
import sqlite3
import sys
import urllib.error
import urllib.request
import urllib.parse
from datetime import date

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), '..', 'src')))
os.environ.setdefault('APP_SECRET', 'local-dev-secret-not-for-production')
from app.app import make_token  # noqa: E402

BASE = 'http://127.0.0.1:8100'
P = '__t41_'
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
        ("DELETE FROM audit_logs WHERE detail LIKE ? ESCAPE '~'", ('%~_t41_%',)),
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
    for u in ('x', 'm1', 'cc', 'dh', 'n1', 'n2'):
        c.execute("INSERT INTO users(username,password_hash,role,active_seq) VALUES(?,'x','editor',1)", (P + u,))
        c.execute("INSERT INTO team_members(name,account,created_at,status) VALUES(?,?,datetime('now'),'active')", (P + u, P + u))
    mid = {u: c.execute('SELECT id FROM team_members WHERE name=?', (P + u,)).fetchone()[0] for u in ('x', 'm1', 'cc', 'dh', 'n1', 'n2')}
    cid = c.execute("INSERT INTO org_nodes(name,node_type,parent_id,sort) VALUES(?,'center',0,997)", (P + 'C',)).lastrowid
    did = c.execute("INSERT INTO org_nodes(name,node_type,parent_id,sort) VALUES(?,'dept',?,998)", (P + 'D', cid)).lastrowid
    g1 = c.execute("INSERT INTO org_nodes(name,node_type,parent_id,sort) VALUES(?,'group',?,999)", (P + 'G1', did)).lastrowid
    d2 = c.execute("INSERT INTO org_nodes(name,node_type,parent_id,sort) VALUES(?,'dept',?,1000)", (P + 'D2', cid)).lastrowid
    d3 = c.execute("INSERT INTO org_nodes(name,node_type,parent_id,sort) VALUES(?,'dept',?,1001)", (P + 'D3', cid)).lastrowid
    d4 = c.execute("INSERT INTO org_nodes(name,node_type,parent_id,sort) VALUES(?,'dept',?,1003)", (P + 'D4', cid)).lastrowid
    c2 = c.execute("INSERT INTO org_nodes(name,node_type,parent_id,sort) VALUES(?,'center',0,1002)", (P + 'C2',)).lastrowid
    for rk, u, nid in [('dept_clerk', 'x', did), ('group_leader', 'x', g1), ('member', 'm1', g1),
                       ('center_clerk', 'cc', cid), ('dept_head', 'dh', did),
                       ('dept_clerk', 'dh', d2),
                       ('member', 'n1', g1), ('dept_clerk', 'n1', d3),
                       ('member', 'n2', g1), ('center_clerk', 'n2', c2)]:
        c.execute("INSERT INTO org_appointments(node_id,member_id,role_key,is_primary,created_at) VALUES(?,?,?,1,datetime('now'))", (nid, mid[u], rk))
    c.commit()
    c.close()
    tk = {u: make_token(P + u) for u in ('x', 'm1', 'cc', 'dh', 'n1', 'n2')}
    ROW = [{'category': '年度重点工作', 'board': 'B', 'item': 'I', 'progress': 'P', 'src_card': 'TCARD'}]
    try:
        # ① x 以组长身份提交 → lvl2 正式件 submitted
        st, b = req(tk['x'], '/api/weekly/submit?role=group_leader', 'POST', {'week': WEEK, 'content': ROW, 'extras': ''})
        ok(st == 200, '① x 以组长角色提交', b)
        # ② 文书视角：children 含自己(组长角色)；my=None（组长层状态不泄漏）
        st, info = req(tk['x'], '/api/weekly/info?week=' + urllib.parse.quote(WEEK) + '&role=dept_clerk')
        print('  [debug] 文书视角 children:', [(c['account'], c['role_key'], c['status'], c['level']) for c in (info.get('children') or [])])
        selfs = [c for c in (info.get('children') or []) if c['account'] == P + 'x']
        ok(st == 200 and len(selfs) == 1 and selfs[0]['role_key'] == 'group_leader' and selfs[0]['status'] == 'submitted',
           '② 文书视角下级含自己-组长（第三人呈现，status=submitted）', selfs)
        ok(info.get('my') is None, '② 文书视角 my=None（组长层状态不泄漏）', info.get('my'))
        # ③ 组长视角：my.level=2；children 不含自己
        st, info2 = req(tk['x'], '/api/weekly/info?week=' + urllib.parse.quote(WEEK) + '&role=group_leader')
        ok(st == 200 and info2.get('my') and info2['my']['level'] == 2, '③ 组长视角 my.level=2', info2.get('my'))
        ok(all(c['account'] != P + 'x' for c in (info2.get('children') or [])), '③ 组长视角下级不含自己', info2.get('children'))
        # ④ 文书视角查看/审核自己组长层提交（level 定位）→ reviewed
        st, v = req(tk['x'], '/api/weekly/view?week=' + urllib.parse.quote(WEEK) + '&target=' + P + 'x&level=2')
        ok(st == 200 and v['report']['status'] == 'submitted', '④ 文书视角查看自己组长件(level=2)', v.get('report', {}).get('status'))
        st, b = req(tk['x'], '/api/weekly/review', 'POST', {'week': WEEK, 'target': P + 'x', 'action': 'approve', 'role': 'dept_clerk', 'level': 2})
        ok(st == 200, '④ 文书视角审核自己组长件 → 通过', b)
        st, info3 = req(tk['x'], '/api/weekly/info?week=' + urllib.parse.quote(WEEK) + '&role=dept_clerk')
        selfs3 = [c for c in (info3.get('children') or []) if c['account'] == P + 'x']
        ok(selfs3 and selfs3[0]['status'] == 'reviewed', '④ 下级卡状态同步为 reviewed', selfs3)
        # ⑤ 反审核 → rejected（打回自己组长件）
        st, b = req(tk['x'], '/api/weekly/review', 'POST', {'week': WEEK, 'target': P + 'x', 'action': 'unreview', 'role': 'dept_clerk', 'level': 2})
        ok(st == 200, '⑤ 文书视角反审核自己组长件', b)
        rej = db_read("SELECT status FROM weekly_reports WHERE week=? AND username=? AND level=2", (WEEK, P + 'x'))
        ok(rej and rej[0]['status'] == 'rejected', '⑤ 组长层行 rejected', rej)
        # ⑥ 部门有部门长：x 以部门文书身份提交 → 审核边=部门长 dh（不落中心文书）
        st, b = req(tk['x'], '/api/weekly/submit?role=dept_clerk', 'POST', {'week': WEEK, 'content': ROW, 'extras': ''})
        ok(st == 200, '⑥ x 以部门文书角色提交', b)
        st, info4 = req(tk['cc'], '/api/weekly/info?week=' + urllib.parse.quote(WEEK) + '&role=center_clerk')
        x4 = [c for c in (info4.get('children') or []) if c['account'] == P + 'x' and c['role_key'] == 'dept_clerk']
        ok(not x4, '⑥ 中心文书视角不含 x-文书（其审核边=部门长 dh）', info4.get('children'))
        # ⑦ dh（部门长）审核 x 的文书件 → reviewed；负向：cc 不可审 x 文书件（边=dh）也不可审 x 组长件（边=x-文书）
        st, b = req(tk['dh'], '/api/weekly/review', 'POST', {'week': WEEK, 'target': P + 'x', 'action': 'approve', 'role': 'dept_head', 'level': 3})
        ok(st == 200, '⑦ 部门长 dh 审核 x 文书件(level=3)', b)
        st, b = req(tk['cc'], '/api/weekly/review', 'POST', {'week': WEEK, 'target': P + 'x', 'action': 'approve', 'role': 'center_clerk', 'level': 3})
        ok(st == 403, '⑦ 负向：中心文书不可审 x 文书件（边=部门长）', (st, b))
        st, b = req(tk['cc'], '/api/weekly/review', 'POST', {'week': WEEK, 'target': P + 'x', 'action': 'approve', 'role': 'center_clerk', 'level': 2})
        ok(st == 403, '⑦ 负向：中心文书不可审 x 组长件（边=x-文书）', (st, b))
        # ⑧ 负向：x 的部门文书行与组长层行互不泄漏——组长视角 my.level=2 仍为 rejected，不串文书层 submitted
        st, info5 = req(tk['x'], '/api/weekly/info?week=' + urllib.parse.quote(WEEK) + '&role=group_leader')
        ok(info5.get('my') and info5['my']['level'] == 2 and info5['my']['status'] == 'rejected',
           '⑧ x 组长视角 my 仍为组长层 rejected（不串文书层 submitted）', info5.get('my'))
        # ⑨ 部门长视角下级含 x-文书（第三人）；不含自己-部门长（my 不重复）
        st, info6 = req(tk['dh'], '/api/weekly/info?week=' + urllib.parse.quote(WEEK) + '&role=dept_head')
        xs6 = [c for c in (info6.get('children') or []) if c['account'] == P + 'x' and c['role_key'] == 'dept_clerk']
        ok(xs6 and xs6[0]['status'] == 'reviewed', '⑨ 部门长视角下级含 x-文书（第三人呈现，⑦已审核）', info6.get('children'))
        selfs6 = [c for c in (info6.get('children') or []) if c['account'] == P + 'dh' and c['role_key'] == 'dept_head']
        ok(not selfs6, '⑨ 部门长视角不含自己-部门长（my 不重复）', selfs6)
        # ⑩/⑪ 兼任文书视角：自己×同岗位候选排除（那是 my 不是下级）
        st, info7 = req(tk['dh'], '/api/weekly/info?week=' + urllib.parse.quote(WEEK) + '&role=dept_clerk')
        ok(info7.get('children') == [], '⑩ dh 文书视角（D2 兼任）children=[]（同岗位自我排除）', info7.get('children'))
        st, info8 = req(tk['n1'], '/api/weekly/info?week=' + urllib.parse.quote(WEEK) + '&role=dept_clerk')
        ok(info8.get('children') == [], '⑪ n1 文书视角（D3 兼任）children=[]（同岗位自我排除）', info8.get('children'))
        # ⑫ 无部门长部门（D2/D3）的文书件上推中心文书：n1/dh 以文书身份提交 → cc 视角含二者；dh 自审被拒（边=cc）
        st, b = req(tk['n1'], '/api/weekly/submit?role=dept_clerk', 'POST', {'week': WEEK, 'content': ROW, 'extras': ''})
        ok(st == 200, '⑫ n1 以 D3 文书身份提交（边=中心文书）', b)
        st, b = req(tk['dh'], '/api/weekly/submit?role=dept_clerk', 'POST', {'week': WEEK, 'content': ROW, 'extras': ''})
        ok(st == 200, '⑫ dh 以 D2 文书身份提交（边=中心文书）', b)
        st, info9 = req(tk['cc'], '/api/weekly/info?week=' + urllib.parse.quote(WEEK) + '&role=center_clerk')
        accs9 = [(c['account'], c['role_key'], c['status']) for c in (info9.get('children') or [])]
        ok((P + 'n1', 'dept_clerk', 'submitted') in accs9 and (P + 'dh', 'dept_clerk', 'submitted') in accs9,
           '⑫ 中心文书视角含无部门长部门的兼职文书（第三人呈现）', accs9)
        st, b = req(tk['dh'], '/api/weekly/review', 'POST', {'week': WEEK, 'target': P + 'dh', 'action': 'approve', 'role': 'dept_head', 'level': 3})
        ok(st == 403, '⑫ 负向：dh 不可自审 D2 文书件（边=中心文书）', (st, b))
        st, b = req(tk['cc'], '/api/weekly/review', 'POST', {'week': WEEK, 'target': P + 'n1', 'action': 'approve', 'role': 'center_clerk', 'level': 3})
        ok(st == 200, '⑫ 中心文书审核 n1 文书件(level=3)', b)
        # ⑬ 中心文书兼任部门文书：cc 增加 dept_clerk@D4 任命（无部门长 → 审核边=自己-中心文书）
        c = sqlite3.connect(DB, timeout=15)
        c.execute('PRAGMA busy_timeout=15000')
        cc_mid = c.execute('SELECT id FROM team_members WHERE name=?', (P + 'cc',)).fetchone()[0]
        c.execute("INSERT INTO org_appointments(node_id,member_id,role_key,is_primary,created_at) VALUES(?,?,?,1,datetime('now'))", (d4, cc_mid, 'dept_clerk'))
        c.commit()
        c.close()
        st, b = req(tk['cc'], '/api/weekly/submit?role=dept_clerk', 'POST', {'week': WEEK, 'content': ROW, 'extras': ''})
        ok(st == 200, '⑬ cc 以 D4 文书身份提交（兼任）', b)
        st, infoa = req(tk['cc'], '/api/weekly/info?week=' + urllib.parse.quote(WEEK) + '&role=dept_clerk')
        ok(infoa.get('my') and infoa['my']['level'] == 3 and infoa['my']['status'] == 'submitted',
           '⑬ cc 文书视角 my=D4 文书件(submitted)', infoa.get('my'))
        st, infob = req(tk['cc'], '/api/weekly/info?week=' + urllib.parse.quote(WEEK) + '&role=center_clerk')
        ccs = [c for c in (infob.get('children') or []) if c['account'] == P + 'cc' and c['role_key'] == 'dept_clerk']
        ok(ccs and ccs[0]['status'] == 'submitted', '⑬ 中心文书视角含自己-D4文书（第三人呈现）', infob.get('children'))
        st, b = req(tk['cc'], '/api/weekly/review', 'POST', {'week': WEEK, 'target': P + 'cc', 'action': 'approve', 'role': 'center_clerk', 'level': 3})
        ok(st == 200, '⑬ cc 中心文书视角审核自己 D4 文书件(level=3)', b)
        # ⑭ 组员兼任另一中心文书：n2=组员@G1 + 中心文书@C2（独立中心）——两视角数据互不混
        st, info10 = req(tk['n2'], '/api/weekly/info?week=' + urllib.parse.quote(WEEK) + '&role=center_clerk')
        ok(info10.get('children') == [], '⑭ n2 中心文书视角（C2 无部门）children=[]', info10.get('children'))
        st, info11 = req(tk['n2'], '/api/weekly/info?week=' + urllib.parse.quote(WEEK) + '&role=member')
        ok(info11.get('children') == [] and (info11.get('my') is None or info11['my']['level'] == 1),
           '⑭ n2 组员视角无下级、my 为组员层', info11.get('my'))
    finally:
        cleanup()
    print('结果: PASS=%d/%d' % (sum(_results), len(_results)))
    sys.exit(0 if all(_results) else 1)


if __name__ == '__main__':
    main()
