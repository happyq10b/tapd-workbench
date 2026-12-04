# -*- coding: utf-8 -*-
"""数据库「分域快照 / 分域回滚」控制器（本地执行，2026-12-04 · T-267i110 支持多环境）

与 db-sync-ctl.py 的分工：
  db-sync-ctl.py  → 整库级（apply 本地整库 / push 服务器整库）
  本脚本          → 分域级（只回滚某一域的表，其余表零接触）
                    ★ 快照可来自 local / prod / dev，回滚目标也可选 local / prod / dev

命令：
  snap [local|prod|dev]   拍分域快照（local=本地 src/app.db；prod/dev=先从服务器拉一致性快照）
  list                    列出已有分域快照（带来源环境 + 各域行数）
  restore                 交互式：选**目标环境** → 选快照 → 选域（可多选）→ 执行
  domains                 查看域定义（哪些表属于哪个域 / 是否有表未归属）
  apply                   非交互执行（供服务器端调用）：
                          apply --db <目标库> --snap <快照库> --domains <a,b>

域：8 个域覆盖 44 张表；audit_logs 明确排除（只增不改，回滚会破坏审计完整性）。

安全设计（HANDOFF §3.4）：
  ① 回滚前**整库留底**（本地：domain-bak_<ts>/；服务器：tapd snap <env> <env>-rollback-before-domain-<ts>）
  ② 回滚前**停服务**（本地 8100 / 服务器 tapd-web|tapd-dev），结束后按原状态恢复
  ③ 写操作在**单事务**内，失败整体回滚
  ④ 只按**列名交集**写库（快照与目标库列不一致时不炸）
  ⑤ 二次确认 + 行数预览；服务器回滚后从服务器**回读行数**校验
"""
import os
import re
import sqlite3
import subprocess
import sys
import datetime

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
SNAP_ROOT = os.path.join(ROOT, "data", "db-snapshots")
LOCAL_DB = os.path.join(ROOT, "src", "app.db")
LOCAL_CTL = os.path.join(HERE, "local-ctl.py")
SSH_CFG = os.path.join(HERE, "secrets", "sshcfg").replace("\\", "/")
RELEASE_DIR = "/var/backups/tapd-workbench/release"

ENVS = {
    "local": {"cn": "本地开发（8100）", "db": LOCAL_DB, "svc": None,
              "url": "http://127.0.0.1:8100/login", "remote": False},
    "prod": {"cn": "生产（https://123.207.252.195）", "db": "/opt/tapd-workbench/src/app.db",
             "svc": "tapd-web", "url": "https://123.207.252.195/login", "remote": True},
    "dev": {"cn": "开发（https://123.207.252.195:8443）", "db": "/opt/tapd-dev/src/app.db",
            "svc": "tapd-dev", "url": "https://123.207.252.195:8443/login", "remote": True},
}

# ============================================================
# 域定义：域 key -> (中文名, 说明, [表...])
# ⚠️ 新增表时要归入某个域，否则 domains 命令会报「未归属表」
# ============================================================
DOMAINS = {
    "staff": ("人员信息", "成员档案 / 个人偏好 / 头像媒体 / 登录记录", [
        "team_members", "user_prefs", "user_board_sorts",
        "user_media_history", "user_media_snapshots", "login_attempts",
    ]),
    "role": ("角色权限", "登录账号与角色（users）/ 角色定义（org_roles）/ 任命（org_appointments）", [
        "users", "org_roles", "org_appointments",
    ]),
    "org": ("组织架构", "架构树节点 / 工作组 / 部门文化页 / 部门荣誉 / 部门文章", [
        "org_nodes", "workgroups", "dept_profile", "dept_honors", "dept_posts",
    ]),
    "config": ("字段配置", "字数限制配置 / 系统参数 / 导出模板 / 看板归属配置", [
        "text_field_limits", "app_settings", "export_templates", "board_config",
    ]),
    "board": ("看板业务", "看板 / 板块 / 事项 / 子任务 / 周进展 / 评论 / 操作日志", [
        "boards", "board_columns", "cards", "card_subtasks", "card_week_progress",
        "comments", "column_comments", "column_actions", "column_todos",
        "actions", "state_history", "notices", "messages",
    ]),
    "weekly": ("周报", "周报主表 / 明细 / 流转 / 催促 / 归档", [
        "weekly_reports", "weekly_report_items", "weekly_report_flows",
        "weekly_report_reminds", "weekly_week_flow", "weekly_archive",
    ]),
    "syn": ("综合看板", "方案 / 方案成员 / 邀请 / 归属 / 看板白名单", [
        "syn_scheme", "syn_scheme_member", "syn_config_invite",
        "syn_config_member", "syn_board_config",
    ]),
    "pet": ("小精灵", "分区与图片", ["pet_images", "pet_zones"]),
}

