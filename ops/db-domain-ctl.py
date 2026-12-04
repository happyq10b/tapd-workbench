# -*- coding: utf-8 -*-
"""数据库「分域快照 / 分域回滚」控制器（本地执行，2026-12-04）

背景：
  `db-sync-ctl.py` 的 apply / push 是**整库级**回滚（45 张表全覆盖），
  但实际运维中常只需要回退某一块：人员信息改坏了、字段配置配错了、
  架构被误调整、角色任命错乱…… 整库回滚会连带丢掉其他域的最新数据。

本脚本提供：
  snap     拍一份**分域快照**（整库副本 + 各域行数元信息，一份快照可服务所有域）
  list     列出已有分域快照（含各域行数）
  restore  选「时间点 + 域」→ **只回滚该域的表**，其余表零接触
  domains  查看域定义（哪些表属于哪个域）

安全设计（与 HANDOFF §3.4 数据守则一致）：
  ① 回滚前**自动留底**当前整库（data/db-snapshots/domain-bak_<ts>/）
  ② 回滚前**停本地服务**（避免 WAL 并发写）；结束后按原状态恢复
  ③ 全部写操作在**单事务**内，失败即整体回滚
  ④ 只按**列名交集**写库（快照与当前库列不一致时不炸，缺列用默认值）
  ⑤ 二次确认 + 影响行数预览

快照存储：<项目根>/data/db-snapshots/domain_<YYYYMMDD-HHMMSS>/app.db + meta.txt
编码约定：由调用方（数据库同步回滚.bat）设置 PYTHONIOENCODING=gbk。
"""
import os
import sqlite3
import shutil
import subprocess
import sys
import datetime

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
SNAP_ROOT = os.path.join(ROOT, "data", "db-snapshots")
LOCAL_DB = os.path.join(ROOT, "src", "app.db")
LOCAL_CTL = os.path.join(HERE, "local-ctl.py")

# ============================================================
# 域定义：域 key -> (中文名, 说明, [表...])
# ⚠️ 新增表时要归入某个域，否则 domains 命令会报「未归属表」
# ============================================================
DOMAINS = {
    "staff": ("人员信息", "成员档案 / 账号绑定 / 个人偏好 / 头像媒体", [
        "team_members",
        "user_prefs",
        "user_board_sorts",
        "user_media_history",
        "user_media_snapshots",
        "login_attempts",
    ]),
    "role": ("角色权限", "登录账号与角色（users）/ 角色定义（org_roles）/ 任命（org_appointments）", [
        "users",
        "org_roles",
        "org_appointments",
    ]),
    "org": ("组织架构", "架构树节点 / 工作组 / 部门文化页 / 部门荣誉 / 部门文章", [
        "org_nodes",
        "workgroups",
        "dept_profile",
        "dept_honors",
        "dept_posts",
    ]),
    "config": ("字段配置", "字数限制配置 / 系统参数 / 导出模板 / 看板归属配置", [
        "text_field_limits",
        "app_settings",
        "export_templates",
        "board_config",
    ]),
    "board": ("看板业务", "看板 / 板块 / 事项 / 子任务 / 周进展 / 评论 / 操作日志", [
        "boards",
        "board_columns",
        "cards",
        "card_subtasks",
        "card_week_progress",
        "comments",
        "column_comments",
        "column_actions",
        "column_todos",
        "actions",
        "state_history",
        "notices",
        "messages",
    ]),
    "weekly": ("周报", "周报主表 / 明细 / 流转 / 催促 / 归档", [
        "weekly_reports",
        "weekly_report_items",
        "weekly_report_flows",
        "weekly_report_reminds",
        "weekly_week_flow",
        "weekly_archive",
    ]),
    "syn": ("综合看板", "方案 / 方案成员 / 邀请 / 归属 / 看板白名单", [
        "syn_scheme",
        "syn_scheme_member",
        "syn_config_invite",
        "syn_config_member",
        "syn_board_config",
    ]),
    "pet": ("小精灵", "分区与图片", [
        "pet_images",
        "pet_zones",
    ]),
}

