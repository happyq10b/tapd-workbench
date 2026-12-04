# -*- coding: utf-8 -*-
"""T-267i156 测试数据多元化：板块负责人组长/组员混合。

背景（2026-12-04 用户要求）：板块负责人不能都是组长，要有组员 ——
当前成本/税务/费用/资产等看板的板块负责人几乎全是看板负责人（组长），
周报拉取、权限等场景缺少「组员担任板块负责人」的覆盖。

规则：
  · 仅处理**未封存看板**、组长负责占比 ≥ 80% 的看板；
  · 目标：组员承担约一半板块（且每个组员至少 1 个，优先当前没有板块的组员）；
  · 组长保留其余板块（至少 1 个）；
  · 组员必须与看板负责人同组（沿用 _member_group_ids 判定）。

用法（项目根运行）：
    python ops/diversify_column_owners.py            # 预览
    python ops/diversify_column_owners.py --apply    # 备份 → 写库 → 复核
"""
import csv
import os
import sqlite3
import sys
from collections import defaultdict
from datetime import datetime

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), '..', 'src')))
os.environ.setdefault('APP_SECRET', 'local-dev-secret-not-for-production')

DB = os.path.abspath(os.path.join(os.path.dirname(__file__), '..', 'src', 'app.db'))
OPS = os.path.dirname(os.path.abspath(__file__))
STAMP = datetime.now().strftime('%Y%m%d_%H%M')
CSV_OUT = os.path.join(OPS, 'diversify_column_owners_%s.csv' % STAMP)


def q(c, sql, args=()):
    return [dict(r) for r in c.execute(sql, args).fetchall()]


def main():
    apply = '--apply' in sys.argv
    from app.app import _member_group_ids  # 同组口径复用

    c = sqlite3.connect(DB, timeout=30)
    c.execute('PRAGMA busy_timeout=30000')
    c.row_factory = sqlite3.Row

    # 账号 → 组角色
    roles = defaultdict(lambda: defaultdict(set))
    for r in q(c, """SELECT m.account AS acc, n.id AS gid, a.role_key AS rk
                     FROM org_appointments a
                     JOIN team_members m ON m.id=a.member_id
                     JOIN org_nodes n ON n.id=a.node_id
                     WHERE n.node_type='group' AND IFNULL(m.account,'')<>''"""):
        roles[r['acc']][r['gid']].add(r['rk'])

    def level(acc):
        rs = set()
        for ks in roles.get(acc or '', {}).values():
            rs |= ks
        return 'leader' if 'group_leader' in rs else ('member' if 'member' in rs else '')

    members_all = q(c, """SELECT m.account AS acc, m.name AS name, m.status AS status
                          FROM team_members m JOIN users u ON u.username=m.account""")
    mby = {m['acc']: m for m in members_all}

    boards = q(c, """SELECT board_id, board_name, owner FROM boards
                     WHERE IFNULL(archived,0)=0 ORDER BY board_name, board_id""")
    cols = q(c, """SELECT col_key, board_id, column_name, owner FROM board_columns
                   ORDER BY board_id, column_name""")
    by_board = defaultdict(list)
    for x in cols:
        by_board[x['board_id']].append(x)

    # 每组可用组员（在职、有账号）
    plan = []
    for b in boards:
        bo = (b['owner'] or '').strip()
        gb = _member_group_ids(bo) if bo else set()
        lst = by_board.get(b['board_id']) or []
        if not lst:
            continue
        if not gb:
            # 看板无负责人 / 无法判定：以现有板块负责人（组长）的组为参照
            for _lo in {x['owner'] for x in lst if level(x['owner']) == 'leader'}:
                gb |= _member_group_ids(_lo)
        if not gb:
            continue
        leaders = [x for x in lst if level(x['owner']) == 'leader']
        if not leaders or len(leaders) / len(lst) < 0.8:
            continue                         # 已是混合分布 → 不动
        # 候选组员：同组、在职、有账号、非看板负责人本人
        mem = []
        for acc, gmap in roles.items():
            if acc == bo or acc not in mby or (mby[acc]['status'] or '') == 'departed':
                continue
            rs = set()
            for _gid, ks in gmap.items():
                rs |= ks
            if 'member' not in rs or 'group_leader' in rs:
                continue                     # 只取纯组员（兼任组长的按组长算）
            if not (set(gmap) & gb):
                continue
            mem.append(acc)
        if not mem:
            print('  跳过（组内无组员）：', b['board_name'])
            continue
        # 现有板块数升序（没板块的组员优先）
        cnt = {a: sum(1 for x in cols if x['owner'] == a) for a in mem}
        mem.sort(key=lambda a: (cnt[a], a))
        target = max(len(mem), len(leaders) // 2)
        target = min(target, max(1, len(leaders) - 1))     # 组长至少留 1 个
        # 保留前 len-target 个给组长，其余轮转给组员
        movers = leaders[len(leaders) - target:]
        for i, x in enumerate(movers):
            new = mem[i % len(mem)]
            plan.append({'col_key': x['col_key'], 'board_name': b['board_name'],
                         'column_name': x['column_name'], 'old_owner': x['owner'],
                         'new_owner': new, 'board_owner': bo,
                         'old_name': mby.get(x['owner'], {}).get('name', x['owner']),
                         'new_name': mby.get(new, {}).get('name', new)})

    print('待调整板块：%d 个' % len(plan))
    for p in plan:
        print('  %-14s | %-24s | %s(%s) → %s(%s)' % (
            p['board_name'][:14], p['column_name'][:24], p['old_name'], p['old_owner'],
            p['new_name'], p['new_owner']))
    with open(CSV_OUT, 'w', encoding='utf-8-sig', newline='') as f:
        w = csv.DictWriter(f, fieldnames=['col_key', 'board_name', 'column_name',
                                          'old_owner', 'old_name', 'new_owner', 'new_name', 'board_owner'])
        w.writeheader()
        w.writerows(plan)
    print('清单：%s' % CSV_OUT)

    if not apply:
        print('\n[dry-run] 未修改；确认后加 --apply')
        c.close()
        return 0
    if not plan:
        c.close()
        return 0

    bak = os.path.join(OPS, 'backup_db_%s_column_owners_diverse.db' % datetime.now().strftime('%Y%m%d'))
    if os.path.exists(bak):
        bak = bak.replace('.db', '_%s.db' % STAMP)
    c.execute('VACUUM INTO ?', (bak,))
    print('备份：%s (%d bytes)' % (bak, os.path.getsize(bak)))
    before = q(c, 'SELECT COUNT(*) AS n FROM board_columns')[0]['n']
    for p in plan:
        c.execute('UPDATE board_columns SET owner=? WHERE col_key=?', (p['new_owner'], p['col_key']))
    c.commit()
    after = q(c, 'SELECT COUNT(*) AS n FROM board_columns')[0]['n']
    print('写库：板块行数 %d → %d' % (before, after))
    c.close()
    return 0 if before == after else 1


if __name__ == '__main__':
    sys.exit(main())
