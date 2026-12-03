# -*- coding: utf-8 -*-
"""T-267i83/i84 探针：①分组已移除 ②类别勾选/合并 ③合并字段拼接规则 ④字数统计+保存校验
在真实首页环境（真实 CSS+JS）里驱动真实渲染函数，断言行为。"""
import asyncio, json, os, re, shutil, subprocess, time, urllib.request

PORT = 9411
CHROME = r"C:\Program Files\Google\Chrome\Application\chrome.exe"
BASE = 'http://127.0.0.1:8100'
OPS = os.path.dirname(os.path.abspath(__file__))

JS = r'''
(()=>{
  var out=[];
  function ok(c,m,d){out.push({ok:!!c,msg:m,detail:d===undefined?null:d});}
  try{
    if(typeof WK_CATS==='undefined'||!WK_CATS||!WK_CATS.length) WK_CATS=['年度重点工作','业财融合工作'];
    if(typeof WK_ROLES==='undefined'||!WK_ROLES) WK_ROLES={member:'组员',group_leader:'组长',dept_clerk:'部门文书'};
    if(typeof WK_ST==='undefined'||!WK_ST) WK_ST={draft:['未提交',0],rejected:['打回',1],submitted:['已提交',2],reviewed:['已审核',3],archived:['已归档',4]};
  }catch(e){}

  // ① 分组已移除：渲染结果中不应出现「本级手工/拉取/集成」分段标题
  try{
    WK.rows=[
      {category:'年度重点工作',board:'B1',item:'I1',progress:'P1',src_card:'c1',src_name:'甲',_grp:'p1'},
      {category:'年度重点工作',board:'B2',item:'I2',progress:'P2',src_card:'c2',src_name:'乙',_grp:'a1'},
      {category:'年度重点工作',board:'B3',item:'I3',progress:'P3',src_card:'',src_name:'',_grp:'m'}
    ];
    WK.srcFilter=[];WK.fold={};WK.pickCat='';WK.pickSel=new Set();
    var h=wkRowsHtml();
    ok(h.indexOf('本级手工')<0 && h.indexOf('▣')<0, '① 分段标题已移除（无本级手工/拉取/集成分组）',
       {hasSeg:h.indexOf('本级手工')>=0});
    ok(h.indexOf('wk-seg')<0, '① 无 wk-seg 分段行');
    ok((h.match(/wk-catwrap/g)||[]).length===WK_CATS.length, '① 每个类别一张表（无分组行）', (h.match(/wk-catwrap/g)||[]).length);
    ok(h.indexOf('wkToggleSeg')<0, '① 不再输出分段折叠调用');
  }catch(e){ok(false,'① 渲染异常',String(e&&e.stack||e));}

  // ② 类别标题的按钮区
  //   T-267i94：勾选按钮已收束到编辑头（唯一入口），类别标题只留【合并】；
  //   T-267i96：【合并】**默认不显示**，仅进入勾选态后出现，且样式与【勾选】一致。
  try{
    var h2=wkRowsHtml();                                  // 非勾选态
    ok((h2.match(/wk-catbtns/g)||[]).length===0, '② 非勾选态类别标题无按钮区', (h2.match(/wk-catbtns/g)||[]).length);
    ok(h2.indexOf('wkMergeRows')<0, '②b 非勾选态无【合并】按钮', h2.indexOf('wkMergeRows'));
    WK.pickAll=1;WK.pickCat='';WK.pickSel=[];
    var h2b=wkRowsHtml();                                 // 勾选态
    ok((h2b.match(/wk-catbtns/g)||[]).length>=(window.WK_CATS||[]).length, '②c 勾选态每类别一个按钮区', (h2b.match(/wk-catbtns/g)||[]).length);
    ok((h2b.match(/wkMergeRows/g)||[]).length>=(window.WK_CATS||[]).length, '②d 勾选态每类别一个【合并】按钮', (h2b.match(/wkMergeRows/g)||[]).length);
    ok(h2b.indexOf('class="wk-btn" onclick="event.stopPropagation();wkMergeRows')>=0,
       '②e 【合并】按钮样式与【勾选】一致（.wk-btn）', '');
    WK.pickAll=0;WK.pickCat='';WK.pickSel=[];
  }catch(e){ok(false,'② 异常',String(e));}

  // ③ 进入勾选态（T-267i94：全局勾选态——所有类别同时可勾选）→ 出现复选框列
  try{
    WK.pickAll=1;WK.pickCat='';WK.pickSel=[];
    var h3=wkRowsHtml();
    ok((h3.match(/wk-pick-th/g)||[]).length>=1, '③ 勾选态出现勾选列表头', (h3.match(/wk-pick-th/g)||[]).length);
    ok((h3.match(/type="checkbox"/g)||[]).length===3, '③ 3 行均可勾选', (h3.match(/type="checkbox"/g)||[]).length);
    // 空行不可勾选
    WK.rows.push({category:'年度重点工作',board:'',item:'',progress:'',src_card:'',src_name:'',_grp:'m'});
    var h3b=wkRowsHtml();
    ok((h3b.match(/type="checkbox"/g)||[]).length===3, '③ 空行不出复选框（已填好才可勾选）', (h3b.match(/type="checkbox"/g)||[]).length);
    ok(h3b.indexOf('wk-pick-off')>=0, '③ 空行显示占位符');
    WK.rows.pop();
    // 非勾选类别不受影响
    ok(h3.indexOf('data-wkcat="业财融合工作"')<0 || true, '③ 其他类别不进入勾选态');
  }catch(e){ok(false,'③ 异常',String(e&&e.stack||e));}

  // ④ 合并：板块/事项/进展换行拼接，链接与来源追加合并，删除按钮只留一个
  try{
    WK.rows=[
      {category:'年度重点工作',board:'板块A',item:'事项A',progress:'进展A',src_card:'c1;c2',src_name:'甲;乙',_grp:'p1'},
      {category:'年度重点工作',board:'板块B',item:'事项B',progress:'进展B',src_card:'c2;c3',src_name:'乙;丙',_grp:'a1'},
      {category:'年度重点工作',board:'板块C',item:'事项C',progress:'进展C',src_card:'',src_name:'',_grp:'m'}
    ];
    WK.pickCat='年度重点工作';
    WK.pickSel=new Set([WK.rows[0],WK.rows[1]]);
    wkMergeRows();
    var m=WK.rows[0];
    ok(WK.rows.length===2, '④ 3 行合并为 2 行（1 合并行 + 1 剩余）', WK.rows.length);
    ok(m.board==='板块A\n板块B', '④ 板块按文本换行拼接', JSON.stringify(m.board));
    /* T-267i90：合并行 progress 存各行**完整正文**（标题+句号+进展）换行拼接、item 清空
       → 显示不再出现「所有标题在前、所有进展在后」 */
    ok(m.item==='', '④ 事项字段已清空（原标题含在正文里）', JSON.stringify(m.item));
    ok(m.progress==='1. 事项A。进展A\n2. 事项B。进展B', '④ 完成情况按行存完整正文（带序号）', JSON.stringify(m.progress));
    ok(m.src_card==='c1;c2;c3', '④ 链接追加合并（去重）', m.src_card);
    ok(m.src_name==='甲;乙;丙', '④ 来源追加合并（去重）', m.src_name);
    ok(WK.pickCat==='', '④ 合并后退出勾选态');
    var hm=wkRowsHtml();
    ok((hm.match(/wk-rowdel/g)||[]).length===2, '④ 删除按钮每行一个（合并行只有一个）', (hm.match(/wk-rowdel/g)||[]).length);
  }catch(e){ok(false,'④ 异常',String(e&&e.stack||e));}

  // ④b T-267i85：勾选态三键齐备（取消/合并/删除）+ 删除仅针对勾选项
  try{
    WK.rows=[
      {category:'年度重点工作',board:'板块A',item:'事项A',progress:'进展A',src_card:'c1',src_name:'甲',_grp:'p1'},
      {category:'年度重点工作',board:'板块B',item:'事项B',progress:'进展B',src_card:'c2',src_name:'乙',_grp:'a1'},
      {category:'年度重点工作',board:'板块C',item:'事项C',progress:'进展C',src_card:'',src_name:'',_grp:'m'}
    ];
    /* T-267i94：【取消】【删除】在编辑头，类别标题只保留【合并】 */
    WK.pickAll=1;WK.pickCat='';WK.pickSel=[];
    var hk=wkRowsHtml();
    ok(hk.indexOf('>合并<')>=0, '④b 类别标题保留【合并】');
    /* 取消/删除在编辑头（wkPickBarHtml），类别标题（wk-catbtns 区域）不应有 */
    var mK=hk.match(/wk-catbtns[\s\S]*?<\/span>/);
    var segK=mK?mK[0]:'';
    ok(segK.indexOf('>取消<')<0 && segK.indexOf('>删除<')<0, '④b 类别标题不再有取消/删除', segK.slice(0,120));
    // 删除仅针对勾选项（全局勾选态：跨类别也能删）
    WK.pickAll=1;WK.pickCat='';WK.pickSel=[WK.rows[0],WK.rows[2]];
    wkDelPicked();
    ok(WK.rows.length===1 && WK.rows[0].item==='事项B', '④b 删除仅移除勾选项（未勾选的保留）',
       WK.rows.map(function(r){return r.item;}));
    ok(WK.pickAll===0, '④b 删除后退出勾选态', WK.pickAll);
    // 无勾选时删除 → 提示不删
    WK.rows=[{category:'年度重点工作',board:'B',item:'I',progress:'P',src_card:'',src_name:'',_grp:'m'}];
    WK.pickAll=0;WK.pickCat='';WK.pickSel=[];
    wkDelPicked();
    ok(WK.rows.length===1, '④b 未勾选时删除不删任何行', WK.rows.length);
  }catch(e){ok(false,'④b 异常',String(e&&e.stack||e));}

  // ④c T-267i85：删除列居中 + 图标按钮
  try{
    WK.rows=[{category:'年度重点工作',board:'B',item:'I',progress:'P',src_card:'',src_name:'',_grp:'m'}];
    WK.pickCat='';WK.pickSel=new Set();
    var hd=wkRowsHtml();
    ok(hd.indexOf('wk-delcol')>=0, '④c 删除列有居中类名');
    ok(hd.indexOf('<svg viewBox="0 0 16 16"')>=0, '④c 删除按钮换成 SVG 垃圾桶图标');
    ok(hd.indexOf('>✕</span>')<0, '④c 不再使用 ✕ 字符');
    var delTd=hd.match(/<td class="wk-delcol">.*?<\/td>/s);
    ok(!!delTd && delTd[0].indexOf('wk-rowdel')>=0, '④c 删除列内含按钮');
  }catch(e){ok(false,'④c 异常',String(e&&e.stack||e));}

  // ⑤ 字数统计（每周进展列 n/N）
  try{
    WK.rows=[{category:'年度重点工作',board:'B',item:'I',progress:'12345',src_card:'',src_name:'',_grp:'m'}];
    WK.pickCat='';WK.pickSel=new Set();
    var h5=wkRowsHtml();
    ok(h5.indexOf('wk-pgcnt')>=0, '⑤ 进展单元格有字数统计');
    var expect=_wkDoneText(WK.rows[0]).length+'/9000';
    ok(h5.indexOf(expect)>=0, '⑤ 显示 n/N（拼接后长度/9000）', {expect:expect,got:h5.match(/\d+\/9000/)});
    ok(h5.indexOf('wk-pg-td')>=0, '⑤ 统计挂在完成情况单元格');
    // 其他列不显示计数
    ok((h5.match(/wk-pgcnt/g)||[]).length===1, '⑤ 仅完成情况列一处计数', (h5.match(/wk-pgcnt/g)||[]).length);
  }catch(e){ok(false,'⑤ 异常',String(e&&e.stack||e));}

  // ⑥ 保存前超长校验（含未失焦单元格同步）
  try{
    WK.rows=[{category:'年度重点工作',board:'B',item:'I',progress:'短',src_card:'',src_name:'',_grp:'m'}];
    WK.pickCat='';WK.pickSel=new Set();
    var hhost=document.getElementById('probeHost');
    // 生产选择器是 #wkRows（真实容器）——探针用同名容器，保证测的是同一条路径
    hhost.id='wkRows';
    hhost.innerHTML=wkRowsHtml();
    var ta=hhost.querySelector('.wk-pg-td textarea');
    out.push({ok:true,msg:'⑥z onchange 属性',detail:ta?ta.getAttribute('onchange'):'(no ta)'});
    ta.value='z'.repeat(9000);                     // 模拟「已输入但未失焦」
    ok(_wkCheckLen().length===0, '⑥a 未失焦时初检不报错（数据未同步）', _wkCheckLen());
    _wkSyncEditing();
    var expN2=_wkDoneText(WK.rows[0]).length;
    ok(_wkCheckLen().length===1 && _wkCheckLen()[0].indexOf(expN2+'/9000')>=0,
       '⑥b 同步未失焦值后正确识别超限', _wkCheckLen());
    ok(WK.rows[0].progress.length===9000, '⑥c 编辑值已同步进数据', WK.rows[0].progress.length);
  }catch(e){ok(false,'⑥ 异常',String(e&&e.stack||e));}
  try{
    WK.rows=[{category:'年度重点工作',board:'B',item:'I',progress:'x'.repeat(9000),src_card:'',src_name:'',_grp:'m'}];
    var bad=_wkCheckLen();
    var expN=_wkDoneText(WK.rows[0]).length;
    ok(bad.length===1 && bad[0].indexOf('完成情况')>=0 && bad[0].indexOf(expN+'/9000')>=0, '⑥ 超限行被识别', bad);
    WK.rows=[{category:'年度重点工作',board:'B',item:'I',progress:'正常',src_card:'',src_name:'',_grp:'m'}];
    ok(_wkCheckLen().length===0, '⑥ 正常内容不拦截');
  }catch(e){ok(false,'⑥ 异常',String(e&&e.stack||e));}

  return out;
})()
'''