# 明确**不参与**分域回滚的表（审计/日志类，回滚会破坏审计完整性）
EXCLUDED = {
    "audit_logs": "审计日志（只增不改，回滚会破坏审计完整性）",
}


def now_ts():
    return datetime.datetime.now().strftime("%Y%m%d-%H%M%S")


def all_tables(con):
    return [r[0] for r in con.execute(
        "SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%' ORDER BY name")]


def domain_tables():
    out = {}
    for k, (cn, desc, tbls) in DOMAINS.items():
        out[k] = [t for t in tbls]
    return out


def unassigned(con):
    """库里存在、但既不属于任何域也不在 EXCLUDED 的表"""
    known = set()
    for _, _, tbls in DOMAINS.values():
        known.update(tbls)
    known.update(EXCLUDED.keys())
    return [t for t in all_tables(con) if t not in known]


def table_counts(con, tables=None):
    d = {}
    for t in (tables if tables is not None else all_tables(con)):
        try:
            d[t] = con.execute('SELECT COUNT(*) FROM "%s"' % t).fetchone()[0]
        except Exception:
            d[t] = -1
    return d


# ---------------- snap：拍分域快照 ----------------
def cmd_snap():
    if not os.path.isfile(LOCAL_DB):
        print("[ERROR] 本地库不存在: %s" % LOCAL_DB)
        return 1
    ts = now_ts()
    dest = os.path.join(SNAP_ROOT, "domain_%s" % ts)
    os.makedirs(dest, exist_ok=True)
    src = sqlite3.connect("file:%s?mode=ro" % LOCAL_DB.replace("\\", "/"), uri=True)
    dst = sqlite3.connect(os.path.join(dest, "app.db"))
    src.backup(dst)
    cnt = table_counts(src)
    dst.close()
    src.close()

    lines = ["分域快照  %s" % ts, "源库  %s" % LOCAL_DB, ""]
    for k, (cn, desc, tbls) in DOMAINS.items():
        n = sum(v for t, v in cnt.items() if t in tbls)
        lines.append("%-8s %-10s %6d 行  %s" % (k, cn, n, desc))
    lines.append("")
    lines.append("（未参与分域回滚：%s）" % "、".join(EXCLUDED.keys()))
    meta = "\n".join(lines)
    with open(os.path.join(dest, "meta.txt"), "w", encoding="utf-8") as f:
        f.write(meta + "\n")
    print(meta)
    print()
    print("√ 分域快照已创建: data/db-snapshots/domain_%s/" % ts)
    return 0


# ---------------- list ----------------
def snapshots():
    if not os.path.isdir(SNAP_ROOT):
        return []
    out = []
    for n in sorted(os.listdir(SNAP_ROOT), reverse=True):
        if n.startswith("domain_") and os.path.isfile(os.path.join(SNAP_ROOT, n, "app.db")):
            out.append(n)
    return out


def cmd_list():
    names = snapshots()
    if not names:
        print("还没有分域快照。先执行 [1] 拍分域快照。")
        return 0
    print("已有分域快照（新 → 旧）：")
    for i, n in enumerate(names, 1):
        p = os.path.join(SNAP_ROOT, n, "app.db")
        try:
            con = sqlite3.connect("file:%s?mode=ro" % p.replace("\\", "/"), uri=True)
            cnt = table_counts(con)
            con.close()
            summ = " ".join("%s=%d" % (k, sum(v for t, v in cnt.items() if t in tbls))
                             for k, (_, _, tbls) in DOMAINS.items())
        except Exception as ex:
            summ = "(读取失败: %s)" % ex
        print("  [%d] %-24s %5.1fMB  %s" % (i, n, os.path.getsize(p) / 1048576.0, summ))
    return 0


def pick_snapshot():
    names = snapshots()
    if not names:
        print("还没有分域快照。")
        return None
    cmd_list()
    v = input("\n选择快照序号（直接回车取消）: ").strip()
    if not v.isdigit() or not (1 <= int(v) <= len(names)):
        return None
    return names[int(v) - 1]


