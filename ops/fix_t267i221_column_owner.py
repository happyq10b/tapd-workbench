# -*- coding: utf-8 -*-
"""T-267i221 一次性数据补齐：板块负责人（空值）按平台既有规则补全。

用户口径（2026-12-08）：
  「所有的板块、事项都要有负责人！没有的你补上（按原有规则，不要瞎补），
    但记住这是一次性操作，不要影响平台功能！」

**只补空值，不改任何已有负责人**；不改表结构、不加校验、不改接口。

补全规则（与平台现有校验/选人池同源）：
  1. 候选池 = 看板负责人 ∪ 看板参与人（colPickPool 口径）；
  2. 排除「管辖该看板归属部门的部门长」（_column_owner_dept_error）；
  3. 须与看板负责人同一小组（_column_owner_group_error）；
  4. 优先看板负责人本身，其次参与人（按参与人顺序）。
  池为空 / 全部被规则排除 → 不补，列入报告由人工决定。

用法：
  python ops/fix_t267i221_column_owner.py --dry-run
  python ops/fix_t267i221_column_owner.py --apply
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
    ap.add_argument('--dry-run', action='store_true')
    args = ap.parse_args()
    apply = args.apply

    rows = db("""SELECT bc.col_key, bc.board_id, bc.column_name, b.board_name,
                        IFNULL(b.owner,'') AS board_owner, IFNULL(b.participants,'') AS parts
                 FROM board_columns bc JOIN boards b ON b.board_id=bc.board_id
                 WHERE TRIM(IFNULL(bc.owner,''))=''
                 ORDER BY bc.board_id, bc.col_key""")
    print('待补板块数:', len(rows))
    plan, skipped = [], []
    for r in rows:
        pool = [x for x in ([r['board_owner']] + (r['parts'] or '').split(',')) if x.strip()]
        pool = list(dict.fromkeys(x.strip() for x in pool))
        pick = None
        for acc in pool:
            if not db('SELECT 1 FROM team_members WHERE account=?', (acc,)):
                continue
            if A._column_owner_reject_error(r['board_id'], acc):
                continue
            pick = acc
            break
        item = dict(r, pool=pool, pick=pick)
        (plan if pick else skipped).append(item)

    for p in plan:
        print('  [补] %-22s | %-32s | 看板=%s 池=%s → %s(%s)'
              % (p['board_name'], p['column_name'][:32], p['board_owner'] or '空',
                 ','.join(p['pool']) or '空', p['pick'], A._account_member_name(p['pick'])))
    for s in skipped:
        print('  [跳过] %-20s | %-30s | 池=%s（无合规候选）'
              % (s['board_name'], s['column_name'][:30], ','.join(s['pool']) or '空'))

    if not apply:
        print('\n--dry-run：未写入。确认后加 --apply 执行。')
        return 0

    c = sqlite3.connect(DB, timeout=20)
    try:
        n = 0
        for p in plan:
            # 精确主键更新，且二次确认当前仍为空（避免覆盖并发写入）
            cur = c.execute("UPDATE board_columns SET owner=? WHERE col_key=? AND TRIM(IFNULL(owner,''))=''",
                            (p['pick'], p['col_key']))
            n += cur.rowcount
        c.commit()
    finally:
        c.close()
    print('\n已更新行数:', n)

    left = db("SELECT COUNT(*) AS n FROM board_columns WHERE TRIM(IFNULL(owner,''))=''")[0]['n']
    print('仍为空板块数:', left)
    # 规则复核：新补的必须通过平台校验
    bad = [p for p in plan if A._column_owner_reject_error(p['board_id'], p['pick'])]
    print('补后仍不合规:', len(bad))
    return 0 if left == 0 and not bad else 1


if __name__ == '__main__':
    sys.exit(main())
