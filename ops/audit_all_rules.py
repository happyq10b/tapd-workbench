# -*- coding: utf-8 -*-
"""T-267i161 全量业务规则审计（只读，一次校验所有要求）。

用途：对当前库中的全部看板 / 板块 / 事项 / 架构任命 / 周报挂靠做**集成校验**，
输出 通过 / 失败 / 警告 三类结果，定位到具体对象；有 ERROR 时退出码 1。

规则分组：
  A 结构完整性   —— 外键、唯一性、命名、层级、挂靠引用
  B 人员范围岗位 —— 板块/事项负责人与参与人是否在上级池内、部门长/同组/组长组员身份
  C 时间与枚举   —— 开始≤截止、周数格式、类别/性质/完成情况/状态枚举、完成一致性
  D 看板与架构   —— 归属部门有效、封存解绑、已删节点看板封存、封存元数据
  E 周报链       —— 每组有组长、组长兼组员（与 B 同源）
  F 测试数据健康 —— 每板块至少 1 事项、负责人角色分布（INFO）

口径与前端选人池一致（colPickPool / cardPickPool）：
  · 看板池 = 看板负责人 + 参与人 + 协同部门成员；
  · 板块池 = 板块负责人 + 参与人（板块未登记回退看板池）；
  · 事项负责人/参与人必须在板块池内（姓名/账号双口径）。

用法：
    python ops/audit_all_rules.py            # 控制台 + JSON 报告
    python ops/audit_all_rules.py --json out.json
退出码：0 = 无 ERROR；1 = 存在 ERROR（WARN/INFO 不阻断）。
"""
import json
import os
import re
import sqlite3
import sys
from collections import Counter, defaultdict
from datetime import datetime

OPS = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(OPS)
sys.path.insert(0, os.path.join(ROOT, 'src'))
os.environ.setdefault('APP_SECRET', 'local-dev-secret-not-for-production')

DB = os.path.join(ROOT, 'src', 'app.db')
WEEK_RE = re.compile(r'^\d{4}年第\d{1,2}周$')

# 与后端常量同源（src/app/app.py）
COLUMN_NATURES = {'日常', '专项'}
COLUMN_COMPLETIONS = ('notstarted', 'progressing', 'done', 'open')
COLUMN_CATEGORIES = ('年度重点工作', '业财融合工作', '财务数智化工作', '其他重点工作', '文化及团队建设')
CARD_STATUS = ('open', 'progressing', 'done', 'notstarted')
CARD_STATUS_LEGACY = ('todo',)          # TAPD 历史状态（导入映射 todo→open，前端兼容显示）
STATUS_NAME = {'open': '未完成', 'progressing': '进行中', 'done': '已完成', 'notstarted': '未开始'}
INCLUDE_SEALED = '--include-sealed' in sys.argv   # 默认跳过封存看板的人员/时间规则（不可见）
# 演示/测试看板：无业务架构归属，人员/时间规则仅作提示（不计 ERROR）
EXEMPT_BOARD_NAMES = {'展示案例', '商务测试', 'T260owner校验测试板块'}


def week_key(w):
    """周数排序键：年*100+周号（字符串排序会让 第10周 < 第2周）。"""
    m = re.match(r'^(\d{4})年第(\d{1,2})周$', (w or '').strip())
    return (int(m.group(1)) * 100 + int(m.group(2))) if m else -1
ROLE_NODE_OK = {
    'group': {'group_leader', 'member'},
    # 专项小组与常规小组岗位相同（T-267i202 起支持）
    'special': {'group_leader', 'member'},
    'dept': {'dept_head', 'dept_clerk', 'dept_backbone'},
    'center': {'center_head', 'center_clerk', 'center_backbone', 'gm'},
}


def split_list(s):
    return [x.strip() for x in (s or '').replace('；', ';').replace(',', ';').split(';') if x.strip()]


