# -*- coding: utf-8 -*-
"""T-267i86 探针：勾选态表格溢出（真实 CSS/JS + 真实全局列宽记忆机制）
关键：表格必须留在 #wkRows 内（wkApplyColW 选择器）且容器参与布局（能测到真实渲染宽度）。
"""
import asyncio, json, os, re, shutil, subprocess, time, urllib.request

PORT = 9427
CHROME = r"C:\Program Files\Google\Chrome\Application\chrome.exe"
BASE = 'http://127.0.0.1:8100'
OPS = os.path.dirname(os.path.abspath(__file__))

JS = r'''
(()=>{
  var out=[];
  function ok(c,m,d){out.push({ok:!!c,msg:m,detail:d===undefined?null:d});}
  try{
    if(typeof WK_CATS==='undefined'||!WK_CATS||!WK_CATS.length) WK_CATS=['年度重点工作'];
    if(typeof WK_ROLES==='undefined'||!WK_ROLES) WK_ROLES={member:'组员',group_leader:'组长'};
    if(typeof WK_ST==='undefined'||!WK_ST) WK_ST={draft:['未提交',0],rejected:['打回',1],submitted:['已提交',2],reviewed:['已审核',3],archived:['已归档',4]};
  }catch(e){}
  try{
    var host=document.getElementById('wkRows');
    // 容器参与布局（否则渲染宽度全 0，测不出溢出）
    var chain=host;
    while(chain&&chain!==document.body){chain.style.display='';chain=chain.parentElement;}
    host.style.width='1000px';
    host.style.display='block';

    var rows=[
      {category:'年度重点工作',board:'业财融合组（第27周）',item:'推进业财融合数据治理与口径统一工作',progress:'已完成数据口径梳理，正在推进系统对接与历史数据补齐工作',src_card:'c1',src_name:'庄文婷',_grp:'p1'},
      {category:'年度重点工作',board:'数智化组（第28周）',item:'上线财务共享平台二期并完成全流程压测',progress:'需求评审通过，开发排期已确认',src_card:'c2',src_name:'吴春梅',_grp:'a1'}
    ];
    WK.rows=rows;WK.srcFilter=[];WK.fold={};WK.pickCat='';WK.pickSel=[];WK.pickAll=0;
    host.innerHTML=wkRowsHtml();

    function tblOf(){return host.querySelector('table[data-wkcat]');}
    function measure(tag){
      var t=tblOf();
      var host2=t.parentNode;
      var ths=[].slice.call(t.querySelectorAll('tr:first-child th'));
      var sum=0,cols=[];
      ths.forEach(function(th){
        var w=parseFloat(th.style.width)||0;
        sum+=w;
        cols.push({fld:th.getAttribute('data-fld')||'',cls:(th.className||''),
                   style:th.style.width||'',offset:Math.round(th.getBoundingClientRect().width)});
      });
      var r=t.getBoundingClientRect();
      return {stage:tag,
        avail:Math.round(host2.clientWidth),
        tblW:Math.round(r.width),
        scrollW:t.scrollWidth, clientW:t.clientWidth,
        overflow:Math.round(r.width-host2.clientWidth),
        fixedSum:Math.round(sum), cols:cols};
    }

    // 模拟真实场景：用户拖拽过列宽（全局记忆 = 固定像素，跨表联动）
    try{
      localStorage.setItem('wkColWGlobal', JSON.stringify({board:300,done:340,link:240,src:180,del:120}));
      localStorage.setItem('wkColWManual', JSON.stringify({board:1,done:1,link:1,src:1,del:1}));
    }catch(e){}

    // ① 非勾选态（拖拽记忆下本来就会溢出）
    WK.pickCat='';WK.pickSel=[];WK.pickAll=0;
    host.innerHTML=wkRowsHtml();
    wkApplyColW();
    var m1=measure('非勾选态');
    out.push({ok:true,msg:'① 非勾选态测量',detail:m1});
    ok(m1.overflow<=1, '① 非勾选态不溢出', {tbl:m1.tblW,avail:m1.avail,over:m1.overflow});
    var prog1=m1.cols.filter(function(c){return c.fld==='done';})[0];
    ok(prog1&&prog1.offset>60, '① 完成情况列有余量', prog1);

    // ② 勾选态（多一列 28px）
    WK.pickAll=1;WK.pickCat='年度重点工作';
    host.innerHTML=wkRowsHtml();
    wkApplyColW();
    var m2=measure('勾选态');
    out.push({ok:true,msg:'② 勾选态测量',detail:m2});
    ok(m2.overflow<=1, '② 勾选态不溢出（总宽=容器宽）', {tbl:m2.tblW,avail:m2.avail,over:m2.overflow});
    var pk=m2.cols.filter(function(c){return (c.cls||'').indexOf('wk-pick-th')>=0;})[0];
    ok(!!pk, '② 勾选列存在且固定 28px', m2.cols);
    var prog2=m2.cols.filter(function(c){return c.fld==='done';})[0];
    ok(prog2&&prog2.offset>60, '② 完成情况列仍有余量', prog2);
    // 压缩生效：固定列之和 ≤ 容器宽
    ok(m2.fixedSum<=m2.avail, '② 固定列宽之和 ≤ 容器宽', {sum:m2.fixedSum,avail:m2.avail});

    // ③ 退出勾选态 → 恢复（非勾选态也不溢出）
    WK.pickCat='';WK.pickSel=[];WK.pickAll=0;
    host.innerHTML=wkRowsHtml();
    wkApplyColW();
    var m3=measure('退出勾选态');
    ok(m3.overflow<=1, '③ 退出勾选态仍不溢出', {tbl:m3.tblW,avail:m3.avail});

    // ④ 无拖拽记忆（全新用户）→ 正常自适应，不溢出
    try{localStorage.removeItem('wkColWGlobal');localStorage.removeItem('wkColWManual');}catch(e){}
    WK.pickAll=1;WK.pickCat='年度重点工作';
    host.innerHTML=wkRowsHtml();
    wkApplyColW();
    var m4=measure('无记忆+勾选态');
    ok(m4.overflow<=1, '④ 无拖拽记忆时勾选态不溢出', {tbl:m4.tblW,avail:m4.avail,over:m4.overflow});
    var prog4=m4.cols.filter(function(c){return c.fld==='done';})[0];
    ok(prog4&&prog4.offset>60, '④ 完成情况列有余量', prog4);

    // ⑤ 手动拖拽宽度不被自适应覆盖（组件其他逻辑不动）：
    //    单独一列超宽时，其余列不应被无谓收窄（自适应只收窄到内容所需，不放大）
    try{
      try{localStorage.setItem('wkColWGlobal', JSON.stringify({board:300,done:340,link:240,src:180,del:120}));
          localStorage.setItem('wkColWManual', JSON.stringify({board:1,done:1,link:1,src:1,del:1}));}catch(e){}
      WK.pickAll=1;WK.pickCat='年度重点工作';
      host.innerHTML=wkRowsHtml();
      wkApplyColW();
      var t5=host.querySelector('table[data-wkcat]');
      var th5=[].slice.call(t5.querySelectorAll('tr:first-child th'));
      var doneTh=th5.filter(function(x){return x.getAttribute('data-fld')==='done';})[0];
      var itW=doneTh?(parseFloat(doneTh.style.width)||0):0;
      ok(itW>0 && itW<=340+1, '⑤ 手动宽度列未被放大（≤记忆值）', {doneW:itW,memory:340});
      // 表格仍不溢出
      var r5=t5.getBoundingClientRect();
      ok(Math.round(r5.width)<=Math.round(t5.parentNode.clientWidth)+1, '⑤ 手动宽度下仍不溢出',
         {tblW:Math.round(r5.width),avail:t5.parentNode.clientWidth});
      // 每周进展列仍有余量
      var pg5=th5.filter(function(x){return x.getAttribute('data-fld')==='done';})[0];
      ok(pg5.getBoundingClientRect().width>60, '⑤ 完成情况列仍有余量', Math.round(pg5.getBoundingClientRect().width));
    }catch(e){ok(false,'⑤ 异常',String(e&&e.stack||e));}

    // ⑥ 列宽记忆迁移：旧 item/progress → 新 done（保留拖拽偏好）
    try{
      try{localStorage.setItem('wkColWGlobal', JSON.stringify({board:300,item:340,progress:210,link:240}));
          localStorage.setItem('wkColWManual', JSON.stringify({board:1,item:1,link:1}));}catch(e){}
      var g6=_wkColWRead(), m6=_wkColWManual();
      ok(g6.done!=null && g6.done===340, '⑥ 全局记忆迁移 item/progress → done（取大）', g6);
      ok(g6.item==null && g6.progress==null, '⑥ 旧键已清理', g6);
      ok(m6.done!=null && m6.item==null, '⑥ 手动标记同步迁移', m6);
    }catch(e){ok(false,'⑥ 异常',String(e&&e.stack||e));}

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
    tmp = os.path.join(OPS, '.shots', 'probe_i86.html')
    os.makedirs(os.path.join(OPS, '.shots'), exist_ok=True)
    open(tmp, 'w', encoding='utf-8').write(page)

    profile = os.path.join(os.environ.get('TEMP', '.'), 'cdp_i86_%d' % PORT)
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
            print('%-4s %s %s' % (mark, it['msg'], '' if it['detail'] is None else ('| ' + json.dumps(it['detail'], ensure_ascii=False))))
        print('---- %d/%d 通过' % (len(res) - fails, len(res)))
        if fails:
            raise SystemExit(1)


asyncio.run(main())
