# -*- coding: utf-8 -*-
"""T-267i94 探针：三项界面调整。

① 流程条靠右 + 右侧留白（不贴边、不溢出）
② 【退出编辑】红色加粗
③ 勾选组件收束：编辑头唯一【勾选】入口 → 所有类别展开并进入勾选态；
   【取消】【删除】在编辑头；类别标题只留【合并】；合并仅限同类别。
"""
import asyncio, json, os, re, shutil, subprocess, sys, time, urllib.request

BASE = 'http://127.0.0.1:8100'
OPS = os.path.dirname(os.path.abspath(__file__))
CHROME = r"C:\Program Files\Google\Chrome\Application\chrome.exe"
PORT = 9457

JS = r'''
(()=>{
  var out=[];
  function ok(c,m,d){out.push({ok:!!c,msg:m,detail:d});}
  try{
    if(typeof WK==='undefined'||!WK)WK={rows:[],fold:{},srcFilter:[],week:'2026年第48周',asmSel:{},editRid:0,editStatus:'',pickCat:'',pickSel:[],pickAll:0};
    if(typeof WK_CATS==='undefined'||!WK_CATS||!WK_CATS.length)WK_CATS=['年度重点工作','费用工作事项'];
    var host=document.getElementById('wkRows');
    host.id='wkRows';

    // ② 退出编辑样式（红色加粗）
    var btn=document.createElement('button');
    btn.className='wx-ghost wk-exit-edit';btn.textContent='退出编辑';
    document.body.appendChild(btn);
    var cs=getComputedStyle(btn);
    var col=cs.color.replace(/\s/g,'').toLowerCase();
    var isRed=(col.indexOf('cf1322')>=0||col.indexOf('a8071a')>=0||col.indexOf('ff7875')>=0
      ||/rgb\((\d+),\s*(\d+),\s*(\d+)\)/.test(col)&&(function(m){return +m[1]>=150&&+m[2]<90&&+m[3]<90;})(col.match(/rgb\((\d+),\s*(\d+),\s*(\d+)\)/)));
    ok(isRed,'② 退出编辑文字为红色', cs.color);
    ok(parseInt(cs.fontWeight,10)>=600,'② 退出编辑已加粗', cs.fontWeight);
    btn.remove();

    // ③ 类别标题只保留【合并】（无勾选/取消/删除）
    WK.rows=[{category:'年度重点工作',board:'B1',item:'I1',progress:'P1',src_card:'',src_name:'甲',_grp:'m'},
             {category:'年度重点工作',board:'B2',item:'I2',progress:'P2',src_card:'',src_name:'乙',_grp:'m'},
             {category:'费用工作事项',board:'B3',item:'I3',progress:'P3',src_card:'',src_name:'丙',_grp:'m'}];
    WK.fold={'费用工作事项':true};       // 预置：第二个类别折叠
    WK.pickAll=0;WK.pickCat='';WK.pickSel=[];
    var nCat=(window.WK_CATS||[]).length;
    /* T-267i96：【合并】默认不显示，仅勾选态出现 → 非勾选态类别标题无按钮 */
    var h0=wkRowsHtml();
    ok((h0.match(/wk-catbtns/g)||[]).length===0,'③ 非勾选态类别标题无按钮区（T-267i96）',
       (h0.match(/wk-catbtns/g)||[]).length);
    /* 进入勾选态 → 每类别一个【合并】（样式与【勾选】一致） */
    WK.pickAll=1;WK.pickCat='';WK.pickSel=[];
    var h=wkRowsHtml();
    var catBtns=(h.match(/class="wk-btn wk-catbtn/g)||[]).length;    // 旧类名（应已废弃）
    var mergeBtns=(h.match(/class="wk-btn" onclick="event.stopPropagation\(\);wkMergeRows/g)||[]).length;
    ok(mergeBtns===nCat,'③ 勾选态每类别各一个【合并】按钮',{cats:nCat,btns:mergeBtns});
    ok(catBtns===0,'③ 类别标题按钮统一用 .wk-btn（无旧 .wk-catbtn 样式）',{cats:nCat,btns:catBtns});
    /* 取消/删除在编辑头，类别标题区域不应有（只取第一个类别标题段） */
    var mSeg=h.match(/wk-catbtns[\s\S]*?<\/span>/);
    var seg=mSeg?mSeg[0]:'';
    ok(seg.indexOf('>取消<')<0 && seg.indexOf('>删除<')<0 && seg.indexOf('>勾选<')<0,
       '③ 类别标题只有合并按钮（无勾选/取消/删除）', seg.slice(0,160));
    ok(h.indexOf('>勾选<')<0,
       '③ 类别标题内无【勾选】按钮');

    // ③ 进入勾选态 → 所有类别展开 + 全部可勾选
    wkPickEnter();
    ok(WK.pickAll===1,'③ 进入勾选态（全局）', WK.pickAll);
    ok(Object.keys(WK.fold).length===0 || !WK.fold['费用工作事项'],'③ 所有类别自动展开', WK.fold);
    var h2=wkRowsHtml();
    var pickTh=(h2.match(/wk-pick-th/g)||[]).length;
    var pickTd=(h2.match(/<td class="wk-pick-td">/g)||[]).length;
    ok(pickTh===nCat,'③ 每个类别都出现勾选列（%d 类别）',{cats:nCat,ths:pickTh});
    ok(pickTd===2,'③ 该类别 2 行都可勾选', pickTd);
    var bar=document.getElementById('wkPickBar');
    if(bar){
      var bt=bar.innerHTML;
      ok(bt.indexOf('>取消<')>=0 && bt.indexOf('>删除<')>=0,'③ 编辑头显示【取消】【删除】', bt);
    }else ok(false,'③ 未找到编辑头勾选槽 #wkPickBar');

    // ③ 跨类别合并被拦截（勾选 A类2条 + B类1条，在 A类点合并 → 只合并 A 的 2 条）
    WK.rows=[{category:'年度重点工作',board:'B1',item:'I1',progress:'P1',src_card:'',src_name:'甲',_grp:'m'},
             {category:'年度重点工作',board:'B2',item:'I2',progress:'P2',src_card:'',src_name:'乙',_grp:'m'},
             {category:'费用工作事项',board:'B3',item:'I3',progress:'P3',src_card:'',src_name:'丙',_grp:'m'}];
    WK.pickAll=1;WK.pickCat='';WK.pickSel=[];
    wkPickToggle(0,true);wkPickToggle(1,true);wkPickToggle(2,true);   // 跨类别勾 3 条
    wkMergeRows('年度重点工作');                                      // 在 A 类点合并
    var mg=WK.rows.filter(function(r){return r._grp==='mg';})[0];
    ok(!!mg && mg.board==='B1\nB2','③ 跨类别勾选时合并仅取同类别（B1/B2，不含 B3）', mg?mg.board:null);
    ok(!!mg && String(mg.progress).indexOf('I3')<0,'③ 其他类别的行未参与合并', mg?mg.progress:null);

    // ③ 合并按钮带类别参数
    var h3=wkRowsHtml();
    ok(h3.indexOf('wkMergeRows(')>=0 && /wkMergeRows\('[^']+'\)/.test(h3),'③ 合并按钮传入类别参数',
       (h3.match(/wkMergeRows\([^)]*\)/)||[])[0]);
  }catch(e){ok(false,'异常',String(e&&e.stack||e));}
  return out;
})()
'''

