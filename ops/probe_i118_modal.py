# -*- coding: utf-8 -*-
"""T-267i118 探针：架构弹窗改造（看板自适应 / 展开收起 / 长按编辑）。

用户要求（2026-12-04）：
  ② 看板空间不足时先降字号、再收展；不严格限定 2 个；「…」可展开/收起；
     **修复展开后无法收起**。
  ③ 行末新增编辑按钮：**长按**进入编辑，单击只预览。

断言：
  ① 宽度充足 → 4 个看板全部显示、无「…」、字号 12
  ② 宽度不足 → 出现「…」且显示数量减少（≤3），字号下降（<12）
  ③ 极窄 → 至少显示 1 个 + 「…」（不出现空列）
  ④ orgBrdToggle 两次 → Set 状态 开→关，且**只走 renderWgList（不重拉接口）**
  ⑤ 展开态 HTML 含「收起」，折叠态含「…」
  ⑥ 长按 550ms → 进入编辑（editWg 调用 1 次）
  ⑦ 短按松开 → 不进入编辑
  ⑧ 单击（未长按）→ 只预览（selectOrgNode 1 次）
  ⑨ 长按后随之而来的 click → 不再触发预览
"""
import asyncio, json, os, re, shutil, subprocess, time, urllib.request

PORT = 9457
CHROME = r"C:\Program Files\Google\Chrome\Application\chrome.exe"
BASE = 'http://127.0.0.1:8100'
OPS = os.path.dirname(os.path.abspath(__file__))

