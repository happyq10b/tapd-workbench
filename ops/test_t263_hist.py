# -*- coding: utf-8 -*-
"""T-263 历史周报调整 实测：
① 同周多草稿（草稿1/草稿2 并存，title 命名）
② 草稿提交转正（title→周名，同层级正式件覆盖内容；其余草稿保留）
③ 打回/反审核 → rejected；打回行可定向编辑保存、再提交转正
④ 提交链路解锁门槛保持（下级未提交 409）
⑤ 历史角色隔离：own 按当前角色过滤；children 仅下级正式件（草稿不可见）
⑥ 一键归档：仅中心文书；归档周 save/submit/review/remind/admin 删除 全 409；全周行状态 archived
⑦ 草稿删除：本人 draft 200；正式件 409；他人 403
夹具 __t263_ 前缀 + try/finally 清理。运行约定：从项目根运行。
"""
import json
import os
import sqlite3
import sys
import urllib.error
import urllib.request
from datetime import date, timedelta

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), '..', 'src')))
os.environ.setdefault('APP_SECRET', 'local-dev-secret-not-for-production')
from app.app import make_token  # noqa: E402

BASE = 'http://127.0.0.1:8100'
P = '__t263_'
DB = os.path.abspath(os.path.join(os.path.dirname(__file__), '..', 'src', 'app.db'))
PAT = P.replace('_', '~_') + '%'
WEEK = '%d年第%d周' % date.today().isocalendar()[:2]
WEEK2 = '2020年第2周'   # 归档测试专用固定过去周——严禁用相对今天推算（2026-11-30 撞真实第48周误伤事故）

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


def db_exec(sql, args=()):
    c = sqlite3.connect(DB, timeout=15)
    c.execute('PRAGMA busy_timeout=15000')
    c.execute(sql, args)
    c.commit()
    c.close()


