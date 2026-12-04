# -*- coding: utf-8 -*-
"""T-267i159 岗位约束数据治理：部门长不可担任板块负责人 + 组长补组员身份。

用户口径（2026-12-04）：
  ① 板块的负责人不能是部门长 → 存量 5 个板块改派给同组组员/组长；
  ② 组长也要有组员的身份 → 给仅 group_leader 任命的组长补一条同组 member 任命
     （多岗并存，周报可切「组员」视角；与 wtt 现状一致）。

用法（项目根运行）：
    python ops/fix_owner_roles.py            # 预览
    python ops/fix_owner_roles.py --apply    # 备份 → 写库 → 复核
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
CSV_OUT = os.path.join(OPS, 'fix_owner_roles_%s.csv' % STAMP)


def q(c, sql, args=()):
    return [dict(r) for r in c.execute(sql, args).fetchall()]


def main():
    apply = '--apply' in sys.argv
    from app.app import _member_group_ids

    c = sqlite3.connect(DB, timeout=30)
    c.execute('PRAGMA busy_timeout=30000')
    c.row_factory = sqlite3.Row

    appts = defaultdict(lambda: defaultdict(set))     # acc -> gid -> {role_key}
    node_of = {}                                      # (acc, role_key) -> node_id
    for r in q(c, """SELECT m.account AS acc, m.name AS name, a.role_key AS rk,
                            a.node_id AS nid, n.name AS nname, n.node_type AS ntype
                     FROM org_appointments a
                     JOIN team_members m ON m.id=a.member_id
                     JOIN org_nodes n ON n.id=a.node_id
                     WHERE IFNULL(m.account,'')<>''"""):
        appts[r['acc']][r['nid']].add(r['rk'])
        node_of[(r['acc'], r['rk'])] = (r['nid'], r['nname'], r['ntype'])

    def is_dept_head(acc):
        return any('dept_head' in ks for ks in appts.get(acc or '', {}).values())

    members = {m['account']: m for m in q(c, """SELECT m.account AS account, m.name AS name, m.status AS status
                                               FROM team_members m JOIN users u ON u.username=m.account""")}
    active = {a for a, m in members.items() if (m['status'] or '') != 'departed'}

    def pure_member(acc):
        rs = set()
        for ks in appts.get(acc or '', {}).values():
            rs |= ks
        return 'member' in rs and 'group_leader' not in rs and 'dept_head' not in rs

    def leader(acc):
        rs = set()
        for ks in appts.get(acc or '', {}).values():
            rs |= ks
        return 'group_leader' in rs and 'dept_head' not in rs

    # ---------- ① 部门长负责的板块改派 ----------
    boards = {b['board_id']: b for b in q(c, "SELECT board_id, board_name, owner FROM boards WHERE IFNULL(archived,0)=0")}
    cols = q(c, """SELECT bc.col_key, bc.board_id, bc.column_name, bc.owner
                   FROM board_columns bc JOIN boards b ON b.board_id=bc.board_id
                   WHERE IFNULL(b.archived,0)=0
                   ORDER BY bc.board_id, bc.column_name""")
    by_board = defaultdict(list)
    for x in cols:
        by_board[x['board_id']].append(x)

    plan = []
    rotate = defaultdict(int)
    for x in cols:
        ow = (x['owner'] or '').strip()
        if not ow or not is_dept_head(ow):
            continue
        b = boards.get(x['board_id']) or {}
        # 候选：看板负责人所在组的组员优先，其次组长；看板无组 → 同看板其他负责人
        cands = []
        gb = _member_group_ids(b.get('owner') or '')
        if gb:
            for acc in sorted(active):
                if acc == ow or is_dept_head(acc):
                    continue
                if set(appts.get(acc, {})) & gb and (pure_member(acc) or leader(acc)):
                    cands.append(acc)
            cands.sort(key=lambda a: (0 if pure_member(a) else 1, a))
        if not cands:
            for y in by_board.get(x['board_id'], []):
                a = (y['owner'] or '').strip()
                if a and a != ow and a in active and not is_dept_head(a):
                    cands.append(a)
            cands = sorted(set(cands))
        if not cands:
            continue
        new = cands[rotate[x['board_id']] % len(cands)]
        rotate[x['board_id']] += 1
        plan.append({'col_key': x['col_key'], 'board_name': b.get('board_name', ''),
                     'column_name': x['column_name'], 'old_owner': ow,
                     'new_owner': new,
                     'old_name': members.get(ow, {}).get('name', ow),
                     'new_name': members.get(new, {}).get('name', new)})

    print('① 部门长负责的板块：%d 个' % len(plan))
    for p in plan:
        print('   %-16s | %-24s | %s(%s) → %s(%s)' % (p['board_name'][:16], p['column_name'][:24],
                                                      p['old_name'], p['old_owner'], p['new_name'], p['new_owner']))

    # ---------- ② 组长补 member 任命 ----------
    add_appts = []
    for acc, gmap in appts.items():
        if 'group_leader' not in {k for ks in gmap.values() for k in ks}:
            continue
        if is_dept_head(acc):
            continue
        for gid, ks in gmap.items():
            if 'group_leader' in ks and 'member' not in ks:
                nd = q(c, "SELECT id, name FROM org_nodes WHERE id=?", (gid,))
                if not nd:
                    continue
                # 同节点已有 member 任命？（无则补）
                dup = q(c, """SELECT 1 AS hit FROM org_appointments a JOIN team_members m ON m.id=a.member_id
                              WHERE m.account=? AND a.node_id=? AND a.role_key='member' LIMIT 1""", (acc, gid))
                if not dup:
                    add_appts.append({'account': acc, 'name': members.get(acc, {}).get('name', acc),
                                      'node_id': gid, 'node_name': nd[0]['name']})
    print('\n② 需补组员(member)任命：%d 条' % len(add_appts))
    for a in add_appts:
        print('   %s(%s) @ %s' % (a['name'], a['account'], a['node_name']))

    with open(CSV_OUT, 'w', encoding='utf-8-sig', newline='') as f:
        w = csv.writer(f)
        w.writerow(['类型', '看板/节点', '板块/账号', '原值', '新值'])
        for p in plan:
            w.writerow(['板块改派', p['board_name'], p['column_name'],
                        '%s(%s)' % (p['old_name'], p['old_owner']),
                        '%s(%s)' % (p['new_name'], p['new_owner'])])
        for a in add_appts:
            w.writerow(['补组员任命', a['node_name'], a['account'], 'group_leader', 'group_leader + member'])
    print('清单：%s' % CSV_OUT)

    if not apply:
        print('\n[dry-run] 未修改；确认后加 --apply')
        c.close()
        return 0

    bak = os.path.join(OPS, 'backup_db_%s_owner_roles.db' % datetime.now().strftime('%Y%m%d'))
    if os.path.exists(bak):
        bak = bak.replace('.db', '_%s.db' % STAMP)
    c.execute('VACUUM INTO ?', (bak,))
    print('\n备份：%s (%d bytes)' % (bak, os.path.getsize(bak)))

    before_cols = q(c, 'SELECT COUNT(*) AS n FROM board_columns')[0]['n']
    before_appts = q(c, 'SELECT COUNT(*) AS n FROM org_appointments')[0]['n']
    mid = {}
    for p in plan:
        c.execute('UPDATE board_columns SET owner=? WHERE col_key=?', (p['new_owner'], p['col_key']))
    for a in add_appts:
        if a['account'] not in mid:
            r = q(c, "SELECT id FROM team_members WHERE account=?", (a['account'],))
            mid[a['account']] = r[0]['id'] if r else None
        if mid[a['account']]:
            c.execute("""INSERT INTO org_appointments(node_id, member_id, role_key, is_primary, created_at)
                         VALUES (?,?,'member',0,datetime('now'))""", (a['node_id'], mid[a['account']]))
    c.commit()
    after_cols = q(c, 'SELECT COUNT(*) AS n FROM board_columns')[0]['n']
    after_appts = q(c, 'SELECT COUNT(*) AS n FROM org_appointments')[0]['n']
    print('写库：板块行 %d→%d；任命行 %d→%d（预期 +%d）' % (
        before_cols, after_cols, before_appts, after_appts, len(add_appts)))

    # 复核
    left = q(c, """SELECT bc.column_name, b.board_name, bc.owner FROM board_columns bc
                   JOIN boards b ON b.board_id=bc.board_id WHERE IFNULL(b.archived,0)=0""")
    dh = [x for x in left if is_dept_head(x['owner'])]
    print('复核：部门长仍任板块负责人 %d 个' % len(dh))
    for x in dh[:5]:
        print('   ', x)
    c.close()
    return 0 if not dh and before_cols == after_cols and after_appts == before_appts + len(add_appts) else 1


if __name__ == '__main__':
    sys.exit(main())
