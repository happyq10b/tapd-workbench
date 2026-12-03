# -*- coding: utf-8 -*-
"""T-267i96 探针：勾选与合并交互升级（三项）。

① 【合并】按钮默认不显示，仅勾选态出现；样式与【勾选】一致（.wk-btn 白底描边）
② 被勾选的项按**实际勾选顺序**显示数字序号徽标
③ 已合并（带序号）的项再次追加勾选 → 清除原序号 → 按新勾选顺序统一重编号；
   序号与合并按钮状态在追加/取消勾选后保持一致

用真实页面脚本 + file:// 夹具（与 probe_i95_align 同款，真实 CSS/JS）。
"""
import asyncio, json, os, re, shutil, subprocess, time, urllib.request

PORT = 9445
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
    if(typeof ME==='undefined'||!ME) ME={username:'probe',display_name:'探针',is_super:false};
    if(typeof bcMemberName==='undefined') window.bcMemberName=function(){return '探针';};
  }catch(e){}

  function mkRows(){
    return [
      {category:'年度重点工作',board:'板块甲',item:'事项甲',progress:'进展甲',src_card:'c1',src_name:'甲',_grp:'m'},
      {category:'年度重点工作',board:'板块乙',item:'事项乙',progress:'进展乙',src_card:'c2',src_name:'乙',_grp:'m'},
      {category:'年度重点工作',board:'板块丙',item:'事项丙',progress:'进展丙',src_card:'c3',src_name:'丙',_grp:'m'}
    ];
  }
  function setup(){
    var host=document.getElementById('wkRows');
    var chain=host;
    while(chain&&chain!==document.body){chain.style.display='';chain=chain.parentElement;}
    host.style.width='1200px';host.style.display='block';
    WK.rows=mkRows();WK.srcFilter=[];WK.fold={};WK.pickCat='';WK.pickSel=[];WK.pickAll=0;
    return host;
  }
  function countMergeBtns(h){return (h.match(/wkMergeRows/g)||[]).length;}
  function pickNos(h){return Array.from(h.matchAll(/wk-pick-no[^>]*>(\d+)</g)).map(function(m){return +m[1];});}

  try{
    var host=setup();

    /* ① 非勾选态：类别标题**无【合并】按钮** */
    host.innerHTML=wkRowsHtml();
    var h0=wkRowsHtml();
    ok(countMergeBtns(h0)===0,'① 非勾选态不显示【合并】按钮', {n:countMergeBtns(h0)});

    /* ①b 勾选态：【合并】按钮出现，且样式与【勾选】一致（同为 .wk-btn） */
    WK.pickAll=1;WK.pickCat='';WK.pickSel=[];
    host.innerHTML=wkRowsHtml();
    var h1=wkRowsHtml();
    var nCat=(window.WK_CATS||[]).length;
    ok(countMergeBtns(h1)===nCat,'①b 勾选态每个类别显示【合并】按钮（%d 类别）',{cats:nCat,btns:countMergeBtns(h1)});
    ok(h1.indexOf('class="wk-btn" onclick="event.stopPropagation();wkMergeRows')>=0,
       '①c 【合并】按钮样式与【勾选】一致（.wk-btn 白底描边）',
       h1.indexOf('class="wk-btn" onclick="event.stopPropagation();wkMergeRows')>=0?'已用 .wk-btn':'未找到');
    ok(h1.indexOf('class="wk-btn wk-catbtn')<0 && h1.indexOf('wk-catbtn p')<0,
       '①d 旧 .wk-catbtn 类名不再出现在按钮上（不特立独行）',
       h1.indexOf('wk-catbtn')>=0?'仍存在':'已清除');

    /* ② 勾选后显示序号徽标，按勾选顺序 */
    WK.pickAll=1;WK.pickCat='';WK.pickSel=[];
    wkPickToggle(0,true);            // 先勾第 1 行
    wkPickToggle(2,true);            // 再勾第 3 行
    var nos=pickNos(wkRowsHtml());
    ok(nos.length===2 && nos[0]===1 && nos[1]===2,
       '② 勾选项按勾选顺序显示序号徽标', nos);
    ok(_wkPickOrder(WK.rows[0])===1 && _wkPickOrder(WK.rows[2])===2,
       '②b _wkPickOrder 反映实际勾选先后', {_wkPickOrder:[_wkPickOrder(WK.rows[0]),_wkPickOrder(WK.rows[2])]});

    /* ③ 合并 → 生成带序号的合并行 */
    WK.pickAll=1;WK.pickCat='';WK.pickSel=[];
    wkPickToggle(0,true);wkPickToggle(2,true);
    wkMergeRows('年度重点工作');
    var mg=WK.rows.filter(function(r){return r._grp==='mg';})[0];
    ok(!!mg,'③ 合并产生合并行', !!mg);
    ok(mg && mg.progress.indexOf('1. ')>=0 && mg.progress.indexOf('2. ')>=0,
       '③b 合并行按勾选顺序编号【1. 】【2. 】', mg?mg.progress:null);
    ok(mg && mg.progress.indexOf('事项甲')>=0 && mg.progress.indexOf('进展甲')>=0,
       '③b2 合并行保留事项标题与进展正文', mg?mg.progress:null);
    ok(mg && mg.progress.indexOf('1. 1.')<0 && mg.progress.indexOf('2. 2.')<0,
       '③c 无序号叠加', mg?mg.progress:null);

    /* ③d 追加勾选已合并的行 → 清除原序号 + 统一重编号 */
    WK.pickAll=1;WK.pickCat='';WK.pickSel=[];
    wkPickToggle(0,true);wkPickToggle(2,true);     // 勾两个普通行
    wkMergeRows('年度重点工作');
    mg=WK.rows.filter(function(r){return r._grp==='mg';})[0];
    var before=mg?mg.progress:'';
    /* 现在追加勾选第 3 行（原第 1 行，未被合并）→ 合并体 + 新增项 */
    var other=WK.rows.filter(function(r){return r._grp!=='mg';})[0];
    ok(!!other,'③d 存在未合并的其他行', !!other);
    wkPickToggle(WK.rows.indexOf(other),true);
    var after=mg?mg.progress:'';
    ok(after.indexOf('1. 1.')<0 && after.indexOf('2. 2.')<0 && after.indexOf('3. 3.')<0,
       '③e 追加勾选后清除原有序号（无叠加）', {before:before,after:after});
    /* ③e2 关键：追加勾选**必须真正触发重编号**——
       构造「合并体(2行) + 新增行」场景：合并体序号应重排、且新增行在最终合并时续号 */
    /* ③f 序号应**按实际勾选顺序**连续。
       语义：序号空间只由「已合并体的正文行」占用（普通行正文里没有序号，
             它在合并那一刻才被编号）→ 合并体 2 行占 1、2。 */
    var seqs=[];
    String(after).split('\n').forEach(function(l){var m=l.match(/^(\d+)\.\s/);if(m)seqs.push(+m[1]);});
    var mgLines=0;
    WK.pickSel.forEach(function(r){
      if(r._grp==='mg')mgLines+=_wkBodyLines(r).length;
    });
    var expect=[];for(var q=1;q<=mgLines;q++)expect.push(q);
    ok(JSON.stringify(seqs)===JSON.stringify(expect),
       '③f 重新编号后序号按勾选顺序连续（无空洞）', {seqs:seqs,expect:expect});
    /* ③f2 合并体排在**前面**时，其内部序号应从 1 开始连续 */
    WK.pickAll=1;WK.pickCat='';WK.pickSel=[];
    var mgA=WK.rows.filter(function(r){return r._grp==='mg';})[0];
    var restA=WK.rows.filter(function(r){return r._grp!=='mg';})[0];
    wkPickToggle(WK.rows.indexOf(mgA),true);      // 先勾合并体
    wkPickToggle(WK.rows.indexOf(restA),true);     // 再勾新行
    var sa=[],st=mgA?mgA.progress:'';
    String(st).split('\n').forEach(function(l){var m=l.match(/^(\d+)\.\s/);if(m)sa.push(+m[1]);});
    ok(sa.length===2 && sa[0]===1 && sa[1]===2,
       '③f2 合并体在前时其内部序号为 1、2（新增项续 3）', {mg:st});

    /* ③e2 端到端：合并体(2行) + 追加勾选新行 → 合并后序号连续 1、2、3 */
    WK.pickAll=1;WK.pickCat='';WK.pickSel=[];
    WK.rows=mkRows();
    wkPickToggle(0,true);wkPickToggle(1,true);     // 勾 2 个普通行
    wkMergeRows('年度重点工作');                   // → 合并体（2 行，序号 1、2）
    var mg2=WK.rows.filter(function(r){return r._grp==='mg';})[0];
    var pre=mg2?mg2.progress:'';
    ok(pre.indexOf('1. ')>=0 && pre.indexOf('2. ')>=0,'③e2 合并体初始序号为 1、2',pre);
    /* 追加勾选一个新行（在合并体之后）→ 合并体序号不变（它仍占 1、2），
       但**新行加入序列** → 再合并时新行应拿到序号 3 */
    WK.pickAll=1;WK.pickCat='';WK.pickSel=[];
    var mgRow=WK.rows.filter(function(r){return r._grp==='mg';})[0];
    var newRow=WK.rows.filter(function(r){return r._grp!=='mg';})[0];
    wkPickToggle(WK.rows.indexOf(mgRow),true);     // 先勾合并体
    wkPickToggle(WK.rows.indexOf(newRow),true);    // 再勾新行
    var mid=mgRow?mgRow.progress:'';
    ok(mid.indexOf('1. ')>=0 && mid.indexOf('2. ')>=0 && mid.indexOf('3. ')<0,
       '③e3 合并体在前时序号保持 1、2（新增项续 3）',mid);
    /* 最终合并 → 三行连续 1、2、3 */
    wkMergeRows('年度重点工作');
    var fin=WK.rows.filter(function(r){return r._grp==='mg';})[0];
    var fs=[];
    String(fin?fin.progress:'').split('\n').forEach(function(l){var m=l.match(/^(\d+)\.\s/);if(m)fs.push(+m[1]);});
    ok(JSON.stringify(fs)==='[1,2,3]','③e4 合并后序号连续 1、2、3（含新增项）',
       {progress:fin?fin.progress:null,seqs:fs});

    /* ③g 取消勾选 → 剩余项序号重排（不留空洞）
       场景自建（不依赖前面的行索引）：合并 2 行 → 合并体(2行) + 1 个普通行 */
    WK.pickAll=1;WK.pickCat='';WK.pickSel=[];
    WK.rows=mkRows();
    wkPickToggle(0,true);wkPickToggle(1,true);
    wkMergeRows('年度重点工作');
    WK.pickAll=1;WK.pickCat='';WK.pickSel=[];
    var mgX=WK.rows.filter(function(r){return r._grp==='mg';})[0];
    var restX=WK.rows.filter(function(r){return r._grp!=='mg';})[0];
    wkPickToggle(WK.rows.indexOf(mgX),true);       // 勾合并体
    wkPickToggle(WK.rows.indexOf(restX),true);      // 勾普通行
    var s1=mgX?mgX.progress:'';
    wkPickToggle(WK.rows.indexOf(restX),false);     // 取消普通行
    var s2=mgX?mgX.progress:'';
    /* 关键回归：普通行正文**不得**被写入序号（序号只在合并那一刻生成） */
    ok(restX && restX.progress.indexOf('1. ')<0,
       '③g 普通行正文不被序号污染', {rest:restX?restX.progress:null});
    /* 已合并行取消勾选后（此时序列里只剩它）→ 序号重排为 1..N */
    ok(mgX && mgX.progress.split('\n').every(function(l){return /^[12]\.\s/.test(l);}),
       '③g2 已合并行取消勾选后序号重排为 1..N', mgX?mgX.progress:null);

    /* ③h 合并行与普通行混合勾选时，序号互不干扰 */
    WK.pickAll=1;WK.pickCat='';WK.pickSel=[];
    WK.rows=mkRows();
    wkPickToggle(0,true);wkPickToggle(1,true);
    wkMergeRows('年度重点工作');
    WK.pickAll=1;WK.pickCat='';WK.pickSel=[];
    var mg2=WK.rows.filter(function(r){return r._grp==='mg';})[0];
    var rest=WK.rows.filter(function(r){return r._grp!=='mg';})[0];
    wkPickToggle(WK.rows.indexOf(mg2),true);
    wkPickToggle(WK.rows.indexOf(rest),true);
    var mgs=mg2?mg2.progress:'';
    var rs=rest?rest.progress:'';
    ok(mgs.indexOf('1. 1.')<0 && rs.indexOf('2. 2.')<0,
       '③i 合并行与普通行各自编号清晰、无叠加', {mg:mgs,rest:rs});

    /* ③j 合并按钮状态：退出勾选态后【合并】消失 */
    WK.pickAll=0;WK.pickCat='';WK.pickSel=[];
    host.innerHTML=wkRowsHtml();
    ok(countMergeBtns(wkRowsHtml())===0,'③j 退出勾选态后【合并】按钮消失',{n:countMergeBtns(wkRowsHtml())});
    /* ③k T-267i103：真实勾选调用（checkbox onchange → wkPickToggle）后，
       序号徽标必须出现在 **DOM** 里 —— 原实现只改数据不重绘，
       故勾选后徽标永远不出现（用户 2026-12-03 报障）。 */
    WK.pickAll=1;WK.pickCat='';WK.pickSel=[];
    host.innerHTML=wkRowsHtml();
    var _n0=host.querySelectorAll('.wk-pick-no').length;
    wkPickToggle(1,true);
    var _n1=host.querySelectorAll('.wk-pick-no').length;
    ok(_n0===0 && _n1===1,'③k 勾选后 DOM 中出现序号徽标（重绘生效）',{before:_n0,after:_n1});
    wkPickToggle(0,true);
    var _n2=host.querySelectorAll('.wk-pick-no').length;
    ok(_n2===2,'③k2 连续勾选第二个 → DOM 徽标数=2',{n:_n2});
    wkPickToggle(1,false);
    var _txt=[].slice.call(host.querySelectorAll('.wk-pick-no')).map(function(x){return x.textContent;}).join(',');
    ok(_txt==='1','③k3 取消第一个后剩余徽标重排为 1',{badges:_txt});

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
    tmp = os.path.join(OPS, '.shots', 'probe_i96.html')
    os.makedirs(os.path.join(OPS, '.shots'), exist_ok=True)
    open(tmp, 'w', encoding='utf-8').write(page)

    profile = os.path.join(os.environ.get('TEMP', '.'), 'cdp_i96_%d' % PORT)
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
