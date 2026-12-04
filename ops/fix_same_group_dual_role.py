# -*- coding: utf-8 -*-
"""T-267i166 存量治理：同一小组「组长 ⇄ 组员」互斥（组长优先，删组员）。

用户口径（2026-12-05）：组员与组长逻辑要和负责人/参与人一致 ——
当选组长时自动从该小组组员除名。写入路径已由 _excl_same_node_appoint 保证，
本脚本清理存量：同一 group/special 节点中同时有 group_leader 与 member 的成员，
**删除其 member 任命**（组长保留）。

用法：
    python ops/fix_same_group_dual_role.py            # 预览
    python ops/fix_same_group_dual_role.py --apply    # 备份 → 写库 → 复核
"""
import csv
import os
import sqlite3
import sys
from datetime import datetime

OPS = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(OPS)
DB = os.path.join(ROOT, 'src', 'app.db')
STAMP = datetime.now().strftime('%Y%m%d_%H%M%S')
CSV_OUT = os.path.join(OPS, 'fix_same_group_dual_role_%s.csv' % STAMP)


def main():
    apply = '--apply' in sys.argv
    c = sqlite3.connect(DB, timeout=30)
    c.execute('PRAGMA busy_timeout=30000')
    c.row_factory = sqlite3.Row

    rows = [dict(r) for r in c.execute("""
        SELECT a.id AS aid, a.node_id AS nid, a.member_id AS mid, a.role_key AS rk,
               n.name AS nname, n.node_type AS ntype, m.name AS mname, m.account AS acc
        FROM org_appointments a
        JOIN org_nodes n ON n.id=a.node_id
        JOIN team_members m ON m.id=a.member_id
        WHERE n.node_type IN ('group','special') AND n.deleted=0
          AND a.role_key IN ('group_leader','member')""")]
    by = {}
    for r in rows:
        by.setdefault((r['nid'], r['mid']), {})[r['rk']] = r
    plan = []
    for (nid, mid), g in by.items():
        if 'group_leader' in g and 'member' in g:
            r = g['member']
            plan.append([r['nname'], r['ntype'], r['mname'], r['acc'], r['aid']])

    print('待删除的同组组员任命：%d 条（组长保留）' % len(plan))
    for p in plan[:20]:
        print('  %-10s %-6s %s(%s) appointment_id=%s' % (p[0], p[1], p[2], p[3], p[4]))
    if len(plan) > 20:
        print('  ... 共 %d 条（见 CSV）' % len(plan))
    with open(CSV_OUT, 'w', encoding='utf-8-sig', newline='') as f:
        w = csv.writer(f)
        w.writerow(['节点', '类型', '成员', '账号', 'appointment_id'])
        w.writerows(plan)
    print('清单：%s' % CSV_OUT)

    if not apply:
        print('\n[dry-run] 未修改；确认后加 --apply')
        c.close()
        return 0
    if not plan:
        c.close()
        return 0

    bak = os.path.join(OPS, 'backup_db_%s_same_group_dual.db' % datetime.now().strftime('%Y%m%d'))
    if os.path.exists(bak):
        bak = bak.replace('.db', '_%s.db' % STAMP)
    c.execute('VACUUM INTO ?', (bak,))
    print('\n备份：%s (%d bytes)' % (bak, os.path.getsize(bak)))
    before = c.execute('SELECT COUNT(*) FROM org_appointments').fetchone()[0]
    ids = [p[4] for p in plan]
    marks = ','.join('?' * len(ids))
    c.execute('DELETE FROM org_appointments WHERE id IN (%s)' % marks, ids)
    c.commit()
    after = c.execute('SELECT COUNT(*) FROM org_appointments').fetchone()[0]
    print('写库：任命行数 %d → %d（预期 -%d）' % (before, after, len(ids)))

    # 复核
    left = c.execute("""
        SELECT COUNT(*) FROM (
          SELECT a.node_id, a.member_id FROM org_appointments a
          JOIN org_nodes n ON n.id=a.node_id
          WHERE n.node_type IN ('group','special') AND n.deleted=0
            AND a.role_key IN ('group_leader','member')
          GROUP BY a.node_id, a.member_id
          HAVING SUM(a.role_key='group_leader')>0 AND SUM(a.role_key='member')>0
        )""").fetchone()[0]
    print('复核：仍同组双岗 %d 条' % left)
    c.close()
    return 0 if (left == 0 and after == before - len(ids)) else 1


if __name__ == '__main__':
    sys.exit(main())
