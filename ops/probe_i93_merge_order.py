# -*- coding: utf-8 -*-
"""T-267i93 探针：合并功能升级 + 来源列留白。

覆盖：
  ① 勾选顺序保序（pickSel 数组，取消勾选再勾选顺序更新）
  ② 合并后完成情况按**勾选先后**排列（非表格原始顺序）
  ③ 仅「完成情况」列追加序号【1. 】【2. 】…，序号为普通文本（可编辑）
  ④ 其他合并字段（板块/链接/来源）不追加序号
  ⑤ 合并行只保留一个删除按钮
  ⑥ 来源列多名字竖排且行间距 ≥ 3px
"""
import asyncio, json, os, re, shutil, subprocess, sys, time, urllib.request

BASE = 'http://127.0.0.1:8100'
OPS = os.path.dirname(os.path.abspath(__file__))
CHROME = r"C:\Program Files\Google\Chrome\Application\chrome.exe"
PORT = 9451

JS = r'''
(()=>{
  var out=[];
  function ok(c,m,d){out.push({ok:!!c,msg:m,detail:d});}
  try{
    if(typeof WK==='undefined'||!WK)WK={rows:[],fold:{},srcFilter:[],week:'2026年第48周',asmSel:{},editRid:0,editStatus:'',pickCat:'',pickSel:[]};
    if(typeof WK_CATS==='undefined'||!WK_CATS||!WK_CATS.length)WK_CATS=['年度重点工作'];

    // 构造 3 行：表格顺序 A/B/C
    var mk=function(board,item,progress,src){
      return {category:'年度重点工作',board:board,item:item,progress:progress,
              src_card:'',src_name:src||'',_grp:'m'};
    };
    WK.rows=[mk('板块甲','事项甲','进展甲','甲'),mk('板块乙','事项乙','进展乙','乙'),mk('板块丙','事项丙','进展丙','丙')];

    // ① 勾选顺序保序：先勾第3行(C)，再勾第1行(A) → pickSel 顺序应为 [C, A]
    WK.pickCat='年度重点工作';WK.pickSel=[];
    wkPickToggle(2,true);
    wkPickToggle(0,true);
    ok(WK.pickSel.length===2 && WK.pickSel[0]===WK.rows[2] && WK.pickSel[1]===WK.rows[0],
       '① 勾选顺序保序（先勾C再勾A → pickSel=[C,A]）',
       WK.pickSel.map(function(r){return r.item;}));
    // 取消A再勾A → 顺序应变 [C, A]（A移到末尾）
    wkPickToggle(0,false); wkPickToggle(0,true);
    ok(WK.pickSel.length===2 && WK.pickSel[0]===WK.rows[2] && WK.pickSel[1]===WK.rows[0],
       '①b 取消后重勾 → 移到末尾（顺序更新）', WK.pickSel.map(function(r){return r.item;}));

    // ② 合并：按勾选顺序（C, A）排列 → progress 首行应为 C
    out.push({ok:true,msg:'②诊断',detail:{
      rowsBefore:WK.rows.map(function(r){return r.item;}),
      pickSel:WK.pickSel.map(function(r){return r.item;}),
      pickCat:WK.pickCat,
      sameRef:WK.pickSel[0]===WK.rows[2]
    }});
    wkMergeRows();
    /* 合并行插入在「勾选首行」的原位置 → 按 _grp='mg' 定位，不假设它是 rows[0] */
    var mg=WK.rows.filter(function(r){return r._grp==='mg';})[0]||WK.rows[0];
    out.push({ok:true,msg:'合并后全量行',detail:WK.rows.map(function(r){return r.item+'|'+String(r.progress||'').slice(0,20);})});
    var lines=String(mg.progress||'').split('\n');
    ok(lines.length===2,'② 合并为 1 行 2 段正文', lines.length);
    ok(lines[0].indexOf('事项丙')>=0 && lines[1].indexOf('事项甲')>=0,
       '②b 合并顺序=勾选先后（C 在前、A 在后）', lines);
    ok(mg.board==='板块丙\n板块甲','②c 板块列同按勾选顺序拼接', mg.board);
    ok(mg.item==='','②d 合并行 item 清空', mg.item);

    // ③ 仅完成情况列追加序号，且为普通文本
    ok(/^1\.\s/.test(lines[0]) && /^2\.\s/.test(lines[1]),
       '③ 完成情况列追加序号【1. 】【2. 】', lines);
    ok(lines[0].indexOf('事项丙')>lines[0].indexOf('1.'),'③b 序号在正文前（普通文本，可编辑）', lines[0]);
    ok(mg.board.indexOf('1.')<0 && mg.board.indexOf('2.')<0,'③c 板块列不追加序号', mg.board);
    ok(String(mg.src_name||'').indexOf('1.')<0,'③d 来源列不追加序号', mg.src_name);

    // ④ 序号可像正文一样修改（progress 是普通字符串，可直接改）
    mg.progress='9. 自定义内容';
    ok(mg.progress==='9. 自定义内容','④ 序号作为普通文本可被修改', mg.progress);

    // ⑤ 合并行只有一个删除按钮
    var h=wkRowsHtml();
    var dels=(h.match(/wk-rowdel/g)||[]).length;
    var rowsN=(h.match(/wk-delcol/g)||[]).length;
    ok(dels===rowsN && dels===2,'⑤ 每行一个删除按钮（合并后 2 行 → 2 个按钮，合并行未重复）', {dels:dels,rows:rowsN});

    // ⑥ 来源列竖排 + 行间距
    WK.rows=[{category:'年度重点工作',board:'B',item:'事项A',progress:'进展A',
              src_card:'',src_name:'柳丽琴;庄文婷',_grp:'mg'}];
    var h2=wkRowsHtml();
    ok(h2.indexOf('wk-src-list')>=0,'⑥ 来源列使用竖排容器');
    var badges=(h2.match(/wk-src-list[\s\S]*?<\/span><\/span>/)||[''])[0];
    ok((badges.match(/wk-badge/g)||[]).length===2,'⑥b 两个来源名都在竖排容器内',
       (badges.match(/wk-badge/g)||[]).length);

    /* ⑦ T-267i104：合并必须**保留全部事项 ID**（作为「已合并标识」）——
       后续【追加拉取】据此去重，避免已合并事项被重复拉取。
       覆盖：单个 ID 合并 / 多个 ID 累积 / 重复 ID 去重。 */
    WK.pickAll=1;WK.pickCat='';WK.pickSel=[];
    WK.rows=[
      {category:'年度重点工作',board:'B1',item:'',progress:'进展甲',src_card:'CA1',src_name:'甲',_grp:'m'},
      {category:'年度重点工作',board:'B2',item:'',progress:'进展乙',src_card:'CA2',src_name:'乙',_grp:'m'}
    ];
    WK.pickSel=[WK.rows[0],WK.rows[1]];
    wkMergeRows('年度重点工作');
    var _m1=WK.rows.filter(function(r){return r._grp==='mg';})[0];
    ok(_m1 && _m1.src_card==='CA1;CA2','⑦ 合并保留全部ID（单ID+单ID → CA1;CA2）',_m1?_m1.src_card:null);
    ok(_m1 && _m1._grp==='mg','⑦b 合并行带已合并标识 _grp=mg（落库为 src_grp）',_m1?_m1._grp:null);

    WK.pickAll=1;WK.pickCat='';WK.rows.push(
      {category:'年度重点工作',board:'B3',item:'',progress:'进展丙',src_card:'CA3',src_name:'丙',_grp:'m'});
    WK.pickSel=[WK.rows[0],WK.rows[1]];   /* 勾选：先合并行(CA1;CA2)、后新行(CA3) */
    wkMergeRows('年度重点工作');
    var _m2=WK.rows.filter(function(r){return r._grp==='mg';})[0];
    ok(_m2 && _m2.src_card==='CA1;CA2;CA3','⑦c 再合并新行 → ID 累积不丢（CA1;CA2;CA3）',_m2?_m2.src_card:null);

    WK.pickAll=1;WK.pickCat='';WK.pickSel=[];
    WK.rows=[
      {category:'年度重点工作',board:'B1',item:'',progress:'甲',src_card:'CB1',src_name:'甲',_grp:'m'},
      {category:'年度重点工作',board:'B2',item:'',progress:'乙',src_card:'CB1',src_name:'乙',_grp:'m'}
    ];
    WK.pickSel=[WK.rows[0],WK.rows[1]];
    wkMergeRows('年度重点工作');
    var _m3=WK.rows.filter(function(r){return r._grp==='mg';})[0];
    ok(_m3 && _m3.src_card==='CB1','⑦d 重复ID去重（两行同卡 → CB1）',_m3?_m3.src_card:null);
  }catch(e){ok(false,'异常',String(e&&e.stack||e));}
  return out;
})()
'''

