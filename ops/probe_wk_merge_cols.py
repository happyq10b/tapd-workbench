# -*- coding: utf-8 -*-
"""T-267i87 探针：周报表格列合并
  ① 【主要事项（板块）】列名 + 【完成情况】合并列（事项 + 句号 + 进展）
  ② 句号规则：事项末尾已有句号 → 不重复添加
  ③ 编辑完成情况列 → 整段存入 progress
  ④ 字数统计口径（拼接后长度）+ 超限校验指出行号与超出字数
  ⑤ 必填校验：完成情况/主要事项（板块）必填，事项不再必填
"""
import asyncio, json, os, re, shutil, subprocess, time, urllib.request

PORT = 9431
CHROME = r"C:\Program Files\Google\Chrome\Application\chrome.exe"
BASE = 'http://127.0.0.1:8100'
OPS = os.path.dirname(os.path.abspath(__file__))

JS = r'''
(()=>{
  var out=[];
  function ok(c,m,d){out.push({ok:!!c,msg:m,detail:d===undefined?null:d});}
  try{
    if(typeof WK_CATS==='undefined'||!WK_CATS||!WK_CATS.length) WK_CATS=['年度重点工作'];  // 真实脚本已定义 5 类
    if(typeof WK_ROLES==='undefined'||!WK_ROLES) WK_ROLES={member:'组员',group_leader:'组长'};
    if(typeof WK_ST==='undefined'||!WK_ST) WK_ST={draft:['未提交',0],rejected:['打回',1],submitted:['已提交',2],reviewed:['已审核',3],archived:['已归档',4]};
  }catch(e){}
  try{
    var host=document.getElementById('wkRows');
    var chain=host; while(chain&&chain!==document.body){chain.style.display='';chain=chain.parentElement;}
    host.style.display='block';host.style.width='1100px';

    // ① 拼接规则
    try{
      ok(_wkDoneText({item:'业务部门成本动因分析',progress:'完成动因模型初版。'})==='业务部门成本动因分析。完成动因模型初版。',
         '① 事项+句号+进展 拼接', _wkDoneText({item:'业务部门成本动因分析',progress:'完成动因模型初版。'}));
      ok(_wkDoneText({item:'测试事项。',progress:'已完成。'})==='测试事项。已完成。',
         '① 事项末尾已有句号 → 不重复添加', _wkDoneText({item:'测试事项。',progress:'已完成。'}));
      ok(_wkDoneText({item:'无进展事项',progress:''})==='无进展事项',
         '① 进展为空 → 只显示事项', _wkDoneText({item:'无进展事项',progress:''}));
      ok(_wkDoneText({item:'',progress:'仅进展内容。'})==='仅进展内容。',
         '① 事项为空 → 只显示进展', _wkDoneText({item:'',progress:'仅进展内容。'}));
      ok(_wkDoneText({item:'事项',progress:'进展'})==='事项。进展',
         '① 无换行插入（直接拼接）', _wkDoneText({item:'事项',progress:'进展'}));
    }catch(e){ok(false,'① 拼接异常',String(e&&e.stack||e));}

    // ② 列名与列结构
    try{
      WK.rows=[{category:'年度重点工作',board:'年度重点工作板块',item:'测试事项',progress:'测试进展内容',src_card:'',src_name:'',_grp:'m'}];
      WK.srcFilter=[];WK.fold={};WK.pickCat='';WK.pickSel=[];WK.pickAll=0;   /* T-267i94：复位全局勾选态 */
      var h=wkRowsHtml();
      host.innerHTML=h;                // 写回 DOM 才能量到真实渲染的列
      ok(h.indexOf('主要事项（板块）')>=0, '② 列名【主要事项（板块）】');
      ok(h.indexOf('>完成情况<')>=0, '② 列名【完成情况】');
      ok(h.indexOf('>事项<')<0, '② 原【事项】列名已移除');
      ok(h.indexOf('>每周进展<')<0, '② 原【每周进展】列名已移除');
      ok(h.indexOf('data-fld="done"')>=0, '② 完成情况列 data-fld=done');
      // 行内完成情况单元格内容 = 拼接结果
      ok(h.indexOf('测试事项。测试进展内容')>=0, '② 单元格内容为拼接文本', h.slice(h.indexOf('测试事项')-40,h.indexOf('测试事项')+60));
      // 列数：勾选列 + 主要事项 + 完成情况 + 链接 + 来源 + 删除 = 6
      var t2=host.querySelector('table[data-wkcat]');
      var ths=t2?t2.querySelectorAll('tr:first-child th'):[];
      ok(ths.length===5, '② 非勾选态 5 列', ths.length);
    }catch(e){ok(false,'② 异常',String(e&&e.stack||e));}

    // ③ 编辑完成情况列 → 整段存入 progress
    try{
      WK.rows=[{category:'年度重点工作',board:'B',item:'原事项',progress:'原进展',src_card:'',src_name:'',_grp:'m'}];
      wkSetDone(0,'新完成情况全文');
      ok(WK.rows[0].progress==='新完成情况全文', '③ 编辑后 progress=整段文本', WK.rows[0].progress);
      ok(WK.rows[0].item==='', '③ 编辑后 item 已清空（原标题含在整段正文里，不再重复拼接）', WK.rows[0].item);
      // 重新渲染 → 显示 = item + 句号 + 新 progress
      var h3=wkRowsHtml();
      ok(h3.indexOf('新完成情况全文')>=0 && h3.indexOf('原事项。新完成情况全文')<0, '③ 重渲染显示用户输入原文（标题不重复）');
    }catch(e){ok(false,'③ 异常',String(e&&e.stack||e));}

    // ④ 字数统计与超限校验（按拼接后口径）
    try{
      var long=('x'.repeat(9000));
      WK.rows=[{category:'年度重点工作',board:'B',item:'事项标题',progress:long,src_card:'',src_name:'',_grp:'m'}];
      var h4=wkRowsHtml();
      ok(h4.indexOf('9004/')>=0 || h4.indexOf('/9000')>=0, '④ 字数统计按拼接后长度', h4.match(/\d+\/\d+/g));
      var bad=_wkCheckLen();
      ok(bad.length===1, '④ 超限被识别', bad);
      ok(bad[0]&&bad[0].indexOf('第 1 行')>=0 && bad[0].indexOf('完成情况')>=0 && bad[0].indexOf('超出')>=0,
         '④ 指出行号+字段+超出字数', bad[0]);
      // 正常内容不拦
      WK.rows=[{category:'年度重点工作',board:'B',item:'事项',progress:'正常进展',src_card:'',src_name:'',_grp:'m'}];
      ok(_wkCheckLen().length===0, '④ 正常内容不拦截');
    }catch(e){ok(false,'④ 异常',String(e&&e.stack||e));}

    // ⑤ 必填校验：完成情况/主要事项（板块）必填，事项不必填
    try{
      WK.rows=[{category:'年度重点工作',board:'B',item:'',progress:'有完成情况',src_card:'',src_name:'',_grp:'m'}];
      ok(_wkValidateRows()==='', '⑤ 事项为空可通过（不再必填）', _wkValidateRows());
      WK.rows=[{category:'年度重点工作',board:'',item:'x',progress:'有完成情况',src_card:'',src_name:'',_grp:'m'}];
      ok(_wkValidateRows().indexOf('主要事项（板块）')>=0, '⑤ 主要事项（板块）必填', _wkValidateRows());
      WK.rows=[{category:'年度重点工作',board:'B',item:'x',progress:'',src_card:'',src_name:'',_grp:'m'}];
      ok(_wkValidateRows().indexOf('完成情况')>=0, '⑤ 完成情况必填', _wkValidateRows());
    }catch(e){ok(false,'⑤ 异常',String(e&&e.stack||e));}

    // ⑥ 勾选态列结构（多一列勾选列）+ 合并功能仍可用
    try{
      WK.rows=[
        {category:'年度重点工作',board:'板块A',item:'事项A',progress:'进展A',src_card:'c1',src_name:'甲',_grp:'p1'},
        {category:'年度重点工作',board:'板块B',item:'事项B',progress:'进展B',src_card:'c2',src_name:'乙',_grp:'a1'}
      ];
      WK.pickAll=1;WK.pickCat='';WK.pickSel=[];   /* T-267i94：全局勾选态 */
      var h6=wkRowsHtml();
      host.innerHTML=h6;              // 写回 DOM 才能量到真实渲染的列
      // 勾选态的表是【年度重点工作】那张（data-wkcat=类别名）
      var t6=null;
      [].slice.call(host.querySelectorAll('table[data-wkcat]')).forEach(function(t){
        if((t.getAttribute('data-wkcat')||'')==='年度重点工作')t6=t;
      });
      var ths6=t6?t6.querySelectorAll('tr:first-child th'):[];
      out.push({ok:true,msg:'⑥诊断',detail:{pickCat:WK.pickCat,cats:WK_CATS,
        tblCats:[].slice.call(host.querySelectorAll('table[data-wkcat]')).map(function(t){return t.getAttribute('data-wkcat');}),
        rowCat:WK.rows[0].category, n:ths6.length}});
      ok(ths6.length===6, '⑥ 勾选态 6 列（多勾选列）', {n:ths6.length,flds:[].slice.call(ths6).map(function(x){return x.getAttribute('data-fld')||'pick';})});
      // 合并 → 完成情况逐行换行拼接
      WK.pickSel=[WK.rows[0],WK.rows[1]];   /* T-267i93：数组保序 */
      wkMergeRows('年度重点工作');   /* T-267i94：合并按类别 */
      var m=WK.rows.filter(function(r){return r._grp==='mg';})[0]||WK.rows[0];
      /* T-267i90：合并行 progress 存各行**完整正文**换行拼接、item 清空 */
      ok(m.item==='', '⑥ 合并后事项字段已清空（原标题含在正文里）', JSON.stringify(m.item));
      ok(m.progress==='1. 事项A。进展A\n2. 事项B。进展B', '⑥ 合并后完成情况按行存完整正文（带序号）', JSON.stringify(m.progress));
      ok(WK.rows.length===1, '⑥ 合并为 1 行', WK.rows.length);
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
    tmp = os.path.join(OPS, '.shots', 'probe_i87.html')
    os.makedirs(os.path.join(OPS, '.shots'), exist_ok=True)
    open(tmp, 'w', encoding='utf-8').write(page)

    profile = os.path.join(os.environ.get('TEMP', '.'), 'cdp_i87_%d' % PORT)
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
