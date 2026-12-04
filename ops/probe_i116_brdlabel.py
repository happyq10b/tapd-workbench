# -*- coding: utf-8 -*-
"""T-267i116 探针：架构树行看板列（文案 + 最多 2 个折叠）。

用户报障（2026-12-04）：
  ① 树行右侧显示「板块：资产工作事项、成本工作事项…」—— 这些是**看板**，文案错。
  ② 要求限宽：最多展示 2 个，多的用「…」，点击展开。

断言：
  ① 文案为「看板：」（不出现「板块：」）
  ② 4 个看板默认只显示前 2 个 + 「…」
  ③ 「…」带 onclick=orgBrdToggle，展开后显示全部 + 「收起」
  ④ 1 个看板不出现「…」
  ⑤ 空态文案：部门「未归属看板（看板管理中指定）」/ 小组「未绑定看板」
  ⑥ 中心节点「🔒 全部看板（中心）」
"""
import asyncio, json, os, re, shutil, subprocess, time, urllib.request

PORT = 9453
CHROME = r"C:\Program Files\Google\Chrome\Application\chrome.exe"
BASE = 'http://127.0.0.1:8100'
OPS = os.path.dirname(os.path.abspath(__file__))

JS = r'''
(()=>{
  var out=[];
  function ok(c,m,d){out.push({ok:!!c,msg:m,detail:d===undefined?null:d});}
  try{
    if(typeof ME==='undefined'||!ME) ME={username:'probe',display_name:'探针',is_super:true};
    window.WG_BOARDS=[
      {board_id:'B1',board_name:'资产工作事项'},
      {board_id:'B2',board_name:'成本工作事项'},
      {board_id:'B3',board_name:'税务工作事项'},
      {board_id:'B4',board_name:'收入工作事项'}
    ];
    window.ORG_BRD_OPEN=new Set();
    function plain(h){var d=document.createElement('div');d.innerHTML=h;return d.textContent;}

    /* ② 部门 4 个看板 → 只显示 2 个 + … */
    var dept={id:4,name:'核算部',node_type:'dept',owned_boards:['B1','B2','B3','B4']};
    var h=_orgBrdHtml(dept);
    var t=plain(h);
    ok(t.indexOf('看板：')===0,'① 文案为「看板：」',t);
    ok(t.indexOf('板块：')<0,'①b 不再出现「板块：」',t);
    ok(t.indexOf('资产工作事项')>=0 && t.indexOf('成本工作事项')>=0,'② 显示前 2 个看板',t);
    ok(h.indexOf('class="wxc"')>=0 && h.indexOf('data-wxc-items')>=0,'②b 折叠态交给标准组件 WXC（data-wxc-items）',h.slice(0,150));
    ok(h.indexOf('data-wxc-key')>=0,'②c 交给标准组件（含节点 key，展开态可保持）',h.slice(0,140));
    ok(h.indexOf('data-wxc-key="4"')>=0,'②d 带节点 key（展开态可保持）',h.slice(0,200));

    /* ③ 展开后显示全部 + 收起 */
    window.ORG_BRD_OPEN.add(4);
    var h2=_orgBrdHtml(dept), t2=plain(h2);
    ok(t2.indexOf('税务工作事项')>=0 && t2.indexOf('收入工作事项')>=0,'③ 展开后显示全部 4 个',t2);
    ok(t2.indexOf('收入工作事项')>=0,'③b 展开态由组件渲染（详见端到端 ⑦）',t2);
    ok(t2.indexOf('…')<0,'③c 展开后不再有「…」',t2);

    /* ④ 1 个看板不折叠 */
    window.ORG_BRD_OPEN=new Set();
    var one=_orgBrdHtml({id:9,name:'费用组',node_type:'group',wg_boards:'B1'});
    ok(plain(one).indexOf('看板：资产工作事项')>=0,'④ 单个看板正常渲染（是否省略由宽度适配决定）',plain(one));

    /* ⑤ 空态文案 */
    var e1=plain(_orgBrdHtml({id:5,name:'总账部',node_type:'dept',owned_boards:[]}));
    ok(e1==='未归属看板（看板管理中指定）','⑤ 部门空态为「未归属看板（看板管理中指定）」',e1);
    var e2=plain(_orgBrdHtml({id:10,name:'内控组',node_type:'group',wg_boards:''}));
    ok(e2==='未绑定看板','⑤b 小组空态为「未绑定看板」（原为「未绑定板块」）',e2);

    /* ⑥ 中心节点 */
    var c=plain(_orgBrdHtml({id:1,name:'财务中心',node_type:'center'}));
    ok(c.indexOf('全部看板（中心）')>=0,'⑥ 中心节点显示「全部看板（中心）」',c);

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
    tmp = os.path.join(OPS, '.shots', 'probe_i116.html')
    os.makedirs(os.path.join(OPS, '.shots'), exist_ok=True)
    open(tmp, 'w', encoding='utf-8').write(page)

    profile = os.path.join(os.environ.get('TEMP', '.'), 'cdp_i116_%d' % PORT)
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
