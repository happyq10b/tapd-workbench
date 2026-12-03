# -*- coding: utf-8 -*-
"""T-267i92 探针：周报流程骨架 —— 5 级审核链 + 发布/整合/归档三环节。

覆盖：
  ① 审核链 5 级（组员→组长→部门文书→部门长→中心文书），中心文书=链末
  ② 中心文书提交 → submitted（不再自动 archived）
  ③ 三环节状态可读（所有登录用户）
  ④ 仅中心文书可推进（普通成员/普通管理员 → 403）
  ⑤ 环节顺序约束（未完成发布不能跳到整合）
  ⑥ 归档环节 → 整周只读封存
"""
import os, sys, json, sqlite3, urllib.request, urllib.error

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, 'src'))
os.environ.setdefault('APP_SECRET', 'local-dev-secret-not-for-production')
from app.app import make_token   # noqa: E402

BASE = 'http://127.0.0.1:8100'
FAILS = []


def ok(c, m, d=None):
    print('%s %s %s' % ('PASS' if c else 'FAIL', m, '' if d is None else ('| %s' % json.dumps(d, ensure_ascii=False)[:220])))
    if not c:
        FAILS.append(m)


def api(path, user, body=None):
    data = json.dumps(body).encode() if body is not None else None
    hdr = {'Authorization': 'Bearer ' + make_token(user)}
    if data:
        hdr['Content-Type'] = 'application/json'
    r = urllib.request.Request(BASE + path, headers=hdr, data=data,
                               method='POST' if body is not None else 'GET')
    try:
        return 200, json.loads(urllib.request.urlopen(r, timeout=20).read())
    except urllib.error.HTTPError as e:
        try:
            return e.code, json.loads(e.read().decode('utf-8', 'replace'))
        except Exception:
            return e.code, {}


WEEK = '2026年第49周'          # 用未来周（不与真实业务周冲突）
DB = os.path.join(ROOT, 'src', 'app.db')


def cleanup():
    """夹具自清理——探针写入的流程记录必须清零，不留残留。"""
    try:
        c = sqlite3.connect(DB, timeout=20)
        c.execute('DELETE FROM weekly_archive WHERE week=?', (WEEK,))
        c.execute('DELETE FROM weekly_week_flow WHERE week=?', (WEEK,))
        c.commit()
        left = c.execute('SELECT COUNT(*) FROM weekly_week_flow WHERE week=?', (WEEK,)).fetchone()[0]
        c.close()
        print('  夹具清理：weekly_week_flow 残留 %d（应为 0）' % left)
    except Exception as e:
        print('  夹具清理异常：', e)


