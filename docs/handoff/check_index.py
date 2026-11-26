# -*- coding: utf-8 -*-
"""交接索引一致性校验器（**交接时运行**；2026-11-26 #216 起不再当日常门禁）。

规则来源：`HANDOFF.md` §0.5.4 ——「索引行的正文路径不许指空」。
2026-11-26 16:10 起：日常不写 §六/§七/归档，本脚本只在**用户发起交接、集中重建索引后**跑一次。

分层口径（与 §0.5.1 一致）：
  L2 索引 = `HANDOFF.md` §六（近 40 行）+ `docs/handoff/INDEX.md`（全量）。
  所以 §六 是 INDEX 的**子集**，不再要求两处记录号集合相等。

检查：
  1. 每条「正文路径」目标真实存在（records 文件 / §七 小节 / memory 文件）；
  2. §六 的每个记录号都出现在 INDEX；
  3. §六 不超过 40 行（机制上限）；
  4. 重号 / 缺号 = **历史遗留警告**，不算失败（编号一律不改写历史，见 §五 T-017）。

用法：  /d/py/python.exe docs/handoff/check_index.py   （交接/重建索引后跑，日常不用）
退出码：0 = 通过（允许历史警告）；1 = 有问题（逐条打印）
"""
import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
HANDOFF = os.path.join(ROOT, "HANDOFF.md")
INDEX = os.path.join(ROOT, "docs", "handoff", "INDEX.md")
SEC6_MAX = 40

with open(HANDOFF, "r", encoding="utf-8") as f:
    h = f.read()
with open(INDEX, "r", encoding="utf-8") as f:
    idx = f.read()

bad, warn = [], []
nums_idx, nums_sec6 = [], []


def paths_of(cell):
    m = re.search(r"`([^`]+)`", cell)
    if m:
        return m.group(1)
    m = re.search(r"正文在\s+`?([^`\s]+)`?", cell)
    if m:
        return m.group(1)
    return None


def check_rows(text, label):
    for line in text.split("\n"):
        m = re.match(r"^\|\s*(#[0-9A-Za-z]+)\s*\|", line)
        if not m:
            continue
        num = m.group(1).lstrip("#")
        tail = line.rstrip().rstrip("|")
        cell = tail.rsplit("|", 2)[-1].strip()      # 最后一列（7 列格式的正文路径）
        p = paths_of(cell) or paths_of(tail.rsplit("|", 3)[-2].strip())
        if p is None:
            bad.append("%s #%s：正文路径列为空" % (label, num))
            continue
        if p.startswith("HANDOFF.md §七"):
            if ("### #%s · " % num) not in h:
                bad.append("%s #%s：主文档缺该记录小节（%s）" % (label, num, p))
        elif p.startswith("git "):
            pass
        else:
            full = os.path.join(ROOT, p.replace("/", os.sep))
            if not os.path.isfile(full):
                bad.append("%s #%s：文件不存在（%s）" % (label, num, p))
        (nums_idx if label == "INDEX" else nums_sec6).append(num)


sec6 = h.split("## 六、变更记录索引")[1].split("## 七、")[0]
check_rows(sec6, "§六")
idx_tbl = idx.split("## 二、全量记录索引")[1].split("## 三、")[0]   # 只认表体，别把 §三 的说明行算进去
check_rows(idx_tbl, "INDEX")

# 1) §六 ⊆ INDEX
missing = sorted(set(nums_sec6) - set(nums_idx))
if missing:
    bad.append("§六 有 %d 个记录号不在 INDEX：%s" % (len(missing), missing[:15]))

# 2) §六 行数上限
if len(nums_sec6) > SEC6_MAX:
    bad.append("§六 %d 行，超过上限 %d（应把更早的行移入 INDEX）" % (len(nums_sec6), SEC6_MAX))

# 3) 历史遗留：重号 / 缺号（警告；§六 是子集，不查缺号）
def ranges(xs, limit=8):
    if not xs:
        return ""
    out, s, p = [], xs[0], xs[0]
    for x in xs[1:]:
        if x == p + 1:
            p = x
            continue
        out.append(str(s) if s == p else "%d–%d" % (s, p))
        s = p = x
    out.append(str(s) if s == p else "%d–%d" % (s, p))
    txt = "、".join(out[:limit])
    return txt + ("…（共 %d 段）" % len(out) if len(out) > limit else "")


for name, nums in (("INDEX", nums_idx), ("§六", nums_sec6)):
    seen = {}
    for n in nums:
        if n.isdigit():
            seen[n] = seen.get(n, 0) + 1
    dups = sorted(k for k, v in seen.items() if v > 1)
    if dups:
        warn.append("%s 重号（历史遗留，未改写）：%s" % (name, dups))
    if name == "INDEX":
        ints = sorted(int(k) for k in seen)
        if ints:
            gaps = [i for i in range(1, ints[-1] + 1) if str(i) not in seen]
            if gaps:
                warn.append("INDEX 缺号（历史遗留）：%s" % ranges(gaps))

print("§七 记录：%d 条　§六 行：%d　INDEX 行：%d　归档文件：%d"
      % (len(re.findall(r"^### #", h, re.M)), len(nums_sec6), len(nums_idx),
         len([f for f in os.listdir(os.path.join(ROOT, "docs", "handoff", "records"))
              if f.startswith("R") and f != "README.md"])))
print("主文档行数：%d" % len(h.split("\n")))

for w in warn:
    print("  ⚠ " + w)
if bad:
    print("\n❌ 有问题：")
    for b in bad:
        print("  - " + b)
    sys.exit(1)
print("\n✅ 交接校验通过：路径无指空、§六 ⊆ INDEX、§六 ≤ %d 行" % SEC6_MAX)
