/* =======================================================================
   文本字段字数限制 —— 字段注册表（系统唯一真源）
   -----------------------------------------------------------------------
   ⚠️ 部署约束：ops/sync.sh 只推 static/*.html，独立 .js 不会上线 →
      本文件内容由 ops/build_text_limits.py 内联进 src/static/index.html
      （独立 <script> 块，先于主脚本加载）。改字段清单请改本文件再重新内联。

   每个字段一条：
     key      存库主键（后端/前端通用）
     name     中文名
     module   所属模块（配置页分组）
     page     所属页面
     loc      输入位置（精确到弹窗/区域）
     max      默认上限（0 = 无限制）
     min      默认下限（0 = 无下限）
     storage  1=落库字段（下限/上限下发后端做校验与截断）；0=查询类，仅前端提示
     hint     说明
   ======================================================================= */
window.TEXT_FIELDS = [
  /* ── 事项编辑/新增 ── */
  {key:'card_name',        name:'事项名称',      module:'事项编辑/新增', page:'事项工作台', loc:'编辑/新增事项弹窗 · 名称',      max:0,    min:1, storage:1, hint:'事项主标题'},
  {key:'card_desc',        name:'事项描述',      module:'事项编辑/新增', page:'事项工作台', loc:'编辑/新增事项弹窗 · 描述',      max:8000, min:0, storage:1, hint:'多行文本；后端原不截断'},
  {key:'card_board',       name:'归属板块',      module:'事项编辑/新增', page:'事项工作台', loc:'新增事项弹窗 · 归属板块',      max:0,    min:1, storage:1, hint:'下拉/输入选择'},
  {key:'card_week',        name:'周数维度',      module:'事项编辑/新增', page:'事项工作台', loc:'编辑/新增事项弹窗 · 周数',      max:0,    min:0, storage:1, hint:'自然周，可多选'},
  {key:'subtask_title',    name:'待办任务标题',  module:'事项编辑/新增', page:'事项工作台', loc:'编辑事项弹窗 · 子任务行内',    max:0,    min:0, storage:1, hint:'回车确认添加'},
  {key:'card_comment',     name:'事项评论',      module:'评论',          page:'事项工作台', loc:'事项详情 · 评论框',              max:200,  min:0, storage:1, hint:'后端原限 200'},

  /* ── 板块编辑/新增 ── */
  {key:'column_name',      name:'板块名称',      module:'板块编辑/新增', page:'事项工作台', loc:'编辑/新增板块弹窗 · 名称',      max:0,    min:1, storage:1, hint:'板块主标题'},
  {key:'column_desc',      name:'板块说明',      module:'板块编辑/新增', page:'事项工作台', loc:'编辑/新增板块弹窗 · 说明',      max:4000, min:0, storage:1, hint:'多行文本；后端原不截断'},
  {key:'column_copy_name', name:'复制板块名称',  module:'板块编辑/新增', page:'事项工作台', loc:'复制板块弹窗 · 名称',          max:0,    min:1, storage:1, hint:''},
  {key:'column_year',      name:'归属年份',      module:'板块编辑/新增', page:'事项工作台', loc:'编辑板块弹窗 · 归属年份',      max:4,    min:4, storage:1, hint:'固定 4 位年份'},

  /* ── 看板管理 ── */
  {key:'board_name',       name:'看板名称',      module:'看板管理',      page:'事项工作台', loc:'新建/编辑看板弹窗 · 名称',      max:100   ,    min:1, storage:1, hint:''},
  {key:'board_remark',     name:'看板备注',      module:'看板管理',      page:'事项工作台', loc:'新建看板弹窗 · 备注',            max:0,    min:0, storage:1, hint:'多行文本'},
  {key:'board_col_name',   name:'看板名称（表内）', module:'看板管理',    page:'事项工作台', loc:'看板表格 · 行内编辑',            max:100,  min:0, storage:1, hint:''},

  /* ── 周报撰写 ── */
  {key:'wk_board',         name:'主要事项（板块）', module:'周报撰写',    page:'周报工作台', loc:'周报编辑表格 · 主要事项列',    max:500,  min:1, storage:1, hint:'周报表格行字段'},
  {key:'wk_done',          name:'完成情况',      module:'周报撰写',      page:'周报工作台', loc:'周报编辑表格 · 完成情况列',      max:9000, min:1, storage:1, hint:'事项+句号+进展 拼接后的正文'},
  {key:'wk_extras',        name:'周报备注',      module:'周报撰写',      page:'周报工作台', loc:'周报编辑区 · 备注',              max:0,    min:0, storage:1, hint:'选填；前后端原均无上限'},
  {key:'wk_progress_desc', name:'每周进展',      module:'事项编辑/新增', page:'事项工作台', loc:'事项详情 · 每周进展输入框',      max:2000, min:0, storage:1, hint:'逐周填写；后端原限 2000'},
  {key:'wk_reject',        name:'驳回意见',      module:'周报撰写',      page:'周报工作台', loc:'下级状态卡 · 驳回意见框',        max:0,    min:0, storage:1, hint:'驳回时必填'},

  /* ── 周报历史 ── */
  {key:'hk_reject',        name:'打回意见',      module:'周报历史',      page:'周报工作台', loc:'周报历史 · 审核行打回意见框',    max:0,    min:0, storage:1, hint:'打回时必填'},

  /* ── 部门管理 ── */
  {key:'dept_slogan',      name:'部门口号',      module:'部门管理',      page:'人员管理',   loc:'部门编辑弹窗 · 口号',            max:200,  min:0, storage:1, hint:''},
  {key:'dept_intro',       name:'部门介绍',      module:'部门管理',      page:'人员管理',   loc:'部门编辑弹窗 · 介绍',            max:4000, min:0, storage:1, hint:'多行文本'},
  {key:'dept_honor_name',  name:'荣誉名称',      module:'部门管理',      page:'人员管理',   loc:'部门荣誉列表 · 名称',            max:60    ,    min:0, storage:1, hint:''},
  {key:'dept_honor_remark',name:'荣誉备注',      module:'部门管理',      page:'人员管理',   loc:'部门荣誉列表 · 备注',            max:200   ,    min:0, storage:1, hint:''},

  /* ── 人员管理 ── */
  {key:'staff_empno',      name:'工号',          module:'人员管理',      page:'人员管理',   loc:'人员信息表 · 行内编辑',          max:0,    min:0, storage:1, hint:''},
  {key:'staff_name',       name:'姓名',          module:'人员管理',      page:'人员管理',   loc:'人员信息表 · 行内编辑',          max:0,    min:1, storage:1, hint:''},
  {key:'staff_account',    name:'登录账号',      module:'人员管理',      page:'人员管理',   loc:'人员信息表 · 行内编辑',          max:0,    min:1, storage:1, hint:''},
  {key:'pf_native_province',name:'籍贯省',       module:'人员管理',      page:'人员管理',   loc:'人员档案 · 籍贯省',              max:20,   min:0, storage:1, hint:''},
  {key:'pf_native_city',   name:'籍贯市',        module:'人员管理',      page:'人员管理',   loc:'人员档案 · 籍贯市',              max:20,   min:0, storage:1, hint:''},
  {key:'pf_political',     name:'政治面貌',      module:'人员管理',      page:'人员管理',   loc:'人员档案 · 政治面貌',            max:20,   min:0, storage:1, hint:''},
  {key:'pf_status',        name:'个人状态',      module:'人员管理',      page:'人员管理',   loc:'人员档案 · 个人状态',            max:120,  min:0, storage:1, hint:''},
  {key:'pf_version',       name:'版本号',        module:'人员管理',      page:'人员管理',   loc:'人员档案 · 版本号',              max:20,   min:0, storage:1, hint:''},

  /* ── 架构管理 ── */
  {key:'org_group_name',   name:'架构组名称',    module:'架构管理',      page:'架构管理',   loc:'新增架构组弹窗 · 名称',          max:0,    min:1, storage:1, hint:''},
  {key:'arch_acc_name',    name:'登录账号',      module:'架构管理',      page:'架构管理',   loc:'新增架构账号弹窗 · 账号',        max:0,    min:1, storage:1, hint:''},
  {key:'arch_acc_pwd',     name:'初始密码',      module:'架构管理',      page:'架构管理',   loc:'新增架构账号弹窗 · 密码',        max:0,    min:1, storage:1, hint:'安全项，建议设置上限'},
  {key:'arch_acc_boards',  name:'可访问看板',    module:'架构管理',      page:'架构管理',   loc:'新增架构账号弹窗 · 可访问看板',  max:0,    min:0, storage:1, hint:'逗号分隔 ID'},

  /* ── 账号管理 ── */
  {key:'team_name',        name:'成员姓名',      module:'账号管理',      page:'账号管理',   loc:'新增账号弹窗 · 姓名',            max:0,    min:1, storage:1, hint:''},
  {key:'team_account',     name:'登录账号',      module:'账号管理',      page:'账号管理',   loc:'新增账号弹窗 · 账号',            max:0,    min:1, storage:1, hint:''},

  /* ── 文章/公告 ── */
  {key:'notice_title',     name:'文章标题',      module:'文章/公告',     page:'文章公告',   loc:'文章编辑弹窗 · 标题',            max:100,  min:1, storage:1, hint:''},
  {key:'notice_content',   name:'文章正文',      module:'文章/公告',     page:'文章公告',   loc:'文章编辑弹窗 · 正文',            max:4000, min:1, storage:1, hint:'多行文本'},
  {key:'post_title',       name:'公告标题',      module:'文章/公告',     page:'文章公告',   loc:'公告编辑弹窗 · 标题',            max:0,    min:1, storage:1, hint:''},
  {key:'post_content',     name:'公告正文',      module:'文章/公告',     page:'文章公告',   loc:'公告编辑弹窗 · 正文',            max:0,    min:0, storage:1, hint:'多行文本'},

  /* ── 评论 ── */
  {key:'column_comment',   name:'板块评论',      module:'评论',          page:'事项工作台', loc:'板块详情 · 评论框',              max:2000, min:1, storage:1, hint:'后端原限 2000'},

  /* ── 导入导出模板 ── */
  {key:'export_tpl_name',  name:'导入模板名',    module:'导入导出模板',  page:'导入导出',   loc:'导出模板弹窗 · 名称',            max:50    ,    min:1, storage:1, hint:''},

  /* ── 查询/筛选类（不落库，仅前端提示） ── */
  {key:'q_search',         name:'全局搜索',      module:'查询筛选',      page:'事项工作台', loc:'顶部工具栏 · 搜索框',            max:0, min:0, storage:0, hint:'查询用，不落库'},
  {key:'q_col_status',     name:'状态筛选',      module:'查询筛选',      page:'事项工作台', loc:'顶部筛选栏 · 状态',              max:0, min:0, storage:0, hint:'查询用，不落库'},
  {key:'q_attr',           name:'属性筛选',      module:'查询筛选',      page:'事项工作台', loc:'顶部筛选栏 · 属性',              max:0, min:0, storage:0, hint:'查询用，不落库'},
  {key:'q_cat',            name:'类别筛选',      module:'查询筛选',      page:'事项工作台', loc:'顶部筛选栏 · 类别',              max:0, min:0, storage:0, hint:'查询用，不落库'},
  {key:'q_person',         name:'人员筛选',      module:'查询筛选',      page:'事项工作台', loc:'顶部筛选栏 · 人员',              max:0, min:0, storage:0, hint:'查询用，不落库'},
  {key:'q_cc',             name:'参与人筛选',    module:'查询筛选',      page:'事项工作台', loc:'顶部筛选栏 · 参与人',            max:0, min:0, storage:0, hint:'查询用，不落库'},
  {key:'q_year',           name:'年份筛选',      module:'查询筛选',      page:'事项工作台', loc:'顶部筛选栏 · 年份',              max:0, min:0, storage:0, hint:'查询用，不落库'},
  {key:'q_week',           name:'周数筛选',      module:'查询筛选',      page:'事项工作台', loc:'顶部筛选栏 · 周数',              max:0, min:0, storage:0, hint:'查询用，不落库'},
  {key:'q_staff',          name:'姓名搜索',      module:'查询筛选',      page:'人员管理',   loc:'人员信息 · 搜索框',              max:0, min:0, storage:0, hint:'查询用，不落库'},
  {key:'q_staff_media',    name:'媒体库搜索',    module:'查询筛选',      page:'人员管理',   loc:'媒体库 · 搜索框',                max:0, min:0, storage:0, hint:'查询用，不落库'},
  {key:'q_staff_dept',     name:'部门筛选',      module:'查询筛选',      page:'人员管理',   loc:'人员信息 · 部门筛选',            max:0, min:0, storage:0, hint:'查询用，不落库'},
  {key:'q_sync_board',     name:'看板搜索',      module:'查询筛选',      page:'同步导入',   loc:'同步弹窗 · 搜索框',              max:0, min:0, storage:0, hint:'查询用，不落库'},
  {key:'q_sync_member',    name:'成员搜索',      module:'查询筛选',      page:'同步导入',   loc:'同步弹窗 · 成员搜索',            max:0, min:0, storage:0, hint:'查询用，不落库'},
  {key:'q_col_seal',       name:'板块封存搜索',  module:'查询筛选',      page:'同步导入',   loc:'同步弹窗 · 板块搜索',            max:0, min:0, storage:0, hint:'查询用，不落库'},
  {key:'q_audit_user',     name:'日志操作人',    module:'查询筛选',      page:'操作日志',   loc:'日志筛选 · 操作人',              max:0, min:0, storage:0, hint:'查询用，不落库'},
  {key:'q_audit_ip',       name:'日志 IP',       module:'查询筛选',      page:'操作日志',   loc:'日志筛选 · IP',                  max:0, min:0, storage:0, hint:'查询用，不落库'},
  {key:'q_tpl',            name:'模板搜索',      module:'查询筛选',      page:'排序设定',   loc:'模板筛选 · 搜索框',              max:0, min:0, storage:0, hint:'查询用，不落库'},
  {key:'q_org_boards',     name:'架构看板搜索',  module:'查询筛选',      page:'架构管理',   loc:'架构管理 · 搜索框',              max:0, min:0, storage:0, hint:'查询用，不落库'},
  {key:'q_org_member',     name:'任命成员姓名',  module:'查询筛选',      page:'架构管理',   loc:'架构节点 · 任命输入框',          max:0, min:0, storage:1, hint:'联想搜索后写入任命'}
];
