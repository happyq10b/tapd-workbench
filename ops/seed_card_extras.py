# -*- coding: utf-8 -*-
"""为事项随机追加「每周进度 / 评论 / 待办」，为板块与事项补齐描述。

用法：
    python ops/seed_card_extras.py            # dry-run：只打印样本与统计，不写库
    python ops/seed_card_extras.py --apply    # 写入（幂等：周进度按主键去重，描述只填空值）

设计约束（来自项目纪律）：
  · 只新增 / 只补空，绝不覆盖已有真实内容（已有描述的板块与事项全部跳过）；
  · 周进度周数键必须符合后端 WEEK_RE（^\\d{4}年第\\d{1,2}周$）；
  · 周进度、评论、待办的时间不得晚于今天（避免出现「未来已完成」）；
  · 评论人 / 待办创建人必须是该事项负责人或参与人（账号），不越界；
  · 内容按事项主题分类生成，不复用「工作事项N」这类占位模板。
"""
import datetime as dt
import random
import re
import sqlite3
import sys

DB = 'src/app.db'
TODAY = dt.date.today()
rnd = random.Random(20261204)

WEEK_RE = re.compile(r'^(\d{4})年第(\d{1,2})周$')

# ---------------------------------------------------------------- 主题识别
THEME_RULES = [
    ('tax',         r'税|申报|发票|增值税|所得税|退税|免抵|税负|稽查|税审'),
    ('accounting',  r'结账|核算|账务|凭证|科目|分录|结转|成本|费用|报销|计提|摊销|'
                    r'结算|往来|保证金|押金|加油|油款|开票'),
    ('audit',       r'审计|函证|核查|自查|检查|抽查|盘点|复核底稿|对账|核对|核实|审阅'),
    ('system',      r'系统|上线|数智|测试|接口|自动化|平台|数据治理|数字化|模型|信息化|PowerBI|RPA'),
    ('asset',       r'资产|折旧|减值|处置|在建|工程|决算|卡片|租赁|车辆|房产|寿命'),
    ('treasury',    r'收款|付款|资金|融资|银行|授信|回款|应收|应付|账户|票据|承兑'),
    ('reporting',   r'报表|财报|决算|预算|分析|经营|指标|预测|考核'),
    ('business',    r'合同|协议|招标|采购|供应商|客户|报价|运价|计费|账单|商务'),
    ('governance',  r'制度|流程|培训|手册|规范|优化|梳理|方案|标准|体系|建设|学习'),
    ('coordination', r'会议|汇报|沟通|协调|对接|走访|调研|交流|推进|跟踪'),
]


def theme_of(text):
    t = text or ''
    for name, pat in THEME_RULES:
        if re.search(pat, t):
            return name
    return 'general'


