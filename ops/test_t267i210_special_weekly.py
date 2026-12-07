# -*- coding: utf-8 -*-
"""T-267i210 专项小组进入周报链（多节点身份 + 行按节点隔离）

用户口径（2026-12-07）：专项小组的架构未在周报中生效 —— 专项的事项未能继承在周报，
人员也没有同步进来。

覆盖：
  ① 组长视角可切到专项组（group_leader@统筹）→ 下级 = 专项组成员
  ② 专项组成员与常规组同层（level=1）各自独立成行，互不覆盖
  ③ 组长同层（level=2）在两个组提交 → 两行独立（节点不同）
  ④ 常规组视角不串入专项组成员
  ⑤ 专项组员的审核人 = 专项组长
运行：项目根；测试用周 '2024年第7周'，测后清理（报告/明细/通知）并自查零残留。
"""
import json
import os
import sqlite3
import sys
import urllib.error
import urllib.parse
import urllib.request

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), '..', 'src')))
os.environ.setdefault('APP_SECRET', 'local-dev-secret-not-for-production')
from app.app import make_token  # noqa: E402

BASE = 'http://127.0.0.1:8100'
DB = os.path.abspath(os.path.join(os.path.dirname(__file__), '..', 'src', 'app.db'))
WEEK = '2024年第7周'
SP = 972296      # 统筹（管理部 · 专项小组）
G_BUDGET = 971790  # 预算组
G_CTRL = 971792    # 内控组

PASS = FAIL = 0


def ok(cond, label, detail=None):
    global PASS, FAIL
    print(('  PASS ' if cond else '  FAIL ') + label + ('' if cond else ('  ← ' + str(detail)[:240])))
    if cond:
        PASS += 1
    else:
        FAIL += 1


def req(tok, path, method='GET', body=None):
    r = urllib.request.Request(
        BASE + path, method=method,
        headers={'Authorization': 'Bearer ' + tok, 'Content-Type': 'application/json'},
        data=json.dumps(body).encode() if body is not None else None)
    try:
        resp = urllib.request.urlopen(r, timeout=25)
        return resp.status, json.loads(resp.read() or b'{}')
    except urllib.error.HTTPError as e:
        try:
            return e.code, json.loads(e.read().decode())
        except Exception:
            return e.code, {}


def db(sql, args=()):
    c = sqlite3.connect(DB, timeout=20)
    c.execute('PRAGMA busy_timeout=20000')
    c.row_factory = sqlite3.Row
    rows = [dict(r) for r in c.execute(sql, args).fetchall()]
    c.close()
    return rows


def db_exec(sql, args=()):
    c = sqlite3.connect(DB, timeout=20)
    c.execute('PRAGMA busy_timeout=20000')
    c.execute(sql, args)
    c.commit()
    c.close()


def cleanup():
    db_exec("DELETE FROM weekly_report_items WHERE report_id IN (SELECT id FROM weekly_reports WHERE week=?)", (WEEK,))
    db_exec("DELETE FROM weekly_reports WHERE week=?", (WEEK,))
    db_exec("DELETE FROM messages WHERE card_id=? AND kind LIKE 'weekly_%'", (WEEK,))
    db_exec("DELETE FROM weekly_week_flow WHERE week=?", (WEEK,))
    left = db("SELECT COUNT(*) AS c FROM weekly_reports WHERE week=?", (WEEK,))[0]['c']
    print('零残留自查:', 'PASS' if left == 0 else 'FAIL', '(%d)' % left)
    return left == 0


def info(acc, role=''):
    q = '?week=%s&role=%s' % (urllib.parse.quote(WEEK), urllib.parse.quote(role))
    return req(make_token(acc), '/api/weekly/info' + q)


def submit(acc, role, board='__t210_板块'):
    row = {'category': '日常', 'board': board, 'item': '专项事项', 'progress': '进展 x',
           'src_card': 'TEST-CARD'}
    q = '?role=' + urllib.parse.quote(role)
    return req(make_token(acc), '/api/weekly/submit' + q, 'POST',
               {'week': WEEK, 'content': [row], 'extras': ''})


def main():
    cleanup()
    # ① 组长切专项组 → 4 名成员
    st, d = info('kpl', 'group_leader@%d' % SP)
    ctx = d.get('ctx') or {}
    ok(st == 200 and ctx.get('node_id') == SP and ctx.get('role_key') == 'group_leader',
       '① 组长切到专项组视角', {'role': ctx.get('role_key'), 'node': ctx.get('node_name')})
    ch = d.get('children') or []
    ok({c['name'] for c in ch} == {'苏春景', '杜诗煜', '张珊珊', '贺凡成'},
       '①b 专项组成员作为下级出现', [c['name'] for c in ch])

    # ④ 常规组视角不串入专项成员
    st, d2 = info('kpl', 'group_leader@%d' % G_CTRL)
    ok({c['name'] for c in (d2.get('children') or [])} == {'施志娴'},
       '④ 常规组视角仅本组成员', [c['name'] for c in (d2.get('children') or [])])

    # ② 专项组员与常规组员同层各自独立
    st, b = submit('hfc', 'member')
    ok(st == 200, '② hfc 以专项组员提交', b)
    st, b = submit('scj', 'member@%d' % SP)
    ok(st == 200, '②b scj 以专项组员提交', b)
    st, b = submit('scj', 'member@%d' % G_BUDGET)
    ok(st == 200, '②c scj 以预算组员提交', b)

    rows = db("""SELECT username, level, node_id FROM weekly_reports WHERE week=?
                 ORDER BY username, node_id""", (WEEK,))
    scj = [(r['level'], r['node_id']) for r in rows if r['username'] == 'scj']
    ok(sorted(scj) == [(1, G_BUDGET), (1, SP)], '②d scj 同层两行互不覆盖', scj)
    hfc = [(r['level'], r['node_id']) for r in rows if r['username'] == 'hfc']
    ok(hfc == [(1, SP)], '②e hfc 专项组员行落在专项节点', hfc)

    # ③ 组长同层两组各一行
    st, b = submit('kpl', 'group_leader@%d' % SP)
    ok(st == 200, '③ kpl 以专项组长提交', b)
    st, b = submit('kpl', 'group_leader@%d' % G_CTRL)
    ok(st == 200, '③b kpl 以内控组长提交', b)
    kpls = [(r['level'], r['node_id']) for r in db(
        "SELECT level,node_id FROM weekly_reports WHERE week=? AND username='kpl'", (WEEK,))]
    ok(sorted(kpls) == [(2, G_CTRL), (2, SP)], '③c 组长同层两行独立', kpls)

    # ⑤ 专项组员审核人 = 专项组长；且组长视角能看到成员已提交
    st, d = info('scj', 'member@%d' % SP)
    rv = (d.get('ctx') or {}).get('reviewer') or {}
    ok(rv.get('account') == 'kpl' and rv.get('role_key') == 'group_leader',
       '⑤ 专项组员审核人=专项组长', rv)
    st, d = info('kpl', 'group_leader@%d' % SP)
    sts = {c['name']: c['status'] for c in (d.get('children') or [])}
    ok(sts.get('贺凡成') == 'submitted' and sts.get('苏春景') == 'submitted',
       '⑤b 组长视角看到专项成员已提交', sts)

    return cleanup()


if __name__ == '__main__':
    try:
        okc = main()
    except Exception:
        import traceback
        traceback.print_exc()
        okc = cleanup()
    print('---- 汇总: PASS %d / FAIL %d' % (PASS, FAIL))
    sys.exit(0 if (FAIL == 0 and okc) else 1)
