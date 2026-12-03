# -*- coding: utf-8 -*-
"""T-267i95 探针：周报编辑表格「跨表列对齐」。

场景（复现用户截图）：同页面多个类别表，**各表内容长度差异大**
  · 年度重点工作：板块名很长 + 完成情况很长
  · 业财融合工作：板块名很短 + 完成情况很短
  · 财务数智化工作：内容居中

断言：
  ① 各表同字段（board/done/link/src/del）的**左边界与宽度完全一致**
  ② 展开/折叠某类别后仍然对齐（用户诉求：每次展开都要对齐）
  ③ 表格不溢出容器（既有 T-267i86 语义不能被破坏）
  ④ 勾选态（多一列 28px）也保持对齐

用真实页面脚本 + file:// 夹具（与 probe_wk_colw_fit 同款，真实 CSS/JS）。
"""
import asyncio, json, os, re, shutil, subprocess, time, urllib.request

PORT = 9443
CHROME = r"C:\Program Files\Google\Chrome\Application\chrome.exe"
BASE = 'http://127.0.0.1:8100'
OPS = os.path.dirname(os.path.abspath(__file__))

JS = r'''
(()=>{
  var out=[];
  function ok(c,m,d){out.push({ok:!!c,msg:m,detail:d===undefined?null:d});}
  try{
    if(typeof WK_CATS==='undefined'||!WK_CATS||!WK_CATS.length)
      WK_CATS=['年度重点工作','业财融合工作','财务数智化工作'];
    if(typeof WK_ROLES==='undefined'||!WK_ROLES) WK_ROLES={member:'组员',group_leader:'组长'};
    if(typeof WK_ST==='undefined'||!WK_ST) WK_ST={draft:['未提交',0],rejected:['打回',1],submitted:['已提交',2],reviewed:['已审核',3],archived:['已归档',4]};
    if(typeof ME==='undefined'||!ME) ME={username:'probe',display_name:'探针',is_super:false};
    if(typeof bcMemberName==='undefined') window.bcMemberName=function(){return '探针';};
  }catch(e){}

  function setup(){
    var host=document.getElementById('wkRows');
    var chain=host;
    while(chain&&chain!==document.body){chain.style.display='';chain=chain.parentElement;}
    host.style.width='1200px';
    host.style.display='block';
    /* 各表内容长度差异大 —— 用户截图的真实形态 */
    var rows=[
      {category:'年度重点工作',board:'2026年第18-19周（4.27-5.8）向余总专题汇报的工作',
       item:'向余总专题汇报18-19周的工作',progress:'本周围绕「向余总专题汇报18-19周的工作」开展核对与整理，结果已与相关同事确认，进入正常推进阶段，下周继续跟进落地情况并同步汇报。',
       src_card:'c1',src_name:'庄文婷'},
      {category:'年度重点工作',board:'短板块名',item:'短事项',
       progress:'短进展。',src_card:'c2',src_name:'吴春梅'},

      {category:'业财融合工作',board:'短',item:'短',
       progress:'短。',src_card:'c3',src_name:'柳丽琴'},

      {category:'财务数智化工作',board:'中等长度的板块名称示例',item:'中',
       progress:'中等长度的进展描述文字内容示例说明。',src_card:'c4',src_name:'明晓瑶'}
    ];
    WK.rows=rows;WK.srcFilter=[];WK.fold={};WK.pickCat='';WK.pickSel=[];WK.pickAll=0;
    return host;
  }

  /* 量测各表各列的 left/width（相对表格左边界 → 与视觉列边界一致） */
  function measureAlign(){
    var host=document.getElementById('wkRows');
    var tbls=[].slice.call(host.querySelectorAll('table[data-wkcat]'));
    var per={};
    tbls.forEach(function(t){
      var cat=t.getAttribute('data-wkcat');
      var tb=t.getBoundingClientRect();
      var cols={};
      [].slice.call(t.querySelectorAll('tr:first-child th')).forEach(function(th){
        var b=th.getBoundingClientRect();
        cols[th.getAttribute('data-fld')||'pick']=
          {left:Math.round(b.left-tb.left),w:Math.round(b.width)};
      });
      per[cat]={cols:cols,tableW:Math.round(tb.width),
                avail:Math.round(t.parentNode.clientWidth),
                overflow:Math.round(tb.width-t.parentNode.clientWidth)};
    });
    return per;
  }

  /* 跨表一致性判定 */
  function checkAlign(per,tag){
    var byfld={};
    Object.keys(per).forEach(function(cat){
      Object.keys(per[cat].cols).forEach(function(f){
        (byfld[f]=byfld[f]||[]).push({cat:cat,left:per[cat].cols[f].left,w:per[cat].cols[f].w});
      });
    });
    var bad=[];
    Object.keys(byfld).forEach(function(f){
      /* 折叠态的表 display:none → 渲染宽度为 0，不参与列边界比对
         （用户诉求是「展开后对齐」，折叠表不可见无需对齐） */
      var lst=byfld[f].filter(function(x){return x.w>0;});
      if(lst.length<2)return;
      var ls={},ws={};
      lst.forEach(function(x){ls[x.left]=1;ws[x.w]=1;});
      if(Object.keys(ls).length>1||Object.keys(ws).length>1)
        bad.push({fld:f,rows:lst});
    });
    ok(bad.length===0, tag+'：各表同字段列宽/左边界一致', bad.length?bad:Object.keys(byfld).map(function(f){
      var l=byfld[f];return f+'@'+l[0].left+'/'+l[0].w;}));
    return bad;
  }

  try{
    var host=setup();
    /* ① 初始渲染（各表内容长度差异大） */
    host.innerHTML=wkRowsHtml();
    wkApplyColW();
    var per=measureAlign();
    out.push({ok:true,msg:'各表列宽快照',detail:per});
    checkAlign(per,'① 初始渲染');

    /* ② 不溢出（T-267i86 语义不能被破坏） */
    var ov=Object.keys(per).filter(function(c){return per[c].overflow>1;});
    ok(ov.length===0,'② 各表不溢出容器', ov.length?ov.map(function(c){return {cat:c,over:per[c].overflow};}):'无溢出');

    /* ③ 展开/折叠某类别后仍对齐（用户核心诉求：每次展开都要对齐） */
    WK.fold={};WK.fold['业财融合工作']=true;
    host.innerHTML=wkRowsHtml();
    wkApplyColW();
    var perFold=measureAlign();
    checkAlign(perFold,'③ 折叠态仍对齐');

    /* ③b 折叠表的列宽设置（style.width）应与其他表一致 → 展开瞬间不会跳变 */
    var styFold={};
    [].slice.call(host.querySelectorAll('table[data-wkcat]')).forEach(function(t){
      var cat=t.getAttribute('data-wkcat');
      styFold[cat]=[].slice.call(t.querySelectorAll('tr:first-child th')).map(function(th){
        return (th.getAttribute('data-fld')||'pick')+'='+(th.style.width||'auto');}).join('|');
    });
    var sVals=Object.keys(styFold).map(function(k){return styFold[k];});
    ok(sVals.every(function(v){return v===sVals[0];}),
       '③b 折叠表列宽设置与其他表一致（展开不跳变）', sVals[0]);

    WK.fold={};
    host.innerHTML=wkRowsHtml();
    wkApplyColW();
    var per2=measureAlign();
    checkAlign(per2,'④ 展开后仍对齐');

    /* ⑤ 勾选态（多一列 28px）也保持对齐 */
    WK.pickAll=1;WK.pickCat='';WK.pickSel=[];
    host.innerHTML=wkRowsHtml();
    wkApplyColW();
    var per3=measureAlign();
    checkAlign(per3,'⑤ 勾选态仍对齐');
    var ov3=Object.keys(per3).filter(function(c){return per3[c].overflow>1;});
    ok(ov3.length===0,'⑤ 勾选态不溢出', ov3.length?ov3:'无溢出');

    /* ⑥ 恢复非勾选态 */
    WK.pickAll=0;WK.pickCat='';WK.pickSel=[];
    host.innerHTML=wkRowsHtml();
    wkApplyColW();

    return out;
  }catch(e){ok(false,'探针异常',String(e&&e.stack||e));return out;}
})()
'''