# ---------------------------------------------------------------- 文案库
# 每主题：进度 / 评论 / 待办 / 描述
PROGRESS = {
    'accounting': [
        '完成{name}的凭证处理与复核，本期共过账 {n} 笔，科目余额与明细账核对一致。',
        '推进{name}，已核对往来差异 {n} 笔，其中 {m} 笔完成调整，剩余待业务部门确认。',
        '{name}按计划开展，完成本期计提与摊销测算，金额与上期波动已做说明。',
        '整理{name}相关原始单据 {n} 份，缺件 {m} 份已向经办人发出补充通知。',
        '完成{name}的阶段核对，结转分录已编制完成，待复核后入账。',
    ],
    'reporting': [
        '完成{name}的数据取数与口径校验，与业务系统导出结果差异 {n} 处，均已排查。',
        '{name}初稿编制完成，主要指标同比变动原因已补充说明，待复核。',
        '推进{name}，完成 {n} 张附表填列，勾稽关系校验通过。',
        '就{name}与业务部门核对关键假设，调整 {n} 项测算参数后重新出具。',
        '完成{name}的阶段汇报材料，重点差异与风险点已列明。',
    ],
    'tax': [
        '完成{name}的申报数据归集与复核，进项抵扣凭证 {n} 份已勾选确认。',
        '推进{name}，与主管税务机关沟通口径后调整 {n} 项填报内容。',
        '{name}按期申报完成，税款已缴纳，完税凭证归档。',
        '梳理{name}涉及的税收政策适用条件，形成 {n} 条执行口径说明。',
        '完成{name}的资料准备，待内部复核后提交。',
    ],
    'audit': [
        '推进{name}，完成 {n} 个科目的样本抽查，发现 {m} 项需补充说明。',
        '{name}的函证已发出 {n} 份，回收 {m} 份，未回函部分安排二次跟催。',
        '完成{name}的现场核查，形成问题清单 {n} 条，已明确整改责任人与时限。',
        '就{name}的差异事项与相关部门确认，取得书面说明 {n} 份。',
        '{name}底稿整理完成，索引与结论已交叉复核。',
    ],
    'system': [
        '推进{name}，完成 {n} 个场景的用例验证，遗留问题 {m} 项已提单跟踪。',
        '完成{name}的需求确认与方案评审，进入开发排期。',
        '{name}开展数据初始化与联调，接口返回结果与预期一致。',
        '组织{name}的用户试用，收集反馈 {n} 条，其中 {m} 条纳入本期优化。',
        '完成{name}的上线前检查清单，回滚方案已准备。',
    ],
    'treasury': [
        '跟进{name}，本期收付款 {n} 笔均按时完成，无逾期。',
        '推进{name}，与银行确认额度与费率，材料已提交待批复。',
        '完成{name}的账户信息核对，异常 {n} 项已联系开户行处理。',
        '{name}的票据台账已更新，到期托收安排就绪。',
        '就{name}的资金安排与业务部门对齐，编制滚动计划。',
    ],
    'asset': [
        '推进{name}，完成 {n} 项资产的现场核实，账实差异 {m} 项已记录。',
        '完成{name}的测算底稿，关键假设与折现率取值已复核。',
        '{name}的资料收集完成，待评估机构出具正式报告。',
        '完成{name}的账务处理，资产卡片信息同步更新。',
        '就{name}的处置方案与相关部门沟通，形成初步意见。',
    ],
    'business': [
        '推进{name}，完成 {n} 家供应商/客户的条款沟通，形成比价说明。',
        '完成{name}的合同条款审核，就付款节点与违约责任提出 {n} 条修改意见。',
        '{name}的台账已更新，执行进度与合同约定一致。',
        '就{name}与业务部门核对计费口径，差异 {n} 项已确认处理方式。',
        '完成{name}的资料归档，后续按约定节点跟踪。',
    ],
    'governance': [
        '完成{name}的初稿编写，覆盖 {n} 个环节，待征求意见。',
        '推进{name}，收集相关部门意见 {n} 条，采纳 {m} 条。',
        '组织{name}的宣贯与培训，参训 {n} 人次，测试通过率良好。',
        '{name}完成流程梳理，识别冗余环节 {n} 处并提出简化建议。',
        '完成{name}的落地检查，执行偏差 {n} 项已反馈责任部门。',
    ],
    'coordination': [
        '组织{name}的沟通会，明确分工与时间节点，形成会议纪要。',
        '推进{name}，与 {n} 个部门完成对接，待办事项已分派。',
        '完成{name}的走访调研，收集问题 {n} 条，已汇总反馈。',
        '{name}的汇报材料准备完成，数据与口径已确认。',
        '跟进{name}的落实情况，本期新增完成 {n} 项。',
    ],
    'general': [
        '推进{name}，本期完成计划节点的 {n} 项工作，未发现风险事项。',
        '完成{name}的阶段目标，相关台账与附件已同步更新。',
        '{name}按计划开展，需协调的事项已提报，等待反馈。',
        '梳理{name}的后续工作清单，明确责任人与时间安排。',
        '完成{name}的资料整理与归档，过程记录完整。',
    ],
}

