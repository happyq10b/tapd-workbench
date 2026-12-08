"""T-267i237 一次性补齐：板块负责人/参与人 ⊇ 事项人员；看板 ACL ⊇ 板块人员

用户口径（2026-12-08）：
  「按结构要求，事项的负责人与参与人必须在板块的负责人与参与人中勾选（部门长除外），
    这里什么都没有，但事项确有！请补齐，记住是一次性补齐，不要影响整个平台功能！！」

规则层级（平台写入口径，见 _column_allowed_accounts / 板块创建时的静默剔除）：
  事项 owner/cc  ⊆  板块 owner/participants  ⊆  看板 owner/participants
存量数据在两层都有缺口（历史配置早于规则）：
  A. 板块池缺事项人员 → 板块池补 participants；
  B. 板块人员不在看板 ACL → 读接口会把这些人员过滤掉（列表显示「负责人 —」）→ 看板 participants 补齐。

安全边界：
  · 只**追加**人员，不删除任何现有配置；部门长（dept_head）按用户口径豁免，不参与补齐；
  · 受影响的看板仅 3 个：经营分析工作（在岗，hfc 本已通过组长范围可见）、
    海南工作专项 / 综合工作事项（均已封存，可见性无影响）；统筹事项仅 +dsy（管理员）。
  · 备份：--apply 前自动写 ops/backup_db_<时间>_col_pool.db

用法：
  python ops/fix_t267i237_column_pool.py --dry-run
  python ops/fix_t267i237_column_pool.py --apply
"""
import os
import sqlite3
import sys
from datetime import datetime

DB = os.path.join('src', 'app.db')


def split(s):
    return [x.strip() for x in str(s or '').replace('；', ';').replace('，', ';').replace(',', ';').split(';') if x.strip()]


def join(seq):
    return ','.join(seq)


def load(conn):
    conn.row_factory = sqlite3.Row
    acc2name = {}
    name2acc = {}
    for m in conn.execute("SELECT account,name FROM team_members WHERE IFNULL(account,'')<>''"):
        acc2name[m['account']] = m['name'] or m['account']
        if m['name']:
            name2acc[m['name']] = m['account']
    dept_heads = {r['account'] for r in conn.execute(
        """SELECT m.account FROM org_appointments a JOIN team_members m ON m.id=a.member_id
           WHERE a.role_key='dept_head'""")}
    return acc2name, name2acc, dept_heads


def to_account(name_or_acc, name2acc, acc2name):
    if name_or_acc in acc2name:
        return name_or_acc
    return name2acc.get(name_or_acc, '')


def plan(conn):
    acc2name, name2acc, dept_heads = load(conn)
    col_fix, board_fix = [], []
    boards = {r['board_id']: dict(r) for r in conn.execute(
        'SELECT board_id,board_name,owner,participants,archived FROM boards')}
    cols = [dict(r) for r in conn.execute(
        'SELECT board_id,column_id,column_name,owner,participants FROM board_columns')]
    for col in cols:
        cards = [dict(x) for x in conn.execute(
            "SELECT owner,cc FROM cards WHERE board_id=? AND column_id=? AND IFNULL(deleted,0)=0",
            (col['board_id'], col['column_id']))]
        if not cards:
            continue
        need = set()
        for x in cards:
            for f in (x['owner'], x['cc']):
                for nm in split(f):
                    a = to_account(nm, name2acc, acc2name)
                    if a and a not in dept_heads:
                        need.add(a)
        pool = set(split(col['owner'])) | set(split(col['participants']))
        miss = sorted(need - pool)
        if miss:
            col_fix.append({'board_id': col['board_id'], 'column_id': col['column_id'],
                            'board': boards[col['board_id']]['board_name'],
                            'col': col['column_name'], 'add': miss,
                            'old': col['participants'] or ''})
    # 板块池 → 看板 ACL（用补齐后的列池计算）
    add_by_col = {(x['board_id'], x['column_id']): x['add'] for x in col_fix}
    for col in cols:
        pool = set(split(col['owner'])) | set(split(col['participants'])) | set(add_by_col.get((col['board_id'], col['column_id']), []))
        b = boards[col['board_id']]
        acl = set(split(b['owner'])) | set(split(b['participants']))
        miss = sorted(pool - acl)
        if miss:
            board_fix.append({'board_id': col['board_id'], 'board': b['board_name'],
                              'archived': bool(b['archived']), 'add': miss,
                              'old': b['participants'] or ''})
    # 合并同一看板的多条缺口
    merged = {}
    for x in board_fix:
        m = merged.setdefault(x['board_id'], {'board_id': x['board_id'], 'board': x['board'],
                                             'archived': x['archived'], 'add': set(), 'old': x['old']})
        m['add'] |= set(x['add'])
    board_fix = [dict(x, add=sorted(x['add'])) for x in merged.values()]
    return col_fix, board_fix


def main():
    apply = '--apply' in sys.argv
    conn = sqlite3.connect(DB, timeout=20)
    try:
        col_fix, board_fix = plan(conn)
        print('== 板块池补齐（事项人员 → 板块参与人）', len(col_fix), '个板块')
        for x in col_fix:
            print('  [%s] %s ← %s' % (x['board'], x['col'], ','.join(x['add'])))
        print('== 看板 ACL 补齐（板块人员 → 看板参与人）', len(board_fix), '个看板')
        for x in board_fix:
            print('  %s（%s）← %s' % (x['board'], '封存' if x['archived'] else '在岗', ','.join(x['add'])))
        if not col_fix and not board_fix:
            print('无需补齐')
            return 0
        if not apply:
            print('\n[dry-run] 未写入。加 --apply 执行（自动备份）。')
            return 0
        bak = os.path.join('ops', 'backup_db_%s_col_pool.db' % datetime.now().strftime('%Y%m%d_%H%M'))
        dst = sqlite3.connect(bak)
        with dst:
            conn.backup(dst)
        dst.close()
        print('已备份:', bak)
        with conn:
            for x in col_fix:
                parts = split(x['old'])
                parts += [a for a in x['add'] if a not in parts]
                conn.execute('UPDATE board_columns SET participants=? WHERE board_id=? AND column_id=?',
                             (join(parts), x['board_id'], x['column_id']))
            for x in board_fix:
                parts = split(x['old'])
                parts += [a for a in x['add'] if a not in parts]
                conn.execute('UPDATE boards SET participants=? WHERE board_id=?',
                             (join(parts), x['board_id']))
        print('已写入')
        return 0
    finally:
        conn.close()


if __name__ == '__main__':
    sys.exit(main())
