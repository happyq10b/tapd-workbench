# -*- coding: utf-8 -*-
"""T-267i161b 存量收敛：子事项人员/时间必须落在父事项范围内。

审计（audit_all_rules.py）发现业务看板存量违规：
  · 子事项负责人/参与人 ⊆ 父事项 owner+cc —— 56 条
  · 子事项开始/截止 ∈ 父事项时间范围 —— 189 条
用户口径：数据必须符合所有规则 → 按规则直接收敛（不改变父事项）。

规则：
  · 子 owner = 原 owner ∩ 父人员；交集为空 → 取父 owner 第一人；
  · 子 cc   = 原 cc ∩ 父人员（可为空）；
  · 子 begin = max(子 begin, 父 begin)（空则取父）；子 due = min(子 due, 父 due)。
跳过：封存看板、演示/测试看板（展示案例/商务测试/T260）。

用法：
    python ops/fix_subtask_constraints.py            # 预览
    python ops/fix_subtask_constraints.py --apply    # 备份 → 写库 → 复核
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
CSV_OUT = os.path.join(OPS, 'fix_subtask_constraints_%s.csv' % STAMP)
EXEMPT = {'展示案例', '商务测试', 'T260owner校验测试板块'}


def sp(s):
    return [x.strip() for x in (s or '').replace('；', ';').split(';') if x.strip()]


def main():
    apply = '--apply' in sys.argv
    c = sqlite3.connect(DB, timeout=30)
    c.execute('PRAGMA busy_timeout=30000')
    c.row_factory = sqlite3.Row
    boards = {b['board_id']: dict(b) for b in c.execute('SELECT board_id,board_name,archived FROM boards')}
    cards = [dict(r) for r in c.execute('SELECT * FROM cards WHERE deleted=0').fetchall()]
    byid = {x['card_id']: x for x in cards}

    plan = []
    for x in cards:
        b = boards.get(x['board_id']) or {}
        if int(b.get('archived') or 0) or b.get('board_name') in EXEMPT:
            continue
        pid = (x.get('parent_id') or '').strip()
        if not pid or pid not in byid:
            continue
        p = byid[pid]
        allow = set(sp(p.get('owner'))) | set(sp(p.get('cc')))
        new_owner, new_cc = x.get('owner') or '', x.get('cc') or ''
        if allow:
            owns = sp(x.get('owner'))
            kept = [n for n in owns if n in allow]
            if not kept:
                kept = sp(p.get('owner'))[:1]
            no = ';'.join(kept)
            ncc = ';'.join([n for n in sp(x.get('cc')) if n in allow])
            if no != (x.get('owner') or ''):
                plan.append({'type': '子事项负责人', 'board': b.get('board_name', ''),
                             'target': x.get('card_name') or x['card_id'],
                             'old': x.get('owner') or '', 'new': no})
                new_owner = no
            if ncc != (x.get('cc') or ''):
                plan.append({'type': '子事项参与人', 'board': b.get('board_name', ''),
                             'target': x.get('card_name') or x['card_id'],
                             'old': x.get('cc') or '', 'new': ncc})
                new_cc = ncc
        # 时间收敛
        pb, pd = (p.get('begin') or '')[:10], (p.get('due') or '')[:10]
        beg, due = (x.get('begin') or '')[:10], (x.get('due') or '')[:10]
        nb, nd = beg, due
        if pb and pd and pb <= pd:          # 父范围有效才收敛
            def _clamp(v):
                if not v:
                    return v
                if v < pb:
                    return pb
                if v > pd:
                    return pd
                return v
            nb, nd = _clamp(beg), _clamp(due)
            if nb and nd and nb > nd:
                nd = nb
        if nb != beg or nd != due:
            plan.append({'type': '子事项时间', 'board': b.get('board_name', ''),
                         'target': x.get('card_name') or x['card_id'],
                         'old': '%s ~ %s' % (beg or '—', due or '—'),
                         'new': '%s ~ %s' % (nb or '—', nd or '—')})
        x['_new_owner'], x['_new_cc'], x['_new_beg'], x['_new_due'] = new_owner, new_cc, nb, nd

    from collections import Counter
    print('待变更：%s' % dict(Counter(p['type'] for p in plan)))
    for p in plan[:20]:
        print('  %-8s | %-14s | %-20s | %s → %s' % (p['type'], p['board'][:14], p['target'][:20],
                                                    p['old'][:32], p['new'][:32]))
    if len(plan) > 20:
        print('  ... 共 %d 条（见 CSV）' % len(plan))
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

    bak = os.path.join(OPS, 'backup_db_%s_subtask_constraints.db' % datetime.now().strftime('%Y%m%d'))
    if os.path.exists(bak):
        bak = bak.replace('.db', '_%s.db' % STAMP)
    c.execute('VACUUM INTO ?', (bak,))
    print('\n备份：%s (%d bytes)' % (bak, os.path.getsize(bak)))
    before = c.execute('SELECT COUNT(*) FROM cards').fetchone()[0]
    for x in cards:
        if '_new_owner' not in x:
            continue
        c.execute('UPDATE cards SET owner=?, cc=?, begin=?, due=? WHERE card_id=?',
                  (x['_new_owner'], x['_new_cc'], x['_new_beg'], x['_new_due'], x['card_id']))
    c.commit()
    after = c.execute('SELECT COUNT(*) FROM cards').fetchone()[0]
    print('写库：cards 行数 %d → %d' % (before, after))
    c.close()
    return 0 if before == after else 1


if __name__ == '__main__':
    sys.exit(main())
