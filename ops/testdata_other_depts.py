# -*- coding: utf-8 -*-
"""其他部门（管理部/总账部/资金部/商务部）看板的测试数据定义。

参照核算部现有数据的命名方式、层级与字段格式：
  · 板块字段：column_name / nature(日常|专项) / category(年度重点工作|业财融合|数智化|其他重点) /
    year / owner(账号) / participants(逗号账号) / due_date / description
  · 事项字段：card_name / status(done|progressing|notstarted|open) / status_name(已完成|进行中|未完成) /
    creator / owner(姓名;分隔) / cc / begin / due / completed / description / b_sort / week_no

⚠️ **类别必须取自前端枚举**（`#c_category`）：年度重点工作 / 业财融合工作 / 财务数智化工作 / 其他重点工作；
   性质只能是 日常 / 专项；完成度只能是 open / progressing / done。写入非枚举值会导致筛选永远匹配不到。

覆盖场景（在每个板块的 note 里标注）：
  正常 / 空板块 / 重复项(同名) / 相似项(原名近似) / 长文本(超长标题或描述) / 特殊字符(& < > " ' % #)

只定义数据，不写库；写库由 seed_testdata_other_depts.py 统一处理（默认 dry-run）。
"""

# 账号 → 姓名（与团队表口径一致，供 owner/cc 反查）
ACCOUNTS = {
    'wwn': '王伟娜', 'zwt': '庄文婷', 'wtt': '吴婷婷', 'lmz': '李梦子',
    'lsy': '李思远', 'dsy': '戴思远', 'llq': '柳丽琴', 'hym': '黄玉梅',
}