COMMENTS = {
    'accounting': [
        '本期凭证已复核，{name}的科目余额与明细账一致，可以进入下一步。',
        '差异那两笔我核对了原始单据，是跨期入账，已在说明里注明。',
        '麻烦把{name}的调整分录发我一份，我这边同步更新台账。',
        '计提口径按上期一致处理，如有变化请提前说一声。',
        '收到，本周内补齐附件。',
    ],
    'reporting': [
        '{name}的取数口径建议与上月保持一致，便于同比分析。',
        '附表三的勾稽我复核过了，差额是四舍五入，不用调整。',
        '这版初稿我看过，主要变动原因再补两句说明会更清楚。',
        '预测假设里费用率是否按新口径？确认后我重算一版。',
        '好的，按这个版本上报。',
    ],
    'tax': [
        '{name}的申报数据我复核了一遍，销项与开票系统一致。',
        '这项税收优惠的适用条件再确认下，避免后续被调整。',
        '完税凭证已归档，编号我记在台账里了。',
        '申报期临近，麻烦提前一天给我终版数据。',
        '已与税务专管员确认口径，按现行政策执行。',
    ],
    'audit': [
        '{name}的样本我抽了 20 笔，有 2 笔缺审批单，已让经办人补。',
        '函证回函有几家一直没消息，建议电话跟一下。',
        '问题清单我更新了一版，整改时限按月底前。',
        '这条差异是口径问题不是错账，说明材料我放附件了。',
        '底稿我看过，结论清楚，可以归档。',
    ],
    'system': [
        '{name}的用例我补了几条边界场景，麻烦安排回归。',
        '接口返回的字段和文档不一致，已提单给开发。',
        '试用反馈里提到导出慢的问题，建议本期一起优化。',
        '上线窗口建议避开月末结账，风险太大。',
        '联调通过，可以进入验收。',
    ],
    'treasury': [
        '{name}的付款申请已审批，今天安排出款。',
        '银行那边反馈额度需要重新核定，材料我重新提交了。',
        '账户年检的资料准备好了，约了下周二办理。',
        '这笔回款已到账，我更新一下台账。',
        '资金计划我调整了一版，请确认。',
    ],
    'asset': [
        '{name}的盘点差异我复核了，有 3 项是标签贴错，已更正。',
        '减值测算的折现率沿用上年是否合适？建议和评估机构确认。',
        '处置方案还需要法务看一下条款。',
        '资产卡片信息我已经同步更新到系统。',
        '现场核实的照片我整理好放共享盘了。',
    ],
    'business': [
        '{name}的付款节点建议改成验收后 30 天，风险更小。',
        '这家供应商的报价比上期高了，需要再谈一轮。',
        '合同台账我更新了，执行进度与约定一致。',
        '计费口径和业务确认过了，滞期费按实际天数计算。',
        '资料已归档，后续按节点跟踪。',
    ],
    'governance': [
        '{name}的征求意见稿我这边没异议，可以走下一步。',
        '流程里有个环节重复审批，建议合并。',
        '培训安排在下周三下午，会议室已订。',
        '落地检查发现两处执行偏差，已反馈责任部门。',
        '制度发布后需要同步更新操作手册。',
    ],
    'coordination': [
        '{name}的会议纪要已发出，请各位确认分工。',
        '这个节点需要业务部门配合，我已经对接好了。',
        '走访收集的问题我整理成清单了，本周反馈。',
        '汇报材料的数据我再核一遍，明早给终版。',
        '跟踪事项本期完成 3 项，剩余按计划推进。',
    ],
    'general': [
        '{name}的进度我同步一下，目前按计划推进，无风险。',
        '这块需要协调资源，麻烦帮忙推动一下。',
        '相关材料已放共享目录，需要的话自取。',
        '时间节点是否需要调整？目前看略有压力。',
        '收到，按计划执行。',
    ],
}

