# -*- coding: utf-8 -*-
"""T-267i163 存量治理：负责人自动从参与人除名（互斥不变量）。

用户口径（2026-12-05）：成为负责人即自动从参与人除名，后台静默执行、无提示；
所有负责人与参与人统一走同一组件（看板 / 板块 / 事项 / 子事项）。

本脚本只清理存量重叠（写入路径已由 _excl_owner_pair 组件保证）：
  · boards.owner ∈ boards.participants
  · board_columns.owner ∈ board_columns.participants
  · cards.owner ∩ cards.cc

用法：
    python ops/fix_owner_participants_overlap.py            # 预览
    python ops/fix_owner_participants_overlap.py --apply    # 备份 → 写库 → 复核
"""
import csv
import os
import sqlite3
import sys
from datetime import datetime

OPS = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(OPS)
sys.path.insert(0, os.path.join(ROOT, 'src'))
os.environ.setdefault('APP_SECRET', 'local-dev-secret-not-for-production')
DB = os.path.join(ROOT, 'src', 'app.db')
STAMP = datetime.now().strftime('%Y%m%d_%H%M%S')
CSV_OUT = os.path.join(OPS, 'fix_owner_participants_overlap_%s.csv' % STAMP)


def sp(s):
    return [x.strip() for x in (s or '').replace('；', ';').replace(',', ';').split(';') if x.strip()]


def main():
    apply = '--apply' in sys.argv
    from app.app import _excl_owner_from_parts  # 同源组件

    c = sqlite3.connect(DB, timeout=30)
    c.execute('PRAGMA busy_timeout=30000')
    c.row_factory = sqlite3.Row

    plan = []
    boards = [dict(r) for r in c.execute('SELECT board_id, board_name, owner, participants FROM boards')]
    for b in boards:
        ow = (b['owner'] or '').strip()
        parts = b['participants'] or ''
        new = _excl_owner_from_parts(ow, parts, ',')
        if new != parts:
            plan.append({'type': '看板参与人', 'target': b['board_name'], 'owner': ow,
                         'old': parts, 'new': new})
    cols = [dict(r) for r in c.execute('SELECT col_key, board_id, column_name, owner, participants FROM board_columns')]
    for x in cols:
        ow = (x['owner'] or '').strip()
        parts = x['participants'] or ''
        new = _excl_owner_from_parts(ow, parts, ',')
        if new != parts:
            plan.append({'type': '板块参与人', 'target': x['column_name'], 'owner': ow,
                         'old': parts, 'new': new})
    cards = [dict(r) for r in c.execute('SELECT card_id, card_name, owner, cc FROM cards WHERE deleted=0')]
    for x in cards:
        ow = x['owner'] or ''
        cc = x['cc'] or ''
        new = _excl_owner_from_parts(ow, cc, ';')
        if new != cc:
            plan.append({'type': '事项参与人', 'target': x['card_name'], 'owner': ow,
                         'old': cc, 'new': new})

    from collections import Counter
    print('待清理：%s' % dict(Counter(p['type'] for p in plan)))
    for p in plan[:15]:
        print('  %-8s | %-20s | 负责人 %s | 参与人 %s → %s' % (
            p['type'], p['target'][:20], p['owner'], p['old'][:40], p['new'][:40]))
    if len(plan) > 15:
        print('  ... 共 %d 条（见 CSV）' % len(plan))
    with open(CSV_OUT, 'w', encoding='utf-8-sig', newline='') as f:
        w = csv.DictWriter(f, fieldnames=['type', 'target', 'owner', 'old', 'new'])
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

    bak = os.path.join(OPS, 'backup_db_%s_owner_parts_excl.db' % datetime.now().strftime('%Y%m%d'))
    if os.path.exists(bak):
        bak = bak.replace('.db', '_%s.db' % STAMP)
    c.execute('VACUUM INTO ?', (bak,))
    print('\n备份：%s (%d bytes)' % (bak, os.path.getsize(bak)))
    before = {t: c.execute('SELECT COUNT(*) FROM %s' % t).fetchone()[0]
              for t in ('boards', 'board_columns', 'cards')}
    for b in boards:
        c.execute('UPDATE boards SET participants=? WHERE board_id=?',
                  (_excl_owner_from_parts((b['owner'] or '').strip(), b['participants'] or '', ','), b['board_id']))
    for x in cols:
        c.execute('UPDATE board_columns SET participants=? WHERE col_key=?',
                  (_excl_owner_from_parts((x['owner'] or '').strip(), x['participants'] or '', ','), x['col_key']))
    for x in cards:
        c.execute('UPDATE cards SET cc=? WHERE card_id=?',
                  (_excl_owner_from_parts(x['owner'] or '', x['cc'] or '', ';'), x['card_id']))
    c.commit()
    after = {t: c.execute('SELECT COUNT(*) FROM %s' % t).fetchone()[0] for t in before}
    print('行数守恒：', {t: (before[t], after[t]) for t in before})
    # 复核：仍重叠数应为 0
    bad = 0
    for b in c.execute('SELECT owner, participants FROM boards'):
        if (b['owner'] or '') and (b['owner'] in sp(b['participants'])):
            bad += 1
    for x in c.execute('SELECT owner, participants FROM board_columns'):
        if (x['owner'] or '') and (x['owner'] in sp(x['participants'])):
            bad += 1
    for x in c.execute('SELECT owner, cc FROM cards WHERE deleted=0'):
        if set(sp(x['owner'])) & set(sp(x['cc'])):
            bad += 1
    print('复核：剩余重叠 %d 条' % bad)
    c.close()
    return 0 if bad == 0 and before == after else 1


if __name__ == '__main__':
    sys.exit(main())
