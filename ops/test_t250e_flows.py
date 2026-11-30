# -*- coding: utf-8 -*-
"""T-250e 周报提交/审核/反审核/通知跳转 状态机实测。
① 下级 submitted（未审核）→ 可保存修改覆盖 + 重新提交（resubmitted=True，内容覆盖，通知"重新提交了"）
② 上级审核通过（reviewed）→ 下级再提交/保存 409「已审核，请联系上级反审核打回」
③ 上级反审核（unreview）→ 打回 draft + weekly_unreview 通知 → 下级可再次提交
④ 驳回（reject）路径回归
⑤ 越权：非审核人 review/unreview 均 403；消息 card_id=week（通知跳转数据）
夹具 __t250e_ 前缀 + 清理。从项目根运行。"""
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
P = '__t250e_'
DB = os.path.abspath(os.path.join(os.path.dirname(__file__), '..', 'src', 'app.db'))
PAT = P.replace('_', '~_') + '%'
WEEK = '%d年第%d周' % date.today().isocalendar()[:2]

_results = []


def ok(cond, label, detail=''):
    _results.append(bool(cond))
    print(('PASS ' if cond else 'FAIL ') + label + ((' | ' + str(detail)[:150]) if detail else ''))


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
        ("DELETE FROM weekly_report_reminds WHERE target LIKE ? ESCAPE '~'", (PAT,)),
        ("DELETE FROM messages WHERE receiver LIKE ? ESCAPE '~'", (PAT,)),
        ("DELETE FROM messages WHERE sender LIKE ? ESCAPE '~'", (PAT,)),
        ("DELETE FROM org_appointments WHERE member_id IN (SELECT id FROM team_members WHERE name LIKE ? ESCAPE '~')", (PAT,)),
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
    users = {}
    for u in ('m1', 'l1', 'dh'):
        c.execute("INSERT INTO users(username,password_hash,role,active_seq) VALUES(?,'x','editor',1)", (P + u,))
        c.execute("INSERT INTO team_members(name,account,created_at,status) VALUES(?,?,datetime('now'),'active')", (P + u, P + u))
        users[u] = P + u
    mid = {u: c.execute('SELECT id FROM team_members WHERE name=?', (P + u,)).fetchone()[0] for u in users}
    cid = c.execute("INSERT INTO org_nodes(name,node_type,parent_id,sort) VALUES(?,'center',0,995)", (P + 'C',)).lastrowid
    did = c.execute("INSERT INTO org_nodes(name,node_type,parent_id,sort) VALUES(?,'dept',?,996)", (P + 'D', cid)).lastrowid
    gid = c.execute("INSERT INTO org_nodes(name,node_type,parent_id,sort) VALUES(?,'group',?,997)", (P + 'G', did)).lastrowid
    for rk, u, nid in (('group_leader', 'l1', gid), ('member', 'm1', gid), ('dept_head', 'dh', did),
                       ('gm', 'dh', cid)):
        c.execute("INSERT INTO org_appointments(node_id,member_id,role_key,is_primary,created_at) VALUES(?,?,?,1,datetime('now'))",
                  (nid, mid[u], rk))
    c.commit()
    c.close()
    tk = {u: make_token(P + u) for u in users}

    # ① 首次提交 → 重新提交覆盖
    st, b = req(tk['m1'], '/api/weekly/submit', 'POST', {'week': WEEK, 'content': [{'category': '年度重点工作', 'board': 'B', 'item': '原始事项', 'progress': '原始进展'}], 'extras': 'v1'})
    ok(st == 200 and b.get('status') == 'submitted' and not b.get('resubmitted'), '① 首次提交', b)
    st, b = req(tk['m1'], '/api/weekly/submit', 'POST', {'week': WEEK, 'content': [{'category': '年度重点工作', 'board': 'B', 'item': '修改后事项', 'progress': '覆盖后进展'}], 'extras': 'v2'})
    ok(st == 200 and b.get('resubmitted') is True, '① 上级未审核 → 重新提交 200/覆盖', b)
    st, b = req(tk['l1'], '/api/weekly/view?week=' + urllib.request.quote(WEEK) + '&target=' + urllib.request.quote(P + 'm1'))
    ok(st == 200 and b['items'] and b['items'][0]['item'] == '修改后事项' and b['report']['extras'] == 'v2',
       '① 重新提交后内容已覆盖', b.get('items'))
    msg = db_read("SELECT card_id, kind, content FROM messages WHERE receiver=? AND kind='weekly_submit'", (P + 'l1',))
    ok(len(msg) == 2 and all(m['card_id'] == WEEK for m in msg) and '重新提交' in msg[-1]['content'],
       '① 通知 2 条且 card_id=周数（跳转数据）+ 重提话术', msg[-1] if msg else None)

    # ② 审核通过 → 下级被锁
    st, b = req(tk['l1'], '/api/weekly/review', 'POST', {'week': WEEK, 'target': P + 'm1', 'action': 'approve'})
    ok(st == 200 and b.get('status') == 'reviewed', '② 审核通过', b)
    st, b = req(tk['m1'], '/api/weekly/submit', 'POST', {'week': WEEK, 'content': [{'category': '年度重点工作', 'board': 'B', 'item': 'I', 'progress': 'P'}], 'extras': ''})
    ok(st == 409 and '反审核' in str(b), '② reviewed 态下级再提交 409（提示反审核）', b)
    st, b = req(tk['m1'], '/api/weekly/save', 'POST', {'week': WEEK, 'content': [{'category': '年度重点工作', 'board': 'B', 'item': 'I', 'progress': 'P'}], 'extras': ''})
    # T-263：普通保存恒生成新草稿（正式件 reviewed 不可被保存覆盖，历史里仍 reviewed）
    ok(st == 200 and b.get('status') == 'draft', '② reviewed 态普通保存=新建草稿（正式件不受影响）', b)

    # ③ 反审核打回 → 下级可再次提交
    st, b = req(tk['l1'], '/api/weekly/review', 'POST', {'week': WEEK, 'target': P + 'm1', 'action': 'unreview', 'comment': '数字有误，请核对'})
    ok(st == 200 and b.get('status') == 'rejected', '③ 反审核 → 打回 rejected（T-263）', b)
    unv = db_read("SELECT kind, card_id, content FROM messages WHERE receiver=? AND kind='weekly_unreview'", (P + 'm1',))
    ok(unv and unv[0]['card_id'] == WEEK and '反审核' in unv[0]['content'], '③ 反审核通知（带周数）', unv)
    st, b = req(tk['m1'], '/api/weekly/submit', 'POST', {'week': WEEK, 'content': [{'category': '年度重点工作', 'board': 'B', 'item': 'I', 'progress': 'P'}], 'extras': 'v3'})
    ok(st == 200 and b.get('status') == 'submitted', '③ 打回后下级可再次提交', b)

    # ④ 驳回路径回归
    st, b = req(tk['l1'], '/api/weekly/review', 'POST', {'week': WEEK, 'target': P + 'm1', 'action': 'reject', 'comment': '重填'})
    ok(st == 200 and b.get('status') == 'rejected', '④ 驳回 → rejected（T-263）', b)
    st, b = req(tk['m1'], '/api/weekly/submit', 'POST', {'week': WEEK, 'content': [{'category': '年度重点工作', 'board': 'B', 'item': 'I', 'progress': 'P'}], 'extras': ''})
    ok(st == 200, '④ 打回后重新提交', b)

    # ⑤ 越权拦截 + 反审核闭环（⑤ 起点：m1 已重新提交 → submitted）
    st, b = req(tk['dh'], '/api/weekly/review', 'POST', {'week': WEEK, 'target': P + 'm1', 'action': 'approve'})
    ok(st == 403, '⑤ 非审核人 approve 403', b)
    st, b = req(tk['dh'], '/api/weekly/review', 'POST', {'week': WEEK, 'target': P + 'm1', 'action': 'unreview'})
    ok(st == 403, '⑤ 非审核人 unreview 403', b)
    st, b = req(tk['l1'], '/api/weekly/review', 'POST', {'week': WEEK, 'target': P + 'm1', 'action': 'approve'})
    ok(st == 200 and b.get('status') == 'reviewed', '⑤ 审核人 approve → reviewed', b)
    st, b = req(tk['l1'], '/api/weekly/review', 'POST', {'week': WEEK, 'target': P + 'm1', 'action': 'unreview', 'comment': '核对后重提'})
    ok(st == 200 and b.get('status') == 'rejected', '⑤ 反审核 → 打回 rejected（下级可再提交）', b)
    st, b = req(tk['l1'], '/api/weekly/review', 'POST', {'week': WEEK, 'target': P + 'm1', 'action': 'approve'})
    ok(st == 409, '⑤ 下级处于 rejected（未提交）时上级审核推进 409', b)
    st, b = req(tk['l1'], '/api/weekly/review', 'POST', {'week': WEEK, 'target': P + 'm1', 'action': 'unreview'})
    ok(st == 409, '⑤ rejected 件误用 unreview 409（提示语区分）', b)

    n_pass = sum(1 for x in _results if x)
    print('结果: PASS=%d/%d' % (n_pass, len(_results)))
    cleanup()
    print('清理完成')


if __name__ == '__main__':
    try:
        main()
    finally:
        cleanup()