# 未启动 / 待处理事项专用（避免出现「已完成/推进中」与状态矛盾）
PRE_PROGRESS = [
    '本期{name}尚未启动，前置资料仍在收集中，已列入下期计划。',
    '本期完成{name}的准备工作：明确范围、责任人与时间安排，等待正式启动。',
    '本期就{name}与相关部门确认口径，方案初稿已形成，待审批后执行。',
    '本期{name}暂缓推进，等待上游数据到位后安排实施。',
    '本期{name}进入启动准备，已完成资料清单梳理，下周安排执行。',
]
PRE_COMMENTS = [
    '这项建议提前排期，前置资料还没到位。',
    '{name}本期的资源还没落实，是否需要调整时间节点？',
    '先把口径确认清楚，再安排执行，避免返工。',
    '已列入下期计划，本周先做准备工作。',
    '收到，等业务那边资料齐了就开始。',
    '时间上有点紧，建议先做范围最小的一版。',
]

TODOS = {
    'accounting': ['整理{name}的原始凭证与附件', '复核科目余额与明细账差异', '编制调整分录并交复核',
                   '更新往来台账并标注未达账项'],
    'reporting': ['完成{name}的取数与口径校验', '填列附表并做勾稽校验', '补充主要指标变动说明',
                  '组织{name}的复核会并定稿'],
    'tax': ['归集{name}的申报数据', '核对进项抵扣凭证', '完成申报表填报与复核',
            '归档完税凭证与申报回执'],
    'audit': ['抽取{name}的样本并留痕', '发出并跟催函证', '汇总问题清单并明确整改责任人',
              '整理{name}底稿并交叉复核'],
    'system': ['梳理{name}的需求与场景清单', '完成用例编写与回归验证', '跟踪遗留问题单闭环',
               '准备上线检查清单与回滚方案'],
    'treasury': ['编制{name}的滚动资金计划', '提交并跟踪银行材料审批', '核对账户与票据台账',
                 '确认本期收付款到账情况'],
    'asset': ['开展{name}的现场核实', '整理账实差异并更正卡片', '完成减值/处置测算底稿',
              '归档评估报告与审批材料'],
    'business': ['梳理{name}的合同条款与风险点', '完成供应商比价与谈判记录', '更新合同台账执行进度',
                 '归档签署版本与附件'],
    'governance': ['起草{name}初稿并征求意见', '汇总意见并修订条款', '组织宣贯培训',
                   '开展落地检查并反馈偏差'],
    'coordination': ['组织{name}沟通会并出纪要', '分解待办并明确责任人', '跟踪落实情况并更新台账',
                     '准备汇报材料'],
    'general': ['细化{name}的工作清单', '推进本期计划节点', '更新台账与附件', '梳理下期工作安排'],
}

CARD_DESC = {
    'accounting': '核对原始单据与业务系统数据，完成凭证编制与复核，确保科目余额与明细账一致；'
                  '差异事项逐笔查明原因并留痕。',
    'reporting': '完成数据取数与勾稽校验，对主要指标波动补充原因说明，经复核后定稿上报。',
    'tax': '归集申报数据、核对抵扣凭证，按期完成申报与缴纳，并归档完税凭证备查。',
    'audit': '抽取样本、发出函证、汇总问题清单，推动责任部门限期整改并跟踪闭环。',
    'system': '完成需求确认与方案评审，开展用例验证与数据初始化，跟踪遗留问题闭环后组织验收上线。',
    'treasury': '编制滚动资金计划，办理收付款与银行手续，核对账户与票据台账，确保账实一致。',
    'asset': '开展现场核实与账实核对，完成计量与减值测算，规范处置流程并同步资产卡片。',
    'business': '审核合同关键条款，完成比价与谈判记录，跟踪执行节点并归档签署版本。',
    'governance': '梳理现状与痛点，起草规范并征求意见，组织宣贯培训，检查落地执行情况。',
    'coordination': '组织沟通会明确分工与节点，跟踪待办落实，形成纪要并定期汇报进展。',
    'general': '明确阶段目标与责任人，跟踪关键节点，及时同步进展与风险，完成后归档留痕。',
}

COL_DESC = '本板块聚焦{theme}，共 {n} 项工作，周期 {begin} 至 {due}，' \
           '当前已完成 {done} 项、推进中 {doing} 项、未启动 {todo} 项。'

