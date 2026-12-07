# -*- coding: utf-8 -*-
"""T-267i181 单元测试：连续周数压缩为区间摘要 _wkRangeSummary（从 index.html 抽取真实实现）。

用户口径（2026-12-07）：周数连续时显示「2026年第3周-2026年第53周」，
仅显示约束（字段仍全量），不影响其他筛选。

覆盖：
  ① 连续 3..53 → 「2026年第3周-2026年第53周」
  ② 乱序但连续 → 同样压缩（内部排序）
  ③ 中间有缺口 → ''（不压缩）
  ④ 跨年连续 → ''（ISO 周边界复杂，保持原样）
  ⑤ 只有 1 项 → ''
  ⑥ 格式异常（含非「YYYY年第N周」）→ ''
  ⑦ 单个区间仅 2 项 → 压缩
运行：项目根 `python ops/test_t267i181_week_range.py`（需 node）。
"""
import os
import re
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
HTML = os.path.join(ROOT, 'src', 'static', 'index.html')

PASS = FAIL = 0


def ok(cond, label, detail=None):
    global PASS, FAIL
    print(('  PASS ' if cond else '  FAIL ') + label + ('' if cond else ('  ← ' + str(detail)[:240])))
    if cond:
        PASS += 1
    else:
        FAIL += 1


def grab(name):
    s = open(HTML, encoding='utf-8').read()
    m = re.search(r'\nfunction ' + name + r'\([^)]*\)\{.*?\n\}', s, re.S)
    if not m:
        raise SystemExit('未找到函数 ' + name)
    return m.group(0)


def main():
    wk = lambda a, b: ['%d年第%d周' % (a, i) for i in range(b[0], b[1] + 1)]
    js = grab('_wkRangeSummary') + """

function assert(c,msg,d){console.log((c?'PASS ':'FAIL ')+msg+(c?'':' | '+JSON.stringify(d)));if(!c)process.exitCode=1;}
var A='2026年第3周-2026年第53周';
var r1=_wkRangeSummary(%s);
assert(r1===A,'① 连续 3..53 → 区间',r1);
var r2=_wkRangeSummary(['2026年第5周','2026年第3周','2026年第4周']);
assert(r2==='2026年第3周-2026年第5周','② 乱序但连续 → 区间',r2);
var r3=_wkRangeSummary(['2026年第3周','2026年第4周','2026年第6周']);
assert(r3==='','③ 有缺口 → 不压缩',r3);
var r4=_wkRangeSummary(['2026年第52周','2027年第1周']);
assert(r4==='','④ 跨年 → 不压缩',r4);
var r5=_wkRangeSummary(['2026年第3周']);
assert(r5==='','⑤ 单项 → 不压缩',r5);
var r6=_wkRangeSummary(['2026年第3周','W05']);
assert(r6==='','⑥ 格式异常 → 不压缩',r6);
var r7=_wkRangeSummary(['2026年第7周','2026年第8周']);
assert(r7==='2026年第7周-2026年第8周','⑦ 两项连续 → 区间',r7);
""" % (repr(wk(2026, (3, 53))).replace("'", '"'))
    tmp = os.path.join(ROOT, 'ops', '_tmp_i181_unit.js')
    open(tmp, 'w', encoding='utf-8').write(js)
    try:
        r = subprocess.run(['node', tmp], capture_output=True, text=True, encoding='utf-8', errors='replace')
        out = (r.stdout or '') + (r.stderr or '')
        for line in out.splitlines():
            if line.startswith('PASS '):
                ok(True, line[5:])
            elif line.startswith('FAIL '):
                ok(False, line[5:])
        if not out.strip():
            ok(False, 'node 无输出', r.returncode)
    finally:
        try:
            os.remove(tmp)
        except OSError:
            pass
    print('\n汇总：PASS %d / FAIL %d' % (PASS, FAIL))


if __name__ == '__main__':
    main()
    sys.exit(0 if FAIL == 0 else 1)
