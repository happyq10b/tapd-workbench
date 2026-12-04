#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""为「其他部门」空看板生成测试数据（板块 + 事项）—— 生成文档 / 导入数据库。

用法：
    python ops/seed_testdata_other_depts.py            # 只生成文档（docs/测试数据-其他部门.md）
    python ops/seed_testdata_other_depts.py --apply    # 写入本地库（幂等：同看板同板块名跳过）

数据定义见 ops/testdata_other_depts.py（含字段口径与场景标注）。
写库字段严格对齐核算部现有数据：board_columns 17 个必填字段、cards 的默认值取自现有行。
"""
import os
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)

import sqlite3  # noqa: E402

from testdata_other_depts import ACCOUNTS, DATA, TEST_CASES  # noqa: E402

DB = os.path.join(ROOT, 'src', 'app.db')
DOC = os.path.join(ROOT, 'docs', '测试数据-其他部门.md')

STATUS_MAP = {
    'done': '已完成', 'progressing': '进行中', 'notstarted': '未完成',
    'open': '未完成', 'todo': '未完成',
}


def dept_board_map(c):
    """部门 → [(board_id, board_name)]（按 board_config.dept_node_id 关联）。"""
    out = {}
    for r in c.execute("""SELECT n.name dept, b.board_id, b.board_name
                          FROM board_config bc
                          JOIN org_nodes n ON n.id = bc.dept_node_id
                          JOIN boards b ON b.board_id = bc.board_id
                          WHERE n.node_type='dept' ORDER BY n.id, b.sort"""):
        out.setdefault(r['dept'], []).append((r['board_id'], r['board_name']))
    return out


def gen_id(prefix, seq):
    """19 位数字 id（前缀区分于既有数据，避免撞号）。"""
    return '%s%09d' % (prefix, (int(time.time()) % 100000 + seq) % 10 ** 9)


def card_defaults(c):
    """从现有 cards 取一条作为默认值模板（必填字段极多）。"""
    r = c.execute("""SELECT * FROM cards WHERE IFNULL(deleted,0)=0 LIMIT 1""").fetchone()
    d = dict(r) if r else {}
    d.pop('card_id', None)
    return d


def plan(c):
    """构建写入计划：{dept, board_id, board_name, col, cards:[...]}。"""
    dmap = dept_board_map(c)
    existing = {(r['board_id'], r['column_name']) for r in
                c.execute("SELECT board_id, column_name FROM board_columns")}
    tpl = card_defaults(c)
    items, seq = [], 0
    for dept, boards in DATA.items():
        for board_name, cols in boards.items():
            match = [b for b in dmap.get(dept, []) if b[1] == board_name]
            if not match:
                items.append({'dept': dept, 'board_name': board_name, 'error': '看板不存在或不属于该部门'})
                continue
            bid = match[0][0]
            for col in cols:
                seq += 1
                items.append({
                    'dept': dept, 'board_id': bid, 'board_name': board_name,
                    'col': col, 'skip': (bid, col['name']) in existing, 'seq': seq,
                })
    return items, tpl


def render_doc(items):
    lines = ['# 其他部门测试数据（管理部 / 总账部 / 资金部 / 商务部）', '',
             '> 参照核算部现有数据的命名方式、层级与字段口径生成；'
             '**不写生产库**，由 `ops/seed_testdata_other_depts.py --apply` 写入本地库（幂等）。', '']
    # 概览
    tot_c = sum(1 for i in items if 'col' in i)
    tot_k = sum(len(i['col']['cards']) for i in items if 'col' in i)
    lines += ['## 概览', '', '| 部门 | 看板 | 板块数 | 事项数 |', '|---|---|---|---|']
    for dept, boards in DATA.items():
        bnames = list(boards.keys())
        nc = sum(len(v) for v in boards.values())
        nk = sum(len(col['cards']) for v in boards.values() for col in v)
        lines.append('| %s | %s | %d | %d |' % (dept, '、'.join(bnames), nc, nk))
    n_boards = sum(len(v) for v in DATA.values())
    lines += ['', '合计：**%d 个板块 / %d 条事项**（覆盖 %d 个空看板）' % (tot_c, tot_k, n_boards), '']
    # 明细
    for dept, boards in DATA.items():
        lines += ['## %s' % dept, '']
        for board_name, cols in boards.items():
            lines += ['### %s' % board_name, '',
                      '| 板块 | 性质 | 类别 | 负责人 | 参与人 | 截止 | 事项 | 场景 |',
                      '|---|---|---|---|---|---|---|---|']
            for col in cols:
                lines.append('| %s | %s | %s | %s | %s | %s | %d | %s |' % (
                    col['name'], col['nature'], col['category'],
                    ACCOUNTS.get(col['owner'], col['owner']), col['participants'] or '—',
                    col['due_date'] or '—', len(col['cards']), col.get('note', '')))
            lines.append('')
            for col in cols:
                if not col['cards']:
                    lines.append('- **%s**：空板块（无事项），用于空状态验证' % col['name'])
                    continue
                lines.append('- **%s**' % col['name'])
                lines.append('')
                lines.append('  | 事项 | 状态 | 负责人 | 开始 | 截止 | 说明 |')
                lines.append('  |---|---|---|---|---|---|')
                for k in col['cards']:
                    st = k.get('status_name') or STATUS_MAP.get(k['status'], '')
                    desc = (k.get('desc') or '').replace('\n', '<br>')
                    if len(desc) > 90:
                        desc = desc[:90] + '…'
                    lines.append('  | %s | %s | %s | %s | %s | %s |' % (
                        k['name'].replace('|', '\\|'), st, k['owner'],
                        k.get('begin') or '—', k.get('due') or '—', desc or '—'))
                lines.append('')
    # 测试用例
    lines += ['## 配套测试用例', '', '| 场景 | 数据位置与验证点 |', '|---|---|']
    for name, desc in TEST_CASES:
        lines.append('| %s | %s |' % (name, desc))
    lines += ['', '### 建议执行顺序', '',
              '1. **列表/详情正常渲染** → 随机抽 3 个板块，检查板块行字段（年份/类别/负责人/开始/截止/倒计时）与事项详情',
              '2. **空状态** → 逐个打开 8 个空板块，确认空态文案、统计 0、不报错',
              '3. **重复项** → 在「稽核工作事项」下看两条同名「费用报销单据抽检（月度）」；全局搜索「银行账户年检」应命中 2 个板块',
              '4. **相似项** → 搜「账龄」「帐龄」「合并」，确认都能命中且条目不串',
              '5. **长文本** → 打开两条超长标题事项，检查列表省略、tooltip、详情完整显示、复制标题',
              '6. **特殊字符** → 检查 & < > " \' % # 是否原样显示（不转义错乱、不破坏 DOM）',
              '7. **状态覆盖** → 按状态筛选，确认 done/progressing/notstarted/open/todo 均有命中',
              '8. **时间边界** → 检查无 due 的未完成事项是否显示「—」、倒计时是否留空而不报错', '']
    open(DOC, 'w', encoding='utf-8').write('\n'.join(lines))
    return DOC


def apply_db(c, items, tpl):
    c.isolation_level = None
    c.execute('BEGIN')
    try:
        n_col = n_card = 0
        seq = 0
        for it in items:
            if 'error' in it:
                print('  [SKIP] %s / %s：%s' % (it['dept'], it['board_name'], it['error']))
                continue
            col = it['col']
            if it['skip']:
                print('  [SKIP] 已存在：%s / %s / %s' % (it['dept'], it['board_name'], col['name']))
                continue
            seq += 1
            cid = gen_id('1162069798', seq)
            c.execute("""INSERT INTO board_columns
                (col_key,column_id,board_id,column_name,created_at,creator,nature,pinned,year,
                 copy_from,owner,participants,completion,description,due_date,category,sealed)
                VALUES (?,?,?,?,?,?,?,0,?,?,?,?,?,?,?,?,0)""", (
                it['board_id'] + '::' + col['name'], cid, it['board_id'], col['name'],
                time.strftime('%Y-%m-%d %H:%M:%S'), ACCOUNTS.get(col['owner'], col['owner']),
                col['nature'], '2026', '', col['owner'], col['participants'],
                'open', '', col['due_date'], col['category']))
            n_col += 1
            for idx, k in enumerate(col['cards'], start=1):
                n_card += 1
                cid_card = gen_id('1162069799', n_card)
                row = dict(tpl)
                row.update({
                    'card_id': cid_card, 'board_id': it['board_id'], 'board_name': it['board_name'],
                    'column_id': cid, 'column_name': col['name'],
                    'card_name': k['name'],
                    'status': k['status'], 'status_name': k.get('status_name') or STATUS_MAP.get(k['status'], ''),
                    'priority': '', 'creator': ACCOUNTS.get(col['owner'], col['owner']),
                    'owner': k['owner'], 'cc': k.get('cc', ''), 'follower': '',
                    'begin': k.get('begin', ''), 'due': k.get('due', ''), 'completed': k.get('completed', ''),
                    'created': time.strftime('%Y-%m-%d %H:%M:%S'), 'modified': time.strftime('%Y-%m-%d %H:%M:%S'),
                    'description': k.get('desc', ''), 'b_sort': str(idx),
                    'week_no': '', 'deleted': 0, 'pinned': 0, 'version': 1,
                })
                cols = ','.join(row.keys())
                ph = ','.join('?' * len(row))
                c.execute('INSERT INTO cards (%s) VALUES (%s)' % (cols, ph), tuple(row.values()))
        c.execute('COMMIT')
        print('已写入：板块 %d 个、事项 %d 条' % (n_col, n_card))
        return n_col, n_card
    except Exception as ex:
        c.execute('ROLLBACK')
        print('[ERROR] 已回滚：%s' % ex)
        raise


def main():
    apply = '--apply' in sys.argv
    c = sqlite3.connect(DB, timeout=30)
    c.row_factory = sqlite3.Row
    items, tpl = plan(c)
    doc = render_doc(items)
    print('文档已生成：%s' % os.path.relpath(doc, ROOT))
    total_col = sum(1 for i in items if 'col' in i)
    total_card = sum(len(i['col']['cards']) for i in items if 'col' in i)
    print('计划：板块 %d 个、事项 %d 条' % (total_col, total_card))
    errs = [i for i in items if 'error' in i]
    for e in errs:
        print('  [WARN] %s / %s：%s' % (e['dept'], e['board_name'], e['error']))
    if not apply:
        print('（未写入数据库；加 --apply 执行）')
        return 0
    apply_db(c, items, tpl)
    c.close()
    return 0


if __name__ == '__main__':
    sys.exit(main())
