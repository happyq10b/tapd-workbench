"""T-267i227 组员周报按看板绑定小组拆分流转 + 打回编辑范围（后端）

用户口径（2026-12-08）：
1) 组员周报按事项所属看板绑定的小组，拆分流转、分别审核；
2) 被某个组长打回后，组员只能编辑该组长负责的那部分。

用例（测试周 2024年第16周，测后清理零残留）：
  ① 提交 2 行（经营分析工作→统筹；统筹事项→统筹2）→ 生成 2 个分片
  ② 各分片审核人：统筹=kpl、统筹2=scj；两边都能在集成列表看到该成员
  ③ kpl 审通过 → 仅统筹分片 reviewed，统筹2 分片仍 submitted
  ④ scj 打回 → 统筹2 分片 rejected；组员保存时锁定分片不被覆盖
  ⑤ 清理
"""
import os
import sqlite3
import sys

sys.path.insert(0, 'src')
os.environ.setdefault('APP_SECRET', 'local-dev-secret-not-for-production')
import app.app as A  # noqa: E402

WEEK = '2024年第16周'
ROW_SY = {'category': '年度重点工作', 'board': '月度经营分析',
          'item': '月度经营分析报告（管理层版）', 'progress': '1. 月度经营分析报告（管理层版）。进展甲',
          'src_card': '1162069799000068969', 'src_name': '贺凡成', '_grp': 'p1'}
ROW_TJ = {'category': '年度重点工作', 'board': '案例',
          'item': '工作事项2', 'progress': '1. 工作事项2。进展乙',
          'src_card': 'NC1796697129751', 'src_name': '贺凡成', '_grp': 'p1'}

NODE_TJ = 972296      # 统筹（经营分析工作）
NODE_TJ2 = 972421     # 统筹2（统筹事项）

fails = 0
total = 0


def ok(cond, label, extra=None):
    global fails, total
    total += 1
    print(('PASS ' if cond else 'FAIL ') + label
          + ((' | ' + repr(extra)) if extra is not None else ''))
    if not cond:
        fails += 1


def db(sql, args=()):
    c = sqlite3.connect('src/app.db', timeout=20)
    c.row_factory = sqlite3.Row
    try:
        return [dict(r) for r in c.execute(sql, args)]
    finally:
        c.close()


def db_exec(sql, args=()):
    c = sqlite3.connect('src/app.db', timeout=20)
    try:
        c.execute(sql, args)
        c.commit()
    finally:
        c.close()


def cleanup():
    db_exec("DELETE FROM weekly_report_items WHERE report_id IN (SELECT id FROM weekly_reports WHERE week=?)", (WEEK,))
    db_exec("DELETE FROM weekly_report_flows WHERE report_id IN (SELECT id FROM weekly_reports WHERE week=?)", (WEEK,))
    db_exec("DELETE FROM weekly_reports WHERE week=?", (WEEK,))
    db_exec("DELETE FROM messages WHERE card_id=? AND kind LIKE 'weekly_%'", (WEEK,))


