# -*- coding: utf-8 -*-
"""T-262 周报历史页改造实测：
① /api/weekly/history 下发 id
② POST /api/weekly/history/delete：仅 admin（非 admin 403）；按主键 id 精确删除主行+items+flows；
   不存在 404；重复删除 404；审计留痕 weekly_hist_delete
夹具 __t262_ 前缀 + try/finally 清理。运行约定：从项目根运行。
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
P = '__t262_'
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
        ("DELETE FROM audit_logs WHERE action='weekly_hist_delete' AND detail LIKE ? ESCAPE '~'", ('%' + PAT + '%',)),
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
    c.execute("INSERT INTO users(username,password_hash,role,active_seq) VALUES(?,'x','editor',1)", (P + 'u',))
    c.execute("INSERT INTO team_members(name,account,created_at,status) VALUES(?,?,datetime('now'),'active')", (P + 'u', P + 'u'))
    uid = c.execute('SELECT id FROM team_members WHERE name=?', (P + 'u',)).fetchone()[0]
    gid = c.execute("INSERT INTO org_nodes(name,node_type,parent_id,sort) VALUES(?,'group',0,998)", (P + 'G',)).lastrowid
    c.execute("INSERT INTO org_appointments(node_id,member_id,role_key,is_primary,created_at) VALUES(?,?,?,1,datetime('now'))",
              (gid, uid, 'member'))
    c.commit()
    c.close()

    tk_u = make_token(P + 'u')
    tk_adm = make_token('admin')

    # ① 组员提交（无下级 → 可提交），产生 1 条历史记录
    st, b = req(tk_u, '/api/weekly/submit', 'POST',
                {'week': WEEK, 'content': [{'category': '年度重点工作', 'board': 'B', 'item': 'I', 'progress': 'P'}],
                 'extras': 'x'})
    ok(st == 200, '① 夹具用户提交周报 200', b)

    st, h = req(tk_u, '/api/weekly/history')
    rows = h.get('own') or []          # T-263：history 改版 own/children 结构
    rid = rows[0]['id'] if rows else None
    ok(st == 200 and len(rows) == 1 and rid, '① history 下发 id', rows)

    # 补一条审核留痕（模拟历史留痕随删）
    db_exec('INSERT INTO weekly_report_flows(report_id,reviewer,action,comment) VALUES(?,?,?,?)',
            (rid, 'someone', 'approve', ''))

    # ② 非 admin 删除 403
    st, b = req(tk_u, '/api/weekly/history/delete', 'POST', {'report_id': rid})
    ok(st == 403, '② 非 admin 删除 403', b)

    # ③ admin 删除 200 → 主行/内容/留痕全部清除
    st, b = req(tk_adm, '/api/weekly/history/delete', 'POST', {'report_id': rid})
    ok(st == 200 and b.get('ok'), '③ admin 删除 200', b)
    ok(not db_read('SELECT id FROM weekly_reports WHERE id=?', (rid,)), '③ 主行已删')
    ok(not db_read('SELECT id FROM weekly_report_items WHERE report_id=?', (rid,)), '③ 内容行已删')
    ok(not db_read('SELECT id FROM weekly_report_flows WHERE report_id=?', (rid,)), '③ 审核留痕已删')

    # ④ 重复删除 404 / 不存在 id 404
    st, b = req(tk_adm, '/api/weekly/history/delete', 'POST', {'report_id': rid})
    ok(st == 404, '④ 重复删除 404', st)
    st, b = req(tk_adm, '/api/weekly/history/delete', 'POST', {'report_id': 999999999})
    ok(st == 404, '④ 不存在 id 404', st)

    # ⑤ 审计留痕
    au = db_read("SELECT detail FROM audit_logs WHERE action='weekly_hist_delete' AND detail LIKE ? ESCAPE '~'",
                 ('%' + PAT + '%',))
    ok(au and str(rid) in au[0]['detail'], '⑤ 审计留痕 weekly_hist_delete', au)

    n_pass = sum(1 for x in _results if x)
    print('结果: PASS=%d/%d' % (n_pass, len(_results)))
    cleanup()
    print('清理完成')


if __name__ == '__main__':
    try:
        main()
    finally:
        cleanup()
