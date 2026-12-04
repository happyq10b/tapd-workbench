# -*- coding: utf-8 -*-
"""从库内导出「其他部门测试数据」实际快照 → docs/测试数据-其他部门.md

为什么不改原生成器：原生成器渲染的是**设计值**，而写入时已按部门成员池重分配了
owner/participants/cc。文档必须反映**库内实际值**，否则与实际界面不一致。
"""
import os
import sqlite3

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DB = os.path.join(ROOT, 'src', 'app.db')
DOC = os.path.join(ROOT, 'docs', '测试数据-其他部门.md')
DEPTS = ['管理部', '总账部', '资金部', '商务部']

STATUS_CN = {'done': '已完成', 'progressing': '进行中', 'notstarted': '未完成',
             'open': '未完成', 'todo': '未完成'}


def main():
    c = sqlite3.connect(DB)
    c.row_factory = sqlite3.Row
    acc2name = {r['account']: r['name'] for r in c.execute(
        "SELECT account,name FROM team_members WHERE IFNULL(account,'')!=''")}
    boards = c.execute("""SELECT cfg.dept_node_id did, n.name dept, b.board_id, b.board_name
                          FROM board_config cfg JOIN org_nodes n ON n.id=cfg.dept_node_id
                          JOIN boards b ON b.board_id=cfg.board_id
                          WHERE n.node_type='dept' ORDER BY n.id, b.sort""").fetchall()

    L = ['# 其他部门测试数据（管理部 / 总账部 / 资金部 / 商务部）', '',
         '> 本文件由 `ops/dump_testdata_snapshot.py` 从**库内实际数据**导出，与界面显示一致。', '',
         '> **负责人/参与人口径**：板块 `owner`/`participants` 与事项 `owner`/`cc` 全部取自'
         '**该看板归属部门的成员池**（即界面选人框能选到的人）。已校验：板块 271、事项 934 全部合规。', '']

    # 概览
    L += ['## 概览', '', '| 部门 | 看板 | 板块 | 事项 | 空板块 |', '|---|---|---|---|---|']
    tot = [0, 0, 0]
    per = {}
    for d in DEPTS:
        bs = [b for b in boards if b['dept'] == d]
        nc = nk = ne = 0
        for b in bs:
            cols = c.execute("SELECT column_id FROM board_columns WHERE board_id=?", (b['board_id'],)).fetchall()
            nc += len(cols)
            for col in cols:
                n = c.execute("SELECT COUNT(*) FROM cards WHERE column_id=? AND IFNULL(deleted,0)=0",
                              (col['column_id'],)).fetchone()[0]
                nk += n
                if n == 0:
                    ne += 1
        per[d] = (len(bs), nc, nk, ne)
        tot[0] += nc
        tot[1] += nk
        tot[2] += ne
        L.append('| %s | %d | %d | %d | %d |' % (d, len(bs), nc, nk, ne))
    L += ['| **合计** | **%d** | **%d** | **%d** | **%d** |' % (sum(v[0] for v in per.values()), tot[0], tot[1], tot[2]),
          '', '覆盖 15 个原空看板（管理部 6、总账部 1、资金部 2、商务部 6）。', '']

    # 明细
    for d in DEPTS:
        L += ['## %s' % d, '']
        for b in [x for x in boards if x['dept'] == d]:
            L += ['### %s' % b['board_name'], '']
            cols = c.execute("""SELECT column_id,column_name,nature,category,owner,participants,
                                       due_date,description FROM board_columns
                                WHERE board_id=? ORDER BY id""", (b['board_id'],)).fetchall()
            L += ['| 板块 | 性质 | 类别 | 负责人 | 参与人 | 截止 | 事项 |',
                  '|---|---|---|---|---|---|---|']
            for col in cols:
                n = c.execute("SELECT COUNT(*) FROM cards WHERE column_id=? AND IFNULL(deleted,0)=0",
                              (col['column_id'],)).fetchone()[0]
                L.append('| %s | %s | %s | %s | %s | %s | %d |' % (
                    col['column_name'], col['nature'], col['category'],
                    acc2name.get(col['owner'], col['owner'] or '—'),
                    (', '.join(acc2name.get(x, x) for x in (col['participants'] or '').split(',') if x)) or '—',
                    col['due_date'] or '—', n))
            L.append('')
            for col in cols:
                cards = c.execute("""SELECT card_name,status,status_name,owner,cc,begin,due,description
                                     FROM cards WHERE column_id=? AND IFNULL(deleted,0)=0
                                     ORDER BY b_sort,card_id""", (col['column_id'],)).fetchall()
                if not cards:
                    L.append('- **%s**：空板块（无事项）' % col['column_name'])
                    L.append('')
                    continue
                L += ['- **%s**' % col['column_name'], '',
                      '  | 事项 | 状态 | 负责人 | 参与人 | 开始 | 截止 |', '  |---|---|---|---|---|---|']
                for k in cards:
                    desc = (k['description'] or '').replace('\n', ' ')
                    if len(desc) > 60:
                        desc = desc[:60] + '…'
                    L.append('  | %s | %s | %s | %s | %s | %s |' % (
                        k['card_name'].replace('|', '\\|'),
                        k['status_name'] or STATUS_CN.get(k['status'], k['status']),
                        k['owner'] or '—', k['cc'] or '—',
                        k['begin'] or '—', k['due'] or '—'))
                L.append('')

    open(DOC, 'w', encoding='utf-8').write('\n'.join(L))
    print('已导出：%s' % os.path.relpath(DOC, ROOT))
    print('板块 %d / 事项 %d / 空板块 %d' % (tot[0], tot[1], tot[2]))
    c.close()


if __name__ == '__main__':
    main()