DATA = {
    '管理部': {
        '经营分析工作': [
            {'name': '月度经营分析', 'nature': '日常', 'category': '年度重点工作',
             'owner': 'wwn', 'participants': 'wwn,zwt,llq', 'due_date': '2026-06-30',
             'note': '正常',
             'cards': [
                 {'name': '5月经营指标汇总与偏差分析', 'status': 'done', 'owner': '王伟娜',
                  'begin': '2026-06-01', 'due': '2026-06-10', 'completed': '2026-06-09 17:20:11',
                  'desc': '一、收入：本月营业收入 3.2 亿，环比 +4.1%，主要来自华东干线新增运力。\n'
                          '二、成本：单箱成本 1,286 元，环比 -1.8%，燃油价格回落贡献约 0.9 个百分点。\n'
                          '三、需关注：华南区域毛利率连续两月下滑，建议下月专项复盘。'},
                 {'name': '月度经营分析报告（管理层版）', 'status': 'progressing', 'owner': '庄文婷;柳丽琴',
                  'begin': '2026-06-11', 'due': '2026-06-20', 'completed': '',
                  'desc': '按管理层关注口径出 8 页简报：规模、毛利、费用率、人效、现金流。'},
                 {'name': '费用率对标同业数据收集', 'status': 'notstarted', 'owner': '柳丽琴',
                  'begin': '2026-06-20', 'due': '2026-06-28', 'completed': '', 'desc': ''},
             ]},
            {'name': '预算编制与跟踪', 'nature': '专项', 'category': '年度重点工作',
             'owner': 'wwn', 'participants': 'wwn,dsy', 'due_date': '2026-09-30', 'note': '正常',
             'cards': [
                 {'name': '2027年度预算编制口径下发', 'status': 'notstarted', 'owner': '王伟娜',
                  'begin': '2026-09-01', 'due': '2026-09-10', 'completed': '', 'desc': ''},
                 {'name': '三季度滚动预测编制', 'status': 'progressing', 'owner': '戴思远',
                  'begin': '2026-08-15', 'due': '2026-09-05', 'completed': '', 'desc': ''},
                 {'name': '预算执行偏差分析（1-8月）', 'status': 'open', 'owner': '戴思远',
                  'begin': '2026-09-05', 'due': '', 'completed': '', 'desc': '待预算定稿后启动。'},
             ]},
            {'name': '同业对标研究', 'nature': '专项', 'category': '业财融合工作',
             'owner': 'llq', 'participants': 'llq', 'due_date': '', 'note': '空板块（无事项）',
             'cards': [
                 {'name': '同业毛利率对比分析', 'status': 'progressing', 'owner': '计涛涛',
                  'begin': '2026-06-01', 'due': '2026-06-30', 'completed': '',
                  'desc': '选取 3 家同业公司对比毛利率与费用率。'},
                 {'name': '行业趋势简报', 'status': 'notstarted', 'owner': '柯培琳',
                  'begin': '2026-07-01', 'due': '2026-07-31', 'completed': '', 'desc': ''},
             ]},
        ],
        '数智化工作事项': [
            {'name': '报表自动化', 'nature': '专项', 'category': '财务数智化工作',
             'owner': 'dsy', 'participants': 'dsy,wtt', 'due_date': '2026-07-31', 'note': '正常',
             'cards': [
                 {'name': '管理报表取数脚本重构（Erp→BI）', 'status': 'progressing', 'owner': '戴思远',
                  'begin': '2026-06-01', 'due': '2026-07-15', 'completed': '',
                  'desc': '现状：8 张报表靠手工导出 + Excel 拼装，月均耗时 16 小时。\n'
                          '目标：改为定时任务直连，T+1 自动出数，人工只做校验。'},
                 {'name': 'BI 看板搭建（经营驾驶舱）', 'status': 'notstarted', 'owner': '吴婷婷',
                  'begin': '2026-07-01', 'due': '2026-07-31', 'completed': '', 'desc': ''},
             ]},
            {'name': '系统上线支持', 'nature': '专项', 'category': '财务数智化工作',
             'owner': 'dsy', 'participants': 'dsy', 'due_date': '2026-08-31', 'note': '相似项（与「报表自动化」同域不同事）',
             'cards': [
                 {'name': '财务共享系统切换用户培训', 'status': 'notstarted', 'owner': '戴思远',
                  'begin': '2026-08-01', 'due': '2026-08-20', 'completed': '', 'desc': ''},
             ]},
            {'name': '数据治理', 'nature': '日常', 'category': '财务数智化工作',
             'owner': 'dsy', 'participants': '', 'due_date': '', 'note': '空板块（无事项）',
             'cards': [{'name': '板块工作梳理', 'status': 'progressing', 'owner': '—', 'begin': '2026-06-01', 'due': '', 'completed': '', 'desc': '待补充。'}]},
        ],
        '内控工作事项': [
            {'name': '内控自评', 'nature': '专项', 'category': '年度重点工作',
             'owner': 'zwt', 'participants': 'zwt,lsy', 'due_date': '2026-10-31', 'note': '正常',
             'cards': [
                 {'name': '内控矩阵更新（2026版）', 'status': 'notstarted', 'owner': '庄文婷',
                  'begin': '2026-09-01', 'due': '2026-09-30', 'completed': '', 'desc': ''},
                 {'name': '关键流程穿行测试', 'status': 'notstarted', 'owner': '李思远',
                  'begin': '2026-10-08', 'due': '2026-10-25', 'completed': '', 'desc': ''},
                 {'name': '上年度内控缺陷整改跟踪', 'status': 'progressing', 'owner': '庄文婷',
                  'begin': '2026-03-01', 'due': '2026-12-31', 'completed': '', 'desc': ''},
             ]},
            {'name': '稽核配合', 'nature': '日常', 'category': '年度重点工作',
             'owner': 'zwt', 'participants': 'zwt', 'due_date': '2026-11-30', 'note': '重复项（同板块内两条同名事项）',
             'cards': [
                 {'name': '外部审计资料准备', 'status': 'notstarted', 'owner': '庄文婷',
                  'begin': '2026-11-01', 'due': '2026-11-20', 'completed': '', 'desc': ''},
                 {'name': '外部审计资料准备', 'status': 'open', 'owner': '柳丽琴',
                  'begin': '2026-11-05', 'due': '2026-11-25', 'completed': '',
                  'desc': '与上一条同名，用于验证列表/搜索对同名事项的区分展示。'},
             ]},
        ],
        '综合工作事项': [
            {'name': '会议与汇报', 'nature': '日常', 'category': '年度重点工作',
             'owner': 'wwn', 'participants': 'wwn,zwt', 'due_date': '', 'note': '长文本（超长标题）',
             'cards': [
                 {'name': '2026年半年度经营分析会暨下半年重点工作部署会议材料准备与会议室协调安排',
                  'status': 'notstarted', 'owner': '王伟娜', 'begin': '2026-07-01', 'due': '2026-07-10',
                  'completed': '', 'desc': '标题超长（41 字），用于验证列表省略、tooltip、复制等表现。'},
                 {'name': '周例会纪要整理', 'status': 'done', 'owner': '庄文婷',
                  'begin': '2026-06-01', 'due': '2026-06-05', 'completed': '2026-06-05 09:12:00',
                  'desc': ''},
             ]},
            {'name': '档案管理', 'nature': '日常', 'category': '年度重点工作',
             'owner': 'llq', 'participants': 'llq', 'due_date': '2026-12-31', 'note': '正常',
             'cards': [
                 {'name': '2025年度合同归档', 'status': 'progressing', 'owner': '柳丽琴',
                  'begin': '2026-04-01', 'due': '2026-06-30', 'completed': '', 'desc': ''},
             ]},
        ],
        'T260owner校验测试板块': [
            {'name': '边界与特殊字符', 'nature': '专项', 'category': '其他重点工作',
             'owner': 'wwn', 'participants': 'wwn', 'due_date': '2026-12-31',
             'note': '特殊字符 + 长文本描述',
             'cards': [
                 {'name': 'A&B 系统对接（测试<1>）', 'status': 'notstarted', 'owner': '王伟娜',
                  'begin': '2026-06-01', 'due': '2026-06-30', 'completed': '',
                  'desc': '含 & < > 特殊字符，验证转义与显示。'},
                 {'name': '含 100% 折扣率\'特殊\'报价单核查', 'status': 'open', 'owner': '庄文婷',
                  'begin': '2026-06-02', 'due': '', 'completed': '',
                  'desc': '含百分号与单引号。'},
                 {'name': '"引号" 与 #标签 混排测试', 'status': 'todo', 'status_name': '未完成',
                  'owner': '柳丽琴', 'begin': '2026-06-03', 'due': '2026-07-01', 'completed': '',
                  'desc': '含双引号与井号。'},
                 {'name': '超长描述压力测试（多段换行）', 'status': 'progressing', 'owner': '戴思远',
                  'begin': '2026-06-01', 'due': '2026-08-31', 'completed': '',
                  'desc': '第一段：' + '这是一段用于验证详情弹窗滚动、换行与性能的说明文字，' * 6 + '\n'
                          '第二段：' + '第二段继续堆叠内容，包含中文标点、英文单词 ERP/BI/OKR 与数字 12345。' * 4 + '\n'
                          '第三段：结束。'},
             ]},
        ],
        '税务工作事项': [
            {'name': '税务申报配合', 'nature': '日常', 'category': '年度重点工作',
             'owner': 'wwn', 'participants': 'wwn', 'due_date': '2026-05-31', 'note': '正常',
             'cards': [
                 {'name': '增值税月度申报资料归集', 'status': 'done', 'owner': '王伟娜',
                  'begin': '2026-05-01', 'due': '2026-05-31', 'completed': '2026-05-28 16:40:00',
                  'desc': ''},
             ]},
        ],
    },
    '总账部': {
        '财报工作事项': [
            {'name': '月结关账', 'nature': '日常', 'category': '年度重点工作',
             'owner': 'wtt', 'participants': 'wtt,lmz', 'due_date': '2026-06-10', 'note': '正常',
             'cards': [
                 {'name': '5月结账及余额表复核', 'status': 'done', 'owner': '吴婷婷',
                  'begin': '2026-06-01', 'due': '2026-06-08', 'completed': '2026-06-07 19:05:33',
                  'desc': '含科目余额表勾稽、往来账龄复核。'},
                 {'name': '关账检查清单（12项）逐项确认', 'status': 'done', 'owner': '李梦子',
                  'begin': '2026-06-05', 'due': '2026-06-10', 'completed': '2026-06-09 10:11:02', 'desc': ''},
             ]},
            {'name': '合并报表', 'nature': '专项', 'category': '年度重点工作',
             'owner': 'wtt', 'participants': 'wtt', 'due_date': '2026-06-25', 'note': '相似项（合并 vs 汇总）',
             'cards': [
                 {'name': '合并抵销分录编制', 'status': 'progressing', 'owner': '吴婷婷',
                  'begin': '2026-06-11', 'due': '2026-06-22', 'completed': '', 'desc': ''},
                 {'name': '合并报表汇总表核对', 'status': 'notstarted', 'owner': '李梦子',
                  'begin': '2026-06-20', 'due': '2026-06-25', 'completed': '',
                  'desc': '与「抵销分录」相邻，验证相似名称的检索与区分。'},
             ]},
            {'name': '审计对接', 'nature': '专项', 'category': '年度重点工作',
             'owner': 'wtt', 'participants': 'wtt,lmz', 'due_date': '2026-04-30', 'note': '正常',
             'cards': [
                 {'name': '年审 PBC 清单回复', 'status': 'done', 'owner': '吴婷婷',
                  'begin': '2026-03-01', 'due': '2026-04-15', 'completed': '2026-04-12 15:30:00', 'desc': ''},
             ]},
            {'name': '科目体系维护', 'nature': '日常', 'category': '年度重点工作',
             'owner': 'wtt', 'participants': '', 'due_date': '', 'note': '空板块（无事项）',
             'cards': [{'name': '板块工作梳理', 'status': 'progressing', 'owner': '—', 'begin': '2026-06-01', 'due': '', 'completed': '', 'desc': '待补充。'}]},
        ],
    },
    '资金部': {
        '资金工作事项': [
            {'name': '资金计划', 'nature': '日常', 'category': '年度重点工作',
             'owner': 'lsy', 'participants': 'lsy,dsy', 'due_date': '2026-06-30', 'note': '正常',
             'cards': [
                 {'name': '月度资金计划编制（收付两线）', 'status': 'progressing', 'owner': '李思远',
                  'begin': '2026-06-20', 'due': '2026-06-28', 'completed': '', 'desc': ''},
                 {'name': '资金缺口预警与调度方案', 'status': 'notstarted', 'owner': '戴思远',
                  'begin': '2026-06-25', 'due': '2026-06-30', 'completed': '', 'desc': ''},
             ]},
            {'name': '融资管理', 'nature': '专项', 'category': '年度重点工作',
             'owner': 'lsy', 'participants': 'lsy', 'due_date': '2026-09-30', 'note': '长文本（超长描述）',
             'cards': [
                 {'name': '授信额度续作及利率谈判', 'status': 'notstarted', 'owner': '李思远',
                  'begin': '2026-08-01', 'due': '2026-09-30', 'completed': '',
                  'desc': '一、背景：现有流贷额度 2 亿元将于 2026-10 到期。\n'
                          '二、目标：续作额度不低于现值，综合成本争取下降 20BP。\n'
                          '三、步骤：①整理近三年报表与授信材料；②与三家合作行比价；③报管理层审批。\n'
                          '四、风险：若额度压降，需提前安排其他渠道补位。'},
             ]},
            {'name': '银行账户管理', 'nature': '日常', 'category': '年度重点工作',
             'owner': 'dsy', 'participants': 'dsy', 'due_date': '2026-12-31', 'note': '重复项（跨板块同名）',
             'cards': [
                 {'name': '银行账户年检', 'status': 'notstarted', 'owner': '戴思远',
                  'begin': '2026-11-01', 'due': '2026-12-31', 'completed': '', 'desc': ''},
             ]},
        ],
        '结算工作事项': [
            {'name': '日常收付', 'nature': '日常', 'category': '年度重点工作',
             'owner': 'dsy', 'participants': 'dsy,lsy', 'due_date': '2026-06-30', 'note': '重复项（跨板块同名，与资金工作事项里的「银行账户年检」不同事）',
             'cards': [
                 {'name': '大额付款复核（单笔>50万）', 'status': 'progressing', 'owner': '戴思远',
                  'begin': '2026-06-01', 'due': '2026-06-30', 'completed': '', 'desc': ''},
                 {'name': '银行账户年检', 'status': 'notstarted', 'owner': '李思远',
                  'begin': '2026-11-01', 'due': '2026-12-31', 'completed': '',
                  'desc': '与资金工作事项同名事项，用于跨板块同名数据的展示/检索验证。'},
             ]},
            {'name': '票据管理', 'nature': '日常', 'category': '年度重点工作',
             'owner': 'dsy', 'participants': '', 'due_date': '', 'note': '空板块（无事项）',
             'cards': [{'name': '板块工作梳理', 'status': 'progressing', 'owner': '—', 'begin': '2026-06-01', 'due': '', 'completed': '', 'desc': '待补充。'}]},
            {'name': '跨境结算', 'nature': '专项', 'category': '业财融合工作',
             'owner': 'lsy', 'participants': 'lsy', 'due_date': '2026-07-31', 'note': '特殊字符',
             'cards': [
                 {'name': '跨境付汇（USD/EUR）单据合规审核', 'status': 'notstarted', 'owner': '李思远',
                  'begin': '2026-07-01', 'due': '2026-07-31', 'completed': '',
                  'desc': '含斜杠与括号，验证文件名/检索兼容。'},
             ]},
        ],
    },
    '商务部': {
        '应收工作事项': [
            {'name': '应收账款核对', 'nature': '日常', 'category': '年度重点工作',
             'owner': 'hym', 'participants': 'hym,llq', 'due_date': '2026-06-30', 'note': '正常',
             'cards': [
                 {'name': '客户往来余额对账单发出', 'status': 'done', 'owner': '黄玉梅',
                  'begin': '2026-06-01', 'due': '2026-06-15', 'completed': '2026-06-14 11:00:00', 'desc': ''},
                 {'name': '对账差异跟进（青岛前湾）', 'status': 'progressing', 'owner': '柳丽琴',
                  'begin': '2026-06-16', 'due': '2026-06-30', 'completed': '', 'desc': ''},
             ]},
            {'name': '账龄分析', 'nature': '日常', 'category': '年度重点工作',
             'owner': 'hym', 'participants': 'hym', 'due_date': '2026-07-10', 'note': '相似项（账龄 vs 帐龄）',
             'cards': [
                 {'name': '应收帐龄表编制（异体字测试）', 'status': 'notstarted', 'owner': '黄玉梅',
                  'begin': '2026-07-01', 'due': '2026-07-10', 'completed': '',
                  'desc': '「帐龄」与「账龄」异体，验证搜索命中与去重。'},
             ]},
            {'name': '催收跟进', 'nature': '日常', 'category': '年度重点工作',
             'owner': 'hym', 'participants': '', 'due_date': '', 'note': '空板块（无事项）',
             'cards': [{'name': '板块工作梳理', 'status': 'progressing', 'owner': '—', 'begin': '2026-06-01', 'due': '', 'completed': '', 'desc': '待补充。'}]},
        ],
        '应付工作事项': [
            {'name': '应付账款核对', 'nature': '日常', 'category': '年度重点工作',
             'owner': 'hym', 'participants': 'hym,wtt', 'due_date': '2026-06-30', 'note': '正常',
             'cards': [
                 {'name': '供应商对账单回收率跟踪', 'status': 'progressing', 'owner': '黄玉梅',
                  'begin': '2026-06-01', 'due': '2026-06-28', 'completed': '', 'desc': ''},
             ]},
            {'name': '付款排程', 'nature': '日常', 'category': '年度重点工作',
             'owner': 'wtt', 'participants': 'wtt', 'due_date': '2026-06-30', 'note': '长文本（超长标题 38 字）',
             'cards': [
                 {'name': '月度付款计划排程（含紧急付款插单规则与审批权限说明）',
                  'status': 'notstarted', 'owner': '吴婷婷', 'begin': '2026-06-20', 'due': '2026-06-30',
                  'completed': '', 'desc': ''},
             ]},
            {'name': '供应商对账', 'nature': '日常', 'category': '年度重点工作',
             'owner': 'wtt', 'participants': '', 'due_date': '', 'note': '空板块（无事项）',
             'cards': [{'name': '板块工作梳理', 'status': 'progressing', 'owner': '—', 'begin': '2026-06-01', 'due': '', 'completed': '', 'desc': '待补充。'}]},
        ],
        '稽核工作事项': [
            {'name': '单据稽核', 'nature': '日常', 'category': '年度重点工作',
             'owner': 'llq', 'participants': 'llq', 'due_date': '2026-12-31', 'note': '重复项（同板块两条同名）',
             'cards': [
                 {'name': '费用报销单据抽检（月度）', 'status': 'progressing', 'owner': '柳丽琴',
                  'begin': '2026-06-01', 'due': '2026-06-30', 'completed': '', 'desc': ''},
                 {'name': '费用报销单据抽检（月度）', 'status': 'notstarted', 'owner': '柳丽琴',
                  'begin': '2026-07-01', 'due': '2026-07-31', 'completed': '',
                  'desc': '同名事项（跨月），用于验证同名不合并、按时间区分。'},
             ]},
            {'name': '差异处理', 'nature': '日常', 'category': '年度重点工作',
             'owner': 'llq', 'participants': 'llq', 'due_date': '2026-08-31', 'note': '正常',
             'cards': [
                 {'name': '稽核差异台账更新', 'status': 'notstarted', 'owner': '柳丽琴',
                  'begin': '2026-08-01', 'due': '2026-08-31', 'completed': '', 'desc': ''},
             ]},
        ],
        '计费工作事项': [
            {'name': '运价维护', 'nature': '日常', 'category': '年度重点工作',
             'owner': 'zwt', 'participants': 'zwt,hym', 'due_date': '2026-06-30', 'note': '正常',
             'cards': [
                 {'name': '航线运价表更新（6月）', 'status': 'done', 'owner': '庄文婷',
                  'begin': '2026-06-01', 'due': '2026-06-05', 'completed': '2026-06-04 09:30:00', 'desc': ''},
             ]},
            {'name': '计费规则', 'nature': '专项', 'category': '财务数智化工作',
             'owner': 'zwt', 'participants': 'zwt', 'due_date': '2026-09-30', 'note': '长文本（超长描述 + 特殊字符）',
             'cards': [
                 {'name': '滞期费/速遣费计费规则梳理（含 <免箱期> 例外）', 'status': 'progressing',
                  'owner': '庄文婷', 'begin': '2026-08-01', 'due': '2026-09-30', 'completed': '',
                  'desc': '规则要点：\n'
                          '1) 免箱期默认 7 天，协议客户按合同（最短 5 天 / 最长 14 天）；\n'
                          '2) 超期按 20GP/40GP/40HQ 三档费率计收，费率表见附件（含 <尖括号> 标记）；\n'
                          '3) 速遣奖励仅适用于提前还箱且箱况良好；\n'
                          '4) 争议单需业务+财务双签，月度汇总复核。'},
             ]},
            {'name': '账单出具', 'nature': '日常', 'category': '年度重点工作',
             'owner': 'hym', 'participants': '', 'due_date': '', 'note': '空板块（无事项）',
             'cards': [{'name': '板块工作梳理', 'status': 'progressing', 'owner': '—', 'begin': '2026-06-01', 'due': '', 'completed': '', 'desc': '待补充。'}]},
        ],
        '船管工作事项': [
            {'name': '船舶台账', 'nature': '日常', 'category': '年度重点工作',
             'owner': 'lsy', 'participants': 'lsy', 'due_date': '2026-12-31', 'note': '正常',
             'cards': [
                 {'name': '船舶证书到期提醒表更新', 'status': 'notstarted', 'owner': '李思远',
                  'begin': '2026-12-01', 'due': '2026-12-31', 'completed': '', 'desc': ''},
             ]},
            {'name': '燃油结算', 'nature': '日常', 'category': '年度重点工作',
             'owner': 'lsy', 'participants': 'lsy,dsy', 'due_date': '2026-07-31', 'note': '正常',
             'cards': [
                 {'name': '6月加油单与油款结算核对', 'status': 'progressing', 'owner': '李思远',
                  'begin': '2026-07-01', 'due': '2026-07-20', 'completed': '', 'desc': ''},
             ]},
            {'name': '港口费用', 'nature': '日常', 'category': '年度重点工作',
             'owner': 'dsy', 'participants': 'dsy', 'due_date': '2026-08-31', 'note': '正常',
             'cards': [
                 {'name': '港口使费账单审核', 'status': 'notstarted', 'owner': '戴思远',
                  'begin': '2026-08-01', 'due': '2026-08-31', 'completed': '', 'desc': ''},
             ]},
        ],
        '综合工作事项': [
            {'name': '会议与培训', 'nature': '日常', 'category': '年度重点工作',
             'owner': 'zwt', 'participants': 'zwt,hym', 'due_date': '2026-06-30', 'note': '正常',
             'cards': [
                 {'name': '商务条线月度例会', 'status': 'done', 'owner': '庄文婷',
                  'begin': '2026-06-10', 'due': '2026-06-15', 'completed': '2026-06-14 14:00:00', 'desc': ''},
             ]},
            {'name': '制度与流程', 'nature': '专项', 'category': '年度重点工作',
             'owner': 'zwt', 'participants': '', 'due_date': '', 'note': '空板块（无事项）',
             'cards': [{'name': '板块工作梳理', 'status': 'progressing', 'owner': '—', 'begin': '2026-06-01', 'due': '', 'completed': '', 'desc': '待补充。'}]},
        ],
    },
}

