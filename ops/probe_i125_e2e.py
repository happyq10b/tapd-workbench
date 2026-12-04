# -*- coding: utf-8 -*-
"""T-267i125 端到端盘查：架构管理里【编辑】按钮与「…」的真实行为。

用户报（2026-12-04）：点编辑按钮没进入编辑状态；点「…」没有展开。
本探针走**真实页面 + 真实接口 + 真实登录态**（tk cookie），不 stub：
  ① 打开架构管理，检查 .org-edit-btn / .org-brd-more 的 onclick 是否真的绑定
  ② 点「…」→ ORG_BRD_OPEN 是否变化、DOM 是否重渲染为展开态
  ③ 长按【编辑】→ 标题变「编辑：xxx」、WG_EDIT_ID 是否设置
  ④ 单击【编辑】→ 只预览（不进编辑）
"""
import asyncio, json, os, sys, time, urllib.request

PORT = 9465
CHROME = r"C:\Program Files\Google\Chrome\Application\chrome.exe"
BASE = 'http://127.0.0.1:8100'
OPS = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(os.path.dirname(OPS), 'src'))
os.environ.setdefault('APP_SECRET', 'local-dev-secret-not-for-production')
from app.app import make_token  # noqa: E402

JS = r'''
(async ()=>{
  var out=[];
  function ok(c,m,d){out.push({ok:!!c,msg:m,detail:d===undefined?null:d});}
  var sleep=function(ms){return new Promise(function(r){setTimeout(r,ms);});};
  try{
    ok(typeof TOKEN!=='undefined'&&!!TOKEN,'⓪ 登录态已就绪（TOKEN 非空）',{hasToken:!!(typeof TOKEN!=='undefined'&&TOKEN)});
    ok(typeof ME!=='undefined'&&!!ME&&!!ME.username,'⓪b /api/me 已加载',{me:ME&&ME.username});

    /* 打开架构管理（真实接口） */
    await openWgModal();
    await sleep(400);
    var modal=document.getElementById('wgModal');
    ok(!!modal&&getComputedStyle(modal).display!=='none','① 架构管理弹窗已打开',
       {display:modal?getComputedStyle(modal).display:null});
    var rows=document.querySelectorAll('#wgList .org-node-row');
    ok(rows.length>0,'①b 树已渲染',{rows:rows.length});

    /* ② 编辑按钮属性 */
    var ebs=[].slice.call(document.querySelectorAll('#wgList .org-edit-btn'));
    ok(ebs.length>0,'② 行末【编辑】按钮存在',{n:ebs.length});
    var eb=ebs[0];
    ok(eb&&eb.getAttribute('onclick')&&eb.getAttribute('onclick').indexOf('orgEditClick')>=0,
       '②b 【编辑】按钮已绑定 onclick(orgEditClick)',{onclick:eb?eb.getAttribute('onclick'):null});
    ok(eb&&!eb.getAttribute('onmousedown'),
       '②c 已移除长按逻辑（单击即编辑，不再需要 onmousedown）',{mousedown:eb?eb.getAttribute('onmousedown'):null});

    /* ②d 区块高度（T-267i127）：岗位与任职不加内部滚动；看板绑定高度翻倍 */
    var rb=document.getElementById('g_roles_box'), nb=document.getElementById('g_new_boards');
    var csRb=rb?getComputedStyle(rb):null, csNb=nb?getComputedStyle(nb):null;
    ok(csRb&&csRb.maxHeight==='none','②d 岗位与任职**无**内部最大高度（不出现内部滚动条）',
       {maxHeight:csRb?csRb.maxHeight:null});
    ok(csRb&&(csRb.overflowY==='visible'),'②e 岗位与任职 overflow 为 visible（随外层滚动）',
       {overflowY:csRb?csRb.overflowY:null});
    ok(csNb&&csNb.maxHeight==='240px','②f 看板绑定高度 240px（原 120 翻倍）',
       {maxHeight:csNb?csNb.maxHeight:null});

    /* ③ 点【编辑】→ 进入编辑（单击即生效） */
    var nid=parseInt(eb.closest('.org-node-row').getAttribute('data-org-id'),10);
    ok(!isNaN(nid),'③ 取到节点 id',{nid:nid});
    var before=document.getElementById('g_form_title').textContent;
    eb.dispatchEvent(new MouseEvent('click',{bubbles:true}));
    await sleep(300);
    var after=document.getElementById('g_form_title').textContent;
    ok(after.indexOf('编辑：')===0,'③b 点【编辑】→ 进入编辑态',{before:before,after:after});
    ok(WG_EDIT_ID===nid,'③c WG_EDIT_ID 已设置',{editId:WG_EDIT_ID,nid:nid});

    /* ④ 点行本身 → 只预览（不进编辑） */
    WG_EDIT_ID=0;
    var rowEl=ebs.length>1?ebs[1].closest('.org-node-row'):null;
    var nid2=rowEl?parseInt(rowEl.getAttribute('data-org-id'),10):0;
    document.getElementById('g_form_title').textContent='';
    if(rowEl)rowEl.dispatchEvent(new MouseEvent('click',{bubbles:true}));
    await sleep(300);
    var t2=document.getElementById('g_form_title').textContent;
    ok(t2.indexOf('预览：')===0,'④ 点行本身 → 只预览',{title:t2,nid2:nid2});
    ok(WG_EDIT_ID===0,'④b 点行后仍是预览态（不进编辑）',{editId:WG_EDIT_ID});

    /* ⑤ 「…」展开 */
    var more=[].slice.call(document.querySelectorAll('#wgList .org-brd-more'))
      .filter(function(m){return getComputedStyle(m).display!=='none'&&m.textContent.indexOf('…')>=0;})[0];
    if(!more){
      ok(false,'⑤ 找不到可见的「…」（可能所有行看板都放得下）',{n:document.querySelectorAll('#wgList .org-brd-more').length});
    }else{
      var host=more.parentNode;
      var mid=parseInt(host.closest('.org-node-row').getAttribute('data-org-id'),10);
      var txtBefore=host.textContent;
      more.dispatchEvent(new MouseEvent('click',{bubbles:true}));
      await sleep(300);
      var opened=ORG_BRD_OPEN.has(mid);
      var host2=document.querySelector('#wgList .org-node-row[data-org-id="'+mid+'"] .org-brd');
      ok(opened,'⑤ 点「…」→ ORG_BRD_OPEN 记录了展开',{nodeId:mid,open:Array.from(ORG_BRD_OPEN)});
      ok(host2&&host2.textContent.indexOf('收起')>=0,'⑤b 展开后出现「收起」',
         {text:host2?host2.textContent.slice(-60):null});
      /* 再点一次 → 收起 */
      var m2=host2?host2.querySelector('.org-brd-more'):null;
      if(m2){m2.dispatchEvent(new MouseEvent('click',{bubbles:true}));await sleep(300);}
      var host3=document.querySelector('#wgList .org-node-row[data-org-id="'+mid+'"] .org-brd');
      ok(!ORG_BRD_OPEN.has(mid),'⑤c 再点一次 → 收起成功',{open:Array.from(ORG_BRD_OPEN)});
      ok(host3&&host3.textContent.indexOf('收起')<0,'⑤d 收起后不再是「收起」',
         {text:host3?host3.textContent.slice(-40):null});
    }

    /* ⑥ 真正被截断的行：「…」必须可见、未被容器裁掉、可点开
       —— 先把树容器窄化到 860px 模拟窄屏（宽屏下 5 个看板都放得下，不会截断） */
    var wgBox=document.getElementById('wgList');
    var _oldW=wgBox.style.width;
    wgBox.style.width='860px';
    renderWgList();
    await sleep(400);
    var truncated=null;
    [].slice.call(document.querySelectorAll('#wgList .org-brd-txt')).forEach(function(el){
      if(truncated)return;
      var names=String(el.getAttribute('data-names')||'').split('').filter(Boolean);
      if(names.length<2)return;
      if(el.textContent.indexOf(names[names.length-1])<0)truncated=el;   /* 最后一个名称没显示 = 被截断 */
    });
    if(!truncated){
      ok(false,'⑥ 未找到被截断的看板行（无法验证「…」可见性）',{rows:document.querySelectorAll('#wgList .org-brd').length});
    }else{
      var h=truncated.parentNode;
      var m=h.querySelector('.org-brd-more');
      var mr=m?m.getBoundingClientRect():null, hr=h.getBoundingClientRect();
      ok(!!m&&getComputedStyle(m).display!=='none','⑥ 截断行有**可见**的「…」',
         {txt:truncated.textContent});
      ok(mr&&mr.right<=hr.right+1,'⑥b 「…」未被容器裁掉（在可视区内）',
         {moreRight:mr?Math.round(mr.right):null,hostRight:Math.round(hr.right)});
      if(m){
        var rowId=h.closest('.org-node-row').getAttribute('data-org-id');
        m.dispatchEvent(new MouseEvent('click',{bubbles:true}));
        await sleep(350);
        var h2=document.querySelector('#wgList .org-node-row[data-org-id="'+rowId+'"] .org-brd');
        ok(h2&&h2.textContent.indexOf('收起')>=0,'⑥c 点截断行的「…」→ 展开成功',
           {text:h2?h2.textContent.slice(-60):null});
      }
    }

    wgBox.style.width=_oldW;
    renderWgList();
    await sleep(200);

    return out;
  }catch(e){ok(false,'探针异常',String(e&&e.stack||e));return out;}
})()
'''


async def main():
    jwt = make_token('admin')
    profile = os.path.join(os.environ.get('TEMP', '.'), 'cdp_i125_%d' % PORT)
    import shutil
    shutil.rmtree(profile, ignore_errors=True)
    import subprocess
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
        await send('Network.enable')
        await send('Emulation.setDeviceMetricsOverride', {'width': 1600, 'height': 1000,
                                                          'deviceScaleFactor': 1, 'mobile': False})
        # 注入登录 cookie（服务端按 Bearer 校验，前端 TOKEN 从 tk cookie 读取）
        await send('Network.setCookie', {'name': 'tk', 'value': jwt, 'domain': '127.0.0.1',
                                         'path': '/', 'httpOnly': False, 'sameSite': 'Lax'})
        await send('Page.navigate', {'url': BASE + '/'})
        await asyncio.sleep(4.0)
        r = await send('Runtime.evaluate', {'expression': '(async()=>JSON.stringify(await (' + JS + ')))()',
                                            'returnByValue': True, 'awaitPromise': True})
        raw_v = r.get('result', {}).get('value')
        if raw_v is None:
            print('PROBE ERROR:', json.dumps(r, ensure_ascii=False)[:900])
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
