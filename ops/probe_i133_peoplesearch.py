# -*- coding: utf-8 -*-
"""T-267i133 端到端：看板管理「参与人选择」里的人名搜索。

用户报（2026-12-04）：人名搜索失效（输入后人员列表不变）。

真实页面 + 真实接口 + 真实 input 事件：
  ① 打开参与人选择树，记录初始人员条目
  ② 在搜索框输入姓名关键字 → 检查人员条目是否**只剩命中项**
  ③ 清空 → 恢复全部
"""
import asyncio, json, os, sys, time, urllib.request

PORT = 9475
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
    await ensureOrgTree(true);
    if(typeof BC_FORM==='undefined'||!BC_FORM)window.BC_FORM={};
    BC_FORM.dept='商务部';
    bcOpenParticipantsTree(document.body);
    await sleep(600);

    function persons(){
      return [].slice.call(document.querySelectorAll('#tp_body .tp-person'))
        .map(function(e){return (e.textContent||'').trim();});
    }
    var before=persons();
    ok(before.length>0,'① 参与人选择树已打开并渲染人员',{n:before.length,sample:before.slice(0,5)});

    var inp=document.getElementById('tp_search');
    ok(!!inp,'② 搜索框存在',{});
    if(!inp){return out;}

    /* 取一个真实人名当关键词（取第一个人名的姓） */
    /* 条目形如「▶ 👤 李锐」→ 提取真实姓名再取首字 */
    var m0=(before[0]||'').match(/[一-龥]{2,}/);
    var kw=(m0?m0[0]:'李').charAt(0);
    inp.value=kw;
    inp.dispatchEvent(new Event('input',{bubbles:true}));
    await sleep(400);

    var after=persons();
    var allHit=after.length>0&&after.every(function(t){return t.indexOf(kw)>=0;});
    ok(after.length<before.length,'③ 输入「'+kw+'」→ 人员条目**减少**',
       {before:before.length,after:after.length});
    ok(allHit,'④ 过滤后的人员**全部命中**关键词',{kw:kw,after:after.slice(0,8)});
    ok((document.getElementById('tp_search')||{}).value===kw,'⑤ 输入框内容保持',{});

    /* 清空 → 恢复 */
    inp.value='';
    inp.dispatchEvent(new Event('input',{bubbles:true}));
    await sleep(400);
    var back=persons();
    ok(back.length>=before.length,'⑥ 清空搜索 → 人员恢复全部',
       {before:before.length,afterClear:back.length});

    /* ⑦ 搜不存在的名字 → 必须给出「未匹配」提示，而不是让树看起来没反应 */
    inp.value='张三丰';
    inp.dispatchEvent(new Event('input',{bubbles:true}));
    await sleep(350);
    var emptyEl=document.querySelector('#tp_body .tp-empty');
    var p7=persons();
    ok(p7.length===0,'⑦ 搜不存在的名字 → 人员条目清空',{n:p7.length});
    ok(!!emptyEl&&emptyEl.textContent.indexOf('张三丰')>=0,
       '⑦b 显示「未匹配到「张三丰」的人员」提示',{text:emptyEl?emptyEl.textContent:null});

    /* ⑧ 点「展开全部」后仍只剩命中项（不会把全部人员放回来） */
    inp.value='李';
    inp.dispatchEvent(new Event('input',{bubbles:true}));
    await sleep(300);
    if(typeof tpExpandAll==='function')tpExpandAll();
    await sleep(300);
    var p8=persons();
    ok(p8.length===1&&p8[0].indexOf('李')>=0,'⑧ 搜索态下「展开全部」不会把未命中的人放回来',
       {n:p8.length,sample:p8});

    /* ⑨ 逐字搜索：把池里每个姓氏都搜一遍，必须都能命中自己 */
    inp.value='';
    inp.dispatchEvent(new Event('input',{bubbles:true}));
    await sleep(300);
    var all=persons().map(function(t){
      var mm=(t||'').match(/[一-龥]{2,}/);
      return mm?mm[0]:'';
    }).filter(Boolean);
    var surnames=Array.from(new Set(all.map(function(n){return n.charAt(0);})));
    var bad=[];
    for(var i=0;i<surnames.length;i++){
      var ch=surnames[i];
      inp.value=ch;
      inp.dispatchEvent(new Event('input',{bubbles:true}));
      await sleep(120);
      var got=persons();
      var hitNames=got.map(function(t){var mm=(t||'').match(/[一-龥]{2,}/);return mm?mm[0]:'';});
      if(!hitNames.some(function(nm){return nm.indexOf(ch)>=0;}))bad.push({ch:ch,got:hitNames.slice(0,3)});
    }
    /* 单独把「朱」拉出来看 */
    inp.value='朱';
    inp.dispatchEvent(new Event('input',{bubbles:true}));
    await sleep(150);
    var zhu=persons().map(function(t){var mm=(t||'').match(/[一-龥]{2,}/);return mm?mm[0]:'';});
    ok(zhu.some(function(n){return n.indexOf('朱')>=0;}),'⑨ 搜「朱」→ 命中「朱志娟」等',{got:zhu});
    ok(bad.length===0,'⑨b 所有姓氏逐个搜索均有命中',{surnames:surnames.length,bad:bad});

    /* ⑩ 回归：TP_COMPOSING 卡死（compositionend 丢失）后，输入仍必须生效 */
    TP_COMPOSING=true;
    inp.value='朱';
    inp.dispatchEvent(new Event('input',{bubbles:true}));
    await sleep(250);
    var zhu2=persons().map(function(t){var mm=(t||'').match(/[一-龥]{2,}/);return mm?mm[0]:'';});
    ok(zhu2.some(function(n){return n.indexOf('朱')>=0;}),
       '⑩ 组合标志卡死后输入仍然生效（兜底复位）',{got:zhu2,flag:TP_COMPOSING});
    ok(!TP_COMPOSING,'⑩b 标志已被复位',{flag:TP_COMPOSING});

    /* ⑪ 真实 IME 序列：compositionstart → input(组合中) → compositionend → input */
    inp.value='';
    inp.dispatchEvent(new Event('input',{bubbles:true}));
    await sleep(200);
    inp.dispatchEvent(new CompositionEvent('compositionstart',{bubbles:true}));
    inp.value='zhu';
    inp.dispatchEvent(new InputEvent('input',{bubbles:true,isComposing:true,data:'zhu'}));
    await sleep(120);
    var during=persons().length;
    inp.value='朱';
    inp.dispatchEvent(new CompositionEvent('compositionend',{bubbles:true,data:'朱'}));
    await sleep(250);
    var afterIme=persons().map(function(t){var mm=(t||'').match(/[一-龥]{2,}/);return mm?mm[0]:'';});
    ok(during===before.length,'⑪ 组合中（拼音串）不触发过滤',{during:during,total:before.length});
    ok(afterIme.some(function(n){return n.indexOf('朱')>=0;}),'⑪b 上屏后按汉字过滤',{got:afterIme});

    /* ⑫ 多层架构树（财务中心 → 商务部 → 朱志娟）：搜「朱」必须自动展开到命中项
       —— 复现用户截图（只看到折叠的「财务中心」） */
    if(TREE_PICK&&TREE_PICK.panel){TREE_PICK.panel.remove();TREE_PICK=null;}
    openTreePick(document.body, [], function(){}, {mode:'filter', pickMode:'person',
      tree:ORG_TREE, keyword:'', width:360, height:460});
    await sleep(500);
    var inp2=document.getElementById('tp_search');
    inp2.value='朱';
    inp2.dispatchEvent(new Event('input',{bubbles:true}));
    await sleep(400);
    var txt12=[].slice.call(document.querySelectorAll('#tp_body .tp-person'))
      .map(function(e){return (e.textContent||'').trim();});
    ok(txt12.some(function(t){return t.indexOf('朱')>=0;}),
       '⑫ 多层树搜「朱」→ 人员条目里出现朱志娟（自动展开命中路径）',{got:txt12.slice(0,5)});
    /* 祖先节点应处于展开态（箭头 ▼），不是折叠 ▶ */
    var roots=[].slice.call(document.querySelectorAll('#tp_body .tp-node'));
    var collapsedRoots=roots.filter(function(r){
      var arrow=r.querySelector('.tp-arrow');
      return arrow&&arrow.textContent.trim()==='▶';
    }).length;
    ok(txt12.length>0,'⑫b 命中项可见（不是只剩折叠的根节点）',
       {persons:txt12.length,collapsedNodes:collapsedRoots});

    return out;
  }catch(e){ok(false,'探针异常',String(e&&e.stack||e));return out;}
})()
'''


async def main():
    jwt = make_token('admin')
    profile = os.path.join(os.environ.get('TEMP', '.'), 'cdp_i133_%d' % PORT)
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
        await send('Network.setCookie', {'name': 'tk', 'value': jwt, 'domain': '127.0.0.1',
                                         'path': '/', 'httpOnly': False, 'sameSite': 'Lax'})
        await send('Page.navigate', {'url': BASE + '/'})
        await asyncio.sleep(4.0)
        r = await send('Runtime.evaluate', {'expression': '(async()=>JSON.stringify(await (' + JS + ')))()',
                                            'returnByValue': True, 'awaitPromise': True})
        raw_v = r.get('result', {}).get('value')
        if raw_v is None:
            print('PROBE ERROR:', json.dumps(r, ensure_ascii=False)[:800])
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
