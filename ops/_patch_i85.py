# -*- coding: utf-8 -*-
"""T-267i85：①勾选态追加【删除】按钮（仅删勾选项）②删除列居中 + 按钮换图标 ③板块列名/字段口径复核"""
p = 'src/static/index.html'
s = open(p, encoding='utf-8').read()

# ---------- 1) 勾选态按钮组：取消 / 合并 / 删除 ----------
old_btns = """function wkPickBtns(cat,picking){
  var stop='event.stopPropagation();';
  if(picking){
    return '<span class="wk-catbtns" onclick="'+stop+'">'
      +'<button class="wk-btn wk-catbtn" onclick="'+stop+'wkPickCancel()">取消</button>'
      +'<button class="wk-btn wk-catbtn p" onclick="'+stop+'wkMergeRows()">合并</button></span>';
  }
  return '<span class="wk-catbtns" onclick="'+stop+'">'
    +'<button class="wk-btn wk-catbtn" onclick="'+stop+'wkPickEnter(\\''+wkEsc(cat)+'\\')">勾选</button></span>';
}"""
new_btns = """function wkPickBtns(cat,picking){
  var stop='event.stopPropagation();';
  if(picking){
    /* T-267i85：勾选态三键齐备——【取消】（退出勾选）/【合并】（并成一条）/【删除】（仅删勾选项） */
    return '<span class="wk-catbtns" onclick="'+stop+'">'
      +'<button class="wk-btn wk-catbtn" onclick="'+stop+'wkPickCancel()">取消</button>'
      +'<button class="wk-btn wk-catbtn p" onclick="'+stop+'wkMergeRows()">合并</button>'
      +'<button class="wk-btn wk-catbtn d" onclick="'+stop+'wkDelPicked()">删除</button></span>';
  }
  return '<span class="wk-catbtns" onclick="'+stop+'">'
    +'<button class="wk-btn wk-catbtn" onclick="'+stop+'wkPickEnter(\\''+wkEsc(cat)+'\\')">勾选</button></span>';
}
/* T-267i85：删除当前勾选项（仅限本类别勾选态）——可撤回 */
function wkDelPicked(){
  var cat=WK.pickCat;
  if(!cat){toast('请先点击类别后的【勾选】');return}
  var sel=WK.rows.filter(function(r){return r.category===cat&&WK.pickSel.has(r);});
  if(!sel.length){toast('请先勾选要删除的事项');return}
  wkPushHist();
  WK.rows=WK.rows.filter(function(r){return sel.indexOf(r)<0;});
  WK.pickCat='';WK.pickSel=new Set();
  wkRefreshRows();
  toast('已删除 '+sel.length+' 条事项');
}"""
assert old_btns in s
s = s.replace(old_btns, new_btns, 1)

# ---------- 2) 删除列：居中 + 换成垃圾桶图标按钮 ----------
old_del = """        +'<td><span class="wk-rowdel" title="删除此行（可撤回）" onclick="wkDelRow('+e.i+')">✕</span></td></tr>';"""
new_del = """        +'<td class="wk-delcol"><button class="wk-rowdel" title="删除此行（可撤回）" onclick="wkDelRow('+e.i+')" aria-label="删除此行">'
          +'<svg viewBox="0 0 16 16" width="14" height="14" aria-hidden="true"><path d="M2.5 4.2h11M6.4 4.2V3.1a1 1 0 0 1 1-1h1.2a1 1 0 0 1 1 1v1.1M4 4.2l.7 8.3a1.2 1.2 0 0 0 1.2 1.1h4.2a1.2 1.2 0 0 0 1.2-1.1l.7-8.3" fill="none" stroke="currentColor" stroke-width="1.3" stroke-linecap="round" stroke-linejoin="round"/></svg>'
          +'</button></td></tr>';"""
assert old_del in s
s = s.replace(old_del, new_del, 1)

# ---------- 3) 样式：删除列居中 + 图标按钮 ----------
old_css = """.wk-rowdel{color:var(--danger);cursor:pointer;font-size:12px;padding:0 4px}"""
new_css = """/* T-267i85：行删除按钮——垃圾桶图标按钮（淡灰→hover 红），删除列水平居中 */
.wk-tbl td.wk-delcol{text-align:center;padding:4px 2px;vertical-align:middle}
.wk-rowdel{display:inline-flex;align-items:center;justify-content:center;width:22px;height:22px;
  border:1px solid transparent;border-radius:var(--radius-sm);background:transparent;color:var(--text3);
  cursor:pointer;vertical-align:middle;transition:color .15s,background .15s,border-color .15s}
.wk-rowdel svg{display:block}
.wk-rowdel:hover{color:#cf1322;background:#fff1f0;border-color:#ffccc7}"""
assert old_css in s
s = s.replace(old_css, new_css, 1)

# ---------- 4) 类别按钮：删除键用危险色（沿用 wk-btn.d 语义） ----------
old_cb = """.wk-catbtn.p{background:#2563eb;border-color:#2563eb;color:#fff}"""
new_cb = """.wk-catbtn.p{background:#2563eb;border-color:#2563eb;color:#fff}
.wk-catbtn.d{color:var(--danger);border-color:#ffccc7;background:#fff}
.wk-catbtn.d:hover{background:#fff1f0;border-color:#ffa39e}"""
assert old_cb in s
s = s.replace(old_cb, new_cb, 1)

open(p, 'w', encoding='utf-8').write(s)
print('frontend patched')