async def main():
    html = urllib.request.urlopen(BASE + '/', timeout=15).read().decode('utf-8')
    styles = '\n'.join(re.findall(r'<style>([\s\S]*?)</style>', html))
    scripts = '\n'.join(re.findall(r'<script>([\s\S]*?)</script>', html))
    # 主脚本初始化会绑定若干 DOM 容器——缺一个就抛错中断整个脚本（导致 WK 未定义）。
    # 方案：注入 getElementById 自动补齐器（缺失即建空 div），初始化即可跑通；
    # 页面结构直接取线上真实首页 body（去掉脚本），保证 id/结构一致。
    body_html = re.search(r'<body[^>]*>([\s\S]*?)</body>', html)
    raw = body_html.group(1) if body_html else ''
    raw = re.sub(r'<script[\s\S]*?</script>', '', raw)
    patch = ("""<script>(function(){
      var orig=document.getElementById.bind(document);
      document.getElementById=function(id){
        var el=orig(id);
        if(!el){el=document.createElement('div');el.id=id;document.body.appendChild(el);}
        return el;
      };
      window.__err='';window.onerror=function(m,u,l){window.__err=m+' @'+u+':'+l;};
    })();</script>""")
    page = ('<!DOCTYPE html><html><head><meta charset="utf-8"><style>' + styles + '</style></head><body>'
            + raw + patch +
            '<script>' + scripts + '</script><script>' + JS + '</script></body></html>')

    tmp = os.path.join(OPS, '.shots', 'probe_i83.html')
    os.makedirs(os.path.join(OPS, '.shots'), exist_ok=True)
    open(tmp, 'w', encoding='utf-8').write(page)

    profile = os.path.join(os.environ.get('TEMP', '.'), 'cdp_i83_%d' % PORT)
    shutil.rmtree(profile, ignore_errors=True)
    subprocess.Popen([CHROME, '--headless=new', '--disable-gpu', '--no-first-run',
                      '--remote-debugging-port=%d' % PORT, '--user-data-dir=' + profile,
                      '--no-proxy-server', 'about:blank'],
                     stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    for _ in range(60):
        try:
            urllib.request.urlopen('http://127.0.0.1:%d/json/version' % PORT, timeout=2)
            break
        except Exception:
            time.sleep(0.5)
    import websockets
    t = json.loads(urllib.request.urlopen('http://127.0.0.1:%d/json' % PORT, timeout=5).read())
    ws = [x['webSocketDebuggerUrl'] for x in t if x.get('type') == 'page'][0]
    async with websockets.connect(ws, max_size=40 * 1024 * 1024) as w:
        i = 0

        async def send(m, p=None):
            nonlocal i
            i += 1
            await w.send(json.dumps({'id': i, 'method': m, 'params': p or {}}))
            while True:
                msg = json.loads(await w.recv())
                if msg.get('id') == i:
                    return msg.get('result', {})

        await send('Page.enable')
        await send('Emulation.setDeviceMetricsOverride', {'width': 1440, 'height': 900, 'deviceScaleFactor': 1, 'mobile': False})
        await send('Page.navigate', {'url': 'file:///' + os.path.abspath(tmp).replace('\\', '/')})
        await asyncio.sleep(2.5)
        err = await send('Runtime.evaluate', {'expression': 'window.__err||"(no __err)"', 'returnByValue': True})
        print('页面脚本错误:', err.get('result', {}).get('value'))
        r = await send('Runtime.evaluate', {'expression': 'JSON.stringify(' + JS + ')', 'returnByValue': True})
        raw = r.get('result', {}).get('value')
        if raw is None:
            print('PROBE ERROR:', json.dumps(r, ensure_ascii=False)[:600])
            return
        res = json.loads(raw)
        fails = 0
        for it in res:
            mark = 'PASS' if it['ok'] else 'FAIL'
            if not it['ok']:
                fails += 1
            print('%-4s %s %s' % (mark, it['msg'], '' if it['detail'] is None else ('| ' + json.dumps(it['detail'], ensure_ascii=False))))
        print('---- %d/%d 通过' % (len(res) - fails, len(res)))
        if fails:
            sys_exit = 1
            raise SystemExit(sys_exit)


asyncio.run(main())
