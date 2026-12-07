# -*- coding: utf-8 -*-
"""T-267i184 治理：部门长不得兼任自己架构下看板/板块负责人（存量清理）。

规则（用户 2026-12-07）：
  · 部门长（dept_head）不能是自己管辖架构（本部门节点及其子树）看板的**负责人**；
  · 也不能是该看板下任何**板块负责人**；事项（cards.owner）不受限制。

处理：
  · 看板负责人：owner 恰为该部门长 → 置空（board 仍归属该部门，可见性不变）；
  · 板块负责人：从 owner 分号列表中移除该部门长；移除后为空 → 置空。
  · 只处理 board_config.dept_node_id 落在该部门长管辖范围内的看板。

用法：
  python ops/fix_dept_head_owner.py           # 预览
  python ops/fix_dept_head_owner.py --apply   # 执行（自动备份 + CSV 清单）
"""
import csv
import os
import sqlite3
import sys
from datetime import datetime

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DB = os.path.join(ROOT, 'src', 'app.db')
APPLY = '--apply' in sys.argv
STAMP = datetime.now().strftime('%Y%m%d_%H%M%S')


def main():
    c = sqlite3.connect(DB, timeout=30)
    c.row_factory = sqlite3.Row

    nodes = [dict(r) for r in c.execute(
        "SELECT id,name,parent_id,node_type FROM org_nodes WHERE IFNULL(deleted,0)=0")]
    by_parent = {}
    for n in nodes:
        by_parent.setdefault(n['parent_id'], []).append(n)

    def descendants(nid):
        out, stack = set(), [nid]
        while stack:
            cur = stack.pop()
            for ch in by_parent.get(cur, []):
                if ch['id'] not in out:
                    out.add(ch['id'])
                    stack.append(ch['id'])
        return out

    dhs = [dict(r) for r in c.execute("""
        SELECT m.account AS account, m.name AS name, a.node_id AS nid, n.name AS nname
        FROM org_appointments a JOIN team_members m ON m.id=a.member_id
        JOIN org_nodes n ON n.id=a.node_id
        WHERE a.role_key='dept_head' AND IFNULL(n.deleted,0)=0 AND IFNULL(m.account,'')<>''""")]

    scope = {}   # account → (set(nodes), 部门名)
    for d in dhs:
        s = {d['nid']} | descendants(d['nid'])
        if d['account'] in scope:
            scope[d['account']][0].update(s)
        else:
            scope[d['account']] = [s, [d['nname']]]

    # 看板归属节点
    cfg = {}
    for r in c.execute('SELECT board_id, dept, dept_node_id FROM board_config'):
        cfg[r['board_id']] = dict(r)
    node_by_name = {}
    for n in nodes:
        node_by_name.setdefault(n['name'], n['id'])

    def board_node(bid):
        r = cfg.get(bid)
        if not r:
            return 0
        nid = int(r['dept_node_id'] or 0)
        if nid and nid in {n['id'] for n in nodes}:
            return nid
        return node_by_name.get(r['dept'] or '', 0)

    plan = []          # (kind, board_id, board_name, column?, owner_before, owner_after, account)
    for acc, (s, dnames) in scope.items():
        for b in c.execute('SELECT board_id, board_name, owner FROM boards'):
            bid, bname = b['board_id'], b['board_name']
            if board_node(bid) not in s:
                continue
            if (b['owner'] or '').strip() == acc:
                plan.append(('看板负责人', bid, bname, '', acc, '', acc))
        for r in c.execute("""SELECT bc.board_id AS bid, b.board_name AS bname,
                                     bc.column_name AS cname, bc.owner AS owner
                              FROM board_columns bc JOIN boards b ON b.board_id=bc.board_id
                              WHERE IFNULL(bc.owner,'')<>''"""):
            if board_node(r['bid']) not in s:
                continue
            owners = [x.strip() for x in str(r['owner']).replace('；', ';').replace(',', ';').split(';') if x.strip()]
            if acc not in owners:
                continue
            left = [x for x in owners if x != acc]
            plan.append(('板块负责人', r['bid'], r['bname'], r['cname'], r['owner'], ';'.join(left), acc))

    print('部门长兼任看板/板块负责人（自己架构下）：%d 条' % len(plan))
    for p in plan:
        print('  [%s] %-4s %s / %s：%s → %s'
              % (p[0], p[6], p[2], p[3] or '（整块）', p[4], p[5] or '（空）'))
    if not plan:
        print('无需处理。')
        return
    if not APPLY:
        print('\n（预览）加 --apply 执行；执行前自动备份。')
        return

    bak = os.path.join(ROOT, 'ops', 'backup_db_%s_depthead_owner.db' % STAMP)
    c.execute('VACUUM INTO ?', (bak,))
    print('已备份 →', bak)

    col_updates = {}
    for kind, bid, bname, cname, before, after, acc in plan:
        if kind == '看板负责人':
            c.execute('UPDATE boards SET owner=? WHERE board_id=? AND owner=?', (after, bid, acc))
        else:
            key = (bid, cname)
            vals = col_updates.get(key)
            if vals is None:
                vals = [x.strip() for x in str(before).replace('；', ';').replace(',', ';').split(';') if x.strip()]
            vals = [x for x in vals if x != acc]
            col_updates[key] = vals
    for (bid, cname), vals in col_updates.items():
        c.execute('UPDATE board_columns SET owner=? WHERE board_id=? AND column_name=?',
                  (';'.join(vals), bid, cname))
    c.commit()

    out = os.path.join(ROOT, 'ops', 'fix_dept_head_owner_%s.csv' % STAMP)
    with open(out, 'w', encoding='utf-8-sig', newline='') as f:
        w = csv.writer(f)
        w.writerow(['类型', '看板', '板块', '部门长', '原负责人', '新负责人'])
        for p in plan:
            w.writerow([p[0], p[2], p[3], p[6], p[4], p[5]])
    print('清单 →', out)
    left = 0
    for acc, (s, _) in scope.items():
        for b in c.execute('SELECT board_id, owner FROM boards'):
            if board_node(b['board_id']) in s and (b['owner'] or '').strip() == acc:
                left += 1
        for r in c.execute("""SELECT bc.board_id AS bid, bc.owner AS owner
                              FROM board_columns bc WHERE IFNULL(bc.owner,'')<>''"""):
            if board_node(r['bid']) in s and acc in str(r['owner']).replace('；', ';').replace(',', ';').split(';'):
                left += 1
    print('复核：仍存在的部门长兼任 %d 条' % left)
    c.close()


if __name__ == '__main__':
    main()