def load():
    from app.app import _member_group_ids, _dept_node_of_board
    c = sqlite3.connect(DB, timeout=30)
    c.execute('PRAGMA busy_timeout=30000')
    c.row_factory = sqlite3.Row

    def q(sql, args=()):
        return [dict(r) for r in c.execute(sql, args).fetchall()]

    ctx = {}
    ctx['boards'] = {b['board_id']: b for b in q('SELECT * FROM boards')}
    ctx['cols'] = q('SELECT * FROM board_columns ORDER BY board_id, column_name')
    ctx['cards'] = q('SELECT * FROM cards WHERE deleted=0 ORDER BY card_id')
    ctx['cfgs'] = {r['board_id']: r for r in q('SELECT * FROM board_config')}
    ctx['wgs'] = q('SELECT * FROM workgroups')
    ctx['nodes'] = {n['id']: n for n in q('SELECT * FROM org_nodes')}
    ctx['members'] = q('SELECT * FROM team_members')
    ctx['users'] = {u['username'] for u in q('SELECT username FROM users')}
    ctx['appts'] = q("""SELECT a.node_id AS node_id, a.role_key AS role_key, m.account AS account,
                               m.name AS name, n.node_type AS node_type, n.name AS node_name
                        FROM org_appointments a
                        JOIN team_members m ON m.id=a.member_id
                        JOIN org_nodes n ON n.id=a.node_id
                        WHERE IFNULL(m.account,'')<>'' """)
    ctx['dh'] = {r['account'] for r in q("""SELECT DISTINCT m.account AS account FROM org_appointments a
                                            JOIN team_members m ON m.id=a.member_id
                                            WHERE a.role_key='dept_head' AND IFNULL(m.account,'')<>'' """)}
    ctx['leaders'] = {r['account'] for r in q("""SELECT DISTINCT m.account AS account FROM org_appointments a
                                                 JOIN team_members m ON m.id=a.member_id
                                                 WHERE a.role_key='group_leader' AND IFNULL(m.account,'')<>''""")}
    ctx['member_accs'] = {r['account'] for r in q("""SELECT DISTINCT m.account AS account FROM org_appointments a
                                                     JOIN team_members m ON m.id=a.member_id
                                                     WHERE a.role_key='member' AND IFNULL(m.account,'')<>''""")}
    ctx['acc_name'] = {m['account']: (m['name'] or m['account']) for m in ctx['members'] if m['account']}
    ctx['name_acc'] = {v: k for k, v in ctx['acc_name'].items()}
    ctx['member_by_acc'] = {m['account']: m for m in ctx['members'] if m['account']}
    ctx['cfg_dept_nodes'] = {bid: (r.get('dept_node_id') or 0) for bid, r in ctx['cfgs'].items()}
    # T-267i159b：看板归属节点（失效 id 按归属部门名回退，与后端同口径）
    ctx['board_dept_node'] = {bid: (_dept_node_of_board((r.get('dept') or ''),
                                                        r.get('dept_node_id') or 0) or 0)
                               for bid, r in ctx['cfgs'].items()}
    ctx['collab'] = {bid: split_list(r.get('collab_depts') or '') for bid, r in ctx['cfgs'].items()}
    c.close()

    # 组归属（复用后端同源实现）
    ctx['group_of'] = {}
    for m in ctx['members']:
        acc = m['account']
        if acc:
            ctx['group_of'][acc] = _member_group_ids(acc)
    return ctx


def build_pools(ctx):
    """看板池 / 板块池（与前端 colPickPool / cardPickPool 同口径）。"""
    dep_of = {}
    for m in ctx['members']:
        dep_of[m['account']] = {x.strip() for x in (m['departments'] or '').replace(';', ',').split(',') if x.strip()}
    bp = {}
    for bid, b in ctx['boards'].items():
        pool = set()
        if (b.get('owner') or '').strip():
            pool.add(b['owner'].strip())
        pool |= {x.strip() for x in (b.get('participants') or '').split(',') if x.strip()}
        cd = ctx['collab'].get(bid) or []
        if cd:
            for acc, ds in dep_of.items():
                if ds & set(cd):
                    pool.add(acc)
        bp[bid] = {x for x in pool if x}
    cp = {}
    for x in ctx['cols']:
        p = set()
        if (x.get('owner') or '').strip():
            p.add(x['owner'].strip())
        p |= {a.strip() for a in (x.get('participants') or '').split(',') if a.strip()}
        cp[(x['board_id'], x['column_name'])] = {a for a in p if a} or bp.get(x['board_id'], set())
    return bp, cp


class Report:
    def __init__(self):
        self.items = []

    def add(self, rid, level, name, violations):
        self.items.append({'id': rid, 'level': level, 'name': name,
                           'ok': not violations, 'count': len(violations),
                           'violations': violations[:200]})

    def summary(self):
        err = sum(1 for x in self.items if not x['ok'] and x['level'] == 'ERROR')
        warn = sum(1 for x in self.items if not x['ok'] and x['level'] == 'WARN')
        info = sum(1 for x in self.items if x['level'] == 'INFO')
        return err, warn, info


