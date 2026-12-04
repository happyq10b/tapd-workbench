# -*- coding: utf-8 -*-
"""T-267i84 API 级回归：合并行落库完整（不截断）+ 超限内容被拒 + 合并语义端到端
沿用 t267i41 的夹具模式（__t84_ 前缀 + try/finally 自清理）。"""
import json, os, sqlite3, sys, urllib.error, urllib.parse, urllib.request

BASE = 'http://127.0.0.1:8100'
DB = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'src', 'app.db')
P = '__t84_'
WEEK = '2026年第48周'

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'src'))
os.environ.setdefault('APP_SECRET', 'local-dev-secret-not-for-production')
from app.app import make_token   # noqa: E402

FAILS = []


def ok(cond, msg, detail=None):
    print(('PASS ' if cond else 'FAIL ') + msg + ('' if detail is None else ' | ' + json.dumps(detail, ensure_ascii=False)))
    if not cond:
        FAILS.append(msg)


def req(token, path, method='GET', body=None):
    data = json.dumps(body).encode() if body is not None else None
    r = urllib.request.Request(BASE + path, data=data, method=method,
                               headers={'Authorization': 'Bearer ' + token,
                                        'Content-Type': 'application/json'})
    try:
        with urllib.request.urlopen(r, timeout=20) as resp:
            return resp.status, json.loads(resp.read().decode() or '{}')
    except urllib.error.HTTPError as e:
        try:
            return e.code, json.loads(e.read().decode() or '{}')
        except Exception:
            return e.code, {}


def db_read(sql, args=()):
    c = sqlite3.connect(DB, timeout=15)
    c.row_factory = sqlite3.Row
    try:
        return [dict(x) for x in c.execute(sql, args).fetchall()]
    finally:
        c.close()


def cleanup():
    c = sqlite3.connect(DB, timeout=15)
    c.execute('PRAGMA busy_timeout=15000')
    try:
        ids = [r[0] for r in c.execute(
            "SELECT id FROM weekly_reports WHERE username LIKE ?", (P + '%',)).fetchall()]
        for rid in ids:
            c.execute('DELETE FROM weekly_report_items WHERE report_id=?', (rid,))
            c.execute('DELETE FROM weekly_report_flows WHERE report_id=?', (rid,))
            c.execute('DELETE FROM weekly_reports WHERE id=?', (rid,))
        c.execute("DELETE FROM team_members WHERE name LIKE ?", (P + '%',))
        c.execute("DELETE FROM users WHERE username LIKE ?", (P + '%',))
        c.execute("DELETE FROM org_appointments WHERE member_id NOT IN (SELECT id FROM team_members)")
        c.execute("DELETE FROM org_nodes WHERE name LIKE ?", (P + '%',))
        c.commit()
    finally:
        c.close()