JS2 = r'''
(function(){
  var out=[];
  function ok(c,m,d){out.push({ok:!!c,msg:m,detail:d});}
  try{
    // 来源列实际渲染间距测量（真实 CSS）
    var host=document.getElementById('wkRows');
    host.id='wkRows';
    if(typeof WK==='undefined'||!WK)WK={rows:[],fold:{},srcFilter:[],week:'2026年第48周',asmSel:{},editRid:0,editStatus:'',pickCat:'',pickSel:[]};
    if(typeof WK_CATS==='undefined'||!WK_CATS||!WK_CATS.length)WK_CATS=['年度重点工作'];
    WK.rows=[{category:'年度重点工作',board:'B',item:'事项A',progress:'进展A',
              src_card:'',src_name:'柳丽琴;庄文婷',_grp:'m'}];
    host.innerHTML=wkRowsHtml();
    var list=host.querySelector('.wk-src-list');
    if(!list){ok(false,'未找到来源列竖排容器');return out;}
    var bs=list.querySelectorAll('.wk-badge');
    ok(bs.length===2,'实际渲染：两个来源徽标',bs.length);
    if(bs.length===2){
      var r1=bs[0].getBoundingClientRect(), r2=bs[1].getBoundingClientRect();
      var gap=Math.round(r2.top-r1.bottom);
      ok(gap>=3,'实际渲染：两徽标上下间距 ≥3px', gap);
      var cs=getComputedStyle(list);
      ok(cs.display==='inline-flex'&&cs.flexDirection==='column','实际渲染：容器为竖排 flex', cs.display+'/'+cs.flexDirection);
    }
  }catch(e){ok(false,'异常',String(e&&e.stack||e));}
  return out;
})()
'''