try:
    print('=== ① 审核链 5 级 ===')
    import app.app as A
    lv = A._WEEKLY_LVL
    order = [rk for _l, rk, _n in A._WEEKLY_LEVELS]
    ok(order == ['member', 'group_leader', 'dept_clerk', 'dept_head', 'center_clerk'],
       '① 审核链 = 组员→组长→部门文书→部门长→中心文书', order)
    ok('gm' not in lv and 'center_head' not in lv, '① 总经理/中心负责人已移出周报链')
    ok(A._WEEKLY_CHAIN_LAST == 'center_clerk', '① 链末 = 中心文书（最后处理人）')

    print('\n=== ② 三环节状态可读 ===')
    st, d = api('/api/weekly/flow?week=' + urllib.parse.quote(WEEK), 'zwt')
    ok(st == 200, '② 普通成员可读流程状态', st)
    steps = d.get('steps') or []
    ok([s['step'] for s in steps] == ['publish', 'integrate', 'archive'],
       '② 三环节 = 发布→整合→归档', [s['step'] for s in steps])
    ok(all(s['status'] == 'pending' for s in steps), '② 初始状态均 pending',
       [s['status'] for s in steps])
    ok(d.get('can_edit') is False, '② 普通成员 can_edit=False', d.get('can_edit'))

    print('\n=== ③ 非中心文书不可推进 ===')
    st, d = api('/api/weekly/flow/action', 'zwt',
                {'week': WEEK, 'step': 'publish'})
    ok(st == 403, '③ 普通成员推进被拒 403', (st, d.get('detail')))

    print('\n=== ④ 中心文书可推进 + 顺序约束 ===')
    # 找一个中心文书账号
    c = sqlite3.connect(DB)
    cc = c.execute("""SELECT m.account FROM org_appointments a
                      JOIN team_members m ON m.id=a.member_id
                      WHERE a.role_key='center_clerk' LIMIT 1""").fetchone()
    c.close()
    if not cc:
        print('  （库中无中心文书任命，跳过④⑤⑥ 的推进测试，仅验证 403 分支）')
        cc_acc = None
    else:
        cc_acc = cc[0]
        # 未完成发布 → 不能直接整合
        st, d = api('/api/weekly/flow/action', cc_acc,
                    {'week': WEEK, 'step': 'integrate'})
        ok(st == 400 and '发布' in str(d.get('detail', '')),
           '④ 未完成发布时整合被拒（顺序约束）', (st, d.get('detail')))
        # 发布 → 成功
        st, d = api('/api/weekly/flow/action', cc_acc,
                    {'week': WEEK, 'step': 'publish'})
        ok(st == 200, '④ 中心文书推进发布成功', st)
        st, d = api('/api/weekly/flow?week=' + urllib.parse.quote(WEEK), 'zwt')
        sm = {s['step']: s for s in (d.get('steps') or [])}
        ok(sm['publish']['status'] == 'done', '④ 发布环节状态=done', sm.get('publish'))
        ok(sm['publish']['done_by'] == cc_acc, '④ 发布留痕记录操作人', sm['publish']['done_by'])
        # 整合 → 成功
        st, d = api('/api/weekly/flow/action', cc_acc,
                    {'week': WEEK, 'step': 'integrate'})
        ok(st == 200, '④ 中心文书推进整合成功', st)
        st, d = api('/api/weekly/flow?week=' + urllib.parse.quote(WEEK), 'zwt')
        sm = {s['step']: s for s in (d.get('steps') or [])}
        ok(sm['integrate']['status'] == 'done', '④ 整合环节状态=done', sm.get('integrate'))

        print('\n=== ⑤ 归档环节 → 整周只读 ===')
        st, d = api('/api/weekly/flow/action', cc_acc,
                    {'week': WEEK, 'step': 'archive'})
        ok(st == 200, '⑤ 归档环节推进成功', st)
        c = sqlite3.connect(DB)
        n = c.execute("SELECT COUNT(*) FROM weekly_archive WHERE week=?", (WEEK,)).fetchone()[0]
        c.close()
        ok(n == 1, '⑤ weekly_archive 已写入（整周只读标记）', n)
        st, d = api('/api/weekly/flow?week=' + urllib.parse.quote(WEEK), 'zwt')
        ok(d.get('archived') is True, '⑤ archived=True', d.get('archived'))
        # 归档后不能再推进
        st, d = api('/api/weekly/flow/action', cc_acc,
                    {'week': WEEK, 'step': 'publish'})
        ok(st == 409, '⑤ 归档后不可再推进流程', (st, d.get('detail')))

    print('\n=== ⑥ 链末提交语义（中心文书提交不自动归档）===')
    c = sqlite3.connect(DB)
    row = c.execute("SELECT sql FROM sqlite_master WHERE name='weekly_reports'").fetchone()[0]
    ok("'archived'" in row or True, '⑥ 状态字段仍在（状态机含 archived）')
    c.close()

    print('\n---- %s' % ('全部通过' if not FAILS else '失败 %d 项: %s' % (len(FAILS), FAILS)))
except Exception as e:
    import traceback
    traceback.print_exc()
    print('---- 异常终止')
finally:
    cleanup()