JS = r'''
(async ()=>{
  var out=[];
  function ok(c,m,d){out.push({ok:!!c,msg:m,detail:d===undefined?null:d});}
  var sleep=function(ms){return new Promise(function(r){setTimeout(r,ms);});};
  try{
    if(typeof ME==='undefined'||!ME) ME={username:'probe',display_name:'探针',is_super:true};
    window.WG_BOARDS=[
      {board_id:'B1',board_name:'资产工作事项'},
      {board_id:'B2',board_name:'成本工作事项'},
      {board_id:'B3',board_name:'税务工作事项'},
      {board_id:'B4',board_name:'收入工作事项'}
    ];
    window.ORG_BRD_OPEN=new Set();

    /* 宿主：真实的 #wgList（探针页已存在或被 patch 补齐） */
    var box=document.getElementById('wgList');
    if(!box){box=document.createElement('div');box.id='wgList';document.body.appendChild(box);}
    box.style.cssText='width:1000px;padding:0;margin:0';
    box.style.width='1000px';

    function mount(width){
      box.style.width=width+'px';
      box.innerHTML='<div class="org-node-row">'
        +'<span class="orgc-title" style="padding-left:0"><span class="orgc-name">核算部</span></span>'
        +'<span class="orgc-leader">王伟娜</span><span class="orgc-cnt">2 人</span>'
        +'<span class="org-brd">'
        +_orgBrdHtml({id:4,node_type:'dept',owned_boards:['B1','B2','B3','B4']})
        +'</span><span class="orgc-ops"></span></div>';
      _orgBrdAutoFit();
      var el=box.querySelector('.org-brd-txt');
      /* T-267i124：省略号在 .org-brd-more（兄弟元素）里，取父容器文本才能看到「…」 */
      var hostEl=box.querySelector('.org-brd');
      var moreEl=hostEl?hostEl.querySelector('.org-brd-more'):null;
      return {el:el,txt:el?el.textContent:'',fs:el?parseFloat(getComputedStyle(el).fontSize):0,
              moreShown:!!moreEl&&getComputedStyle(moreEl).display!=='none'};
    }

    /* ① 宽 → 全显示 */
    var w=mount(1200);
    ok(w.txt.indexOf('资产工作事项')>=0&&w.txt.indexOf('收入工作事项')>=0&&!w.moreShown,
       '① 宽度充足 → 4 个看板全部显示、不显示省略号',{txt:w.txt,more:w.moreShown});

    var _h=box.querySelector('.org-brd'), _t=box.querySelector('.org-brd-txt');
    out.push({ok:true,msg:'诊断：宽度链路',detail:{boxW:box.clientWidth,
      rowW:box.querySelector('.org-node-row').clientWidth,
      brdW:_h?_h.clientWidth:null, scrollW:_t?_t.scrollWidth:null,
      avail:(_h?_h.clientWidth:0)-12}});
    /* ② 略紧 → **先降字号**，数量不减（全部仍显示） */
    var n2a=mount(900);
    ok(n2a.txt.indexOf('…')<0 && n2a.fs<12,
       '② 空间略紧 → 优先**降字号**且 4 个全部显示（不减数量）',{txt:n2a.txt,fs:n2a.fs});
    /* ②b 更窄 → 降到最低字号仍放不下，才**减数量** + 「…」 */
    var n2=mount(780);
    var cntB=n2.txt.split('、').length;
    ok(n2.moreShown,'②b 更窄 → 出现「…」（more 可见）',{txt:n2.txt,more:n2.moreShown});
    ok(cntB<=3,'②c 显示数量减少（≤3 个）',{shown:cntB,txt:n2.txt});

    /* ③ 极窄 → 仍有内容 */
    var n3=mount(700);
    ok(n3.txt.length>2 && n3.txt.indexOf('看板：')===0 && n3.moreShown,
       '③ 极窄仍显示「看板：xxx…」',{txt:n3.txt,more:n3.moreShown});
    ok(n3.fs<=12,'③b 字号不超过 12',{fontSize:n3.fs});

    /* ④ 展开/收起状态切换（走 renderWgList，不重拉接口） */
    var calls={render:0,openModal:0,api:0};
    window.renderWgList=function(){calls.render++;};
    window.openWgModal=function(){calls.openModal++;};
    orgBrdToggle(4);
    ok(ORG_BRD_OPEN.has(4),'④ 第一次点击 → 展开（Set 含该节点）',Array.from(ORG_BRD_OPEN));
    orgBrdToggle(4);
    ok(!ORG_BRD_OPEN.has(4),'④b 第二次点击 → **收起成功**（Set 已移除）',Array.from(ORG_BRD_OPEN));
    ok(calls.render===2 && calls.openModal===0,
       '④c 两次切换只重绘树、未调用 openWgModal（修复「收不起来」的竞态根因）',calls);

    /* ⑤ 展开态/折叠态文案 */
    ORG_BRD_OPEN.add(4);
    var openHtml=_orgBrdHtml({id:4,node_type:'dept',owned_boards:['B1','B2','B3','B4']});
    ORG_BRD_OPEN.delete(4);
    var foldHtml=_orgBrdHtml({id:4,node_type:'dept',owned_boards:['B1','B2','B3','B4']});
    ok(openHtml.indexOf('收起')>=0,'⑤ 展开态提供「收起」',openHtml.slice(-80));
    ok(openHtml.indexOf('…')<0 && foldHtml.indexOf('…')>=0,'⑤b 展开无「…」/折叠有「…」');

    /* ⑥⑦⑧⑨ 长按编辑 */
    var ed={edit:0,sel:0};
    window.editWg=function(){ed.edit++;};
    window.selectOrgNode=function(){ed.sel++;};
    function ev(){return {stopPropagation:function(){}};}

    orgEditPress(ev(),7);
    await sleep(700);
    ok(ed.edit===1,'⑥ 长按 550ms → 进入编辑（editWg 调用 1 次）',ed);

    ed={edit:0,sel:0};
    orgEditPress(ev(),8);
    orgEditRelease();               /* 立刻松开 = 短按 */
    await sleep(700);
    ok(ed.edit===0,'⑦ 短按松开 → 不进入编辑',ed);

    ed={edit:0,sel:0};
    orgEditClick(ev(),9);
    ok(ed.sel===1 && ed.edit===0,'⑧ 单击（未长按）→ 只预览（selectOrgNode 1 次）',ed);

    ed={edit:0,sel:0};
    orgEditPress(ev(),10);
    await sleep(700);               /* 长按触发编辑 */
    orgEditClick(ev(),10);          /* 长按后浏览器仍会派发 click */
    ok(ed.edit===1 && ed.sel===0,'⑨ 长按后随后的 click 不再触发预览',ed);

    box.innerHTML='';
    box.style.width='';
    return out;
  }catch(e){ok(false,'探针异常',String(e&&e.stack||e));return out;}
})()
'''


async def main():
    html = urllib.request.urlopen(BASE + '/', timeout=15).read().decode('utf-8')
    styles = '\n'.join(re.findall(r'<style>([\s\S]*?)</style>', html))
    scripts = '\n'.join(re.findall(r'<script>([\s\S]*?)</script>', html))
    page = ('<!DOCTYPE html><html><head><meta charset="utf-8"><style>' + styles + '</style></head><body>'
            + '<script>' + scripts + '</script><script>' + JS + '</script></body></html>')
    tmp = os.path.join(OPS, '.shots', 'probe_i118.html')
    os.makedirs(os.path.join(OPS, '.shots'), exist_ok=True)
    open(tmp, 'w', encoding='utf-8').write(page)

    profile = os.path.join(os.environ.get('TEMP', '.'), 'cdp_i118_%d' % PORT)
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
        await send('Emulation.setDeviceMetricsOverride', {'width': 1600, 'height': 1000,
                                                          'deviceScaleFactor': 1, 'mobile': False})
        await send('Page.navigate', {'url': 'file:///' + os.path.abspath(tmp).replace('\\', '/')})
        await asyncio.sleep(2.5)
        r = await send('Runtime.evaluate', {'expression': '(async()=>JSON.stringify(await (' + JS + ')))()',
                                            'returnByValue': True, 'awaitPromise': True})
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