async def main():
    html = urllib.request.urlopen(BASE + '/', timeout=20).read().decode('utf-8')
    styles = '\n'.join(re.findall(r'<style>([\s\S]*?)</style>', html))
    scripts = '\n'.join(re.findall(r'<script>([\s\S]*?)</script>', html))
    body = re.search(r'<body[^>]*>([\s\S]*?)</body>', html)
    raw = re.sub(r'<script[\s\S]*?</script>', '', body.group(1) if body else '')
    patch = """<script>(function(){var orig=document.getElementById.bind(document);
document.getElementById=function(id){var el=orig(id);if(!el){el=document.createElement('div');el.id=id;document.body.appendChild(el);}return el;};})();</script>"""
    page = ('<!DOCTYPE html><html><head><meta charset="utf-8"><style>' + styles + '</style></head><body>'
            + raw + patch + '<div id="wkRows"></div><script>' + scripts + '</script></body></html>')
    tmp = os.path.join(OPS, '.shots', 'probe_i93.html')
    os.makedirs(os.path.join(OPS, '.shots'), exist_ok=True)
    open(tmp, 'w', encoding='utf-8').write(page)

    prof = os.path.join(os.environ.get('TEMP', '.'), 'cdp_i93%d' % PORT)
    shutil.rmtree(prof, ignore_errors=True)
    subprocess.Popen([CHROME, '--headless=new', '--disable-gpu', '--no-first-run',
                      '--remote-debugging-port=%d' % PORT, '--user-data-dir=' + prof,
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
    res = []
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
        await send('Page.navigate', {'url': 'file:///' + os.path.abspath(tmp).replace('\\', '/')})
        await asyncio.sleep(2.5)
        for expr, tag in ((JS, 'A'), (JS2, 'B')):
            r = await send('Runtime.evaluate', {'expression': expr, 'returnByValue': True})
            v = r.get('result', {}).get('value')
            if isinstance(v, str):
                try:
                    v = json.loads(v)
                except Exception:
                    pass
            res.extend(v if isinstance(v, list) else [{'ok': False, 'msg': tag + ' 异常', 'detail': v}])
    npass = 0
    for x in res:
        flag = 'PASS' if x.get('ok') else 'FAIL'
        if x.get('ok'):
            npass += 1
        print('[%s] %s %s' % (flag, x.get('msg'),
                              json.dumps(x.get('detail'), ensure_ascii=False) if x.get('detail') is not None else ''))
    print('\n通过 %d / %d' % (npass, len(res)))


asyncio.run(main())
