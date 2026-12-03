/* =======================================================================
   文本字段字数限制 —— 独立配置页（T-267i91）
   -----------------------------------------------------------------------
   权限：仅超级管理员（内置 admin 账号）。普通管理员（role=admin）亦无权限——
         前后端双重把关（前端菜单隐藏 + 后端 require_super 守卫）。
   布局：全屏独立页面（非弹窗），分「页面头 / 工具条 / 模块分组卡片 / 底部操作条」，
         字段表列宽充裕、每行一屏内可读，模块卡片可折叠。
   ======================================================================= */
(function(){
'use strict';

/* 本块在主脚本之前加载 → 不能依赖主脚本的 wkEsc/esc，自带转义 */
function tlEsc(s){
  return String(s==null?'':s).replace(/[&<>"']/g,function(c){
    return ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'})[c];
  });
}

var TL = window.TEXT_LIMIT_CFG = {
  data: null,          // {fields:[...], ceiling:n}
  byKey: {},           // key -> field
  orig: {},            // key -> {max,min}（加载时的值，用于判定改动）
  draft: {},           // key -> {max,min}（当前编辑值）
  filterMod: '',       // 模块筛选（空=全部）
  keyword: '',
  collapsed: {},       // module -> true（折叠）
  dirty: false
};

/* ---------- 读取限制（全局可用） ----------
   数据来源优先级：① 公开只读接口下发的全量限制（所有登录用户，用于输入提示）
                     ② 配置页加载后的完整定义（超管，含默认值/改动标记）
   这样各输入框在前端拿到的始终是「当前生效的限制」。 */
window.tlLimit = function(key){
  var f = TL.byKey[key];
  if(f) return {max:(f.max|0), min:(f.min|0)};
  var pub = (window.TL_LIMITS||{})[key];
  if(pub) return {max:(pub.max|0), min:(pub.min|0)};
  /* 兜底：用注册表的默认值（配置尚未加载时也能拿到限制，不返回 null） */
  var reg=(window.TEXT_FIELDS||[]).filter(function(x){return x.key===key;})[0];
  if(reg) return {max:(reg.max|0), min:(reg.min|0)};
  return null;
};

/* 拉取全量生效限制（登录即可，无需超管权限） */
window.tlLoadPublicLimits = function(cb){
  api('/api/settings/text_limits/public',{method:'GET'}).then(function(r){
    window.TL_LIMITS = (r && r.limits) || {};
    if(typeof cb==='function')cb();
  }).catch(function(){ window.TL_LIMITS = window.TL_LIMITS || {}; if(typeof cb==='function')cb(); });
};
/* 取某字段的上限（0=无限制） */
window.tlMax = function(key){ var l=window.tlLimit(key); return l?l.max:0; };
window.tlMin = function(key){ var l=window.tlLimit(key); return l?l.min:0; };

/* ---------- 打开页面 ---------- */
window.openTextLimitsPage = function(){
  /* T-267i97：权限判定**必须用裸 ME**——主脚本是 `let ME=null` 顶层声明，
     顶层 let **不会挂到 window**（window.ME 恒为 undefined），
     原写法 `window.ME && ME.is_super` 必然失败 → 按钮可见却点不动。
     这里兼容两种形态：ME 为词法绑定时直接用；否则回退 window.ME。 */
  var _me=(typeof ME!=='undefined'&&ME)?ME:(window.ME||null);
  if(!(_me&&_me.is_super)){ toast('仅超级管理员可配置字数限制'); return; }
  var host=document.getElementById('tlPage');
  if(!host) return;
  /* T-267i98：必须用 **flex** —— #tlPage 的 CSS 是 flex-direction:column，
     .tl-body 靠 flex:1 + overflow-y:auto 形成内部滚动区。
     原写法 display='block' 会让 flex 失效 → 内容按自然高度撑出视口、
     超出 fixed inset:0 的部分被裁剪 → 滚轮无效、页面显示不全（用户 2026-12-03 报障）。 */
  host.style.display='flex';
  document.body.style.overflow='hidden';
  if(!window.__tlEscBound){
    document.addEventListener('keydown', window.tlEscClose);
    window.__tlEscBound=1;
  }
  tlLoadConfig(function(){ tlRender(); });
};

/* ---------- 加载配置 ---------- */
function tlLoadConfig(cb){
  api('/api/settings/text_limits',{method:'GET'}).then(function(r){
    TL.data=r||{};
    TL.byKey={}; TL.orig={}; TL.draft={};
    (TL.data.fields||[]).forEach(function(f){
      TL.byKey[f.key]=f;
      TL.orig[f.key]={max:f.max|0, min:f.min|0};
      TL.draft[f.key]={max:f.max|0, min:f.min|0};
    });
    TL.dirty=false;
    if(cb) cb();
  }).catch(function(e){ toast('加载字数限制配置失败：'+(e.message||e)); });
}

/* ---------- 渲染 ---------- */
function tlRender(){
  var host=document.getElementById('tlPage');
  if(!host) return;
  /* T-267i99：本函数**整页重渲染**（innerHTML 重建）→ 滚动位置与输入焦点都会丢失，
     表现为「每改一格就跳回页面顶部，难以连续修改」（用户 2026-12-03 报障）。
     故渲染前记住 .tl-body 的 scrollTop 与待恢复焦点，渲染后原位还原。 */
  var _pb=host.querySelector('.tl-body');
  var _pt=_pb?_pb.scrollTop:0;
  var _fk='', _ff='';
  if(TL._focus && TL._focus.indexOf('|')>0){ _fk=TL._focus.split('|')[0]; _ff=TL._focus.split('|')[1]; }
  var fields=TL.data.fields||[];
  /* 按模块分组 */
  var mods={}, order=[];
  fields.forEach(function(f){
    var m=f.module||'其他';
    if(!mods[m]){mods[m]=[];order.push(m);}
    mods[m].push(f);
  });
  /* 统计 */
  var changed=0, configured=0;
  fields.forEach(function(f){
    var d=TL.draft[f.key];
    if(d.max!==TL.orig[f.key].max||d.min!==TL.orig[f.key].min) changed++;
    if(d.max||d.min) configured++;
  });
  TL.dirty=changed>0;

  var h='';
  /* ① 页面头 */
  h+='<div class="tl-head">'
    +'<div class="tl-head-l">'
      +'<div class="tl-title">字数限制</div>'
      +'<div class="tl-sub">统一配置系统内所有文本输入字段的字数上限与下限。'
        +'落库字段的限制会同步到后端做校验与截断（前后端同源）；查询类字段仅作用于前端输入提示。</div>'
    +'</div>'
    +'<div class="tl-head-r">'
      /* T-267i98：原来没有返回入口（用户报「没办法返回」）→ 补【返回】+ Esc 关闭 */
      +'<button class="btn-default tl-back" onclick="closeTextLimitsPage()" title="返回（Esc）">← 返回</button>'
      +'<button class="btn-default" onclick="tlRestoreDefaults()">恢复默认</button>'
      +'<button class="btn-primary" onclick="tlSave()"'+(TL.dirty?'':' disabled')+'>保存配置</button>'
    +'</div>'
    +'</div>';

  /* ② 工具条 */
  h+='<div class="tl-toolbar">'
    +'<div class="tl-mods">'
      +'<span class="tl-mods-lab">模块</span>'
      +'<button class="tl-chip'+(TL.filterMod===''?' on':'')+'" onclick="tlFilterMod(\'\')">全部 '+fields.length+'</button>'
      +order.map(function(m){
        var n=mods[m].length;
        return '<button class="tl-chip'+(TL.filterMod===m?' on':'')+'" onclick="tlFilterMod(\''+tlEsc(m)+'\')">'+tlEsc(m)+' '+n+'</button>';
      }).join('')
    +'</div>'
    +'<div class="tl-tools-r">'
      +'<input type="text" class="tl-search" id="tlSearch" placeholder="搜索字段名称 / 位置 / 说明…" value="'+tlEsc(TL.keyword)+'" oninput="tlSearch(this.value)">'
      +'<span class="tl-stat">共 '+fields.length+' 个字段 · 已设限 '+configured+' 个'
        +(changed?' · <b class="tl-changed-n">已改动 '+changed+' 项</b>':'')+'</span>'
    +'</div>'
    +'</div>';

  /* ③ 模块分组卡片 */
  h+='<div class="tl-body">';
  var shown=0;
  order.forEach(function(m){
    if(TL.filterMod && TL.filterMod!==m) return;
    var list=mods[m].filter(function(f){ return tlMatch(f); });
    if(!list.length) return;
    shown+=list.length;
    var col=TL.collapsed[m];
    h+='<div class="tl-card'+(col?' collapsed':'')+'">'
      +'<div class="tl-card-h" onclick="tlToggleMod(\''+tlEsc(m)+'\')">'
        +'<span class="tl-fold">'+(col?'▸':'▾')+'</span>'
        +'<span class="tl-card-t">'+tlEsc(m)+'</span>'
        +'<span class="tl-card-n">'+list.length+' 个字段</span>'
      +'</div>';
    if(!col){
      h+='<table class="tl-tbl">'
        +'<thead><tr>'
          +'<th class="c-name">字段名称</th>'
          +'<th class="c-page">所属页面</th>'
          +'<th class="c-loc">输入位置</th>'
          +'<th class="c-max">字数上限</th>'
          +'<th class="c-min">字数下限</th>'
          +'<th class="c-act">操作</th>'
        +'</tr></thead><tbody>';
      list.forEach(function(f){ h+=tlRowHtml(f); });
      h+='</tbody></table>';
    }
    h+='</div>';
  });
  if(!shown){
    h+='<div class="wx-empty">没有匹配的字段<br>试试更换模块或清空搜索词</div>';
  }
  h+='</div>';


  host.innerHTML=h;
  /* T-267i99：渲染后还原滚动位置；若刚才在输入框改值，把焦点放回同一输入框
     （focus 用 preventScroll 避免二次抖动）。 */
  var _nb=host.querySelector('.tl-body');
  if(_nb) _nb.scrollTop=_pt;
  /* 布局未完成时首次赋值可能被忽略 → 下一帧再补一次（幂等） */
  if(_pt) requestAnimationFrame(function(){
    var b=host.querySelector('.tl-body');
    if(b && Math.abs(b.scrollTop-_pt)>2) b.scrollTop=_pt;
  });
  if(_fk){
    var _ni=host.querySelector('input[data-tlk="'+_fk+'"][data-tlf="'+_ff+'"]');
    if(_ni){ try{ _ni.focus({preventScroll:true}); if(_ni.select)_ni.select(); }catch(e){} }
    TL._focus='';
  }
}

function tlRowHtml(f){
  var d=TL.draft[f.key], o=TL.orig[f.key];
  var isChanged=(d.max!==o.max||d.min!==o.min);
  var defTxt=(f.default_max||f.default_min)
      ? ('默认 '+(f.default_max||'无限制')+' / '+(f.default_min||'无下限')) : '（原无限制）';
  return '<tr class="'+(isChanged?'changed':'')+'" data-key="'+tlEsc(f.key)+'">'
    +'<td class="c-name">'
      +'<div class="tl-fname">'+tlEsc(f.name)+(isChanged?'<span class="tl-dot"></span>':'')+'</div>'
      +'<div class="tl-fkey">'+tlEsc(f.key)+(f.storage?'':' · <span class="tl-tag q">不落库</span>')+'</div>'
      +(f.hint?'<div class="tl-fhint">'+tlEsc(f.hint)+'</div>':'')
    +'</td>'
    +'<td class="c-page">'+tlEsc(f.page||'—')+'</td>'
    +'<td class="c-loc">'+tlEsc(f.loc||'—')+'</td>'
    +'<td class="c-max">'
      +'<label class="tl-num"><input type="number" data-tlk="'+tlEsc(f.key)+'" data-tlf="max" min="0" max="'+(TL.data.ceiling||200000)+'" value="'+(d.max||'')+'" placeholder="无限制"'
        +' onchange="tlSet(\''+tlEsc(f.key)+'\',\'max\',this.value)"></label>'
      +'<label class="tl-ck"><input type="checkbox"'+(d.max?'':' checked')+' onchange="tlToggleUnlimited(\''+tlEsc(f.key)+'\',this.checked)">无限制</label>'
    +'</td>'
    +'<td class="c-min">'
      +'<label class="tl-num"><input type="number" data-tlk="'+tlEsc(f.key)+'" data-tlf="min" min="0" max="'+(TL.data.ceiling||200000)+'" value="'+(d.min||'')+'" placeholder="无下限"'
        +' onchange="tlSet(\''+tlEsc(f.key)+'\',\'min\',this.value)"></label>'
      +'<label class="tl-ck"><input type="checkbox"'+(d.min?'':' checked')+' onchange="tlToggleNoMin(\''+tlEsc(f.key)+'\',this.checked)">无下限</label>'
    +'</td>'
    +'<td class="c-act">'
      +'<span class="tl-def">'+tlEsc(defTxt)+'</span>'
      +'<button class="wx-ghost" onclick="tlResetOne(\''+tlEsc(f.key)+'\')">重置</button>'
    +'</td>'
    +'</tr>';
}

/* ---------- 交互 ---------- */
window.tlMatch=function(f){
  var kw=(TL.keyword||'').trim().toLowerCase();
  if(!kw) return true;
  return ((f.name||'')+' '+(f.key||'')+' '+(f.loc||'')+' '+(f.page||'')+' '+(f.module||'')+' '+(f.hint||''))
         .toLowerCase().indexOf(kw)>=0;
};
window.tlSearch=function(v){ TL.keyword=v; tlRender(); };
window.tlFilterMod=function(m){ TL.filterMod=m; tlRender(); };
window.tlToggleMod=function(m){ TL.collapsed[m]=!TL.collapsed[m]; tlRender(); };
window.tlSet=function(key,f,v){
  var n=parseInt(v,10);
  if(isNaN(n)||n<0) n=0;
  if(n>(TL.data.ceiling||200000)){ toast('上限不能超过 '+(TL.data.ceiling||200000)); tlRender(); return; }
  TL.draft[key][f]=n;
  TL._focus=key+'|'+f;   /* T-267i99：渲染后把焦点放回该输入框，便于连续修改 */
  tlRender();
};
window.tlToggleUnlimited=function(key,checked){
  TL.draft[key].max=checked?0:(TL.orig[key].max||100);
  tlRender();
};
window.tlToggleNoMin=function(key,checked){
  TL.draft[key].min=checked?0:(TL.orig[key].min||1);
  tlRender();
};
window.tlResetOne=function(key){
  TL.draft[key]={max:TL.orig[key].max, min:TL.orig[key].min};
  tlRender();
};
window.tlDiscard=function(){
  if(!TL.dirty) return;
  Object.keys(TL.draft).forEach(function(k){ TL.draft[k]={max:TL.orig[k].max, min:TL.orig[k].min}; });
  TL.dirty=false; tlRender(); toast('已放弃改动');
};
window.tlRestoreDefaults=function(){
  var n=0;
  Object.keys(TL.draft).forEach(function(k){
    var f=TL.byKey[k];
    var dm=f.default_max||0, dn=f.default_min||0;
    if(TL.draft[k].max!==dm||TL.draft[k].min!==dn){ TL.draft[k].max=dm; TL.draft[k].min=dn; n++; }
  });
  tlRender();
  toast(n?('已恢复 '+n+' 个字段为默认值，确认后点保存生效'):'当前已是默认值');
};
window.tlSave=function(){
  var items=[], bad=[];
  Object.keys(TL.draft).forEach(function(k){
    var d=TL.draft[k], o=TL.orig[k];
    if(d.max===o.max&&d.min===o.min) return;
    var f=TL.byKey[k];
    if(d.max&&d.min&&d.min>d.max){
      bad.push((f?f.name:k)+'：下限 '+d.min+' 大于上限 '+d.max);
      return;
    }
    items.push({key:k, max:d.max, min:d.min});
  });
  if(bad.length){ wxAlert('配置有误', bad.join('；')); return; }
  if(!items.length){ toast('没有需要保存的改动'); return; }
  api('/api/settings/text_limits',{method:'POST', body:JSON.stringify({items:items})})
    .then(function(){
      toast('已保存 '+items.length+' 个字段的字数限制');
      /* T-267i101：保存成功后必须把新限制**重新下发到各模块内存**——
         否则 WKLEN / WK_MAX 仍是页面初始化时读的旧值：
         用户把「板块说明」改成 2000，板块弹窗提示仍显示 4000（用户 2026-12-03 报障）。 */
      tlLoadConfig(function(){
        tlRender();
        if(typeof window.tlLoadPublicLimits==='function'){
          window.tlLoadPublicLimits(function(){
            if(typeof window._wkApplyLimits==='function')window._wkApplyLimits();
            if(typeof window._wkApplyWorkbenchLimits==='function')window._wkApplyWorkbenchLimits();
          });
        }
      });
    })
    .catch(function(e){ toast('保存失败：'+(e.message||e)); });
};
window.closeTextLimitsPage=function(){
  var host=document.getElementById('tlPage');
  if(host) host.style.display='none';
  document.body.style.overflow='';
};

/* T-267i98：Esc 关闭（有未保存改动时先确认，避免误关丢配置） */
window.tlEscClose=function(ev){
  var host=document.getElementById('tlPage');
  if(!host||getComputedStyle(host).display==='none')return;
  ev=ev||window.event;
  var k=ev.key||ev.keyCode;
  if(k!=='Escape'&&k!==27)return;
  if(typeof TL!=='undefined'&&TL.dirty){
    if(!window.confirm('有未保存的改动，确定返回吗？'))return;
  }
  window.closeTextLimitsPage();
};

/* 内部渲染函数对外暴露（供自动化探针驱动页面验证） */
window.__tlRender=function(){ tlRender(); };

})();