EXCLUDED = {"audit_logs": "审计日志（只增不改，回滚会破坏审计完整性）"}


# ---------------- 基础工具 ----------------
def now_ts():
    return datetime.datetime.now().strftime("%Y%m%d-%H%M%S")


def find_bash():
    cands = [
        r"C:\Program Files\Git\bin\bash.exe",
        r"C:\Program Files (x86)\Git\bin\bash.exe",
        r"C:\Git\bin\bash.exe",
        r"D:\Git\bin\bash.exe",
        r"D:\Program Files\Git\bin\bash.exe",
        os.path.expandvars(r"%LOCALAPPDATA%\Programs\Git\bin\bash.exe"),
        os.path.expandvars(r"%LOCALAPPDATA%\Programs\WorkBuddy\resources\vendor\PortableGit\bin\bash.exe"),
    ]
    for c in cands:
        if c and os.path.exists(c):
            return c
    return None


BASH = find_bash()


def ssh_run(remote_cmd, timeout=90):
    if not BASH:
        print("[ERROR] 未找到 Git Bash")
        sys.exit(1)
    cmd = [BASH, "-c", 'ssh -F "%s" tapd "%s"' % (SSH_CFG, remote_cmd.replace('"', '\\"'))]
    r = subprocess.run(cmd, capture_output=True, timeout=timeout)
    return r.returncode, r.stdout.decode("utf-8", errors="replace")


def scp_pull(remote_path, local_path, timeout=600):
    cmd = [BASH, "-c", 'scp -F "%s" tapd:"%s" "%s"' % (SSH_CFG, remote_path, local_path.replace("\\", "/"))]
    r = subprocess.run(cmd, capture_output=True, timeout=timeout)
    if r.returncode != 0:
        print("[ERROR] scp 拉取失败:", r.stderr.decode("utf-8", errors="replace")[-300:])
        sys.exit(1)


def scp_push(local_path, remote_path, timeout=600):
    cmd = [BASH, "-c", 'scp -F "%s" "%s" tapd:"%s"' % (SSH_CFG, local_path.replace("\\", "/"), remote_path)]
    r = subprocess.run(cmd, capture_output=True, timeout=timeout)
    if r.returncode != 0:
        print("[ERROR] scp 上传失败:", r.stderr.decode("utf-8", errors="replace")[-300:])
        sys.exit(1)


def ro_connect(path):
    return sqlite3.connect("file:%s?mode=ro" % path.replace("\\", "/"), uri=True)


def all_tables(con):
    return [r[0] for r in con.execute(
        "SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%' ORDER BY name")]


def table_counts(con, tables=None):
    d = {}
    for t in (tables if tables is not None else all_tables(con)):
        try:
            d[t] = con.execute('SELECT COUNT(*) FROM "%s"' % t).fetchone()[0]
        except Exception:
            d[t] = -1
    return d


def unassigned(con):
    known = set()
    for _, _, tbls in DOMAINS.values():
        known.update(tbls)
    known.update(EXCLUDED.keys())
    return [t for t in all_tables(con) if t not in known]


