# TAPD 工作台 · 工作空间

腾讯云轻量服务器上的「财务综合事务平台 FISP」——看板/板块/事项的部门协作工作台，含本地开发、验证门禁、同步与回滚工具链。

> 目录结构和行数**会随开发漂移**，以文件实际为准，不要当锚点（本文数字更新于 2026-11-26）。

---

## 目录结构

```
.
├── README.md                ← 本文件（工作空间说明书）
├── HANDOFF.md               ← 交接主文档（#216 起日常不写，交接时集中重建；顶部有时效戳）
├── 工作转移手册.md           ← 跨会话记忆点：坐标 / 红线 / 测试纪律 / 产品决策
├── 同步开关.bat              ← 双击：验证 + 同步到服务器（用户动作）
├── 服务开关.bat              ← 双击：本地 / 服务器 服务启停
├── 强制下线.bat / 发布回滚.bat / 数据库同步回滚.bat / 图片快照管理.bat
│
├── src/                    ← 唯一代码编辑区（独立 git 仓库，先提交它再提交顶层）
│   ├── app/app.py          11.4k 行（路由 + 业务 + 权限）
│   ├── app/init_db.py      1.3k 行（建表 + 幂等迁移）
│   ├── static/index.html   16.4k 行（单页前端，CSS/JS 全内联）
│   ├── static/login.html
│   ├── manage_users.py     账号管理 CLI
│   └── app.db              本地副本（**真实库在服务器**）
│
├── ops/                    ← 运维 + 测试工具箱
│   ├── sync.sh             同步（本地 ↔ 服务器，校验验证凭证）
│   ├── verify.py           阶段一门禁（7 项检查，签发 .verify-stamp）
│   ├── local-ctl.py        本地服务控制（端口 8100；Windows 推荐）
│   ├── local-dev.sh        同上（bash 版）
│   ├── test_t2xx_*.py      回归测试（58 个，不是门禁，按改动面挑）
│   ├── check_residue.py    夹具残留自查
│   ├── deploy.sh / tapd-tool.sh / tapd-backup.sh   服务器侧脚本
│   ├── legacy/             一次性诊断/旧验收脚本（2026-11-26 归档，非门禁）
│   └── secrets/            SSH 配置与私钥（**不进 git**）
│
├── docs/                   ← 文档（先看 docs/README.md 的文档地图，别通读）
│   ├── README.md           文档地图：现行 / 参考 / 归档
│   ├── 调试指南.md          现行操作手册（改代码/交付/服务/同步/FAQ，16 KB）
│   ├── 功能说明-2026-11-04.md 功能实现细节（导出/导入/板块/权限…，改到模块时读）
│   ├── 交付流程规范.md       两阶段交付与门禁规范
│   ├── 组织架构设计.md       组织树与权限模型（设计层）
│   ├── 调试链路地图.md       安全红线 + 历史血泪坑
│   ├── 执行策略.md           执行纪律 / 边界控制 / 分层验证
│   ├── archive/            一次性材料（报告 / 迁移方案 / 旧机制）——只读
│   └── handoff/            交接索引与归档正文（INDEX.md + records/）
│
├── archive/                ← 归档（只读；packages/ backup/ legacy/）
├── .workbuddy/memory/      ← 每日工作日志（**入库**，日常唯一强制留痕）
└── 整合管理抓手规划/         ← 对外汇报材料（只读）
```

---

## 交接文档怎么用（2026-11-26 起：按需交接）

> **日常不写 HANDOFF**。每次改完只留两处痕：**代码注释** + `.workbuddy/memory/<当天>.md`（commit + 改了什么 + 坑/决策）。
> 用户发起交接时，才把这段区间集中补成 `HANDOFF.md` 的索引/正文与 `docs/handoff/records/`。

交接时读的顺序（别通读全文，`HANDOFF.md` 顶部有时效戳，过期部分以代码为准）：

| 步 | 看什么 | 什么时候 |
|---|---|---|
| 1 | `HANDOFF.md` 顶部时效戳 → ★A 当前有效结论 → ★B 当前基线 → §3.1 测试基线 | 先花 5 分钟 |
| 2 | §五 待转交事项（有没有等你认领的活） | 同上 |
| 3 | `工作转移手册.md`（坐标 / 红线 / 测试纪律） | 动手前 |
| 4 | `docs/README.md` → 按需挑「参考」文档 | 改到哪块读哪块 |
| 5 | `docs/handoff/records/R00NN` | 查历史，一次只读一篇 |

三条硬规矩：