async def main():
    html = urllib.request.urlopen(BASE + '/', timeout=15).read().decode('utf-8')
    styles = '\n'.join(re.findall(r'<style>([\s\S]*?)</style>', html))
    scripts = '\n'.join(re.findall(r'<script>([\s\S]*?)</script>', html))
    body = re.search(r'<body[^>]*>([\s\S]*?)</body>', html)
    raw = re.sub(r'<script[\s\S]*?</script>', '', body.group(1)) if body else ''
    patch = ("<script>(function(){var o=document.getElementById.bind(document);"
             "document.getElementById=function(id){var e=o(id);"
             "if(!e){e=document.createElement('div');e.id=id;document.body.appendChild(e);}return e;};})();</script>")
    page = ('<!DOCTYPE html><html><head><meta charset="utf-8"><style>' + styles + '</style></head><body>'
            + raw + patch + '<script>' + scripts + '</script><script>' + JS + '</script></body></html>')
    tmp = os.path.join(OPS, '.shots', 'probe_i95.html')
    os.makedirs(os.path.join(OPS, '.shots'), exist_ok=True)
    open(tmp, 'w', encoding='utf-8').write(page)

    profile = os.path.join(os.environ.get('TEMP', '.'), 'cdp_i95_%d' % PORT)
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
        await send('Emulation.setDeviceMetricsOverride', {'width': 1440, 'height': 900,
                                                          'deviceScaleFactor': 1, 'mobile': False})
        await send('Page.navigate', {'url': 'file:///' + os.path.abspath(tmp).replace('\\', '/')})
        await asyncio.sleep(2.5)
        r = await send('Runtime.evaluate', {'expression': 'JSON.stringify(' + JS + ')', 'returnByValue': True})
        raw_v = r.get('result', {}).get('value')
        if raw_v is None:
            print('PROBE ERROR:', json.dumps(r, ensure_ascii=False)[:600])
            return
        res = json.loads(raw_v)
        fails = 0
        for it in res:
            mark = 'PASS' if it['ok'] else 'FAIL'
            if not it['ok']:
                fails += 1
            print('%-4s %s %s' % (mark, it['msg'], '' if it['detail'] is None
                                  else ('| ' + json.dumps(it['detail'], ensure_ascii=False))))
        print('---- %d/%d 通过' % (len(res) - fails, len(res)))
        if fails:
            raise SystemExit(1)


asyncio.run(main())