JS2 = r'''
(function(){
  var out=[];
  function ok(c,m,d){out.push({ok:!!c,msg:m,detail:d});}
  try{
    // ① 流程条靠右 + 右侧留白（真实 CSS 测量）
    var host=document.getElementById('wkTopFlow');
    if(!host){ok(false,'未找到 #wkTopFlow');return out;}
    var top=host.closest('.wk-top');
    if(!top){ok(false,'未找到顶栏 .wk-top');return out;}
    /* ① 布局在真实页面量测（probe_t92e_flowfit.py）；此处只验 CSS 约束已落地 */
    var padR=parseFloat(getComputedStyle(top).paddingRight)||0;
    var padT=parseFloat(getComputedStyle(top).paddingTop)||0;
    var mr=parseFloat(getComputedStyle(host).marginRight)||0;
    ok(padR>=12,'① 顶栏右侧内边距 ≥12px', padR);
    ok(padT>=6,'① 顶栏上下内边距 ≥6px（不贴上下边缘）', padT);
    ok(mr>=12,'① 流程条右侧外边距 ≥12px（不贴边）', mr);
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
    tmp = os.path.join(OPS, '.shots', 'probe_i94.html')
    os.makedirs(os.path.join(OPS, '.shots'), exist_ok=True)
    open(tmp, 'w', encoding='utf-8').write(page)

    prof = os.path.join(os.environ.get('TEMP', '.'), 'cdp_i94%d' % PORT)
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
        await send('Emulation.setDeviceMetricsOverride',
                   {'width': 1500, 'height': 900, 'deviceScaleFactor': 1, 'mobile': False})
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
