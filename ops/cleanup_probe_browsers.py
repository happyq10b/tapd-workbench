#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""清理探针遗留的调试浏览器与临时 profile（HANDOFF §3.7 账号与会话纪律的配套工具）。

背景（2026-12-04 用户立规「每次完事之后都要退出账号」）：
    端到端探针用 `--headless=new --user-data-dir=%TEMP%\\cdp_xxx` 启动 Chrome，
    若进程未结束就退出，会残留 **带登录 cookie 的 profile** 与后台进程 ——
    单日累积到 479 个目录 / 5.7GB，且持有效会话。

用法：
    python ops/cleanup_probe_browsers.py [--dry-run]

做的事（按顺序，全部限定在「命令行含 cdp_ 的 chrome」与「%TEMP%\\cdp_*」）：
    1. 结束命令行含 `cdp_` 的 chrome 主进程（**不动用户正常浏览器**）；
    2. 删除 %TEMP% 下所有 `cdp_*` 临时 profile 目录（cookie 随之清除）；
    3. 复查并打印结果。

安全边界：
    · 只匹配 `cdp_` 前缀（本项目探针专用命名），不碰其它 chrome 实例；
    · 不删除其它任何目录；
    · 建议每次跑完探针、每次交付前执行一次（Agent 收尾清单第 1 项）。
"""
import os
import re
import shutil
import subprocess
import sys
import tempfile

DRY = '--dry-run' in sys.argv[1:]


def list_cdp_chrome_pids():
    """返回命令行含 cdp_ 的 chrome PID 列表（用 wmic 读 CommandLine）。"""
    try:
        out = subprocess.run(
            ['wmic', 'process', 'where', "name='chrome.exe'", 'get', 'ProcessId,CommandLine', '/FORMAT:LIST'],
            capture_output=True, text=True, timeout=60).stdout
    except Exception as ex:
        print('  [WARN] 无法枚举进程：%s' % ex)
        return []
    pids, cmd = [], ''
    for line in out.replace('\r', '').split('\n'):
        if line.startswith('CommandLine='):
            cmd = line
        elif line.startswith('ProcessId='):
            pid = line.split('=', 1)[1].strip()
            if pid.isdigit() and 'cdp_' in cmd:
                pids.append(int(pid))
            cmd = ''
    return pids


def kill(pids):
    killed = 0
    for p in pids:
        if DRY:
            print('  [dry-run] 将结束 PID %d' % p)
            continue
        r = subprocess.run(['taskkill', '/PID', str(p), '/F'],
                           capture_output=True, text=True)
        if r.returncode == 0:
            killed += 1
    return killed


def profile_dirs():
    tmp = tempfile.gettempdir()
    try:
        return [os.path.join(tmp, d) for d in os.listdir(tmp)
                if d.startswith('cdp_') and os.path.isdir(os.path.join(tmp, d))]
    except Exception:
        return []


def main():
    pids = list_cdp_chrome_pids()
    print('==> 调试浏览器进程（命令行含 cdp_）：%d 个' % len(pids))
    if pids:
        n = kill(pids)
        print('    已结束 %d 个%s' % (n, '（dry-run 未执行）' if DRY else ''))

    dirs = profile_dirs()
    print('==> 临时 profile 目录：%d 个' % len(dirs))
    removed = 0
    for d in dirs:
        if DRY:
            print('  [dry-run] 将删除 %s' % d)
            continue
        shutil.rmtree(d, ignore_errors=True)
        if not os.path.exists(d):
            removed += 1
    if not DRY:
        print('    已删除 %d 个' % removed)

    left_p = len(list_cdp_chrome_pids())
    left_d = len(profile_dirs())
    print('==> 复查：残留进程 %d / 残留目录 %d' % (left_p, left_d))
    if left_p or left_d:
        print('    ⚠️ 仍有残留（可能被占用），请稍后重跑本脚本')
        return 1
    print('    ✅ 登录态已清理干净')
    return 0


if __name__ == '__main__':
    sys.exit(main())
