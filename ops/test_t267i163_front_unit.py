# -*- coding: utf-8 -*-
"""T-267i163 前端单元校验：负责人/参与人 picker 互斥（JS 逻辑，Node 执行）。

从 index.html 抽取真实 ppOwnerExclusive / ppToggle 函数，在干净 JS 环境验证：
  ① 负责人选某人 → 参与人数组立即移除该人
  ② 参与人选负责人 → 静默忽略（不加入、不报错）
（CDP 页面探针易受业务弹窗已初始化的 picker 干扰，改为函数级单元校验。）
"""
import os
import re
import subprocess
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
HTML = os.path.join(ROOT, 'src', 'static', 'index.html')
PASS = FAIL = 0


def ok(cond, label, detail=None):
    global PASS, FAIL
    print(('  PASS ' if cond else '  FAIL ') + label + ('' if cond else ('  ← ' + str(detail)[:200])))
    if cond:
        PASS += 1
    else:
        FAIL += 1


def grab(src, name):
    m = re.search(r'function ' + name + r'\([^)]*\)\{.*?\n\}', src, re.S)
    return m.group(0) if m else ''


def main():
    src = open(HTML, encoding='utf-8').read()
    fn_owner = grab(src, 'ppOwnerExclusive')
    fn_toggle = grab(src, 'ppToggle')
    ok(bool(fn_owner) and bool(fn_toggle), '① 前端互斥函数存在', (bool(fn_owner), bool(fn_toggle)))

    js = """
var PP={};
function ppSyncTags(id){}
function ppRefreshDrop(id){}
%s
%s
PP.o={arr:['A甲'],pair:'p',isOwner:true,inp:{value:''}};
PP.p={arr:['B乙'],pair:'o',isOwner:false,inp:{value:''}};
ppToggle('o','B乙',null);
var ok1=PP.o.arr.indexOf('B乙')>=0 && PP.p.arr.indexOf('B乙')<0;
var n=PP.p.arr.length; ppToggle('p','A甲',null);
var ok2=PP.p.arr.indexOf('A甲')<0 && PP.p.arr.length===n;
console.log(JSON.stringify({ok1:ok1,ok2:ok2,owner:PP.o.arr,parts:PP.p.arr}));
""" % (fn_owner, fn_toggle)

    fd, path = tempfile.mkstemp(suffix='.js')
    try:
        with os.fdopen(fd, 'w', encoding='utf-8') as f:
            f.write(js)
        out = subprocess.run(['node', path], capture_output=True, text=True, timeout=30)
    finally:
        os.unlink(path)
    text = (out.stdout or '').strip()
    ok(bool(text), '② Node 执行成功', (out.returncode, out.stderr[:200]))
    if not text:
        print('\n汇总：PASS %d / FAIL %d' % (PASS, FAIL))
        return 1
    import json
    r = json.loads(text)
    ok(r.get('ok1'), '③ 负责人选中 → 参与人立即除名', r)
    ok(r.get('ok2'), '④ 参与人选负责人 → 静默忽略', r)
    print('\n汇总：PASS %d / FAIL %d' % (PASS, FAIL))
    return 0 if FAIL == 0 else 1


if __name__ == '__main__':
    sys.exit(main())
