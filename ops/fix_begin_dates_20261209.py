"""T-267i246 批量修正测试数据：把「开始=截止」的板块/事项，开始时间前移到「截止 − 21 天」。

用户 2026-12-09 确认：方向=前移开始时间（截止不动），范围=板块+事项里「开始=截止」的。
- 板块 board_columns：53 条；同时重算 week_no（周数列表）与描述里的「周期 A 至 B」文案。
- 事项 cards：240 条（deleted=0）；同时重算 week_no。
周数算法与前端 cpWeekOf 完全一致（ISO 周，周四归属年，week=ceil(((周四-1/1)+1)/7)）。
写前备份 ops/backup_db_20261209_beginfix.db；执行后回读校验（0 条 begin>due，0 条 begin==due）。
"""
import datetime
import math
import os
import re
import shutil
import sqlite3
import sys

DB = 'src/app.db'
BACKUP = 'ops/backup_db_20261209_beginfix.db'
SHIFT_DAYS = 21


def cp_week(d):
    """与前端 cpWeekOf 同算法：'2026年第40周'"""
    t = datetime.date(d.year, d.month, d.day)
    day = t.isoweekday()                 # 周一=1 … 周日=7
    t = t + datetime.timedelta(days=4 - day)   # 移到本周周四
    ys = datetime.date(t.year, 1, 1)
    week = math.ceil(((t - ys).days + 1) / 7)
    return '%d年第%d周' % (t.year, week)


def week_list(begin, due):
    out, cur = [], begin
    while cur <= due:
        w = cp_week(cur)
        if w not in out:
            out.append(w)
        cur += datetime.timedelta(days=1)
    return ';'.join(out)


def parse(s):
    m = re.match(r'^(\d{4})-(\d{1,2})-(\d{1,2})', str(s or ''))
    return datetime.date(int(m.group(1)), int(m.group(2)), int(m.group(3))) if m else None


def main():
    if not os.path.exists(BACKUP):
        shutil.copy2(DB, BACKUP)
        print('已备份 →', BACKUP)
    else:
        print('备份已存在，跳过备份 →', BACKUP)

    c = sqlite3.connect(DB, timeout=30)
    c.row_factory = sqlite3.Row
    cols = [dict(r) for r in c.execute(
        "SELECT col_key, column_name, begin_date, due_date, week_no, description "
        "FROM board_columns WHERE IFNULL(begin_date,'')<>'' AND begin_date=due_date")]
    cards = [dict(r) for r in c.execute(
        "SELECT card_id, card_name, begin, due, week_no FROM cards "
        "WHERE deleted=0 AND IFNULL(begin,'')<>'' AND begin=due")]
    print('待修正：板块 %d 条，事项 %d 条' % (len(cols), len(cards)))

    n_col = n_card = 0
    for r in cols:
        due = parse(r['due_date'])
        if not due:
            continue
        nb = due - datetime.timedelta(days=SHIFT_DAYS)
        wk = week_list(nb, due)
        desc = r['description'] or ''
        desc2 = desc.replace('周期 %s 至 %s' % (r['begin_date'], r['due_date']),
                             '周期 %s 至 %s' % (nb.isoformat(), r['due_date']))
        c.execute('UPDATE board_columns SET begin_date=?, week_no=?, description=? WHERE col_key=?',
                  (nb.isoformat(), wk, desc2, r['col_key']))
        n_col += 1
    for r in cards:
        due = parse(r['due'])
        if not due:
            continue
        nb = due - datetime.timedelta(days=SHIFT_DAYS)
        c.execute('UPDATE cards SET begin=?, week_no=? WHERE card_id=?',
                  (nb.isoformat(), week_list(nb, due), r['card_id']))
        n_card += 1
    c.commit()

    # 回读校验
    bad_col = c.execute("SELECT COUNT(*) FROM board_columns WHERE begin_date<>'' AND due_date<>'' AND begin_date>due_date").fetchone()[0]
    eq_col = c.execute("SELECT COUNT(*) FROM board_columns WHERE begin_date<>'' AND begin_date=due_date").fetchone()[0]
    bad_card = c.execute("SELECT COUNT(*) FROM cards WHERE deleted=0 AND begin<>'' AND due<>'' AND begin>due").fetchone()[0]
    eq_card = c.execute("SELECT COUNT(*) FROM cards WHERE deleted=0 AND begin<>'' AND begin=due").fetchone()[0]
    print('更新：板块 %d / 事项 %d' % (n_col, n_card))
    print('校验：板块 begin>due=%d、begin==due=%d；事项 begin>due=%d、begin==due=%d'
          % (bad_col, eq_col, bad_card, eq_card))
    for r in c.execute("SELECT column_name, begin_date, due_date, week_no FROM board_columns "
                       "WHERE col_key='B1796351884618::预算编制与跟踪'"):
        print('样例板块：', dict(r))
    for r in c.execute("SELECT card_name, begin, due, week_no FROM cards WHERE deleted=0 "
                       "ORDER BY card_id LIMIT 1"):
        print('样例事项：', dict(r))
    c.close()
    return 0 if (bad_col == 0 and bad_card == 0 and eq_col == 0 and eq_card == 0) else 1


if __name__ == '__main__':
    sys.exit(main())
