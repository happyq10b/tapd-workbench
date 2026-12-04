# -*- coding: utf-8 -*-
"""T-267i154 存量治理：把「板块负责人与看板负责人不同组」的板块改派到同组人员。

背景（2026-12-04 用户口径）：板块负责人必须与看板负责人属于同一小组；
此前批量生成的测试数据里存在跨组指派（46 个板块），读侧已按新规则不参与周报拉取，
用户确认「都是测试数据，直接改」。

改派策略（按优先级）：
  ① 板块参与人中与看板负责人同组、在职、已开通账号者（原负责人若已同组则无需处理）；
  ② 看板负责人所在组的其他成员（在职、有账号），按板块顺序轮转分配，避免全压给同一人；
  ③ 兜底：看板负责人本人（组内无其他可用成员时）。
跳过：封存看板、看板负责人为空、任一方无法判定小组（同 _column_owner_group_error 口径）。

用法（从项目根运行）：
    python ops/fix_column_owner_groups.py            # 预览（默认 dry-run，不写库）
    python ops/fix_column_owner_groups.py --apply    # 备份 DB → 写库 → 校验
"""
import csv
import os
import sqlite3
import sys
from datetime import datetime

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), '..', 'src')))
os.environ.setdefault('APP_SECRET', 'local-dev-secret-not-for-production')

DB = os.path.abspath(os.path.join(os.path.dirname(__file__), '..', 'src', 'app.db'))
OPS = os.path.dirname(os.path.abspath(__file__))
STAMP = datetime.now().strftime('%Y%m%d_%H%M')
CSV_OUT = os.path.join(OPS, 'fix_column_owner_groups_%s.csv' % STAMP)


def q(c, sql, args=()):
    cur = c.execute(sql, args)
    return [dict(r) for r in cur.fetchall()]


def main():
    apply = '--apply' in sys.argv
    from app.app import _member_group_ids, _column_owner_group_error  # 只读复用同源判定
    c = sqlite3.connect(DB, timeout=30)
    c.execute('PRAGMA busy_timeout=30000')
    c.row_factory = sqlite3.Row

    groups = {r['id']: r['name'] for r in q(c, "SELECT id,name FROM org_nodes WHERE node_type='group'")}
    members = q(c, "SELECT id,name,account,departments,workgroups,status FROM team_members")
    acc_ok = {r['username'] for r in q(c, 'SELECT username FROM users')}
    by_account = {m['account']: m for m in members if m['account']}

    # 组 → 可用成员（在职 + 有账号）
    gmembers = {}
    cache = {}
    for m in members:
        acc = (m['account'] or '').strip()
        if not acc or acc not in acc_ok or (m['status'] or '') == 'departed':
            continue
        for gid in _member_group_ids(acc, cache):
            gmembers.setdefault(gid, []).append(acc)

    rows = q(c, '''SELECT bc.col_key, bc.column_name, bc.owner AS col_owner, bc.participants,
                          b.board_id, b.board_name, b.owner AS board_owner, b.archived
                   FROM board_columns bc JOIN boards b ON b.board_id=bc.board_id
                   ORDER BY b.board_name, bc.column_name''')

    plan, skip = [], {}
    seen_accounts = {}
    for r in rows:
        co = (r['col_owner'] or '').strip()
        bo = (r['board_owner'] or '').strip()
        if r['archived'] or not co:
            continue
        if not bo or _column_owner_group_error(r['board_id'], co) == '':
            continue                        # 不冲突/无法判定 → 不动
        gb = _member_group_ids(bo, cache)
        parts = [x.strip() for x in (r['participants'] or '').split(',') if x.strip()]

        new = ''
        # 候选池：参与人中的同组者优先 + 组内其他可用成员；按板块顺序轮转，避免全压给同一人
        cands = []
        for p in parts:
            if p != co and p in acc_ok and (by_account.get(p, {}).get('status') or '') != 'departed' \
                    and _member_group_ids(p, cache) & gb and p not in cands:
                cands.append(p)
        for gid in sorted(gb):
            for acc in gmembers.get(gid, []):
                if acc != bo and acc != co and acc not in cands:
                    cands.append(acc)
        if cands:
            k = seen_accounts.get(r['board_id'], 0)
            new = cands[k % len(cands)]
            seen_accounts[r['board_id']] = k + 1
        if not new:                         # 兜底：看板负责人本人
            new = bo if bo in acc_ok else ''
        if not new:
            skip[r['col_key']] = '无可用同组候选人'
            continue
        plan.append({'col_key': r['col_key'], 'board_name': r['board_name'],
                     'column_name': r['column_name'], 'old_owner': co, 'new_owner': new,
                     'board_owner': bo, 'old_name': by_account.get(co, {}).get('name', co),
                     'new_name': by_account.get(new, {}).get('name', new)})

    print('待改派板块：%d 个' % len(plan))
    for p in plan:
        print('  %-14s | %-26s | %s(%s) → %s(%s)' % (
            p['board_name'][:14], p['column_name'][:26], p['old_name'], p['old_owner'],
            p['new_name'], p['new_owner']))
    if skip:
        print('跳过：', skip)

    # 落盘清单（预览也写，便于留痕/审计）
    with open(CSV_OUT, 'w', encoding='utf-8-sig', newline='') as f:
        w = csv.DictWriter(f, fieldnames=['col_key', 'board_name', 'column_name',
                                          'old_owner', 'old_name', 'new_owner', 'new_name', 'board_owner'])
        w.writeheader()
        w.writerows(plan)
    print('清单已写入：%s' % CSV_OUT)

    if not apply:
        print('\n[dry-run] 未修改数据库；确认无误后加 --apply 执行')
        c.close()
        return 0

    if not plan:
        print('无需修改')
        c.close()
        return 0

    # 写前备份（WAL 安全：VACUUM INTO 拿到一致快照）
    bak = os.path.join(OPS, 'backup_db_%s_column_owner_fix.db' % datetime.now().strftime('%Y%m%d'))
    if os.path.exists(bak):
        bak = bak.replace('.db', '_%s.db' % STAMP)
    c.execute('VACUUM INTO ?', (bak,))
    print('备份完成：%s (%d bytes)' % (bak, os.path.getsize(bak)))

    before = q(c, 'SELECT COUNT(*) AS n FROM board_columns')[0]['n']
    for p in plan:
        c.execute('UPDATE board_columns SET owner=? WHERE col_key=?', (p['new_owner'], p['col_key']))
    c.commit()
    after = q(c, 'SELECT COUNT(*) AS n FROM board_columns')[0]['n']
    print('写库完成：板块行数 %d → %d（应守恒）' % (before, after))

    # 改后复核：冲突应为 0
    left = []
    for r in q(c, '''SELECT bc.col_key, bc.column_name, bc.owner AS col_owner,
                            b.board_id, b.board_name, b.owner AS board_owner, b.archived
                     FROM board_columns bc JOIN boards b ON b.board_id=bc.board_id'''):
        if r['archived'] or not (r['col_owner'] or '').strip():
            continue
        if _column_owner_group_error(r['board_id'], r['col_owner']):
            left.append((r['board_name'], r['column_name'], r['col_owner']))
    print('改后剩余冲突：%d' % len(left))
    for x in left[:10]:
        print('  ', x)
    c.close()
    return 0 if not left and before == after else 1


if __name__ == '__main__':
    sys.exit(main())