# ---------------- restore：按域回滚 ----------------
def _service_running():
    try:
        r = subprocess.run([sys.executable, LOCAL_CTL, "status"], capture_output=True, timeout=30)
        txt = (r.stdout or b"").decode("gbk", "replace")
        return ("200" in txt) or ("运行中" in txt)
    except Exception:
        return False


def cmd_restore():
    name = pick_snapshot()
    if not name:
        print("已取消。")
        return 1
    snap_db = os.path.join(SNAP_ROOT, name, "app.db")

    # 选域（可多选：1,3,4）
    print()
    print("可回滚的域（多选用逗号，如 1,3）：")
    keys = list(DOMAINS.keys())
    for i, k in enumerate(keys, 1):
        cn, desc, tbls = DOMAINS[k]
        print("  [%d] %-8s %-10s %s" % (i, k, cn, desc))
    sel = input("\n选择要回滚的域（直接回车取消）: ").strip()
    if not sel:
        print("已取消。")
        return 1
    picked = []
    for part in sel.replace("，", ",").split(","):
        part = part.strip()
        if part.isdigit() and 1 <= int(part) <= len(keys):
            k = keys[int(part) - 1]
            if k not in picked:
                picked.append(k)
    if not picked:
        print("选择无效，已取消。")
        return 1

    # 预览：快照 vs 当前 行数
    snap = sqlite3.connect("file:%s?mode=ro" % snap_db.replace("\\", "/"), uri=True)
    cur = sqlite3.connect(LOCAL_DB)
    print()
    print("=" * 62)
    print("用途：把本地库 src/app.db 的以下域恢复到快照 %s 时点" % name)
    print("=" * 62)
    total_rows = 0
    for k in picked:
        cn, desc, tbls = DOMAINS[k]
        print("\n【%s · %s】" % (k, cn))
        for t in tbls:
            try:
                a = snap.execute('SELECT COUNT(*) FROM "%s"' % t).fetchone()[0]
            except Exception:
                a = None
            try:
                b = cur.execute('SELECT COUNT(*) FROM "%s"' % t).fetchone()[0]
            except Exception:
                b = None
            if a is None and b is None:
                continue
            total_rows += (b or 0)
            mark = "  " if a == b else "→ "
            print("   %s%-24s 当前 %-6s → 快照 %-6s" % (mark, t, b if b is not None else "-",
                                                       a if a is not None else "-"))
    snap.close()
    cur.close()
    print()
    print("!! 影响：以上域的表将被**整表替换**为快照内容（当前 %d 行将被覆盖）" % total_rows)
    print("!! 范围外（其他域）零接触；audit_logs 不动")
    print("!! 执行前会自动：① 停本地服务  ② 整库留底  ③ 单事务写入（失败整体回滚）")
    if input("\n  确认继续？输入 yes: ").strip().lower() != "yes":
        print("已取消。")
        return 1

    was_running = False
    try:
        if _service_running():
            was_running = True
            print("==> [1/5] 停止本地服务（8100）...")
            subprocess.run([sys.executable, LOCAL_CTL, "stop"], timeout=60)

        ts = now_ts()
        keep = os.path.join(SNAP_ROOT, "domain-bak_%s" % ts)
        os.makedirs(keep, exist_ok=True)
        s = sqlite3.connect("file:%s?mode=ro" % LOCAL_DB.replace("\\", "/"), uri=True)
        d = sqlite3.connect(os.path.join(keep, "app.db"))
        s.backup(d)
        d.close()
        s.close()
        print("==> [2/5] 当前整库已留底: data/db-snapshots/domain-bak_%s/" % ts)

        print("==> [3/5] 按域写入（单事务）...")
        con = sqlite3.connect(LOCAL_DB, timeout=30)
        con.execute("ATTACH DATABASE ? AS snap", (snap_db,))
        done, skipped = [], []
        try:
            con.execute("BEGIN IMMEDIATE")
            for k in picked:
                for t in DOMAINS[k][2]:
                    # 两侧都要有这张表
                    if not con.execute("SELECT 1 FROM main.sqlite_master WHERE type='table' AND name=?", (t,)).fetchone():
                        skipped.append("%s（当前库无此表）" % t)
                        continue
                    if not con.execute("SELECT 1 FROM snap.sqlite_master WHERE type='table' AND name=?", (t,)).fetchone():
                        skipped.append("%s（快照无此表）" % t)
                        continue
                    cols_main = [r[1] for r in con.execute('PRAGMA main.table_info("%s")' % t)]
                    cols_snap = [r[1] for r in con.execute('PRAGMA snap.table_info("%s")' % t)]
                    cols = [c for c in cols_main if c in cols_snap]
                    if not cols:
                        skipped.append("%s（无共同列）" % t)
                        continue
                    cl = ",".join('"%s"' % c for c in cols)
                    con.execute('DELETE FROM main."%s"' % t)
                    con.execute('INSERT INTO main."%s" (%s) SELECT %s FROM snap."%s"' % (t, cl, cl, t))
                    done.append((t, con.execute('SELECT COUNT(*) FROM main."%s"' % t).fetchone()[0]))
            con.execute("COMMIT")
        except Exception:
            con.execute("ROLLBACK")
            raise
        finally:
            con.execute("DETACH DATABASE snap")
            con.close()

        print("    已恢复 %d 张表：" % len(done))
        for t, n in done:
            print("      %-24s %d 行" % (t, n))
        if skipped:
            print("    跳过 %d 张表：%s" % (len(skipped), "、".join(skipped)))

        print("==> [4/5] 复查行数...")
        con = sqlite3.connect(LOCAL_DB)
        bad = []
        snap2 = sqlite3.connect("file:%s?mode=ro" % snap_db.replace("\\", "/"), uri=True)
        for k in picked:
            for t in DOMAINS[k][2]:
                try:
                    a = snap2.execute('SELECT COUNT(*) FROM "%s"' % t).fetchone()[0]
                    b = con.execute('SELECT COUNT(*) FROM "%s"' % t).fetchone()[0]
                    if a != b:
                        bad.append("%s 快照 %d / 实际 %d" % (t, a, b))
                except Exception:
                    pass
        snap2.close()
        con.close()
        if bad:
            print("    !! 行数不一致：%s" % "；".join(bad))
        else:
            print("    √ 全部一致")
        print("==> [5/5] 完成。留底目录可随时整库还原: domain-bak_%s/" % ts)
        return 0
    finally:
        if was_running:
            v = input("\n本地服务原本在运行，现在启动？直接回车=启动 / n=暂不: ").strip().lower()
            if v != "n":
                subprocess.run([sys.executable, LOCAL_CTL, "start"], timeout=90)
                print("本地服务已启动：http://127.0.0.1:8100/login")


