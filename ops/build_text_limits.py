# -*- coding: utf-8 -*-
"""T-267i91：把「文本字段字数限制」的三份源文件内联进 src/static/index.html。

部署约束：ops/sync.sh 只推 static/*.html → 独立 .js/.css 不会上线，必须内联。
本脚本是**幂等构建**：重复执行不会重复插入（用标记注释定位替换）。

源文件：
  ops/text_fields.src.js        字段注册表（window.TEXT_FIELDS）
  ops/text_limits_page.src.css  配置页样式
  ops/text_limits_page.src.js   配置页逻辑（window.openTextLimitsPage 等）
"""
import os, re, sys

ROOT = r'E:\WB缓存\2026-10-26-15-55-08'
IDX = os.path.join(ROOT, 'src', 'static', 'index.html')

reg = open(os.path.join(ROOT, 'ops', 'text_fields.src.js'), encoding='utf-8').read()
css = open(os.path.join(ROOT, 'ops', 'text_limits_page.src.css'), encoding='utf-8').read()
js = open(os.path.join(ROOT, 'ops', 'text_limits_page.src.js'), encoding='utf-8').read()

s = open(IDX, encoding='utf-8').read()

BEG = '<!-- ===== T-267i91 BEGIN 内联块 ===== -->'
END = '<!-- ===== T-267i91 END 内联块 ===== -->'

block = (BEG + '\n'
         + '<!-- ① 字段注册表（系统唯一真源 · 与后端 app/text_limits.py 同 key 集合） -->\n'
         + '<script>\n' + reg + '</script>\n'
         + '<!-- ② 配置页样式 -->\n'
         + '<style>\n' + css + '</style>\n'
         + '<!-- ③ 配置页逻辑 -->\n'
         + '<script>\n' + js + '</script>\n'
         + END)

if BEG in s and END in s:
    i = s.index(BEG)
    j = s.index(END) + len(END)
    s = s[:i] + block + s[j:]
    print('替换既有内联块')
else:
    # 插到第一个 <script> 之前（先于主脚本加载）
    anchor = '<script>\n'
    i = s.index(anchor)
    s = s[:i] + block + '\n' + s[i:]
    print('插入新内联块')

open(IDX, 'w', encoding='utf-8').write(s)
print('已内联：字段注册表 + 样式 + 配置页逻辑')