def main():
    ctx = load()
    bp, cp = build_pools(ctx)
    R = Report()
    boards, cols, cards = ctx['boards'], ctx['cols'], ctx['cards']
    acc_name, name_acc = ctx['acc_name'], ctx['name_acc']
    users, dh = ctx['users'], ctx['dh']

    def sealed(bid):
        return bool((boards.get(bid) or {}).get('archived'))

    def skip(bid):
        """默认跳过封存看板（不可见；--include-sealed 时纳入）。"""
        return sealed(bid) and not INCLUDE_SEALED

    def exempt(bid):
        """演示/测试看板：人员/时间规则不计 ERROR（报告单独汇总）。"""
        return (boards.get(bid) or {}).get('board_name') in EXEMPT_BOARD_NAMES

    def n_of(a):
        return acc_name.get(a, a)

    def pool_names(pool):
        return {n_of(a) for a in pool} | set(pool)

    # ---------------- A. 结构完整性 ----------------
    R.add('A01', 'ERROR', '板块所属看板存在', [
        ['%s' % x['col_key'], 'board_id=%s 不在 boards' % x['board_id']]
        for x in cols if x['board_id'] not in boards])

    R.add('A02', 'ERROR', '板块 col_key = board_id::column_name', [
        [x['col_key'], '期望 %s::%s' % (x['board_id'], x['column_name'])]
        for x in cols if x['col_key'] != '%s::%s' % (x['board_id'], x['column_name'])])

    seen_key, seen_cid, dup_key, dup_cid = set(), set(), [], []
    for x in cols:
        if x['col_key'] in seen_key:
            dup_key.append([x['col_key'], 'col_key 重复'])
        seen_key.add(x['col_key'])
        k = (x['board_id'], x['column_id'] or '')
        if x['column_id']:
            if k in seen_cid:
                dup_cid.append(['%s/%s' % (x['board_id'], x['column_name']), 'column_id 重复 %s' % x['column_id']])
            seen_cid.add(k)
    R.add('A03', 'ERROR', '板块主键唯一（col_key / board+column_id）', dup_key + dup_cid)

    # A04 事项归属板块：未挂板块（历史卡片）→ WARN；引用了不存在的板块 → ERROR
    _col_name_set = {(y['board_id'], y['column_name']) for y in cols}
    _col_id_set = {(y['board_id'], y.get('column_id')) for y in cols if y.get('column_id')}
    orphan_cards, dangling_cards = [], []
    for x in cards:
        if skip(x['board_id']) or exempt(x['board_id']):
            continue
        has_any = bool((x.get('column_id') or '').strip() or (x.get('column_name') or '').strip())
        if not has_any:
            orphan_cards.append([x['card_id'] + ' ' + (x.get('card_name') or ''), '未归属任何板块（board 下无板块记录）'])
            continue
        if (x['board_id'], x.get('column_name')) in _col_name_set:
            continue
        if (x['board_id'], x.get('column_id')) in _col_id_set:
            continue
        dangling_cards.append([x['card_id'] + ' ' + (x.get('card_name') or ''),
                               'column_id=%s column_name=%s 无对应板块' % (x.get('column_id') or '',
                                                                        x.get('column_name') or '')])
    R.add('A04', 'ERROR', '事项引用的板块存在', dangling_cards)
    R.add('A04b', 'WARN', '事项已归属板块（未挂板块=历史卡片）', orphan_cards)

    # 事项 column_name 与板块元信息一致（按 column_id 精确）
    cid2name = {(y['board_id'], y.get('column_id')): y['column_name'] for y in cols if y.get('column_id')}
    R.add('A05', 'ERROR', '事项 column_name 与板块元信息一致', [
        [x['card_id'] + ' ' + (x['card_name'] or ''),
         'column_name=%s，板块为 %s' % (x.get('column_name'), cid2name[(x['board_id'], x.get('column_id'))])]
        for x in cards
        if (x['board_id'], x.get('column_id')) in cid2name
        and (x.get('column_name') or '') != cid2name[(x['board_id'], x.get('column_id'))]])

    card_by_id = {x['card_id']: x for x in cards}
    layer_bad, parent_bad = [], []
    for x in cards:
        if skip(x['board_id']) or exempt(x['board_id']):
            continue
        pid = (x.get('parent_id') or '').strip()
        if not pid:
            continue
        p = card_by_id.get(pid)
        if not p:
            parent_bad.append([x['card_id'] + ' ' + (x['card_name'] or ''), '父事项 %s 不存在/已删' % pid])
        elif (p.get('parent_id') or '').strip():
            layer_bad.append([x['card_id'] + ' ' + (x['card_name'] or ''), '父事项 %s 自身是子事项（层级>2）' % pid])
        elif p['board_id'] != x['board_id']:
            parent_bad.append([x['card_id'] + ' ' + (x['card_name'] or ''), '父事项属于其他看板 %s' % p['board_id']])
    R.add('A06', 'ERROR', '子事项父级有效且层级≤2', parent_bad + layer_bad)

    R.add('A07', 'ERROR', '看板名称/ID 完整且唯一', [
        [b['board_id'], 'board_name 为空'] for b in boards.values() if not (b.get('board_name') or '').strip()])

    R.add('A08', 'ERROR', '事项名称非空', [
        [x['card_id'], 'card_name 为空'] for x in cards if not (x.get('card_name') or '').strip()])

    R.add('A09', 'ERROR', '板块名称非空', [
        [x['col_key'], 'column_name 为空'] for x in cols if not (x.get('column_name') or '').strip()])

    # 架构挂靠引用：workgroups.boards 的看板必须存在且未封存（i155）
    wg_bad = []
    for w in ctx['wgs']:
        raw = (w.get('boards') or '').strip()
        if not raw or raw == '*':
            continue
        for bid in [b for b in raw.split(',') if b]:
            b = boards.get(bid)
            if not b:
                wg_bad.append(['workgroup:%s' % w['name'], '绑定看板 %s 不存在' % bid])
            elif b.get('archived'):
                wg_bad.append(['workgroup:%s' % w['name'], '绑定看板「%s」已封存（应解绑）' % b['board_name']])
    R.add('A10', 'ERROR', '架构挂靠看板存在且未封存', wg_bad)

    # ---------------- B. 人员范围与岗位 ----------------
    def lv(bid):
        return 'WARN' if sealed(bid) else 'ERROR'

    # 部门长管辖节点（含后代）——用于「只管自己架构下看板」判定
    _kids = defaultdict(list)
    for _n in ctx['nodes'].values():
        _kids[_n.get('parent_id') or 0].append(_n['id'])
    def _desc(nid):
        out = set()
        st = [nid]
        while st:
            cur = st.pop()
            if cur in out:
                continue
            out.add(cur)
            st += _kids.get(cur, [])
        return out
    _dh_scope = {}
    for _a in ctx['appts']:
        if _a['role_key'] == 'dept_head' and _a['account']:
            _dh_scope.setdefault(_a['account'], set()).update(_desc(_a['node_id']))

    b01, b02, b03, b04, b05, b06 = [], [], [], [], [], []
    for x in cols:
        bid, ow = x['board_id'], (x.get('owner') or '').strip()
        if skip(bid) or exempt(bid):
            continue
        b = boards.get(bid) or {}
        label = '%s / %s' % (b.get('board_name', bid), x['column_name'])
        if not ow:
            b01.append([label, '板块负责人为空'])
            continue
        if ow not in users:
            b02.append([label, '负责人 %s 无登录账号' % ow])
            continue
        if ow in _dh_scope and (_bdn := ctx['board_dept_node'].get(bid) or 0) and _bdn in _dh_scope[ow]:
            b03.append([label, '负责人 %s 是部门长（管辖该看板归属部门）' % n_of(ow)])
        # 同组（无法判定放行）
        bo = (b.get('owner') or '').strip()
        if bo and ctx['group_of'].get(ow) and ctx['group_of'].get(bo):
            if not (ctx['group_of'][ow] & ctx['group_of'][bo]):
                b04.append([label, '%s 与看板负责人 %s 不同组' % (n_of(ow), n_of(bo))])
        if ow not in bp.get(bid, set()):
            b05.append([label, '负责人 %s 不在看板池' % n_of(ow)])
        parts = {a.strip() for a in (x.get('participants') or '').split(',') if a.strip()}
        out = parts - bp.get(bid, set())
        if out:
            b06.append([label, '参与人不在看板池：%s' % '、'.join(n_of(a) for a in sorted(out))])
    R.add('B01', 'ERROR', '板块负责人必填', b01)
    R.add('B02', 'ERROR', '板块负责人是有效账号', b02)
    R.add('B03', 'ERROR', '部门长不担任自己管辖架构下看板的板块负责人', b03)
    R.add('B04', 'ERROR', '板块负责人与看板负责人同组', b04)
    R.add('B05', 'ERROR', '板块负责人 ∈ 看板选人池', b05)
    R.add('B06', 'ERROR', '板块参与人 ⊆ 看板选人池', b06)

    # T-267i188/i202：事项负责人/参与人特殊放行「本架构的部门长」（看板/板块层仍禁止）——
    #   审计池必须同口径，否则合法数据会被误报（本次实测遗留数据即触发）。
    def _dh_names_for(bid):
        nid = int(ctx['cfg_dept_nodes'].get(bid) or 0)
        if not nid:
            return set()
        return {a['name'] for a in ctx['appts']
                if a['role_key'] == 'dept_head' and a['account']
                and nid in _dh_scope.get(a['account'], set())}

    c07, c08, c09 = [], [], []
    for x in cards:
        bid = x['board_id']
        if skip(bid) or exempt(bid):
            continue
        pool = cp.get((bid, x.get('column_name'))) or bp.get(bid, set())
        pn = pool_names(pool) | _dh_names_for(bid)
        label = '%s / %s' % ((boards.get(bid) or {}).get('board_name', bid), x.get('card_name') or x['card_id'])
        owns = split_list(x.get('owner'))
        ccs = split_list(x.get('cc'))
        if not owns:
            c07.append([label, '事项负责人为空'])
        bad = [n for n in owns if n not in pn]
        if bad:
            c08.append([label, '负责人不在板块池：%s' % '、'.join(bad)])
        badc = [n for n in ccs if n not in pn]
        if badc:
            c09.append([label, '参与人不在板块池：%s' % '、'.join(badc)])
    R.add('C01', 'ERROR', '事项负责人必填', c07)
    R.add('C02', 'ERROR', '事项负责人 ∈ 板块选人池', c08)
    R.add('C03', 'ERROR', '事项参与人 ⊆ 板块选人池', c09)

    sub_bad = []
    for x in cards:
        if skip(x['board_id']) or exempt(x['board_id']):
            continue
        pid = (x.get('parent_id') or '').strip()
        if not pid or pid not in card_by_id:
            continue
        p = card_by_id[pid]
        allow = pool_names(set(split_list(p.get('owner'))) | set(split_list(p.get('cc'))) |
                           set(p.get('owner') or '') | set(p.get('cc') or ''))
        # 父事项 owner/cc 存姓名 → 允许集合 = 姓名集合
        allow = set(split_list(p.get('owner'))) | set(split_list(p.get('cc')))
        bad = [n for n in split_list(x.get('owner')) + split_list(x.get('cc')) if n not in allow]
        if bad:
            sub_bad.append([p.get('card_name') + ' → ' + (x.get('card_name') or x['card_id']),
                            '子事项人员不在父事项范围：%s' % '、'.join(bad)])
    R.add('C04', 'ERROR', '子事项负责人/参与人 ⊆ 父事项人员', sub_bad)

    # 看板负责人 / 参与人
    b11, b12 = [], []
    for b in boards.values():
        if skip(b['board_id']) or exempt(b['board_id']):
            continue
        bo = (b.get('owner') or '').strip()
        if bo and bo not in users:
            b11.append([b.get('board_name', b['board_id']), '看板负责人 %s 无账号' % bo])
        badp = [a for a in {x.strip() for x in (b.get('participants') or '').split(',') if x.strip()} if a not in users]
        if badp:
            b12.append([b.get('board_name', b['board_id']), '看板参与人无账号：%s' % '、'.join(sorted(badp))])
    R.add('B07', 'ERROR', '看板负责人是有效账号（或空）', b11)
    R.add('B08', 'ERROR', '看板参与人都是有效账号', b12)

    # T-267i166：同一小组「组长 ⇄ 组员」互斥（当选组长自动除名；取代原 B09「组长必兼组员」）
    b09 = []
    _gm = {}
    for a in ctx['appts']:
        if a['role_key'] in ('group_leader', 'member') and a['node_type'] in ('group', 'special'):
            _gm.setdefault((a['node_id'], a['account']), set()).add(a['role_key'])
    for (nid, acc), rs in _gm.items():
        if 'group_leader' in rs and 'member' in rs:
            b09.append([(ctx['nodes'].get(nid) or {}).get('name', str(nid)),
                        '%s 同时是本组组长与组员' % n_of(acc)])
    R.add('B09', 'ERROR', '同一小组组长与组员不可并存（组长优先，自动除名）', b09)

    # 任命岗位-节点类型匹配 / 重复任命
    role_node_bad, dup_appt = [], []
    seen_appt = set()
    for a in ctx['appts']:
        ok_roles = ROLE_NODE_OK.get(a['node_type'], set())
        if a['role_key'] not in ok_roles:
            role_node_bad.append(['%s@%s' % (n_of(a['account']), a['node_name']),
                                  '%s 不能任命在 %s 节点' % (a['role_key'], a['node_type'])])
        k = (a['node_id'], a['account'], a['role_key'])
        if k in seen_appt:
            dup_appt.append(['%s@%s' % (n_of(a['account']), a['node_name']), '%s 重复任命' % a['role_key']])
        seen_appt.add(k)
    R.add('B10', 'ERROR', '任命岗位与节点类型匹配', role_node_bad)
    R.add('B11', 'ERROR', '同人同节点同岗位不重复任命', dup_appt)

    # T-267i163：负责人自动从参与人除名（互斥不变量）
    b12, b13 = [], []
    for b in boards.values():
        if skip(b['board_id']) or exempt(b['board_id']):
            continue
        ow = (b.get('owner') or '').strip()
        if ow and ow in {x.strip() for x in (b.get('participants') or '').split(',') if x.strip()}:
            b12.append([b.get('board_name', b['board_id']), '负责人 %s 同时出现在参与人' % n_of(ow)])
    for x in cols:
        bid = x['board_id']
        if skip(bid) or exempt(bid):
            continue
        ow = (x.get('owner') or '').strip()
        parts = {a.strip() for a in (x.get('participants') or '').split(',') if a.strip()}
        if ow and ow in parts:
            b13.append(['%s / %s' % ((boards.get(bid) or {}).get('board_name', ''), x['column_name']),
                        '负责人 %s 同时出现在参与人' % n_of(ow)])
    R.add('B12', 'ERROR', '看板负责人不在参与人中', b12)
    R.add('B13', 'ERROR', '板块负责人不在参与人中', b13)

    # T-267i165：每人只隶属一个**常规小组**（专项小组不限）
    # T-267i174：取消「身兼骨干/文书的人跨组豁免」—— 该豁免只针对岗位本身（骨干/文书不占小组名额），
    #   组员/组长的任命一律按此规则校验（kpl 内控组组长 + 数字组组员 的漏检即源于此）。
    _grp_of = defaultdict(set)
    for a in ctx['appts']:
        if a['role_key'] in ('member', 'group_leader') and a['node_type'] == 'group':
            _grp_of[a['account']].add(a['node_id'])
    b14 = []
    for acc, gids in _grp_of.items():
        if len(gids) > 1:
            names = [(ctx['nodes'].get(g) or {}).get('name', str(g)) for g in gids]
            b14.append([n_of(acc), '隶属多个常规小组：%s' % '、'.join(names)])
    R.add('B14', 'ERROR', '每人只隶属一个常规小组（专项组不限）', b14)

    # T-267i175（用户 2026-12-07）：部门长不兼任组长/组员（常规组、专项组都算）
    _dh_set = {a['account'] for a in ctx['appts'] if a['role_key'] == 'dept_head' and a['account']}
    b15 = []
    for a in ctx['appts']:
        if (a['role_key'] in ('member', 'group_leader')
                and a['node_type'] in ('group', 'special')
                and a['account'] in _dh_set):
            rn = '组长' if a['role_key'] == 'group_leader' else '组员'
            b15.append([n_of(a['account']),
                        '部门长兼任「%s」%s' % ((ctx['nodes'].get(a['node_id']) or {}).get('name', ''), rn)])
    R.add('B15', 'ERROR', '部门长不兼任组长/组员', b15)

    # T-267i184（用户 2026-12-07）：部门长不兼任**自己架构下**看板/板块负责人（事项除外）
    _kids = defaultdict(list)
    for _nid, _n in ctx['nodes'].items():
        if not _n.get('deleted'):
            _kids[_n.get('parent_id')].append(_nid)

    def _subtree(nid):
        out, stack = {nid}, [nid]
        while stack:
            cur = stack.pop()
            for ch in _kids.get(cur, []):
                if ch not in out:
                    out.add(ch)
                    stack.append(ch)
        return out

    _dh_scope = defaultdict(set)
    for _a in ctx['appts']:
        if _a['role_key'] == 'dept_head':
            _dh_scope[_a['account']] |= _subtree(_a['node_id'])
    _node_by_name = {}
    for _nid, _n in ctx['nodes'].items():
        if not _n.get('deleted'):
            _node_by_name.setdefault(_n.get('name'), _nid)

    def _board_nid(bid):
        cfg = ctx['cfgs'].get(bid) or {}
        nid = int(cfg.get('dept_node_id') or 0)
        if nid and nid in ctx['nodes']:
            return nid
        return _node_by_name.get(cfg.get('dept') or '', 0)

    b16 = []
    for _b in (ctx['boards'] or {}).values():
        if _b.get('archived'):
            continue
        own = (_b.get('owner') or '').strip()
        if own and _board_nid(_b['board_id']) in _dh_scope.get(own, set()):
            b16.append([n_of(own), '看板负责人：%s' % (_b.get('board_name') or _b['board_id'])])
    for _c in ctx['cols']:
        _brow = ctx['boards'].get(_c['board_id']) or {}
        if _brow.get('archived'):
            continue                     # 封存看板只读，不计入（与看板负责人分支同口径）
        own = (_c.get('owner') or '').replace('；', ';').replace(',', ';')
        for _acc in {x.strip() for x in own.split(';') if x.strip()}:
            if _board_nid(_c['board_id']) in _dh_scope.get(_acc, set()):
                b16.append([n_of(_acc), '板块负责人：%s / %s'
                            % ((ctx['boards'].get(_c['board_id']) or {}).get('board_name', ''),
                               _c.get('column_name', ''))])
    R.add('B16', 'ERROR', '部门长不兼任自己架构下看板/板块负责人', b16)

    # T-267i184：流程岗位互斥（文书除外）—— 同一人同时拥有两个流程岗位
    # T-267i202（用户 2026-12-07）：**专项小组（special）允许跨组兼职** → 其组长/组员
    #   不占流程岗位名额，不计入互斥（否则合法的「常规组组长 + 专项组组员」会被误报）。
    _FLOW = ('center_head', 'gm', 'dept_head', 'group_leader', 'member')
    _flow = defaultdict(list)
    for _a in ctx['appts']:
        if _a['role_key'] in _FLOW and _a.get('node_type') != 'special':
            _flow[_a['account']].append('%s@%s' % (_a['role_key'],
                                                  (ctx['nodes'].get(_a['node_id']) or {}).get('name', '')))
    b17 = [[n_of(acc), '同时拥有流程岗位：' + '、'.join(v)] for acc, v in _flow.items() if len(v) > 1]
    R.add('B17', 'ERROR', '流程岗位不得兼任（文书类除外）', b17)

    # ---------------- C. 时间与枚举 ----------------
    t_begin, t_due, t_order, t_week, t_cat, t_nat, t_comp, t_done, t_year = ([] for _ in range(9))
    for x in cols:
        if skip(x['board_id']) or exempt(x['board_id']):
            continue
        b = boards.get(x['board_id']) or {}
        label = '%s / %s' % (b.get('board_name', x['board_id']), x['column_name'])
        beg = (x.get('begin_date') or '')[:10]
        due = (x.get('due_date') or '')[:10]
        if not beg:
            t_begin.append([label, '开始时间为空'])
        if not due:
            t_due.append([label, '截止时间为空'])
        if beg and due and beg > due:
            t_order.append([label, '开始 %s 晚于截止 %s' % (beg, due)])
        wk = (x.get('week_no') or '').strip()
        if wk:
            bad = [w for w in wk.split(';') if not WEEK_RE.match(w.strip())]
            if bad:
                t_week.append([label, '周数格式非法：%s' % ';'.join(bad)])
        cat = (x.get('category') or '').strip()
        if cat and cat not in COLUMN_CATEGORIES:
            t_cat.append([label, '类别非法：%s' % cat])
        nat = (x.get('nature') or '').strip()
        if nat and nat not in COLUMN_NATURES:
            t_nat.append([label, '性质非法：%s' % nat])
        comp = (x.get('completion') or '').strip()
        if comp and comp not in COLUMN_COMPLETIONS:
            t_comp.append([label, '完成情况非法：%s' % comp])
        yr = (x.get('year') or '').strip()
        if yr and not re.match(r'^\d{4}$', yr):
            t_year.append([label, '年份非法：%s' % yr])
    # 板块完成=done 时其下事项必须全 done（含子事项）
    for x in cols:
        if skip(x['board_id']) or exempt(x['board_id']):
            continue
        if (x.get('completion') or '') != 'done':
            continue
        bad = [c['card_name'] for c in cards if c['board_id'] == x['board_id']
               and c.get('column_name') == x['column_name'] and (c.get('status') or '') != 'done']
        if bad:
            t_done.append(['%s / %s' % ((boards.get(x['board_id']) or {}).get('board_name', ''), x['column_name']),
                           '板块已完成但 %d 个事项未完成（如 %s）' % (len(bad), bad[0])])
    R.add('C05', 'ERROR', '板块开始时间必填', t_begin)
    R.add('C06', 'ERROR', '板块截止时间必填', t_due)
    R.add('C07', 'ERROR', '板块开始 ≤ 截止', t_order)
    R.add('C08', 'ERROR', '板块周数格式合法', t_week)
    R.add('C09', 'ERROR', '板块类别属于标准枚举', t_cat)
    R.add('C10', 'ERROR', '板块性质属于标准枚举', t_nat)
    R.add('C11', 'ERROR', '板块完成情况属于标准枚举', t_comp)
    R.add('C12', 'ERROR', '板块完成=已完成时事项全部完成', t_done)
    R.add('C13', 'ERROR', '板块归属年份为 4 位数字', t_year)

    k_st, k_st_legacy, k_sn, k_wk, k_ord, k_sub = [], [], [], [], [], []
    for x in cards:
        if skip(x['board_id']) or exempt(x['board_id']):
            continue
        b = boards.get(x['board_id']) or {}
        label = '%s / %s' % (b.get('board_name', x['board_id']), x.get('card_name') or x['card_id'])
        st = (x.get('status') or '').strip()
        if st in CARD_STATUS_LEGACY:
            k_st_legacy.append([label, '历史状态 %s（建议规范化为 open）' % st])
        elif st not in CARD_STATUS:
            k_st.append([label, '状态非法：%s' % st])
        sn = (x.get('status_name') or '').strip()
        if st in STATUS_NAME and sn and sn != STATUS_NAME[st]:
            k_sn.append([label, 'status_name=%s 与 status=%s 不一致' % (sn, st)])
        wk = (x.get('week_no') or '').strip()
        if wk:
            parts = [w.strip() for w in wk.split(';') if w.strip()]
            if any(not WEEK_RE.match(w) for w in parts):
                k_wk.append([label, '周数格式非法：%s' % wk])
            elif parts != sorted(parts, key=week_key):
                k_wk.append([label, '多周未升序：%s' % wk])
        beg = (x.get('begin') or '')[:10]
        due = (x.get('due') or '')[:10]
        if beg and due and beg > due:
            k_ord.append([label, '开始 %s 晚于截止 %s' % (beg, due)])
        pid = (x.get('parent_id') or '').strip()
        if pid and pid in card_by_id:
            p = card_by_id[pid]
            pb, pd = (p.get('begin') or '')[:10], (p.get('due') or '')[:10]
            if beg and pb and beg < pb:
                k_sub.append([label, '起始 %s 早于父 %s' % (beg, pb)])
            if due and pd and due > pd:
                k_sub.append([label, '截止 %s 晚于父 %s' % (due, pd)])
    R.add('C14', 'ERROR', '事项状态属于标准枚举', k_st)
    R.add('C14b', 'WARN', '历史状态（todo）待规范化', k_st_legacy)
    R.add('C15', 'INFO', '事项状态文案与状态一致（派生列，仅提示）', k_sn)
    R.add('C16', 'ERROR', '事项周数格式合法且升序', k_wk)
    R.add('C17', 'ERROR', '事项开始 ≤ 截止', k_ord)
    R.add('C18', 'ERROR', '子事项时间在父事项范围内', k_sub)

    # T-267i163：事项负责人不在参与人中（互斥不变量）
    k_excl = []
    for x in cards:
        if skip(x['board_id']) or exempt(x['board_id']):
            continue
        ov = set(split_list(x.get('owner'))) & set(split_list(x.get('cc')))
        if ov:
            b = boards.get(x['board_id']) or {}
            k_excl.append(['%s / %s' % (b.get('board_name', ''), x.get('card_name') or x['card_id']),
                           '负责人同时出现在参与人：%s' % '、'.join(sorted(ov))])
    R.add('C19', 'ERROR', '事项负责人不在参与人中', k_excl)

    # ---------------- D. 看板与架构 ----------------
    d_dept, d_arch, d_meta = [], [], []
    for b in boards.values():
        bid = b['board_id']
        nid = ctx['cfg_dept_nodes'].get(bid) or 0
        if nid:
            n = ctx['nodes'].get(nid)
            if not n or (n.get('deleted') or 0):
                d_dept.append([b.get('board_name', bid), '归属部门节点 %s 不存在/已删除' % nid])
        arch = int(b.get('archived') or 0)
        if arch:
            if not (b.get('archived_at') or '').strip():
                d_meta.append([b.get('board_name', bid), '封存但缺少 archived_at'])
            if not (b.get('archived_by') or '').strip():
                d_meta.append([b.get('board_name', bid), '封存但缺少 archived_by'])
        else:
            if (b.get('archived_at') or '').strip() or (b.get('archived_by') or '').strip():
                d_meta.append([b.get('board_name', bid), '未封存但残留 archived_at/by'])
    # 已删除架构节点绑定的看板必须封存
    for w in ctx['wgs']:
        node_ids = [n['id'] for n in ctx['nodes'].values()
                    if (n.get('deleted') or 0) and (n.get('wg_id') or 0) == w['id']]
        if not node_ids:
            continue
        for bid in [x for x in (w.get('boards') or '').split(',') if x]:
            b = boards.get(bid)
            if b and not int(b.get('archived') or 0):
                d_arch.append([b.get('board_name', bid), '已删除架构节点仍绑定未封存看板'])
    R.add('D01', 'ERROR', '看板归属部门节点有效（未配置允许）', d_dept)
    R.add('D02', 'ERROR', '已删除架构节点的看板必须封存', d_arch)
    R.add('D03', 'WARN', '看板封存元数据一致', d_meta)

    # ---------------- E. 周报链 ----------------
    e_leader = []
    group_nodes = [n for n in ctx['nodes'].values() if n['node_type'] == 'group' and not (n.get('deleted') or 0)]
    has_leader = {a['node_id'] for a in ctx['appts'] if a['role_key'] == 'group_leader'}
    for n in group_nodes:
        if n['id'] not in has_leader:
            e_leader.append([n['name'], '小组没有组长任命（组员无审核人）'])
    R.add('E01', 'WARN', '每个小组都有组长', e_leader)

    # ---------------- F. 测试数据健康（INFO） ----------------
    empty_cols = []
    for x in cols:
        if sealed(x['board_id']):
            continue
        n = sum(1 for c in cards if c['board_id'] == x['board_id'] and c.get('column_name') == x['column_name'])
        if n == 0:
            empty_cols.append(['%s / %s' % ((boards.get(x['board_id']) or {}).get('board_name', ''), x['column_name']),
                               '板块下没有事项'])
    R.add('F01', 'WARN', '未封存板块至少 1 个事项', empty_cols)

    # 角色分布 INFO
    def role_of(acc):
        rs = {a['role_key'] for a in ctx['appts'] if a['account'] == acc}
        if 'dept_head' in rs:
            return '部门长'
        if 'group_leader' in rs:
            return '组长'
        if 'member' in rs:
            return '组员'
        return '无组任命'

    col_roles = Counter(role_of((x.get('owner') or '').strip()) for x in cols
                        if not sealed(x['board_id']) and x.get('owner'))
    card_roles = Counter(role_of(name_acc.get(n, n)) for x in cards
                         for n in split_list(x.get('owner')) if not sealed(x['board_id']))
    R.add('F02', 'INFO', '板块负责人角色分布: %s' % dict(col_roles), [])
    R.add('F03', 'INFO', '事项负责人角色分布: %s' % dict(card_roles), [])
    # 板块负责人是否同时存在组长与组员（多元化）
    multi = len([k for k in col_roles if k in ('组长', '组员')]) >= 2
    R.add('F04', 'INFO' if multi else 'WARN', '板块负责人角色多元化（组长+组员）',
          [] if multi else [['全局', '板块负责人角色单一：%s' % dict(col_roles)]])

    # ---------------- S. 审计范围说明 ----------------
    _sb = [b for b in boards.values() if int(b.get('archived') or 0)]
    _sb_cols = sum(1 for x in cols if sealed(x['board_id']))
    _sb_cards = sum(1 for x in cards if sealed(x['board_id']))
    R.add('S01', 'INFO', '封存看板跳过人员/时间规则（%d 个看板 / 板块 %d / 事项 %d；加 --include-sealed 纳入）'
          % (len(_sb), _sb_cols, _sb_cards), [])
    _ex = [b for b in boards.values() if b.get('board_name') in EXEMPT_BOARD_NAMES]
    _ex_cols = sum(1 for x in cols if (boards.get(x['board_id']) or {}).get('board_name') in EXEMPT_BOARD_NAMES)
    _ex_cards = sum(1 for x in cards if (boards.get(x['board_id']) or {}).get('board_name') in EXEMPT_BOARD_NAMES)
    R.add('S02', 'INFO', '演示/测试看板不计 ERROR：%s（板块 %d / 事项 %d）'
          % ('、'.join(sorted({b['board_name'] for b in _ex})), _ex_cols, _ex_cards), [])

    # ---------------- 输出 ----------------
    groups = [('A', '结构完整性'), ('B', '人员范围与岗位'), ('C', '时间与枚举'),
              ('D', '看板与架构'), ('E', '周报链'), ('F', '测试数据健康')]
    print('=' * 78)
    print(' TAPD 工作台 · 全量业务规则审计（只读）  %s' % datetime.now().strftime('%Y-%m-%d %H:%M:%S'))
    print('=' * 78)
    for gid, gname in groups:
        items = [x for x in R.items if x['id'].startswith(gid)]
        if not items:
            continue
        print('\n[%s] %s' % (gid, gname))
        for it in items:
            mark = 'PASS' if it['ok'] else ('FAIL' if it['level'] == 'ERROR' else it['level'])
            print('  %-4s %-6s %s%s' % (mark, it['id'], it['name'],
                                        '' if it['ok'] else '（%d 条）' % it['count']))
            for v in it['violations'][:5]:
                print('         - %s：%s' % (v[0], v[1]))
    err, warn, info = R.summary()
    print('\n' + '-' * 78)
    print(' 汇总：ERROR %d 项 / WARN %d 项 / INFO %d 项' % (err, warn, info))
    out = os.path.join(OPS, 'audit_all_rules_%s.json' % datetime.now().strftime('%Y%m%d_%H%M%S'))
    idx = sys.argv.index('--json') if '--json' in sys.argv else -1
    if idx > 0 and idx + 1 < len(sys.argv):
        out = sys.argv[idx + 1]
    with open(out, 'w', encoding='utf-8') as f:
        json.dump({'ts': datetime.now().isoformat(), 'summary': {'error': err, 'warn': warn, 'info': info},
                   'items': R.items}, f, ensure_ascii=False, indent=1)
    print(' 报告：%s' % out)
    print(' 结论：%s' % ('✅ 全部 ERROR 规则通过' if err == 0 else '❌ 存在 %d 项 ERROR 规则未通过' % err))
    return 0 if err == 0 else 1


if __name__ == '__main__':
    sys.exit(main())