def main():
    cleanup()
    c = sqlite3.connect(DB, timeout=15)
    c.execute('PRAGMA busy_timeout=15000')
    try:
        for u in ('x',):
            c.execute("INSERT INTO users(username,password_hash,role,active_seq) VALUES(?,'x','editor',1)", (P + u,))
            c.execute("INSERT INTO team_members(name,account,created_at,status) VALUES(?,?,datetime('now'),'active')",
                      (P + u, P + u))
        mid = c.execute('SELECT id FROM team_members WHERE name=?', (P + 'x',)).fetchone()[0]
        did = c.execute("INSERT INTO org_nodes(name,node_type,parent_id,sort) VALUES(?,'dept',0,997)",
                        (P + 'D',)).lastrowid
        g1 = c.execute("INSERT INTO org_nodes(name,node_type,parent_id,sort) VALUES(?,'group',?,998)",
                       (P + 'G1', did)).lastrowid
        c.execute("INSERT INTO org_appointments(node_id,member_id,role_key,is_primary,created_at)"
                  " VALUES(?,?,?,1,datetime('now'))", (g1, mid, 'group_leader'))
        c.commit()
    finally:
        c.close()

    tk = make_token(P + 'x')
    try:
        # ① 合并行落库：换行拼接 + 链接/来源追加合并 → 读回完全一致（不截断）
        merged_board = '板块A\n板块B'
        merged_item = '事项A\n事项B'
        merged_prog = '进展A\n进展B'
        merged_cards = 'c1;c2;c3'
        merged_names = '甲;乙;丙'
        st, b = req(tk, '/api/weekly/save?role=group_leader', 'POST', {
            'week': WEEK, 'report_id': 0,
            'content': [{'category': '年度重点工作', 'board': merged_board, 'item': merged_item,
                         'progress': merged_prog, 'src_card': merged_cards, 'src_name': merged_names,
                         '_grp': 'mg'}],
            'extras': ''})
        ok(st == 200, '① 合并行保存成功', (st, b))
        rid = b.get('report_id') if st == 200 else 0
        rows = db_read("SELECT board,item,progress,src_card,src_name,src_grp FROM weekly_report_items"
                       " WHERE report_id=? ORDER BY seq", (rid,))
        ok(len(rows) == 1, '① 落库 1 行', len(rows))
        if rows:
            r0 = rows[0]
            ok(r0['board'] == merged_board, '① 板块换行拼接完整落库', r0['board'])
            ok(r0['item'] == merged_item, '① 事项换行拼接完整落库', r0['item'])
            ok(r0['progress'] == merged_prog, '① 进展换行拼接完整落库', r0['progress'])
            ok(r0['src_card'] == merged_cards, '① 链接追加合并落库', r0['src_card'])
            ok(r0['src_name'] == merged_names, '① 来源追加合并落库', r0['src_name'])
            ok(r0['src_grp'] == 'mg', '① 合并行组标记持久化', r0['src_grp'])

        # ② 读回（/api/weekly/view）内容一致
        st, v = req(tk, '/api/weekly/view?week=' + urllib.parse.quote(WEEK) + '&target=' + P + 'x')
        ok(st == 200, '② 合并行可读回', st)
        if st == 200 and v.get('items'):
            it = v['items'][0]
            ok(it['board'] == merged_board and it['progress'] == merged_prog,
               '② 读回内容与保存一致', it)

        # ③ 超长进展被服务端拒绝（不静默截断）——T-267i90：progress 上限 9000（与前端完成情况列同口径）
        st, b = req(tk, '/api/weekly/save?role=group_leader', 'POST', {
            'week': WEEK, 'report_id': rid,
            'content': [{'category': '年度重点工作', 'board': 'B', 'item': 'I',
                         'progress': 'x' * 9001, 'src_card': 'T104_CARD', 'src_name': ''}],
            'extras': ''})
        ok(st == 400, '③ 超限进展被服务端拒绝（400）', (st, b))
        ok('超出' in str(b.get('detail', '')), '③ 提示含超出字数', b.get('detail'))
        # 原内容未被破坏（拒绝不落库）
        rows2 = db_read("SELECT progress FROM weekly_report_items WHERE report_id=? ORDER BY seq", (rid,))
        ok(rows2 and rows2[0]['progress'] == merged_prog, '③ 超限保存不覆盖原内容',
           rows2[0]['progress'] if rows2 else None)

        # ④ 临界值：恰好等于上限应通过
        st, b = req(tk, '/api/weekly/save?role=group_leader', 'POST', {
            'week': WEEK, 'report_id': rid,
            'content': [{'category': '年度重点工作', 'board': 'B', 'item': 'I',
                         'progress': 'y' * 9000, 'src_card': 'T104_CARD', 'src_name': ''}],
            'extras': ''})
        ok(st == 200, '④ 恰好等于上限可通过', (st, b))
        rows3 = db_read("SELECT progress FROM weekly_report_items WHERE report_id=? ORDER BY seq", (rid,))
        ok(rows3 and len(rows3[0]['progress']) == 9000, '④ 临界值完整落库',
           len(rows3[0]['progress']) if rows3 else None)

        # ⑤ 超限事项/板块同样被拒
        for fld, label in (('item', '事项'), ('board', '板块')):
            row = {'category': '年度重点工作', 'board': 'B', 'item': 'I', 'progress': 'P',
                   'src_card': 'T104_CARD', 'src_name': ''}
            row[fld] = 'z' * (1001 if fld == 'item' else 501)
            st, b = req(tk, '/api/weekly/save?role=group_leader', 'POST', {
                'week': WEEK, 'report_id': rid, 'content': [row], 'extras': ''})
            ok(st == 400 and label in str(b.get('detail', '')),
               '⑤ 超限%s被拒并指名字段' % label, (st, b.get('detail')))

        # ⑥ 提交同样受长度校验保护
        st, b = req(tk, '/api/weekly/submit?role=group_leader', 'POST', {
            'week': WEEK, 'report_id': 0,
            'content': [{'category': '年度重点工作', 'board': 'B', 'item': 'I',
                         'progress': 'w' * 9001, 'src_card': 'T104_CARD', 'src_name': ''}],
            'extras': ''})
        ok(st == 400, '⑥ 超限内容提交被拒', (st, b))
    finally:
        cleanup()
        # 零残留自查
        left = db_read("SELECT COUNT(*) n FROM weekly_reports WHERE username LIKE ?", (P + '%',))
        ok(left[0]['n'] == 0, '⑦ 夹具零残留（无遗留周报）', left)

    print('---- %s' % ('全部通过' if not FAILS else '失败 %d 项: %s' % (len(FAILS), FAILS)))
    if FAILS:
        raise SystemExit(1)


main()