# ---------------- 按域替换（核心，本地/服务器共用） ----------------
def apply_domains(db_path, snap_path, keys):
    """把 snap_path 中 keys 各域的表整表替换进 db_path。单事务；返回 (done[(t,n)], skipped[str])"""
    con = sqlite3.connect(db_path, timeout=40)
    con.execute("ATTACH DATABASE ? AS snap", (snap_path,))
    done, skipped = [], []
    try:
        con.execute("BEGIN IMMEDIATE")
        for k in keys:
            for t in DOMAINS[k][2]:
                if not con.execute("SELECT 1 FROM main.sqlite_master WHERE type='table' AND name=?", (t,)).fetchone():
                    skipped.append("%s（目标库无此表）" % t)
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
    return done, skipped


# ---------------- snap ----------------
def cmd_snap(env="local"):
    env = (env or "local").lower()
    if env not in ENVS:
        print("[ERROR] 环境只能是 local / prod / dev")
        return 1
    ts = now_ts()
    tag = "domain_%s" % ts if env == "local" else "domain-%s_%s" % (env, ts)
    dest = os.path.join(SNAP_ROOT, tag)
    os.makedirs(dest, exist_ok=True)
    dest_db = os.path.join(dest, "app.db")

    if env == "local":
        if not os.path.isfile(LOCAL_DB):
            print("[ERROR] 本地库不存在: %s" % LOCAL_DB)
            return 1
        print("==> [1/2] 备份本地库（不停服，sqlite backup API）...")
        s = ro_connect(LOCAL_DB)
        d = sqlite3.connect(dest_db)
        s.backup(d)
        d.close()
        s.close()
    else:
        print("==> [1/3] 服务器拍一致性快照（不停服）...")
        if env == "prod":
            rc, out = ssh_run("tapd backup", timeout=180)
            m = re.search(r"(/var/backups/tapd-workbench/app\.db\.\d{8}-\d{6})", out)
            if rc != 0 or not m:
                print("[ERROR] 服务器备份失败（rc=%s）" % rc)
                return 1
            remote_snap = m.group(1)
            tmp_release = None
        else:
            tmp = "domaindev-%s" % ts
            rc, out = ssh_run("tapd snap dev %s" % tmp, timeout=240)
            remote_snap = "%s/dev/%s/app.db" % (RELEASE_DIR, tmp)
            probe = ssh_run('test -f "%s" && echo Y' % remote_snap)[1]
            if rc != 0 or "Y" not in probe:
                print("[ERROR] 开发库快照失败（rc=%s）" % rc)
                return 1
            tmp_release = tmp
        print("==> [2/3] 拉取 → data/db-snapshots/%s/" % tag)
        scp_pull(remote_snap, dest_db)
        if tmp_release:
            ssh_run("rm -rf %s/dev/%s" % (RELEASE_DIR, tmp_release), timeout=60)

    print("==> 统计各域行数...")
    con = ro_connect(dest_db)
    cnt = table_counts(con)
    con.close()
    lines = ["分域快照  %s" % tag, "来源环境  %s" % ENVS[env]["cn"], "源库  %s" % ENVS[env]["db"], ""]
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
    print("√ 分域快照已创建: data/db-snapshots/%s/" % tag)
    return 0


# ---------------- list ----------------
def snapshots():
    if not os.path.isdir(SNAP_ROOT):
        return []
    def _t(n):
        # 名称尾部即拍摄时间（domain_<ts> / domain-prod_<ts> / domain-dev_<ts>）
        tail = n.rsplit("_", 1)[-1]
        try:
            return datetime.datetime.strptime(tail, "%Y%m%d-%H%M%S")
        except Exception:
            return datetime.datetime.min
    out = []
    for n in os.listdir(SNAP_ROOT):
        if n.startswith(("domain_", "domain-prod_", "domain-dev_")):
            if os.path.isfile(os.path.join(SNAP_ROOT, n, "app.db")):
                out.append(n)
    return sorted(out, key=_t, reverse=True)


def snap_env(name):
    if name.startswith("domain-prod_"):
        return "prod"
    if name.startswith("domain-dev_"):
        return "dev"
    return "local"