THEME_LABEL = {
    'accounting': '账务核算与凭证管理', 'reporting': '报表编制与分析', 'tax': '税务申报与合规',
    'audit': '核查审计与整改', 'system': '系统建设与数据治理', 'treasury': '资金与收付管理',
    'asset': '资产管理与核算', 'business': '商务合同与履约', 'governance': '制度流程与培训',
    'coordination': '跨部门协同推进', 'general': '日常事务推进',
}


def acc_of(name):
    return NAME2ACC.get(name, '')


def d2s(d):
    return d.isoformat()


def clamp_date(d):
    return min(d, TODAY)


def pick_weeks(week_no, limit):
    """从事项周数里挑可用周（该周已开始），偏向靠后的周。"""
    ws = []
    for w in (week_no or '').split(';'):
        m = WEEK_RE.match(w.strip())
        if not m:
            continue
        try:
            mon = dt.date.fromisocalendar(int(m.group(1)), int(m.group(2)), 1)
        except Exception:
            continue
        if mon <= TODAY:
            ws.append((mon, w.strip()))
    ws.sort()
    if not ws:
        return []
    if len(ws) <= limit:
        return [w for _, w in ws]
    # 靠后的周权重更高：从尾部取 limit-1 个，再从前段随机补 1 个
    tail = [w for _, w in ws[-(limit - 1):]]
    head = [w for _, w in ws[:-(limit - 1)]]
    return ([rnd.choice(head)] if head else []) + tail


def time_in(mon, span_days=4):
    """该周内的一个工作时刻，不晚于今天。"""
    d = clamp_date(mon + dt.timedelta(days=rnd.randint(0, span_days)))
    return '%s %02d:%02d:%02d' % (d2s(d), rnd.randint(9, 18), rnd.randint(0, 59), rnd.randint(0, 59))


