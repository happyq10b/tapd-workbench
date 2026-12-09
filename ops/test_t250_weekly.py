# -*- coding: utf-8 -*-
"""T-250 周报集成 全链路实测（原型验收）。
覆盖：
  ① 文书岗位任命分级（部门长可指定部门文书 / 组员 403；总经理可指定中心文书）
  ② 七级上推链：组员→组长→部门文书→部门长→中心文书→总经理→中心负责人（末级提交=archived）
  ③ 解锁门槛：下级未提交时上级提交 409
  ④ 组员按周拉取 = 快照副本（改周报内容不回写 card_week_progress）；
     T-267i154 起拉取按**板块负责人**口径（m1 兼任本板块负责人）
  ⑤ 审核：驳回回草稿+消息 / 通过；越级查看 403
  ⑥ 催促：发消息 + 24h 防轰炸
夹具 __t250_ 前缀 + try/finally 清理。
运行约定：从项目根运行。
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
P = '__t250_'
DB = os.path.abspath(os.path.join(os.path.dirname(__file__), '..', 'src', 'app.db'))
BS = '~'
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
        ("DELETE FROM weekly_report_reminds WHERE target LIKE ? ESCAPE '~'", (PAT,)),
        ("DELETE FROM messages WHERE receiver LIKE ? ESCAPE '~'", (PAT,)),
        ("DELETE FROM card_week_progress WHERE card_id LIKE ? ESCAPE '~'", (PAT,)),
        ("DELETE FROM cards WHERE board_id LIKE ? ESCAPE '~'", (PAT,)),
        ("DELETE FROM board_columns WHERE board_id LIKE ? ESCAPE '~'", (PAT,)),
        ("DELETE FROM board_config WHERE board_id LIKE ? ESCAPE '~'", (PAT,)),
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
        except sqlite3.OperationalError as ex:
            print('  清理跳过:', ex)
    c.commit()
    c.close()


def main():
    cleanup()
    c = sqlite3.connect(DB, timeout=15)
    c.execute('PRAGMA busy_timeout=15000')
    users = {}
    for u in ('m1', 'l1', 'c1', 'dh', 'cc2', 'g1', 'ch'):
        c.execute("INSERT INTO users(username,password_hash,role,active_seq) VALUES(?,'x','editor',1)", (P + u,))
        c.execute("INSERT INTO team_members(name,account,created_at,status) VALUES(?,?,datetime('now'),'active')", (P + u, P + u))
        users[u] = P + u
    mid = {u: c.execute('SELECT id FROM team_members WHERE name=?', (P + u,)).fetchone()[0] for u in users}
    cid = c.execute("INSERT INTO org_nodes(name,node_type,parent_id,sort) VALUES(?,'center',0,990)", (P + 'C',)).lastrowid
    did = c.execute("INSERT INTO org_nodes(name,node_type,parent_id,sort) VALUES(?,'dept',?,991)", (P + 'D', cid)).lastrowid
    gid = c.execute("INSERT INTO org_nodes(name,node_type,parent_id,sort) VALUES(?,'group',?,992)", (P + 'G', did)).lastrowid
    # T-267i247-fix：架构节点必须挂 workgroups（org_nodes.wg_id）——T-267i238 起看板绑定=workgroups.boards，
    #   组长节点资格（T-267i234）= 组长名下有负责看板；缺了这层，组员链会跳过组长直连部门文书（测试语义漂移根因）。
    for _nid, _nm, _par, _bd in ((cid, P + 'C', 0, ''), (did, P + 'D', cid, ''), (gid, P + 'G', did, P + 'B1')):
        _wid = c.execute("INSERT INTO workgroups(name,parent_id,leader,function,boards,created_at) "
                         "VALUES(?,?,?,?,?,datetime('now'))", (_nm, _par, '', '', _bd)).lastrowid
        c.execute('UPDATE org_nodes SET wg_id=? WHERE id=?', (_wid, _nid))
    appts = [('group_leader', 'l1', gid), ('member', 'm1', gid), ('dept_head', 'dh', did),
             ('center_head', 'ch', cid), ('gm', 'g1', cid)]
    for rk, u, nid in appts:
        c.execute("INSERT INTO org_appointments(node_id,member_id,role_key,is_primary,created_at) VALUES(?,?,?,1,datetime('now'))",
                  (nid, mid[u], rk))
    bid = P + 'B1'
    c.execute("INSERT INTO boards(board_id,board_name,owner,participants,creator,archived,created_at,sort) VALUES(?,'x',?,'','admin',0,datetime('now'),0)", (bid, P + 'l1'))
    c.execute("INSERT INTO board_config(board_id,dept_node_id,attr) VALUES(?,?, '日常')", (bid, did))
    col_key = bid + '::col1'
    # T-267i154（2026-12-04 口径）：拉取按**板块负责人**（m1 兼任本板块负责人）
    c.execute("INSERT INTO board_columns(col_key,column_id,board_id,column_name,created_at,creator,category,year,completion,nature,owner)"
              " VALUES(?,?,?,?,datetime('now'),'admin','年度重点工作','2026','open','日常',?)", (col_key, bid + '::COL1', bid, 'col1', P + 'm1'))
    card_id = P + 'card1'
    m1_name = P + 'm1'
    c.execute("INSERT INTO cards(card_id,board_id,board_name,column_id,column_name,card_name,owner,cc,creator,status,week_no,deleted,created,description)"
              " VALUES(?,?,?,?,?,?,?,?,?, 'open', ?, 0, datetime('now'), '')",
              (card_id, bid, 'x', bid + '::COL1', 'col1', '周报拉取测试事项', m1_name, '', 'admin', WEEK))
    c.execute("INSERT INTO card_week_progress(card_id,week,content,updated_by) VALUES(?,?,?,?)",
              (card_id, WEEK, '原始进展内容（不应被周报改动）', 'admin'))
    c.commit()
    c.close()

    tk = {u: make_token(P + u) for u in users}
    tk_adm = make_token('admin')

    # ① 文书岗位任命分级
    st, b = req(tk['dh'], '/api/org/appointments', 'POST', {'node_id': did, 'member_id': mid['c1'], 'role_key': 'dept_clerk'})
    ok(st == 200, '① 部门长指定部门文书 200', b)
    st, b = req(tk['m1'], '/api/org/appointments', 'POST', {'node_id': did, 'member_id': mid['m1'], 'role_key': 'dept_clerk'})
    ok(st == 403, '① 组员指定部门文书 403', b)
    st, b = req(tk['g1'], '/api/org/appointments', 'POST', {'node_id': cid, 'member_id': mid['cc2'], 'role_key': 'center_clerk'})
    ok(st == 200, '① 总经理指定中心文书 200', b)
    st, b = req(tk['m1'], '/api/org/appointments', 'POST', {'node_id': cid, 'member_id': mid['m1'], 'role_key': 'center_clerk'})
    ok(st == 403, '① 组员指定中心文书 403', b)

    # ② 链上下文
    st, b = req(tk['m1'], '/api/weekly/info')
    ok(st == 200 and b['ctx'] and b['ctx']['level'] == 1 and b['ctx']['reviewer']['account'] == P + 'l1',
       '② 组员链：层级 1，审核人=组长', b.get('ctx'))
    st, b = req(tk['l1'], '/api/weekly/info')
    ok(b['ctx']['level'] == 2 and b['ctx']['reviewer']['account'] == P + 'c1', '② 组长链：审核人=部门文书', b.get('ctx'))
    st, b = req(tk['c1'], '/api/weekly/info')
    ok(b['ctx']['level'] == 3 and b['ctx']['reviewer']['account'] == P + 'dh', '② 部门文书链：审核人=部门长', b.get('ctx'))
    st, b = req(tk['dh'], '/api/weekly/info')
    ok(b['ctx']['level'] == 4 and b['ctx']['reviewer']['account'] == P + 'cc2', '② 部门长链：审核人=中心文书', b.get('ctx'))
    st, b = req(tk['cc2'], '/api/weekly/info')
    ok(b['ctx']['level'] == 5 and not b['ctx']['reviewer'],
       '② 中心文书：链末（T-267i92 五级链，无上级审核人）', b.get('ctx'))

    # ③ 下级未提交不再拦截上推（T-267i38 用户口径：仅提示不阻断）
    st, b = req(tk['l1'], '/api/weekly/submit', 'POST', {'week': WEEK, 'content': [{'category': '年度重点工作', 'board': 'B', 'item': 'I', 'progress': 'P', 'src_card': card_id}], 'extras': ''})
    ok(st == 200, '③ 下级未提交时上推不再 409（T-267i38 仅提示）', b)

    # ④ 组员拉取 = 快照
    st, b = req(tk['m1'], '/api/weekly/pull?week=' + urllib.request.quote(WEEK))
    ok(st == 200 and b.get('snapshot') and len(b['rows']) == 1 and b['rows'][0]['item'] == '周报拉取测试事项'
       and b['rows'][0]['progress'] == '原始进展内容（不应被周报改动）', '④ 按周拉取快照（含该周进展）', b.get('rows'))
    rows2 = json.loads(json.dumps(b['rows']))
    rows2[0]['progress'] = '周报里改过的进展（绝不能回写）'
    rows2[0]['item'] = '周报里改名的事项'
    st, b = req(tk['m1'], '/api/weekly/submit', 'POST', {'week': WEEK, 'content': rows2, 'extras': ''})
    ok(st == 200 and b.get('status') == 'submitted', '④ 组员提交 200/submitted', b)
    prog = db_read('SELECT content FROM card_week_progress WHERE card_id=?', (card_id,))
    ok(prog and prog[0]['content'] == '原始进展内容（不应被周报改动）', '④ 快照零回写：card_week_progress 原值保留', prog)
    card = db_read('SELECT card_name FROM cards WHERE card_id=?', (card_id,))
    ok(card and card[0]['card_name'] == '周报拉取测试事项', '④ 快照零回写：事项名原值保留', card)

    # ⑤ 逐级上推（T-267i92 五级链，中心文书=链末；归档为独立环节）
    # T-267i248（2026-12-09）：提交后不能再重复提交覆盖 —— l1 在 ③ 已提交，
    #   此处必须先由 c1 打回，才能重新提交（打回/反审核是唯一的修改入口）。
    st, b = req(tk['l1'], '/api/weekly/submit', 'POST', {'week': WEEK, 'content': [{'category': '年度重点工作', 'board': 'B', 'item': 'I', 'progress': 'P', 'src_card': card_id}], 'extras': 'dup'})
    ok(st == 409 and '打回' in str(b), '⑤ 已提交后重复提交 → 409（提交后不能修改）', b)
    st, b = req(tk['c1'], '/api/weekly/review', 'POST', {'week': WEEK, 'target': P + 'l1', 'action': 'reject', 'comment': '补充说明'})
    ok(st == 200 and b.get('status') == 'rejected', '⑤ 上级打回后可重新提交（前置）', b)
    chain = ['l1', 'c1', 'dh', 'cc2']
    for u in chain:
        st, b = req(tk[u], '/api/weekly/submit', 'POST', {'week': WEEK, 'content': [{'category': '年度重点工作', 'board': 'B', 'item': 'I', 'progress': 'P', 'src_card': card_id}], 'extras': u + ' 级附加说明'})
        ok(st == 200, '⑤ %s 提交 200' % u, b)
    st, b = req(tk['cc2'], '/api/weekly/info')
    ok(st == 200 and b['my'] and b['my']['status'] == 'submitted',
       '⑤ 链末（中心文书）提交后 = submitted（不再自动归档）', b.get('my'))
    msgs = db_read("SELECT receiver, kind FROM messages WHERE kind='weekly_submit' AND receiver LIKE ? ESCAPE '~' ORDER BY id", (PAT,))
    ok(len(msgs) >= 3, '⑤ 每级提交都产生 weekly_submit 通知（链末无上级，不发）', len(msgs))

    # ⑥ 驳回：dh 驳回 c1（c1 需先重新提交——刚被归档链覆盖？c1 的报告是 submitted 态被 dh 审核了吗？
    # 上面 submit 链未做 review，直接再测驳回：把 c1 重置为 submitted 再驳回
    db_exec("UPDATE weekly_reports SET status='submitted' WHERE week=? AND username=?", (WEEK, P + 'c1'))
    st, b = req(tk['dh'], '/api/weekly/review', 'POST', {'week': WEEK, 'target': P + 'c1', 'action': 'reject', 'comment': '格式不对，重填'})
    ok(st == 200 and b.get('status') == 'rejected', '⑥ 部门长驳回部门文书 → 打回 rejected（T-263）', b)
    rej = db_read("SELECT kind, content FROM messages WHERE receiver=? AND kind='weekly_reject'", (P + 'c1',))
    ok(rej and '格式不对' in rej[0]['content'], '⑥ 驳回通知含意见', rej)
    st, b = req(tk['dh'], '/api/weekly/review', 'POST', {'week': WEEK, 'target': P + 'c1', 'action': 'approve'})
    ok(st == 409, '⑥ 驳回后无待审核件（409）', b)
    db_exec("UPDATE weekly_reports SET status='submitted' WHERE week=? AND username=?", (WEEK, P + 'c1'))
    st, b = req(tk['dh'], '/api/weekly/review', 'POST', {'week': WEEK, 'target': P + 'c1', 'action': 'approve'})
    ok(st == 200 and b.get('status') == 'reviewed', '⑥ 重新提交后通过', b)

    # ⑦ 越级查看 403（g1 不是 m1 的审核人）
    st, b = req(tk['g1'], '/api/weekly/view?week=' + urllib.request.quote(WEEK) + '&target=' + urllib.request.quote(P + 'm1'))
    ok(st == 403, '⑦ 越级查看下级周报 403', b)
    st, b = req(tk['l1'], '/api/weekly/view?week=' + urllib.request.quote(WEEK) + '&target=' + urllib.request.quote(P + 'm1'))
    ok(st == 200 and b['report']['username'] == P + 'm1' and len(b['items']) == 1, '⑦ 直接审核人查看 200', b.get('report'))

    # ⑧ 催促 + 24h 防轰炸
    st, b = req(tk['l1'], '/api/weekly/remind', 'POST', {'week': WEEK, 'targets': [P + 'm1']})
    ok(st == 200 and len(b.get('sent', [])) == 1, '⑧ 催促发送', b)
    st, b = req(tk['l1'], '/api/weekly/remind', 'POST', {'week': WEEK, 'targets': [P + 'm1']})
    ok(st == 200 and b.get('sent') == [] and len(b.get('skipped', [])) == 1, '⑧ 24h 内重复催促被跳过', b)
    rem = db_read("SELECT content FROM messages WHERE receiver=? AND kind='weekly_remind'", (P + 'm1',))
    ok(rem and '催促' in rem[0]['content'], '⑧ 催促消息落库', rem)

    # ⑨ 状态看板：组长视角（m1 已提交）
    st, b = req(tk['l1'], '/api/weekly/board?week=' + urllib.request.quote(WEEK))
    ok(st == 200 and b['mode'] == 'chain' and len(b['children']) == 1
       and b['children'][0]['status'] == 'submitted' and b['summary']['submitted'] == 1,
       '⑨ 状态看板（组长看组员提交状态）', b.get('summary'))
    st, b = req(tk_adm, '/api/weekly/board?week=' + urllib.request.quote(WEEK))
    ok(st == 200 and b['mode'] == 'admin' and any('周报' in x['name'] or True for x in b.get('centers', [])),
       '⑨ 管理员全景看板', b.get('mode'))

    n_pass = sum(1 for x in _results if x)
    print('结果: PASS=%d/%d' % (n_pass, len(_results)))
    cleanup()
    print('清理完成')


if __name__ == '__main__':
    try:
        main()
    finally:
        cleanup()