def cmd_list():
    names = snapshots()
    if not names:
        print("还没有分域快照。先用 [1]/[2]/[3] 拍一份（本地 / 生产 / 开发）。")
        return 0
    print("已有分域快照（新 → 旧）：")
    for i, n in enumerate(names, 1):
        p = os.path.join(SNAP_ROOT, n, "app.db")
        try:
            con = ro_connect(p)
            cnt = table_counts(con)
            con.close()
            summ = " ".join("%s=%d" % (k, sum(v for t, v in cnt.items() if t in tbls))
                             for k, (_, _, tbls) in DOMAINS.items())
        except Exception as ex:
            summ = "(读取失败: %s)" % ex
        print("  [%d] %-26s [%s] %5.1fMB  %s"
              % (i, n, snap_env(n), os.path.getsize(p) / 1048576.0, summ))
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


# ---------------- restore（交互） ----------------
def _local_running():
    try:
        r = subprocess.run([sys.executable, LOCAL_CTL, "status"], capture_output=True, timeout=30)
        txt = (r.stdout or b"").decode("gbk", "replace")
        return ("200" in txt) or ("运行中" in txt)
    except Exception:
        return False


def _pick_env(prompt="选择目标环境"):
    print()
    print(prompt + "：")
    keys = list(ENVS.keys())
    for i, k in enumerate(keys, 1):
        print("  [%d] %-6s %s" % (i, k, ENVS[k]["cn"]))
    v = input("序号（直接回车取消）: ").strip()
    if not v.isdigit() or not (1 <= int(v) <= len(keys)):
        return None
    return keys[int(v) - 1]


def cmd_restore():
    target = _pick_env("回滚到哪个环境")
    if not target:
        print("已取消。")
        return 1

    name = pick_snapshot()
    if not name:
        print("已取消。")
        return 1
    snap_db = os.path.join(SNAP_ROOT, name, "app.db")
    src_env = snap_env(name)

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

    snap = ro_connect(snap_db)
    print()
    print("=" * 64)
    print("快照 %s（来源：%s）  →  回滚到 %s" % (name, ENVS[src_env]["cn"], ENVS[target]["cn"]))
    print("=" * 64)
    if target == "local":
        cur = ro_connect(LOCAL_DB)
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
                mark = "  " if a == b else "→ "
                print("   %s%-24s 当前 %-6s → 快照 %-6s"
                      % (mark, t, b if b is not None else "-", a if a is not None else "-"))
        cur.close()
    else:
        for k in picked:
            cn, desc, tbls = DOMAINS[k]
            n = 0
            for t in tbls:
                try:
                    n += snap.execute('SELECT COUNT(*) FROM "%s"' % t).fetchone()[0]
                except Exception:
                    pass
            print("   %-8s %-10s %6d 行（将整表替换为目标库的快照版本）" % (k, cn, n))
    snap.close()

    print()
    print("!! 目标环境：%s" % ENVS[target]["cn"])
    print("!! 影响：以上域的表将被整表替换（其余域零接触，audit_logs 不动）")
    if target == "local":
        print("!! 执行前自动：① 停本地服务 ② 整库留底 ③ 单事务写入")
    else:
        print("!! 执行前自动：① 服务器整库留底 ② 停服 ③ 单事务写入 ④ 起服 + 行数回读校验")
        print("!! 会短暂停服（约 15~30 秒），期间用户无法访问")
    if input("\n  确认继续？输入 yes: ").strip().lower() != "yes":
        print("已取消。")
        return 1

    if target == "local":
        return _restore_local(snap_db, picked)
    return _restore_remote(target, snap_db, picked)


