# ops/legacy —— 一次性脚本归档（2026-11-26 清理）

> **这里的东西不是门禁、不是测试基线、不要再拿来跑。** 保留只为追溯"当时是怎么定位的"。

## 为什么在这

2026-11-26 盘点 `ops/`（146 个 py）时，按"是否有任何文档/脚本引用"筛出 40 个纯一次性脚本 +
2 个夹具备份 json，移到此处；同一批还把 5 个 `*.db` 夹具快照移到了 `archive/backup/`。

## 现在什么才是真的

| 用途 | 现行入口 |
|---|---|
| 验证门禁 | `ops/verify.py`（7 项，签发 `.verify-stamp`） |
| 回归测试 | `ops/test_t2xx_*.py`（58 个，按改动面挑；不是门禁） |
| 本地服务 | `ops/local-ctl.py`（Windows）/ `ops/local-dev.sh`（bash） |
| 同步 / 部署 | `ops/sync.sh`、`ops/deploy.sh`、`ops/tapd-tool.sh`、`ops/tapd-backup.sh` |
| 夹具残留自查 | `ops/check_residue.py` / `ops/scan_fixture_residue.py` |
| CDP 测试助手 | `ops/cdp_test_helper.py` |
| 快照 / 监控 | `ops/auto-snap-ctl.py`、`ops/release-snap-ctl.py`、`ops/db-sync-ctl.py`、`ops/dev-watchdog.py` |

## 复原方法

它们都在 git 历史里：`git log --oneline -- ops/legacy/<文件名>`；需要时 `git mv` 回 `ops/` 即可。
移动是可逆的（没有删除任何文件内容）。
