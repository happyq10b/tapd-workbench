# -*- coding: utf-8 -*-
"""T-267i160 人员范围治理：看板/板块/事项的人员严格收敛到架构组池。

用户口径（2026-12-04）：「参与人与负责人没有严格按要求来，根本不在可选范围内，
都属乱来的」→ 按规则直接改。

规则（与前端选人池同源）：
  · 看板池 = 看板负责人所在**小组**的全部成员（排除部门长）；
    看板负责人无组时，退化为板块负责人的组；
  · 看板 participants = 组池 - 看板负责人；
  · 板块负责人：超池 → 改派到组池（优先组员，其次组长）；
  · 板块参与人：仅保留组池内成员；
  · 板块池 = 板块负责人 + 参与人（为空回退看板池）；
  · 事项负责人：超池者改派到板块池（按现有顺序轮转，保留池内原负责人）；
  · 事项参与人：剔除池外人员；
  · 无组参照的看板（演示/测试看板）跳过，清单中标注。

用法：
    python ops/fix_people_scope.py            # 预览
    python ops/fix_people_scope.py --apply    # 备份 → 写库 → 复核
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
STAMP = datetime.now().strftime('%Y%m%d_%H%M%S')
CSV_OUT = os.path.join(OPS, 'fix_people_scope_%s.csv' % STAMP)


def q(c, sql, args=()):
    return [dict(r) for r in c.execute(sql, args).fetchall()]


def split_names(s):
    return [x.strip() for x in (s or '').replace('；', ';').replace(',', ';').split(';') if x.strip()]


def main():
    apply = '--apply' in sys.argv
    from app.app import _member_group_ids

    c = sqlite3.connect(DB, timeout=30)
    c.execute('PRAGMA busy_timeout=30000')
    c.row_factory = sqlite3.Row

    members = q(c, """SELECT m.account AS account, m.name AS name, m.status AS status
                      FROM team_members m JOIN users u ON u.username=m.account""")
    acc_name = {m['account']: m['name'] for m in members}
    name_acc = {v: k for k, v in acc_name.items()}
    active = [m for m in members if (m['status'] or '') != 'departed']
    dh = {r['account'] for r in q(c, """SELECT DISTINCT m.account AS account FROM org_appointments a
                                        JOIN team_members m ON m.id=a.member_id
                                        WHERE a.role_key='dept_head' AND IFNULL(m.account,'')<>''""")}

    def is_dh(a):
        return a in dh

    def gids_of(a):
        return _member_group_ids(a or '')

    def members_of(gids):
        out = []
        for m in active:
            if is_dh(m['account']):
                continue
            if gids_of(m['account']) & gids:
                out.append(m['account'])
        return sorted(out)

    boards = q(c, "SELECT board_id, board_name, owner, participants FROM boards WHERE IFNULL(archived,0)=0")
    cols = q(c, "SELECT col_key, board_id, column_name, owner, participants FROM board_columns")
    cards = q(c, "SELECT card_id, board_id, column_name, card_name, owner, cc FROM cards WHERE deleted=0")
    by_bc = defaultdict(list)
    for x in cols:
        by_bc[x['board_id']].append(x)
    by_bk = defaultdict(list)
    for x in cards:
        by_bk[x['board_id']].append(x)

    plan = []          # 变更记录
    skipped = []
    board_ctx = {}     # bid -> (owner, pool)
    for b in boards:
        bid, bn, bo = b['board_id'], b['board_name'], (b['owner'] or '').strip()
        gids = gids_of(bo)
        if not gids:
            # 看板无负责人：仅当板块负责人**同属唯一组**时才退化（如资产看板全是资产组）；
            # 多组混杂（如演示看板）无法确定架构归属 → 跳过，避免按混合池乱改。
            cand = set()
            for x in by_bc[bid]:
                cand |= gids_of((x['owner'] or '').strip())
            if len(cand) > 1:
                skipped.append(bn + '（板块负责人跨多组）')
                continue
            gids = cand
        if not gids:
            skipped.append(bn)
            continue
        pool = members_of(gids)
        if not pool:
            skipped.append(bn + '（组内无可用成员）')
            continue
        pool_set = set(pool)
        board_ctx[bid] = (bo, pool)
        # ① 看板参与人
        new_bp = [a for a in pool if a != bo]
        old_bp = [a for a in (b['participants'] or '').split(',') if a]
        if set(new_bp) != set(old_bp):
            plan.append({'type': '看板参与人', 'board': bn, 'target': '—',
                         'old': ','.join(old_bp), 'new': ','.join(new_bp)})
        # ② 板块负责人 / 参与人
        for x in by_bc[bid]:
            ow = (x['owner'] or '').strip()
            if ow and ow not in pool_set:
                cands = [a for a in pool if a != ow]
                cands.sort(key=lambda a: (0 if a in set((x['participants'] or '').split(',')) else 1, a))
                new = cands[0] if cands else ''
                if new:
                    plan.append({'type': '板块负责人', 'board': bn, 'target': x['column_name'],
                                 'old': '%s(%s)' % (acc_name.get(ow, ow), ow),
                                 'new': '%s(%s)' % (acc_name.get(new, new), new)})
                    x['owner'] = new
            parts = set((x['participants'] or '').split(',')) - {''}
            kept = parts & pool_set
            if parts != kept:
                plan.append({'type': '板块参与人', 'board': bn, 'target': x['column_name'],
                             'old': ','.join(sorted(parts - kept)), 'new': ','.join(sorted(kept))})
                x['participants'] = ','.join(sorted(kept))
        # 板块池（供事项）
        col_pool = {}
        for x in by_bc[bid]:
            cp = ({x['owner']} if (x['owner'] or '').strip() else set()) | \
                 set((x['participants'] or '').split(',')) - {''}
            col_pool[x['column_name']] = {a for a in cp if a} or pool_set
        # ③ 事项负责人 / 参与人
        rot = defaultdict(int)
        for x in by_bk[bid]:
            cp = col_pool.get(x['column_name']) or pool_set
            cp_names = {acc_name.get(a, a) for a in cp} | cp
            owns = split_names(x['owner'])
            kept = [n for n in owns if n in cp_names]
            drop = [n for n in owns if n not in cp_names]
            if drop:
                cands = sorted(cp)
                k = rot[x['column_name']]
                fill = []
                need = len(drop)
                for i in range(need):
                    if not cands:
                        break
                    a = cands[(k + i) % len(cands)]
                    fill.append(acc_name.get(a, a))
                rot[x['column_name']] = k + need
                new = kept + fill
                # 去重保序
                new = list(dict.fromkeys(new))
                if new:
                    plan.append({'type': '事项负责人', 'board': bn, 'target': x['card_name'],
                                 'old': ';'.join(owns), 'new': ';'.join(new)})
                    x['owner'] = ';'.join(new)
            ccs = split_names(x['cc'])
            kept_c = [n for n in ccs if n in cp_names]
            if ccs != kept_c:
                plan.append({'type': '事项参与人', 'board': bn, 'target': x['card_name'],
                             'old': ';'.join(ccs), 'new': ';'.join(kept_c)})
                x['cc'] = ';'.join(kept_c)

    cnt = defaultdict(int)
    for p in plan:
        cnt[p['type']] += 1
    print('待变更：%s' % dict(cnt))
    for p in plan[:30]:
        print('  %-8s | %-14s | %-22s | %s → %s' % (p['type'], p['board'][:14], p['target'][:22],
                                                    p['old'][:40], p['new'][:40]))
    if len(plan) > 30:
        print('  ... 共 %d 条（完整清单见 CSV）' % len(plan))
    if skipped:
        print('跳过（无组参照）：', skipped)
    with open(CSV_OUT, 'w', encoding='utf-8-sig', newline='') as f:
        w = csv.DictWriter(f, fieldnames=['type', 'board', 'target', 'old', 'new'])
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

    bak = os.path.join(OPS, 'backup_db_%s_people_scope.db' % datetime.now().strftime('%Y%m%d'))
    if os.path.exists(bak):
        bak = bak.replace('.db', '_%s.db' % STAMP)
    c.execute('VACUUM INTO ?', (bak,))
    print('\n备份：%s (%d bytes)' % (bak, os.path.getsize(bak)))

    before = {t: q(c, 'SELECT COUNT(*) AS n FROM %s' % t)[0]['n']
              for t in ('boards', 'board_columns', 'cards')}
    for b in boards:
        bid, bn = b['board_id'], b['board_name']
        if bid not in board_ctx:
            continue
        bo, pool = board_ctx[bid]
        c.execute('UPDATE boards SET participants=? WHERE board_id=?',
                  (','.join([a for a in pool if a != bo]), bid))
        for x in by_bc[bid]:
            c.execute('UPDATE board_columns SET owner=?, participants=? WHERE col_key=?',
                      (x['owner'], x['participants'], x['col_key']))
        for x in by_bk[bid]:
            c.execute('UPDATE cards SET owner=?, cc=? WHERE card_id=?', (x['owner'], x['cc'], x['card_id']))
    c.commit()
    after = {t: q(c, 'SELECT COUNT(*) AS n FROM %s' % t)[0]['n'] for t in before}
    print('行数守恒：', {t: (before[t], after[t]) for t in before})
    c.close()
    return 0 if before == after else 1


if __name__ == '__main__':
    sys.exit(main())
