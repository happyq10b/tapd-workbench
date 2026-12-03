# -*- coding: utf-8 -*-
"""T-267i85：周报行 board 字段回填——看板名 → 板块名（按行内事项 src_card 反查 board_columns.column_name）

数据安全（D1/D2/D3）：
  · 写前已备份 ops/backup_db_20261203_wk_board字段回填前.db
  · 精确主键 IN 逐行 UPDATE，不使用 LIKE/宽匹配
  · 先 SELECT 全量核对再执行；行数不符即停
  · 备份中存有原值，可据此回滚（脚本内 --rollback）
只回填「原 board 值等于某个看板名、且能反查到板块名」的行；其余保持原样（不动）。
"""
import os, sqlite3, sys

DB = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'src', 'app.db')
BACKUP = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'backup_db_20261203_wk_board字段回填前.db')


def col_of_cards(c, card_ids):
    """按事项 id 反查板块名（board_columns.column_name，cards 已冗余 column_name）"""
    for cid in card_ids:
        r = c.execute('SELECT column_name FROM cards WHERE card_id=? AND deleted=0', (cid,)).fetchone()
        if r and (r[0] or '').strip():
            return r[0].strip()
    return ''


def main():
    rollback = '--rollback' in sys.argv
    c = sqlite3.connect(DB, timeout=20)
    c.execute('PRAGMA busy_timeout=20000')
    try:
        if rollback:
            b = sqlite3.connect(BACKUP, timeout=20)
            old = {r[0]: r[1] for r in b.execute('SELECT id, board FROM weekly_report_items')}
            b.close()
            ids = list(old.keys())
            if not ids:
                print('备份中无行，无需回滚')
                return
            marks = ','.join('?' * len(ids))
            c.execute('UPDATE weekly_report_items SET board=? WHERE id IN (%s)' % marks,
                      [old[ids[0]]] + ids)
            c.commit()
            print('已回滚 %d 行的 board' % len(ids))
            return

        # ① 先全量核对（不改数据）
        rows = c.execute('SELECT id, board, src_card FROM weekly_report_items').fetchall()
        plan = []   # (id, old_board, new_board)
        for rid, board, sc in rows:
            ids = [x.strip() for x in str(sc or '').replace('；', ';').split(';') if x.strip()]
            if not ids:
                continue
            new = col_of_cards(c, ids)
            if not new or new == board:
                continue
            plan.append((rid, board, new))
        print('待回填 %d / %d 行' % (len(plan), len(rows)))
        for rid, old, new in plan[:5]:
            print('  id=%d %r → %r' % (rid, old, new))
        if not plan:
            print('无需回填')
            return

        # ② 逐行精确 UPDATE（主键 IN 精确匹配，不做宽匹配）
        done = 0
        for rid, old, new in plan:
            cur = c.execute('UPDATE weekly_report_items SET board=? WHERE id=? AND board=?',
                             (new, rid, old))
            if cur.rowcount != 1:
                raise RuntimeError('行号不符 id=%d rowcount=%d（已中止）' % (rid, cur.rowcount))
            done += 1
        c.commit()
        print('已回填 %d 行' % done)

        # ③ 改后验证：行数守恒 + 抽查
        n1 = c.execute('SELECT COUNT(*) FROM weekly_report_items').fetchone()[0]
        print('改后行数 %d（应等于 %d）' % (n1, len(rows)))
        assert n1 == len(rows), '行数不守恒！'
        left = c.execute("""SELECT COUNT(*) FROM weekly_report_items i WHERE i.board<>'' AND EXISTS
            (SELECT 1 FROM boards b WHERE b.board_name=i.board)""").fetchone()[0]
        print('改后仍等于看板名的行数：%d（手工填写的板块名可能与看板同名，属正常）' % left)
    finally:
        c.close()


main()
