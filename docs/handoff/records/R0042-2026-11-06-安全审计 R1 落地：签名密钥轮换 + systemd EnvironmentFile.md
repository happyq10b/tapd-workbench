### #88 · 2026-11-06 · 主设计师 · 安全审计 R1 落地：签名密钥轮换 + systemd EnvironmentFile

**背景**：安全审计报告（docs/SECURITY_AUDIT_20261106.md）的 R1 项——签名密钥出厂默认值风险。用户授权执行。

**先查后改的关键发现**：生产密钥**并非出厂默认**——tapd-run 包装脚本从 `/etc/tapd-workbench.secret`（65 字节随机值，权限 600）读取，出厂默认串从未在生产生效。但存在**次级隐患**：tapd-run 回退链里有公开写死的 `'tapd-fallback-secret'`——secret 文件一旦丢失会静默回落。

**执行内容（服务器 123.207.252.195）**
1. 备份：secret 与 tapd-run 各留 `.bak-20261106`（回滚点）。
2. 生成 **96 字符新随机密钥**（python secrets.token_hex(48)），双落点：`/etc/tapd-workbench.secret`（tapd-run 现行读取源）+ `/etc/tapd/env`（systemd EnvironmentFile），均 chmod 600。
3. systemd drop-in：`/etc/systemd/system/tapd-web.service.d/override.conf` 注入 `EnvironmentFile=/etc/tapd/env`（不动原 unit 文件，同步脚本重装 unit 也不丢）。
4. tapd-run 回退链加固：`export APP_SECRET="${APP_SECRET:-$(cat /etc/tapd-workbench.secret 2>/dev/null || echo fallback)}"`——取值链 = **systemd 注入值 → secret 文件 → fallback**；即使 secret 文件丢失，systemd 层仍兜住（fallback 变成死代码）。
5. daemon-reload + restart tapd-web。

**复查（全过）**：服务 active；进程环境 APP_SECRET **非默认值**（末 6 位指纹 95e3cf，96 字符随机值）；systemd `EnvironmentFiles=/etc/tapd/env` 已加载；`/login` 本地探活 HTTP 200；两个落点值一致。

**副作用**：密钥轮换使所有用户 token 作废——全体用户重新登录一次（事先已告知）。**回滚**：两份 .bak-20261106 恢复 + daemon-reload + restart。

**教训**：①「审计报告里的风险」必须先查实再定性——R1 写的是"若未设置则高危"，实测发现已有非默认密钥，定性降级为"回退链隐患"，避免了一次不必要的惊慌；②systemd 层注入与包装脚本 export 的**覆盖顺序**（后执行者赢）决定了 drop-in 是否真的生效——包装脚本存在时必须同时梳理回退链；③密钥双落点 + drop-in 的组合让「任一文件丢失」都不再触发公开回退串。