1. **范围外的问题只登记不改动**；需要别人干活**先向用户汇报**（派工权在用户）。
2. **引用一律给路径**（如 `docs/调试指南.md` 的「七、常见问题」），**不要给链接**。
3. **改代码前先看 `git status`**，别覆盖别人的未提交改动。

---

## 交付流程：两阶段强制分离

```
阶段一「本地执行与验证」            阶段二「手动触发热同步」
改代码 → ops/verify.py (7/7)   →   签发 .verify-stamp   →   ops/sync.sh --dev|--prod
```

没凭证 / 代码改过 / 凭证过期 —— 任一情况 `sync.sh` **拒绝同步且不推送任何内容**。

```bash
cd ops
/d/py/python.exe verify.py      # 阶段一：本地验证（必做）
./sync.sh --dev                 # 阶段二：你手动触发同步（用户动作）
```

**最省事的方式：双击根目录 `同步开关.bat`**（自动验证 + 同步，菜单选 dev / prod / 仅验证）。
完整规范见 `docs/交付流程规范.md`。

## 三条最常用的命令

```bash
# 1. 本地起服务（端口 8100，不碰服务器）
cd ops && ./local-ctl.py restart      # start / stop / status 同理

# 2. 验证 + 同步
cd ops && /d/py/python.exe verify.py && ./sync.sh --dev

# 3. 登录服务器
ssh -F ops/secrets/sshcfg tapd
```

跑测试（从项目根，带 UTF-8，否则中文输出会报编码错）：

```bash
export PYTHONIOENCODING=utf-8
ops/.localvenv/Scripts/python.exe ops/test_t245_nodefault.py
```

---

## 线上环境

| 项 | 值 |
|---|---|
| 公网 HTTPS | `https://123.207.252.195` |
| 公网 HTTP | `http://123.207.252.195:8000` |
| 服务器 | 123.207.252.195（广州 ap-guangzhou-6，Ubuntu 24.04，2C2G） |
| 部署目录 | `/opt/tapd-workbench` · systemd 服务 `tapd-web` |
| 登录 | `admin / At159357`（超管）、`dsy / 159357`（admin） |

---

## 修改代码的标准流程

```
1. 改 src/ 里的文件
2. ops/verify.py 7/7 → 挑相关 test_t2xx 跑绿
3. 本地 8100 浏览器验证
4. 先提交 src，再提交顶层（顶层带 src 指针）
5. 用户手动同步（同步开关.bat / ops/sync.sh）
```

**不要直接在服务器上改代码**——`sync.sh` 会覆盖。万一改了，用 `ops/sync.sh --pull` 拉回本地。
**Agent 不主动 push、不主动同步服务器** —— 这两件事由用户决定。

---

## 安全红线

1. **同步只碰代码**：永不覆盖服务器 `app.db`（真实数据）、`venv/`、`/etc/tapd-workbench.secret`
2. **禁用 `rsync --delete`**：会删服务器 venv
3. **改完先语法检查**：`python -m py_compile src/app/app.py src/app/init_db.py`
4. **重启只走 systemd**：`systemctl restart tapd-web`（kill 会被 3 秒拉起，nohup 必绑失败）
5. **验证以「特征字符串 grep」为准**，版本注释只是辅助
6. **数据库真源在服务器**，本地 `src/app.db` 只是副本；改库前先文件级备份
7. **SSH 私钥不外传**：`ops/secrets/tapd_deploy_key`
8. **验证按风险分级、不要过度验证（2026-12-03 用户立规 · 高频违反项）**：
   低风险改动（文案/颜色/样式/间距/注释/单点引用修正/已知根因的一行修复）→ **语法检查通过即直接过**，
   **不截图、不起浏览器探针、不跑全量**；中风险 → 只跑对口的那 1~2 个探针；高风险（DB 写入 / 权限口径 /
   跨表结构 / 删除类 / 多人共用流程）→ 全量回归 + 真实页面验证 + 先申报。
   **截图只在需要人眼判断视觉时拍**；验证的目的是发现真问题，不是留证据。细则见 `docs/执行策略.md` §2.1.1 与 `HANDOFF.md` §3.6。

---

## 文档在哪

**先看 `docs/README.md`（文档地图：现行 / 参考 / 归档 + 已知过期点）**。
一句话版：改代码看 `工作转移手册.md` + 代码注释；查操作步骤看 `docs/调试指南.md`；查功能细节看 `docs/功能说明-2026-11-04.md`（注意过期）；查历史看 `docs/handoff/`；一次性报告都在 `docs/archive/`。