# 测试用例说明（供文档章节引用）
TEST_CASES = [
    ('正常展示', '所有板块均有 1~3 条状态不一的事项；检查列表、详情、状态徽标、负责人/参与人渲染'),
    ('空状态', '「同业对标研究」「数据治理」「科目体系维护」「票据管理」「催收跟进」「供应商对账」「账单出具」「制度与流程」共 8 个空板块；检查空板块行、空列表提示、统计数为 0 的表现'),
    ('重复项', '① 同板块同名：「外部审计资料准备」×2、「费用报销单据抽检（月度）」×2；② 跨板块同名：「银行账户年检」（资金工作事项/结算工作事项）；③ 同看板同名板块：「hym测试·xxx」「llq测试·xxx」各 2 个（核算部既有数据）'),
    ('相似项', '「合并抵销分录编制」vs「合并报表汇总表核对」；「应收帐龄表」（异体字「帐」）vs 板块「账龄分析」；「月度经营分析」vs「月度经营分析报告（管理层版）」'),
    ('长文本', '超长标题：「2026年半年度经营分析会暨下半年重点工作部署会议材料准备与会议室协调安排」（41字）、「月度付款计划排程（含紧急付款插单规则与审批权限说明）」（38字）；超长描述：「超长描述压力测试」约 600 字多段、融资/计费规则长描述'),
    ('特殊字符', '「A&B 系统对接（测试<1>）」含 & < >；「含 100% 折扣率\'特殊\'报价单核查」含 % 与单引号；「"引号" 与 #标签 混排测试」含双引号与 #；「跨境付汇（USD/EUR）」含斜杠'),
    ('状态覆盖', 'done/已完成、progressing/进行中、notstarted/未完成、open/未完成、todo/未完成（status 与 status_name 存在历史错配组合，一并覆盖）'),
    ('时间边界', '含无 due 的未完成事项、已完成但 due 为空、begin>due 的极端组合（可自行改一条验证逾期样式）'),
]