# ---------------- domains ----------------
def cmd_domains():
    print("分域定义（表 → 域）：")
    for k, (cn, desc, tbls) in DOMAINS.items():
        print("\n  %-8s %-10s %s" % (k, cn, desc))
        print("           " + "、".join(tbls))
    print("\n  不参与分域回滚：")
    for t, why in EXCLUDED.items():
        print("     %-24s %s" % (t, why))
    if os.path.isfile(LOCAL_DB):
        con = sqlite3.connect("file:%s?mode=ro" % LOCAL_DB.replace("\\", "/"), uri=True)
        u = unassigned(con)
        con.close()
        if u:
            print("\n  !! 未归属任何域的表（请补进 DOMAINS）：" + "、".join(u))
        else:
            print("\n  √ 全部表已归属（%d 张）" % (len(all_tables(sqlite3.connect(LOCAL_DB))) - len(EXCLUDED)))
    return 0


def main():
    cmd = (sys.argv[1] if len(sys.argv) > 1 else "").lower()
    if cmd == "snap":
        return cmd_snap()
    if cmd == "list":
        return cmd_list()
    if cmd == "restore":
        return cmd_restore()
    if cmd == "domains":
        return cmd_domains()
    print(__doc__)
    print("用法: db-domain-ctl.py snap | list | restore | domains")
    return 1


if __name__ == "__main__":
    sys.exit(main() or 0)
