# -*- coding: utf-8 -*-
"""T-267i112 探针：架构管理「看板绑定」面板（DOM 断言）。

用户报障（2026-12-04）：
  ① 面板标题写「板块绑定」，但列表里列的是**看板**（boards.board_name）→ 文案错。
  ② 商务部节点下出现了归属**核算部**的看板（收入/费用/海南…），且看似可勾选
     —— 不归属本部门、协同部门也没有的看板，不应出现在该节点界面。

断言：
  ① 标题为「看板绑定（可选）」
  ② 部门节点：只列 owned_boards 中的看板（不列其他部门看板），且全部 disabled（只读）
  ③ 部门节点无归属看板 → 空态提示「该节点暂无归属看板…」
  ④ 小组节点：仍可勾选（不 disabled），列表 = 自身绑定 ∪ 上级限制范围
"""
import asyncio, json, os, re, shutil, subprocess, time, urllib.request

PORT = 9449
CHROME = r"C:\Program Files\Google\Chrome\Application\chrome.exe"
BASE = 'http://127.0.0.1:8100'
OPS = os.path.dirname(os.path.abspath(__file__))

JS = r'''
(()=>{
  var out=[];
  function ok(c,m,d){out.push({ok:!!c,msg:m,detail:d===undefined?null:d});}
  try{
    if(typeof ME==='undefined'||!ME) ME={username:'probe',display_name:'探针',is_super:true};

    /* 三个看板：B1/B2 归核算部，B3 归商务部（本测试用 dept node 4 / 6 模拟） */
    window.WG_BOARDS=[
      {board_id:'B1',board_name:'收入工作事项'},
      {board_id:'B2',board_name:'费用工作事项'},
      {board_id:'B3',board_name:'商务部专属看板'}
    ];
    window.WG_MY_BINDABLE=null;        // 管理员：不过滤
    window.WG_BINDING_SCOPE='admin';
    window.WG_FLAT=[];

    function setNode(n){
      window.ORG_SELECTED=n.id;
      window.ORG_FLAT=[n];
    }
    function panels(){
      return [].slice.call(document.querySelectorAll('#g_new_boards .g_brd_chk'));
    }

    /* ① 标题文案 */
    var lb=document.getElementById('g_boards_label');
    ok(lb && lb.textContent.indexOf('看板绑定')>=0,'① 标题为「看板绑定（可选）」',lb?lb.textContent.trim():null);

    /* ② 部门节点（商务 node 6）：owned 只有 B3 → 只列 B3，且 disabled */
    setNode({id:6,name:'商务部',node_type:'dept',owned_boards:['B3'],wg_boards:'',bindable_boards:['B1','B2','B3']});
    renderBoardChecks('', null, '', false);
    var cs=panels();
    ok(cs.length===1,'② 部门节点只列归属本节点的看板（1 个，不列核算部的）',{n:cs.length,
       names:[].slice.call(document.querySelectorAll('#g_new_boards .g_brd_chk')).map(function(c){return c.value;})});
    ok(cs.length===1&&cs[0].value==='B3','②b 列出的正是本节点归属看板 B3',cs.length?cs[0].value:null);
    ok(cs.length===1&&cs[0].disabled===true,'②c 部门节点为只读（checkbox disabled）',cs.length?cs[0].disabled:null);
    ok(cs.length===1&&cs[0].checked===true,'②d 归属看板显示为已勾选（只读展示）',cs.length?cs[0].checked:null);
    var hint=(document.getElementById('g_boards_hint')||{}).textContent||'';
    ok(hint.indexOf('只读展示')>=0,'②e 提示语说明只读展示',hint);

    /* ③ 部门节点无归属 → 空态文案 */
    setNode({id:6,name:'商务部',node_type:'dept',owned_boards:[],wg_boards:'',bindable_boards:['B1','B2']});
    renderBoardChecks('', null, '', false);
    ok(panels().length===0,'③ 无归属看板 → 不列任何看板',{n:panels().length});
    var wrapTxt=(document.getElementById('g_new_boards')||{}).textContent||'';
    ok(wrapTxt.indexOf('该节点暂无归属看板')>=0,'③b 空态提示指向「看板管理 · 归属部门」',wrapTxt.trim());

    /* ④ 小组节点：可勾选，列表 = 自身绑定 ∪ 上级限制 */
    setNode({id:20,name:'费用组',node_type:'group',owned_boards:[],wg_boards:'B1,B2',bindable_boards:[]});
    renderBoardChecks('B1,B2', null, '', false);
    var gs=panels();
    ok(gs.length===3,'④ 小组节点可列上级范围内全部看板（3 个）',{n:gs.length});
    ok(gs.every(function(c){return c.disabled===false;}),'④b 小组节点可勾选（不 disabled）',{disabled:gs.map(function(c){return c.disabled;})});
    ok(gs.filter(function(c){return c.checked;}).length===2,'④c 自身绑定 B1/B2 显示为已勾选',{checked:gs.filter(function(c){return c.checked;}).map(function(c){return c.value;})});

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
    tmp = os.path.join(OPS, '.shots', 'probe_i112.html')
    os.makedirs(os.path.join(OPS, '.shots'), exist_ok=True)
    open(tmp, 'w', encoding='utf-8').write(page)

    profile = os.path.join(os.environ.get('TEMP', '.'), 'cdp_i112_%d' % PORT)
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
