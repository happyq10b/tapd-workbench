# -*- coding: utf-8 -*-
"""T-267i174 治理：一人只隶属一个常规小组（存量清理）。

规则（用户 2026-12-07 澄清）：
  · 常规小组（org_nodes.node_type='group'）的 **组员/组长** 任命，同一账号全局只能有一处；
  · 专项小组（special）不限；
  · 骨干/文书是中心/部门层岗位，本身不占小组名额 —— 但**不能**因为身兼文书/骨干就跨多个小组。

处理策略：
  · 同一人在多个常规小组有任命时，保留「岗位更高」的一条（group_leader > member）；
  · 若岗位相同（都是组员/都是组长），保留最早创建的一条，其余删除；
  · 删前打印明细，`--apply` 才写库；写前自动备份，并输出 CSV 清单。

用法：
  python ops/fix_single_group_scope.py           # 预览
  python ops/fix_single_group_scope.py --apply   # 执行（备份 + 清单）
"""
import csv
import os
import sqlite3
import sys
from collections import defaultdict
from datetime import datetime

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DB = os.path.join(ROOT, 'src', 'app.db')
APPLY = '--apply' in sys.argv
STAMP = datetime.now().strftime('%Y%m%d_%H%M%S')

RANK = {'group_leader': 0, 'member': 1}


def main():
    c = sqlite3.connect(DB, timeout=30)
    c.row_factory = sqlite3.Row
    rows = [dict(r) for r in c.execute("""
        SELECT a.id AS appt_id, a.node_id, a.member_id, a.role_key, a.created_at,
               m.account, m.name AS member_name, n.name AS node_name
        FROM org_appointments a
        JOIN team_members m ON m.id = a.member_id
        JOIN org_nodes n ON n.id = a.node_id
        WHERE n.deleted = 0 AND n.node_type = 'group'
          AND a.role_key IN ('member', 'group_leader')
          AND IFNULL(m.account, '') <> ''
        ORDER BY a.member_id, a.created_at, a.id""")]

    by_member = defaultdict(list)
    for r in rows:
        by_member[r['account']].append(r)

    plan = []
    for acc, lst in by_member.items():
        nodes = {x['node_id'] for x in lst}
        if len(nodes) <= 1:
            continue
        # 保留优先级：组长 > 组员；同岗位取最早创建（lst 已按 created_at, id 升序）
        keep = sorted(lst, key=lambda x: (RANK.get(x['role_key'], 9), x['created_at'] or '', x['appt_id']))[0]
        for x in lst:
            if x['appt_id'] == keep['appt_id']:
                continue
            plan.append({
                'account': acc, 'member_name': x['member_name'],
                'drop_appt': x['appt_id'], 'drop_node': x['node_name'], 'drop_role': x['role_key'],
                'keep_appt': keep['appt_id'], 'keep_node': keep['node_name'], 'keep_role': keep['role_key'],
            })

    print('跨常规小组账号：%d 人 / 待删除任命 %d 条' % (len({p['account'] for p in plan}), len(plan)))
    for p in plan:
        print('  %-6s %-4s 删除：%s（%s）#%s  → 保留：%s（%s）#%s'
              % (p['account'], p['member_name'], p['drop_node'], p['drop_role'], p['drop_appt'],
                 p['keep_node'], p['keep_role'], p['keep_appt']))

    if not plan:
        print('无需处理。')
        return

    if not APPLY:
        print('\n（预览）加 --apply 执行；执行前会自动备份数据库。')
        return

    bak = os.path.join(ROOT, 'ops', 'backup_db_%s_single_group.db' % STAMP)
    c.execute('VACUUM INTO ?', (bak,))
    print('已备份 →', bak)

    for p in plan:
        c.execute('DELETE FROM org_appointments WHERE id=?', (p['drop_appt'],))
    c.commit()

    out = os.path.join(ROOT, 'ops', 'fix_single_group_scope_%s.csv' % STAMP)
    with open(out, 'w', encoding='utf-8-sig', newline='') as f:
        w = csv.writer(f)
        w.writerow(['账号', '姓名', '删除任命', '删除小组', '删除岗位', '保留任命', '保留小组', '保留岗位'])
        for p in plan:
            w.writerow([p['account'], p['member_name'], p['drop_appt'], p['drop_node'],
                        p['drop_role'], p['keep_appt'], p['keep_node'], p['keep_role']])
    print('清单 →', out)
    left = c.execute("""SELECT COUNT(*) FROM (
        SELECT a.member_id FROM org_appointments a JOIN org_nodes n ON n.id=a.node_id
        WHERE n.deleted=0 AND n.node_type='group' AND a.role_key IN ('member','group_leader')
        GROUP BY a.member_id HAVING COUNT(DISTINCT a.node_id)>1)""").fetchone()[0]
    print('复核：仍跨常规小组的账号 %d 个' % left)
    c.close()


if __name__ == '__main__':
    main()