def main():
    apply = '--apply' in sys.argv
    c = sqlite3.connect(DB, timeout=30)
    c.row_factory = sqlite3.Row

    cards = [dict(r) for r in c.execute(
        """SELECT card_id, board_id, column_id, column_name, card_name, status, status_name,
                  owner, cc, begin, due, created, description, week_no
           FROM cards WHERE IFNULL(deleted,0)=0""").fetchall()]
    cols = [dict(r) for r in c.execute(
        """SELECT id, column_id, board_id, column_name, description, begin_date, due_date,
                  owner, participants, completion
           FROM board_columns""").fetchall()]

    # 现有周进度（用于去重，不覆盖真实内容）
    exist_wp = {}
    for r in c.execute('SELECT card_id, week FROM card_week_progress').fetchall():
        exist_wp.setdefault(r['card_id'], set()).add(r['week'])

    plan_wp, plan_cm, plan_td = [], [], []
    for cd in cards:
        th = theme_of(cd['card_name'] + ' ' + (cd['column_name'] or ''))
        owners = [x for x in (cd['owner'] or '').split(';') if x]
        ccs = [x for x in (cd['cc'] or '').split(';') if x]
        people = owners + [x for x in ccs if x not in owners]
        accs = [a for a in (acc_of(p) for p in people) if a]
        if not accs:
            continue
        primary = accs[0]
        name = cd['card_name']

        # ---- 每周进度 ----
        weeks = pick_weeks(cd['week_no'], 3)
        # 同一事项内不重复用同一条模板（避免 2~3 条进度措辞雷同）
        _pool_p = (PRE_PROGRESS if cd['status'] in ('notstarted', 'todo', 'open')
                   else PROGRESS[th])
        _picks_p = rnd.sample(_pool_p, min(len(weeks), len(_pool_p)))
        for _wi, w in enumerate(weeks):
            if w in exist_wp.get(cd['card_id'], set()):
                continue
            m = WEEK_RE.match(w)
            mon = dt.date.fromisocalendar(int(m.group(1)), int(m.group(2)), 1) if m else TODAY
            last = (w == weeks[-1])
            content = _picks_p[_wi % len(_picks_p)].format(
                name=name, n=rnd.randint(2, 12), m=rnd.randint(1, 3))
            if last and cd['status'] == 'done':
                due = cd['due'][:10] if cd['due'] else ''
                if due and due <= d2s(TODAY):
                    content = '本期{name}已完成并归档，过程资料与审批记录齐备。'.format(name=name)
                else:
                    content = '本期{name}主体工作已完成，待最终收尾与归档。'.format(name=name)
            plan_wp.append({'card_id': cd['card_id'], 'week': w, 'content': content,
                            'updated_by': primary, 'updated_at': time_in(mon)})

        # ---- 评论 ----
        base = dt.date.fromisoformat(cd['begin'][:10]) if cd['begin'] else TODAY
        for _ in range(rnd.randint(1, 2)):
            who = rnd.choice(accs)
            pool_cm = PRE_COMMENTS if cd['status'] in ('notstarted', 'todo', 'open') else COMMENTS[th]
            body = rnd.choice(pool_cm).format(name=name)
            d = clamp_date(base + dt.timedelta(days=rnd.randint(0, 20)))
            plan_cm.append({'card_id': cd['card_id'], 'username': who, 'content': body,
                            'created_at': time_in(d - dt.timedelta(days=d.weekday()))})

        # ---- 待办 ----
        pool = TODOS[th]
        rnd.shuffle(pool)
        k = rnd.randint(1, 3)
        all_done = cd['status'] == 'done'
        for i, tpl in enumerate(pool[:k]):
            title = tpl.format(name=name)
            done = 1 if all_done else (1 if (cd['status'] == 'progressing' and i == 0) else 0)
            d = clamp_date(base + dt.timedelta(days=rnd.randint(0, 20)))
            plan_td.append({'card_id': cd['card_id'], 'title': title, 'done': done,
                            'sort': (i + 1) * 10, 'created_by': primary,
                            'created_at': time_in(d - dt.timedelta(days=d.weekday())),
                            'done_by': primary if done else '',
                            'done_at': time_in(d - dt.timedelta(days=d.weekday())) if done else ''})

    # ---- 描述（只补空） ----
    plan_coldesc, plan_carddesc = [], []
    card_by_col = {}
    for cd in cards:
        card_by_col.setdefault(cd['column_id'], []).append(cd)
    for col in cols:
        if (col['description'] or '').strip():
            continue
        th = theme_of(col['column_name'] or '')
        items = card_by_col.get(col['column_id'], [])
        n = len(items)
        done = sum(1 for x in items if x['status'] == 'done')
        doing = sum(1 for x in items if x['status'] == 'progressing')
        todo = n - done - doing
        plan_coldesc.append({
            'id': col['id'],
            'text': COL_DESC.format(theme=THEME_LABEL[th], n=n,
                                    begin=(col['begin_date'] or '—')[:10],
                                    due=(col['due_date'] or '—')[:10],
                                    done=done, doing=doing, todo=todo)})
    for cd in cards:
        if (cd['description'] or '').strip():
            continue
        th = theme_of(cd['card_name'])
        st = cd['status_name'] or cd['status']
        period = '%s 至 %s' % ((cd['begin'] or '—')[:10], (cd['due'] or '—')[:10])
        nm = re.sub(r'[。\uff1b;\s]+$', '', cd['card_name'])
        txt = '%s。本事项为%s类工作：%s 负责人 %s，周期 %s，当前状态%s。' % (
            nm, THEME_LABEL[th], CARD_DESC[th], cd['owner'] or '—', period, st)
        plan_carddesc.append({'card_id': cd['card_id'], 'text': txt})

    # ---------------------------------------------------------------- 输出
    print('=== 计划 ===')
    print('  每周进度 %d 条（覆盖 %d 个事项）' % (len(plan_wp), len({x["card_id"] for x in plan_wp})))
    print('  评论     %d 条（覆盖 %d 个事项）' % (len(plan_cm), len({x["card_id"] for x in plan_cm})))
    print('  待办     %d 条（覆盖 %d 个事项）' % (len(plan_td), len({x["card_id"] for x in plan_td})))
    print('  板块描述 %d 条（已有描述 %d 个跳过）' % (len(plan_coldesc), len(cols) - len(plan_coldesc)))
    print('  事项描述 %d 条（已有描述 %d 条跳过）' % (len(plan_carddesc), len(cards) - len(plan_carddesc)))

    print('\n=== 生成样本 ===')
    for x in plan_wp[:5]:
        print('  [进度] %s ｜ %s' % (x['week'], x['content'][:66]))
    for x in plan_cm[:4]:
        print('  [评论] %s ｜ %s' % (x['username'], x['content'][:60]))
    for x in plan_td[:4]:
        print('  [待办] done=%d ｜ %s' % (x['done'], x['title']))
    for x in plan_coldesc[:3]:
        print('  [板块描述] %s' % x['text'][:80])
    for x in plan_carddesc[:3]:
        print('  [事项描述] %s' % x['text'][:80])

    # 值域自检
    bad_week = [x for x in plan_wp if not WEEK_RE.match(x['week'])]
    assert not bad_week, '非法周数键 %d 条' % len(bad_week)
    assert all(len(x['text']) <= 8000 for x in plan_carddesc), '事项描述超 8000 字'
    assert all(x['created_at'][:10] <= d2s(TODAY) for x in plan_cm), '评论时间超今天'
    assert all(x['updated_at'][:10] <= d2s(TODAY) for x in plan_wp), '进度时间超今天'
    print('\n  ✅ 自检通过（周数键合法 / 描述长度合规 / 时间不超今天）')

    if not apply:
        print('\n（dry-run，未写库。加 --apply 执行）')
        c.close()
        return

    print('\n=== 写入 ===')
    c.isolation_level = None
    c.execute('BEGIN')
    try:
        n1 = 0
        for x in plan_wp:
            cur = c.execute(
                """INSERT OR IGNORE INTO card_week_progress (card_id, week, content, updated_by, updated_at)
                   VALUES (?,?,?,?,?)""",
                (x['card_id'], x['week'], x['content'], x['updated_by'], x['updated_at']))
            n1 += cur.rowcount
        n2 = 0
        for x in plan_cm:
            cur = c.execute(
                'INSERT INTO comments (card_id, username, content, created_at, mentions) VALUES (?,?,?,?,?)',
                (x['card_id'], x['username'], x['content'], x['created_at'], ''))
            n2 += cur.rowcount
        n3 = 0
        for x in plan_td:
            cur = c.execute(
                """INSERT INTO card_subtasks (card_id, title, done, sort, done_by, done_at,
                                              created_by, created_at, parent_id)
                   VALUES (?,?,?,?,?,?,?,?, '0')""",
                (x['card_id'], x['title'], x['done'], x['sort'], x['done_by'], x['done_at'],
                 x['created_by'], x['created_at']))
            n3 += cur.rowcount
        n4 = 0
        for x in plan_coldesc:
            cur = c.execute("UPDATE board_columns SET description=? WHERE id=? AND IFNULL(description,'')=''",
                            (x['text'], x['id']))
            n4 += cur.rowcount
        n5 = 0
        for x in plan_carddesc:
            cur = c.execute("UPDATE cards SET description=? WHERE card_id=? AND IFNULL(description,'')=''",
                            (x['text'], x['card_id']))
            n5 += cur.rowcount
        c.execute('COMMIT')
        print('  周进度 +%d ｜ 评论 +%d ｜ 待办 +%d ｜ 板块描述 +%d ｜ 事项描述 +%d' % (n1, n2, n3, n4, n5))
    except Exception as ex:
        c.execute('ROLLBACK')
        print('  [ERROR] 已回滚：%s' % ex)
        raise
    finally:
        c.close()


# 姓名→账号（模块级，供 acc_of 使用）
_conn = sqlite3.connect(DB)
_conn.row_factory = sqlite3.Row
NAME2ACC = {r['name']: r['account'] for r in _conn.execute(
    "SELECT name, account FROM team_members WHERE IFNULL(account,'')!=''").fetchall()}
_conn.close()

if __name__ == '__main__':
    main()
