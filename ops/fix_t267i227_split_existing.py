# -*- coding: utf-8 -*-
"""T-267i227 存量迁移：把「跨组」的组员周报按看板绑定小组拆成分片。

背景：拆分流转上线前，组员的跨组周报是**一整份**（审核边=提交节点），
例如 hfc 第44周（统筹事项 + 经营分析工作）被统筹组长 kpl 整份审核，
但统筹事项实际属于统筹2组（苏春景），应单独待审。

规则：
  · 原分片（提交节点）保留原状态与原审核留痕；
  · 其他小组的行 → 新建分片，状态置 **submitted**（待该组组长审核）；
  · 只处理 level=1 且状态 in (submitted, reviewed, archived) 的报告；
  · 归档周不动（历史只读）。

用法：--dry-run / --apply
"""
import argparse
import os
import sqlite3
import sys

sys.path.insert(0, 'src')
os.environ.setdefault('APP_SECRET', 'local-dev-secret-not-for-production')
import app.app as A  # noqa: E402

DB = 'src/app.db'


def db(sql, args=()):
    c = sqlite3.connect(DB, timeout=20)
    c.row_factory = sqlite3.Row
    try:
        return [dict(r) for r in c.execute(sql, args)]
    finally:
        c.close()


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--apply', action='store_true')
    args = ap.parse_args()

    reports = db("""SELECT * FROM weekly_reports
                    WHERE level=1 AND status IN ('submitted','reviewed','archived')
                    ORDER BY id""")
    plan = []
    for r in reports:
        if A._wk_week_archived(r['week']):
            continue
        items = db('SELECT * FROM weekly_report_items WHERE report_id=? ORDER BY seq', (r['id'],))
        groups = {}
        for it in items:
            nid = A._wk_row_target_node(it, r['username'], r['node_id'])
            groups.setdefault(nid, []).append(it)
        if len(groups) == 1:
            # 单组但节点不一致（如整份都属统筹，却挂在预算组）→ 迁移到正确节点
            nid = list(groups)[0]
            if nid and nid != int(r['node_id']):
                plan.append((r, groups))
            continue
        if not groups:
            continue
        plan.append((r, groups))

    print('待拆分报告:', len(plan))
    for r, g in plan:
        print('  #%s %s %s（原节点 %s / %s）→ %s' % (
            r['id'], r['week'], r['username'], r['node_id'], r['status'],
            {n: len(x) for n, x in g.items()}))
    if not args.apply:
        print('--dry-run：未写入')
        return 0

    conn = sqlite3.connect(DB, timeout=20)
    conn.row_factory = sqlite3.Row
    try:
        for r, groups in plan:
            keep_node = int(r['node_id'])
            # 原分片保留其节点对应的行；若原节点无行（异常），保留行数最多的那组
            if keep_node not in groups:
                keep_node = max(groups, key=lambda k: len(groups[k]))
            # 单组迁移：节点变化且审核人变了 → 重置为待审（新组长重新审）
            _new_node = keep_node
            _old_edge = A._wk_reviewer_edge('member', int(r['node_id']))
            _new_edge = A._wk_reviewer_edge('member', _new_node)
            if len(groups) == 1 and _new_node != int(r['node_id']):
                _acc_old = (_old_edge or {}).get('account')
                _acc_new = (_new_edge or {}).get('account')
                if r['status'] == 'reviewed' and _acc_old != _acc_new:
                    conn.execute("UPDATE weekly_reports SET node_id=?, status='submitted', updated_at=? WHERE id=?",
                                 (_new_node, A._wk_now(), r['id']))
                    print('  #%s 迁移节点 %s → %s（审核人 %s → %s，重置待审）'
                          % (r['id'], r['node_id'], _new_node, _acc_old, _acc_new))
                else:
                    conn.execute('UPDATE weekly_reports SET node_id=?, updated_at=? WHERE id=?',
                                 (_new_node, A._wk_now(), r['id']))
                    print('  #%s 迁移节点 %s → %s' % (r['id'], r['node_id'], _new_node))
                continue
            conn.execute('DELETE FROM weekly_report_items WHERE report_id=?', (r['id'],))
            for i, it in enumerate(groups[keep_node]):
                conn.execute("""INSERT INTO weekly_report_items
                                (report_id, seq, category, board, item, progress, src_card, src_name, src_grp)
                                VALUES (?,?,?,?,?,?,?,?,?)""",
                             (r['id'], i, it['category'], it['board'], it['item'], it['progress'],
                              it['src_card'], it['src_name'], it['src_grp']))
            for nid, its in groups.items():
                if nid == keep_node:
                    continue
                cur = conn.execute("""INSERT INTO weekly_reports
                                      (week, username, name, level, role_key, node_id, status, title,
                                       extras, submitted_at, updated_at)
                                      VALUES (?,?,?,1,'member',?,'submitted',?,?,?,?)""",
                                   (r['week'], r['username'], r['name'], nid, r['week'],
                                    r['extras'] or '', r['submitted_at'], A._wk_now()))
                new_id = cur.lastrowid
                for i, it in enumerate(its):
                    conn.execute("""INSERT INTO weekly_report_items
                                    (report_id, seq, category, board, item, progress, src_card, src_name, src_grp)
                                    VALUES (?,?,?,?,?,?,?,?,?)""",
                                 (new_id, i, it['category'], it['board'], it['item'], it['progress'],
                                  it['src_card'], it['src_name'], it['src_grp']))
                print('  #%s → 新分片 #%s（node=%s，%d 行，待审）' % (r['id'], new_id, nid, len(its)))
        conn.commit()
    finally:
        conn.close()
    print('完成')
    return 0


if __name__ == '__main__':
    sys.exit(main())
