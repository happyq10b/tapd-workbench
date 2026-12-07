# -*- coding: utf-8 -*-
"""T-267i176 单元测试：hideEmptyCols / isBoardFilterActive（从 index.html 抽取真实实现到 Node 执行）。

用户口径（2026-12-07）：当筛选结果没有事项时，隐藏板块。

覆盖：
  ① 无筛选（filterOn=false）→ 空板块**保留**（#162 口径：便于新增/清理）
  ② 筛选激活 → 无匹配事项的板块被隐藏，有事项的保留
  ③ 全部板块都为空 → 返回空数组
  ④ groups 里没有该板块的 key（undefined）→ 视为空，筛选时隐藏
  ⑤ isBoardFilterActive：仅年份（默认年）不算激活；周数/负责人/状态等算激活
运行：项目根 `python ops/test_t267i176_hide_empty_cols.py`（需要 node 在 PATH）。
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
    js = """
var STATUS_SEL=new Set(), WEEK_SEL=new Set(), PERSON_SEL=new Set(), CC_SEL=new Set();
var COL_STATUS_SEL=new Set(), ATTR_SEL=new Set(), CAT_SEL=new Set();
var curYears=new Set(['2026年']);
""" + grab('isBoardFilterActive') + "\n" + grab('hideEmptyCols') + """

function assert(c,msg,d){console.log((c?'PASS ':'FAIL ')+msg+(c?'':' | '+JSON.stringify(d)));if(!c)process.exitCode=1;}

const G={A:[{id:1}],B:[],C:[{id:2},{id:3}]};
const N=['A','B','C'];
assert(hideEmptyCols(N,G,false).join(',')==='A,B,C','① 无筛选 → 空板块保留');
assert(hideEmptyCols(N,G,true).join(',')==='A,C','② 筛选激活 → 隐藏空板块 B');
assert(hideEmptyCols(['B','D'],{B:[],D:[]},true).length===0,'③ 全空 → 返回空数组');
assert(hideEmptyCols(['X'],{},true).length===0,'④ groups 无该 key → 视为空并隐藏');

// ⑤ isBoardFilterActive
assert(isBoardFilterActive()===false,'⑤ 仅默认年份 → 不算筛选激活');
WEEK_SEL.add('2026年第48周');
assert(isBoardFilterActive()===true,'⑤ 勾了周数 → 激活');
WEEK_SEL.clear();PERSON_SEL.add('柳丽琴');
assert(isBoardFilterActive()===true,'⑤ 勾了负责人 → 激活');
PERSON_SEL.clear();STATUS_SEL.add('open');
assert(isBoardFilterActive()===true,'⑤ 勾了事项状态 → 激活');
"""
    tmp = os.path.join(ROOT, 'ops', '_tmp_i176_unit.js')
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