def _restore_local(snap_db, picked):
    was_running = False
    try:
        if _local_running():
            was_running = True
            print("==> [1/5] 停止本地服务（8100）...")
            subprocess.run([sys.executable, LOCAL_CTL, "stop"], timeout=60)

        ts = now_ts()
        keep = os.path.join(SNAP_ROOT, "domain-bak_%s" % ts)
        os.makedirs(keep, exist_ok=True)
        s = ro_connect(LOCAL_DB)
        d = sqlite3.connect(os.path.join(keep, "app.db"))
        s.backup(d)
        d.close()
        s.close()
        print("==> [2/5] 当前整库已留底: data/db-snapshots/domain-bak_%s/" % ts)

        print("==> [3/5] 按域写入（单事务）...")
        done, skipped = apply_domains(LOCAL_DB, snap_db, picked)
        print("    已恢复 %d 张表：" % len(done))
        for t, n in done:
            print("      %-24s %d 行" % (t, n))
        if skipped:
            print("    跳过 %d 张表：%s" % (len(skipped), "、".join(skipped)))

        print("==> [4/5] 复查行数...")
        snap2 = ro_connect(snap_db)
        con = sqlite3.connect(LOCAL_DB)
        bad = []
        for k in picked:
            for t in DOMAINS[k][2]:
                try:
                    a = snap2.execute('SELECT COUNT(*) FROM "%s"' % t).fetchone()[0]
                    b = con.execute('SELECT COUNT(*) FROM "%s"' % t).fetchone()[0]
                    if a != b:
                        bad.append("%s 快照 %d / 实际 %d" % (t, a, b))
                except Exception:
                    pass
        con.close()
        snap2.close()
        print("    √ 全部一致" if not bad else "    !! 不一致：%s" % "；".join(bad))
        print("==> [5/5] 完成。留底可整库还原: domain-bak_%s/" % ts)
        return 0
    finally:
        if was_running:
            v = input("\n本地服务原本在运行，现在启动？直接回车=启动 / n=暂不: ").strip().lower()
            if v != "n":
                subprocess.run([sys.executable, LOCAL_CTL, "start"], timeout=90)
                print("本地服务已启动：http://127.0.0.1:8100/login")


def _restore_remote(env, snap_db, picked):
    """服务器按域回滚：留底 → 上传快照+脚本 → 停服 → python3 apply → 起服 → 回读校验"""
    ts = now_ts()
    svc = ENVS[env]["svc"]
    db = ENVS[env]["db"]
    tag = "%s-rollback-before-domain-%s" % (env, ts)

    print("==> [1/6] 服务器整库留底（tapd snap %s）..." % env)
    rc, out = ssh_run("tapd snap %s %s" % (env, tag), timeout=240)
    if rc != 0:
        print("[ERROR] 留底失败，中止（服务器未做任何变更）")
        return 1
    print("    留底: %s/%s/%s" % (RELEASE_DIR, env, tag))

    print("==> [2/6] 上传快照库 + 恢复脚本...")
    remote_snap = "/tmp/tapd-domain-%s.db" % ts
    remote_ctl = "/tmp/tapd-domain-ctl-%s.py" % ts
    scp_push(snap_db, remote_snap)
    scp_push(os.path.abspath(__file__), remote_ctl)

    print("==> [3/6] 停服 → 按域写入（单事务）→ 起服 ...")
    domains_arg = ",".join(picked)
    cmd = ("systemctl stop %s && "
           "python3 %s apply --db '%s' --snap '%s' --domains '%s'; "
           "RC=$?; systemctl start %s; sleep 4; systemctl is-active %s; exit $RC"
           % (svc, remote_ctl, db, remote_snap, domains_arg, svc, svc))
    rc, out = ssh_run(cmd, timeout=300)
    if rc != 0:
        print("[ERROR] 按域写入失败（rc=%s）——服务已重启，可用留底 %s 整库还原" % (rc, tag))
        print(out[-600:])
        ssh_run("rm -f %s %s" % (remote_snap, remote_ctl), timeout=60)
        return 1
    for line in out.splitlines():
        s = line.strip()
        if s.startswith(("{", "已恢复", "OK")):
            print("    " + s[:220])

    print("==> [4/6] 回读服务器行数校验...")
    tables = [t for k in picked for t in DOMAINS[k][2]]
    py = ("import sqlite3;c=sqlite3.connect('file:%s?mode=ro',uri=True);ts=%r;"
          "print(','.join('%s=' % t + str(c.execute('SELECT COUNT(*) FROM \"' + t + '\"').fetchone()[0]) for t in ts))"
          % (db, tables))
    rc2, out2 = ssh_run("python3 -c \"%s\"" % py.replace('"', '\\"'), timeout=120)
    if rc2 == 0 and out2.strip():
        actual = {}
        for pair in out2.strip().splitlines()[-1].split(","):
            if "=" in pair:
                k2, v2 = pair.rsplit("=", 1)
                try:
                    actual[k2] = int(v2)
                except Exception:
                    pass
        snap = ro_connect(snap_db)
        bad = []
        for k in picked:
            for t in DOMAINS[k][2]:
                expect = snap.execute('SELECT COUNT(*) FROM "%s"' % t).fetchone()[0]
                got = actual.get(t)
                if got is not None and got != expect:
                    bad.append("%s 快照 %d / 实际 %d" % (t, expect, got))
        snap.close()
        print("    √ 全部一致" if not bad else "    !! 不一致：%s" % "；".join(bad))
    else:
        print("    (回读失败，跳过校验) %s" % out2[:200])

    print("==> [5/6] 清理服务器临时文件...")
    ssh_run("rm -f %s %s" % (remote_snap, remote_ctl), timeout=60)

    print("==> [6/6] 公网健康复查...")
    import urllib.request
    import ssl
    try:
        code = urllib.request.urlopen(urllib.request.Request(ENVS[env]["url"], method="GET"),
                                      timeout=15, context=ssl._create_unverified_context()).status
    except Exception as ex:
        code = "ERR:%s" % ex
    print()
    if code == 200:
        print("√ 分域回滚完成：%s 的 %s 已回到快照时点" % (ENVS[env]["cn"], "、".join(picked)))
        print("  留底（可整库还原）: %s/%s/%s" % (RELEASE_DIR, env, tag))
    else:
        print("!! 写入已执行但健康检查异常（%s）——请人工确认，或用留底 %s 整库还原" % (code, tag))
    return 0