def cleanup():
    c = sqlite3.connect(DB, timeout=15)
    c.execute('PRAGMA busy_timeout=15000')
    for q, a in [
        ("DELETE FROM weekly_report_items WHERE report_id IN (SELECT id FROM weekly_reports WHERE username LIKE ? ESCAPE '~')", (PAT,)),
        ("DELETE FROM weekly_report_flows WHERE report_id IN (SELECT id FROM weekly_reports WHERE username LIKE ? ESCAPE '~')", (PAT,)),
        ("DELETE FROM weekly_reports WHERE username LIKE ? ESCAPE '~'", (PAT,)),
        ("DELETE FROM weekly_archive WHERE archived_by LIKE ? ESCAPE '~'", (PAT,)),
        ("DELETE FROM weekly_archive WHERE week LIKE ? ESCAPE '~'", ('%~_t263%',)),
        ("DELETE FROM weekly_report_reminds WHERE target LIKE ? ESCAPE '~'", (PAT,)),
        ("DELETE FROM messages WHERE receiver LIKE ? ESCAPE '~'", (PAT,)),
        ("DELETE FROM audit_logs WHERE detail LIKE ? ESCAPE '~'", ('%~_t263_%',)),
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
    for u in ('x', 'y', 'm1', 'm2', 'cc'):
        c.execute("INSERT INTO users(username,password_hash,role,active_seq) VALUES(?,'x','editor',1)", (P + u,))
        c.execute("INSERT INTO team_members(name,account,created_at,status) VALUES(?,?,datetime('now'),'active')", (P + u, P + u))
    mid = {u: c.execute('SELECT id FROM team_members WHERE name=?', (P + u,)).fetchone()[0] for u in ('x', 'y', 'm1', 'm2', 'cc')}
    cid = c.execute("INSERT INTO org_nodes(name,node_type,parent_id,sort) VALUES(?,'center',0,993)", (P + 'C',)).lastrowid
    did = c.execute("INSERT INTO org_nodes(name,node_type,parent_id,sort) VALUES(?,'dept',?,994)", (P + 'D', cid)).lastrowid
    g1 = c.execute("INSERT INTO org_nodes(name,node_type,parent_id,sort) VALUES(?,'group',?,995)", (P + 'G1', did)).lastrowid
    g2 = c.execute("INSERT INTO org_nodes(name,node_type,parent_id,sort) VALUES(?,'group',?,996)", (P + 'G2', did)).lastrowid
    for rk, u, nid in [('dept_clerk', 'x', did), ('group_leader', 'x', g1), ('member', 'm1', g1),
                       ('group_leader', 'y', g2), ('member', 'm2', g2), ('center_clerk', 'cc', cid)]:
        c.execute("INSERT INTO org_appointments(node_id,member_id,role_key,is_primary,created_at) VALUES(?,?,?,1,datetime('now'))",
                  (nid, mid[u], rk))
    c.commit()
    c.close()

    tk = {u: make_token(P + u) for u in ('x', 'y', 'm1', 'm2', 'cc')}
    tk_adm = make_token('admin')
    qx = urllib.request.quote

    # ① 同周多草稿
    st, b = req(tk['m1'], '/api/weekly/save', 'POST', {'week': WEEK, 'content': [{'category': '年度重点工作', 'board': 'B', 'item': '行1', 'progress': 'P1', 'src_card': 'TCARD'}], 'extras': 'e1'})
    ok(st == 200 and b.get('title') == WEEK + '-草稿1', '① 新建草稿命名 草稿1', b)
    rid_d1 = b.get('report_id', 0)
    st, b = req(tk['m1'], '/api/weekly/save', 'POST', {'week': WEEK, 'content': [{'category': '年度重点工作', 'board': 'B', 'item': '行2', 'progress': 'P2', 'src_card': 'TCARD'}], 'extras': 'e2'})
    ok(st == 200 and b.get('title') == WEEK + '-草稿2', '① 第二份草稿 草稿2 并存', b)
    rid_d2 = b.get('report_id', 0)
    drafts = db_read("SELECT id,title,status FROM weekly_reports WHERE week=? AND username=? ORDER BY id", (WEEK, P + 'm1'))
    ok(len(drafts) == 2, '① 同周两份草稿并存', drafts)

    # ② 草稿提交转正（草稿2 → 正式件；草稿1 保留）
    st, b = req(tk['m1'], '/api/weekly/submit', 'POST', {'week': WEEK, 'content': [{'category': '年度重点工作', 'board': 'B', 'item': 'I', 'progress': 'P', 'src_card': 'TCARD'}], 'extras': '', 'report_id': rid_d2})
    ok(st == 200 and b.get('status') == 'submitted', '② 草稿提交 200/submitted', b)
    rows = db_read("SELECT id,title,status FROM weekly_reports WHERE week=? AND username=? ORDER BY id", (WEEK, P + 'm1'))
    ok(len(rows) == 2 and rows[0]['title'] == WEEK + '-草稿1' and rows[0]['status'] == 'draft'
       and rows[1]['id'] == rid_d2 and rows[1]['title'] == WEEK and rows[1]['status'] == 'submitted',
       '② 草稿2 转正为周名、草稿1 保留', rows)

    # ③ 链路：m1 的审核人=x(组长)；x as 组长 提交（解锁已满足）；驳回 m1 → rejected
    st, b = req(tk['x'], '/api/weekly/submit?role=group_leader', 'POST', {'week': WEEK, 'content': [{'category': '年度重点工作', 'board': 'B', 'item': 'I', 'progress': 'P', 'src_card': 'TCARD'}], 'extras': ''})
    ok(st == 200, '③ x(组长) 提交（下级 m1 已提交解锁）', b)
    st, b = req(tk['x'], '/api/weekly/review', 'POST', {'week': WEEK, 'target': P + 'm1', 'action': 'reject', 'comment': '重写'})
    ok(st == 200 and b.get('status') == 'rejected', '③ 驳回 → rejected(打回)', b)
    # 打回行定向编辑保存（仍 rejected）→ 再提交转正
    rej_row = db_read("SELECT id FROM weekly_reports WHERE week=? AND username=? AND status='rejected'", (WEEK, P + 'm1'))
    ok(rej_row, '③ 打回行存在', rej_row)
    st, b = req(tk['m1'], '/api/weekly/save', 'POST', {'week': WEEK, 'content': [{'category': '年度重点工作', 'board': 'B', 'item': '改后行', 'progress': 'P*', 'src_card': 'TCARD'}], 'extras': 'e*', 'report_id': rej_row[0]['id']})
    ok(st == 200 and b.get('status') == 'rejected', '③ 打回行定向保存保持 rejected', b)
    st, b = req(tk['m1'], '/api/weekly/submit', 'POST', {'week': WEEK, 'content': [{'category': '年度重点工作', 'board': 'B', 'item': 'I', 'progress': 'P', 'src_card': 'TCARD'}], 'extras': '', 'report_id': rej_row[0]['id']})
    ok(st == 200 and b.get('status') == 'submitted', '③ 打回行再提交转正', b)

    # ④ 反审核：T-267i38 口径——下级未提交不拦截上级提交（组长可先提，m2 后续补交）；m2 提交后 y 重提；x(文书) 审核 → 反审核 → rejected
    st, b = req(tk['y'], '/api/weekly/submit', 'POST', {'week': WEEK, 'content': [{'category': '年度重点工作', 'board': 'B', 'item': 'I', 'progress': 'P', 'src_card': 'TCARD'}], 'extras': ''})
    ok(st == 200 and b.get('ok') and b.get('pend'), '④ 组长提交：组员未提交不拦截（响应附 pend 名单）', b)
    st, b = req(tk['m2'], '/api/weekly/submit', 'POST', {'week': WEEK, 'content': [{'category': '年度重点工作', 'board': 'B', 'item': 'I', 'progress': 'P', 'src_card': 'TCARD'}], 'extras': ''})
    ok(st == 200, '④ m2 提交', b)
    st, b = req(tk['y'], '/api/weekly/submit', 'POST', {'week': WEEK, 'content': [{'category': '年度重点工作', 'board': 'B', 'item': 'I', 'progress': 'P', 'src_card': 'TCARD'}], 'extras': ''})
    ok(st == 200, '④ y 提交 200', b)
    st, b = req(tk['x'], '/api/weekly/review', 'POST', {'week': WEEK, 'target': P + 'y', 'action': 'approve'})
    ok(st == 200 and b.get('status') == 'reviewed', '④ x(文书) 审核 y → reviewed', b)
    st, b = req(tk['x'], '/api/weekly/review', 'POST', {'week': WEEK, 'target': P + 'y', 'action': 'unreview'})
    ok(st == 200 and b.get('status') == 'rejected', '④ 反审核 → rejected(打回)', b)

    # ⑤ 历史角色隔离：x 有 组长+文书 双角色（先造 x 的文书级正式件：y 重提→x 审→x 以文书身份提交）
    st, b = req(tk['y'], '/api/weekly/submit', 'POST', {'week': WEEK, 'content': [{'category': '年度重点工作', 'board': 'B', 'item': 'I', 'progress': 'P', 'src_card': 'TCARD'}], 'extras': '', 'report_id': db_read("SELECT id FROM weekly_reports WHERE week=? AND username=? AND status='rejected'", (WEEK, P + 'y'))[0]['id']})
    ok(st == 200, '⑤ y 打回件重提', b)
    st, b = req(tk['x'], '/api/weekly/review', 'POST', {'week': WEEK, 'target': P + 'y', 'action': 'approve'})
    ok(st == 200, '⑤ x(文书) 审核 y 通过', b)
    st, b = req(tk['x'], '/api/weekly/submit?role=dept_clerk', 'POST', {'week': WEEK, 'content': [{'category': '年度重点工作', 'board': 'B', 'item': 'I', 'progress': 'P', 'src_card': 'TCARD'}], 'extras': ''})
    ok(st == 200, '⑤ x(文书) 提交（下级 y 已审核解锁）', b)
    st, h = req(tk['x'], '/api/weekly/history?role=dept_clerk')
    ok(st == 200 and h.get('ctx', {}).get('role_key') == 'dept_clerk', '⑤ history ctx=文书视角', h.get('ctx', {}).get('role_key'))
    own_rks = {r['role_key'] for r in h.get('own', [])}
    ok(own_rks == {'dept_clerk'} and len(h.get('own', [])) > 0, '⑤ own 仅文书角色行（组长行隔离）', own_rks)
    child_keys = {(r['username'], r['status']) for r in h.get('children', [])}
    ok((P + 'y', 'reviewed') in child_keys and not any(r['status'] in ('draft',) for r in h.get('children', [])),
       '⑤ children=下级正式/打回件（无草稿）', child_keys)
    st, h2 = req(tk['x'], '/api/weekly/history?role=group_leader')
    own2 = {r['role_key'] for r in h2.get('own', [])}
    ok(own2 == {'group_leader'} and h2.get('ctx', {}).get('role_key') == 'group_leader', '⑤ 切组长视角 own 隔离', own2)

    # ⑤-2 行内容读取：本人草稿 items / 打回行留痕
    st, it = req(tk['m1'], '/api/weekly/items?report_id=%d' % rid_d1)
    ok(st == 200 and it.get('report', {}).get('title') == WEEK + '-草稿1' and len(it.get('items', [])) == 1,
       '⑤-2 本人草稿按 id 读取（回填源）', it.get('report', {}).get('title'))
    st, it2 = req(tk['x'], '/api/weekly/items?report_id=%d' % rid_d1)
    ok(st == 403, '⑤-2 他人草稿 403', st)

    # ⑥ 一键归档（WEEK2=无真实数据的过去周，严禁与真实周撞周——2026-11-30 误伤事故教训）：
    #    非文书 403；文书归档 → 正式件转 archived、草稿保持 draft（T-263b 语义）+ 全链路 409
    st, b = req(tk['m1'], '/api/weekly/save', 'POST', {'week': WEEK2, 'content': [{'category': '年度重点工作', 'board': 'B', 'item': 'I', 'progress': 'P', 'src_card': 'TCARD'}], 'extras': ''})
    ok(st == 200, '⑥ WEEK2 造草稿', b)
    rid_w2 = b.get('report_id', 0)
    st, b = req(tk['m1'], '/api/weekly/submit', 'POST', {'week': WEEK2, 'content': [{'category': '年度重点工作', 'board': 'B', 'item': 'I', 'progress': 'P', 'src_card': 'TCARD'}], 'extras': '', 'report_id': rid_w2})
    ok(st == 200, '⑥ WEEK2 草稿转正（供归档测试）', b)
    rid_off2 = b.get('report_id', 0)
    st, b = req(tk['m1'], '/api/weekly/save', 'POST', {'week': WEEK2, 'content': [{'category': '年度重点工作', 'board': 'B', 'item': 'I', 'progress': 'P', 'src_card': 'TCARD'}], 'extras': ''})
    rid_d2b = b.get('report_id', 0)
    ok(st == 200, '⑥ WEEK2 再存一份草稿（应保持 draft）', b)
    st, b = req(tk['m1'], '/api/weekly/archive', 'POST', {'week': WEEK2})
    ok(st == 403, '⑥ 组员归档 403', st)
    st, b = req(tk['cc'], '/api/weekly/archive', 'POST', {'week': WEEK2, 'role': 'center_clerk'})
    ok(st == 200 and b.get('ok'), '⑥ 中心文书归档 200', b)
    rows = {r['id']: r['status'] for r in db_read("SELECT id,status FROM weekly_reports WHERE week=? AND username=?", (WEEK2, P + 'm1'))}
    ok(rows.get(rid_off2) == 'archived', '⑥ 归档周正式件 → archived', rows)
    ok(rows.get(rid_d2b) == 'draft', '⑥ 归档周草稿保持 draft（不虚假归档）', rows)
    st, b = req(tk['m1'], '/api/weekly/save', 'POST', {'week': WEEK2, 'content': [{'category': '年度重点工作', 'board': 'B', 'item': 'I', 'progress': 'P', 'src_card': 'TCARD'}], 'extras': '', 'report_id': rid_w2})
    ok(st == 409, '⑥ 归档周保存 409', st)
    st, b = req(tk['m1'], '/api/weekly/submit', 'POST', {'week': WEEK2, 'content': [{'category': '年度重点工作', 'board': 'B', 'item': 'I', 'progress': 'P', 'src_card': 'TCARD'}], 'extras': ''})
    ok(st == 409, '⑥ 归档周提交 409', st)
    st, b = req(tk['cc'], '/api/weekly/archive', 'POST', {'week': WEEK2, 'role': 'center_clerk'})
    ok(st == 409, '⑥ 重复归档 409', st)
    st, b = req(tk_adm, '/api/weekly/history/delete', 'POST', {'report_id': rid_w2})
    ok(st == 409, '⑥ 归档周 admin 删除 409', st)
    st, b = req(tk['m1'], '/api/weekly/draft/delete', 'POST', {'report_id': rid_w2})
    ok(st == 409, '⑥ 归档周草稿删除 409', st)
    st, b = req(tk['y'], '/api/weekly/remind', 'POST', {'week': WEEK2, 'targets': [P + 'm2']})
    ok(st == 409, '⑥ 归档周催促 409', st)

    # ⑦ 草稿删除（非归档周）：本人草稿 200；他人 403；正式件 409
    st, b = req(tk['m1'], '/api/weekly/save', 'POST', {'week': WEEK, 'content': [{'category': '年度重点工作', 'board': 'B', 'item': 'I', 'progress': 'P', 'src_card': 'TCARD'}], 'extras': ''})
    rid_tmp = b.get('report_id', 0)
    ok(st == 200 and b.get('title') == WEEK + '-草稿2', '⑦ 再建草稿（草稿2 复用编号）', b)
    st, b = req(tk['x'], '/api/weekly/draft/delete', 'POST', {'report_id': rid_tmp})
    ok(st == 403, '⑦ 他人删草稿 403', st)
    off_row = db_read("SELECT id FROM weekly_reports WHERE week=? AND username=? AND status='submitted'", (WEEK, P + 'm1'))
    st, b = req(tk['m1'], '/api/weekly/draft/delete', 'POST', {'report_id': off_row[0]['id']})
    ok(st == 409, '⑦ 正式件删除 409', st)
    st, b = req(tk['m1'], '/api/weekly/draft/delete', 'POST', {'report_id': rid_tmp})
    ok(st == 200, '⑦ 本人草稿删除 200', b)

    n_pass = sum(1 for x in _results if x)
    print('结果: PASS=%d/%d' % (n_pass, len(_results)))
    cleanup()
    print('清理完成')


if __name__ == '__main__':
    try:
        main()
    finally:
        cleanup()