def main():
    cleanup()
    try:
        # ① 提交 2 行
        ctx = A._weekly_context('hfc', 'member')
        req = A.WeeklySaveReq(week=WEEK, content=[ROW_SY, ROW_TJ], extras='')
        res = A._wk_submit_member_split(WEEK, 'hfc', ctx, req, None)
        parts = res.get('parts') or []
        ok(len(parts) == 2, '① 拆成 2 个分片', parts)
        got = {p['node_id']: p for p in parts}
        ok(set(got) == {NODE_TJ, NODE_TJ2}, '①b 分片节点=统筹/统筹2', sorted(got))

        rows = db("SELECT id,node_id,status,level,role_key FROM weekly_reports WHERE week=? AND username='hfc'", (WEEK,))
        ok(len(rows) == 2 and all(r['status'] == 'submitted' for r in rows),
           '①c 两行均已提交', rows)

        # ② 各分片审核人 + 组长可见性
        e1 = A._wk_reviewer_edge('member', NODE_TJ)
        e2 = A._wk_reviewer_edge('member', NODE_TJ2)
        ok(e1 and e1['account'] == 'kpl', '② 统筹分片审核人=kpl', e1)
        ok(e2 and e2['account'] == 'scj', '②b 统筹2分片审核人=scj', e2)

        ch_kpl = A._wk_children('kpl', A._weekly_context('kpl', 'group_leader@%d' % NODE_TJ), WEEK)
        ok(any(c['account'] == 'hfc' and c['status'] == 'submitted' for c in ch_kpl),
           '②c kpl 集成列表能看到贺凡成（统筹分片）',
           [(c['account'], c['node_name'], c['status']) for c in ch_kpl])
        ch_scj = A._wk_children('scj', A._weekly_context('scj', 'group_leader@%d' % NODE_TJ2), WEEK)
        ok(any(c['account'] == 'hfc' and c['status'] == 'submitted' for c in ch_scj),
           '②d scj 集成列表能看到贺凡成（统筹2分片）',
           [(c['account'], c['node_name'], c['status']) for c in ch_scj])

        # ③ kpl 审通过 → 只影响统筹分片
        A.weekly_review(A.WeeklyReviewReq(week=WEEK, target='hfc', action='approve', comment='',
                                          level=1, node=NODE_TJ), 'kpl', None)
        st = {r['node_id']: r['status'] for r in db(
            "SELECT node_id,status FROM weekly_reports WHERE week=? AND username='hfc'", (WEEK,))}
        ok(st.get(NODE_TJ) == 'reviewed' and st.get(NODE_TJ2) == 'submitted',
           '③ 仅统筹分片 reviewed', st)

        # ④ scj 打回 → 统筹2 分片 rejected
        A.weekly_review(A.WeeklyReviewReq(week=WEEK, target='hfc', action='reject', comment='请补充',
                                          level=1, node=NODE_TJ2), 'scj', None)
        st = {r['node_id']: r['status'] for r in db(
            "SELECT node_id,status FROM weekly_reports WHERE week=? AND username='hfc'", (WEEK,))}
        ok(st.get(NODE_TJ2) == 'rejected' and st.get(NODE_TJ) == 'reviewed',
           '④ 统筹2 分片被打回，统筹分片不受影响', st)

        # ④b 组员只保存被打回分片 → 已审分片内容不被覆盖
        before = db("SELECT id,status FROM weekly_reports WHERE week=? AND username='hfc' AND node_id=?",
                    (WEEK, NODE_TJ))
        req2 = A.WeeklySaveReq(week=WEEK, content=[dict(ROW_TJ, progress='1. 工作事项2。补充后的进展')],
                               extras='')
        A._wk_save_member_split(WEEK, 'hfc', ctx, req2, None)
        after = db("SELECT id,status FROM weekly_reports WHERE week=? AND username='hfc' AND node_id=?",
                   (WEEK, NODE_TJ))
        ok(before == after, '④b 已审核分片未被改写', {'before': before, 'after': after})
        n_tj = db("SELECT COUNT(*) AS n FROM weekly_report_items WHERE report_id=?", (after[0]['id'],))[0]['n']
        ok(n_tj == 1, '④c 已审核分片内容仍为 1 行', n_tj)
        tj2 = db("SELECT id,status FROM weekly_reports WHERE week=? AND username='hfc' AND node_id=?",
                 (WEEK, NODE_TJ2))[0]
        ok(tj2['status'] == 'rejected', '④d 打回分片仍为 rejected（可继续编辑）', tj2)
        prog = db("SELECT progress FROM weekly_report_items WHERE report_id=?", (tj2['id'],))[0]['progress']
        ok('补充后的进展' in prog, '④e 打回分片内容已更新', prog)
    finally:
        cleanup()

    left = db("SELECT COUNT(*) AS n FROM weekly_reports WHERE week=?", (WEEK,))[0]['n']
    ok(left == 0, '⑤ 零残留', left)
    print('---- 汇总: PASS %d / FAIL %d' % (total - fails, fails))
    return fails


if __name__ == '__main__':
    sys.exit(1 if main() else 0)