# ---------------- apply（非交互，服务器端调用） ----------------
def cmd_apply_cli(argv):
    db = snap = domains = None
    i = 0
    while i < len(argv):
        a = argv[i]
        if a == "--db" and i + 1 < len(argv):
            db = argv[i + 1]; i += 2
        elif a == "--snap" and i + 1 < len(argv):
            snap = argv[i + 1]; i += 2
        elif a == "--domains" and i + 1 < len(argv):
            domains = argv[i + 1]; i += 2
        else:
            i += 1
    if not (db and snap and domains):
        print("用法: apply --db <目标库> --snap <快照库> --domains a,b")
        return 1
    keys = [k.strip() for k in domains.split(",") if k.strip() in DOMAINS]
    if not keys:
        print("无效的域列表: %s" % domains)
        return 1
    done, skipped = apply_domains(db, snap, keys)
    print("已恢复 %d 张表: %s" % (len(done), "、".join("%s=%d" % (t, n) for t, n in done)))
    if skipped:
        print("跳过: %s" % "、".join(skipped))
    print("OK")
    return 0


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
        con = ro_connect(LOCAL_DB)
        u = unassigned(con)
        total = len(all_tables(con))
        con.close()
        if u:
            print("\n  !! 未归属任何域的表（请补进 DOMAINS）：" + "、".join(u))
        else:
            print("\n  √ 全部表已归属（%d 张，另有 %d 张排除）" % (total - len(EXCLUDED), len(EXCLUDED)))
    return 0


def main():
    args = sys.argv[1:]
    cmd = (args[0] if args else "").lower()
    if cmd == "snap":
        return cmd_snap(args[1] if len(args) > 1 else "local")
    if cmd in ("list", "ls"):
        return cmd_list()
    if cmd == "restore":
        return cmd_restore()
    if cmd == "apply":
        return cmd_apply_cli(args[1:])
    if cmd == "domains":
        return cmd_domains()
    print(__doc__)
    print("用法: snap [local|prod|dev] | list | restore | apply --db .. --snap .. --domains .. | domains")
    return 1


if __name__ == "__main__":
    sys.exit(main() or 0)
