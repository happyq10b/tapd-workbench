# -*- coding: utf-8 -*-
"""T-267i114 探针：架构管理「删除节点」确认弹窗（DOM 断言）。

用户报障（2026-12-04）：「架构管理，节点无法删除」。
后端实测（admin=超管）删 group/dept 均 200，能力位 can_delete_node 对 22 个节点为 true
→ 问题在**前端**：removeWg() 用原生 confirm()，部分浏览器/嵌入环境会拦截（返回 false）
→ 点删除**毫无反应、无任何提示**。

断言：
  ① 调用 removeWg → 出现项目统一弹窗（.wx-dialog-mask），标题「删除节点」，正文含节点名
  ② 点「取消」→ 不发请求
  ③ 点「删除」→ 发出 DELETE /api/org/nodes/<id>
  ④ 中心节点 → 直接 toast 拒绝，不弹窗
"""
import asyncio, json, os, re, shutil, subprocess, time, urllib.request

PORT = 9451
CHROME = r"C:\Program Files\Google\Chrome\Application\chrome.exe"
BASE = 'http://127.0.0.1:8100'
OPS = os.path.dirname(os.path.abspath(__file__))

JS = r'''
(()=>{
  var out=[];
  function ok(c,m,d){out.push({ok:!!c,msg:m,detail:d===undefined?null:d});}
  try{
    if(typeof ME==='undefined'||!ME) ME={username:'probe',display_name:'探针',is_super:true};

    /* 节点夹具：7=收入组（有 2 个子节点、1 条任职），1=财务中心 */
    window.ORG_FLAT=[
      {id:7,name:'收入组',node_type:'group',parent_id:4,children:[{id:71},{id:72}],appointments:[{id:1}],can_delete_node:true},
      {id:1,name:'财务中心',node_type:'center',parent_id:0,children:[],appointments:[],can_delete_node:false}
    ];
    window.ORG_SELECTED=0;

    /* stub：记录请求，不真发；openWgModal 也不执行 */
    var calls=[];
    window.api=function(path,opt){calls.push((opt&&opt.method||'GET')+' '+path);
      return Promise.resolve({ok:true,removed_children:2});};
    window.openWgModal=function(){return Promise.resolve();};

    function masks(){return document.querySelectorAll('.wx-dialog-mask').length;}
    function byText(t){
      return [].slice.call(document.querySelectorAll('.wx-dialog-mask .wk-btn'))
        .filter(function(b){return b.textContent.trim()===t;})[0];
    }
    function clearMask(){[].slice.call(document.querySelectorAll('.wx-dialog-mask')).forEach(function(m){m.remove();});}

    /* ① 点删除 → 弹窗（不是原生 confirm，也不静默） */
    clearMask();calls=[];
    removeWg(7);
    ok(masks()===1,'① 调用 removeWg → 弹出确认弹窗',{masks:masks()});
    var h3=(document.querySelector('.wx-dialog-mask h3')||{}).textContent||'';
    ok(h3==='删除节点','①b 弹窗标题为「删除节点」',h3);
    var body=(document.querySelector('.wx-dialog-mask p')||{}).textContent||'';
    ok(body.indexOf('收入组')>=0,'①c 正文含节点名「收入组」',body.trim());
    ok(body.indexOf('2 个子节点')>=0 && body.indexOf('1 条任职')>=0,
       '①d 正文提示子节点数与任职数',body.trim());

    /* ② 取消 → 不发请求 */
    byText('取消').click();
    setTimeout(function(){},0);
    ok(masks()===0,'② 点取消 → 弹窗关闭',{masks:masks()});
    ok(calls.length===0,'②b 取消后未发出请求',{calls:calls});

    /* ③ 确认 → 发出 DELETE */
    removeWg(7);
    byText('删除').click();
    ok(calls.indexOf('DELETE /api/org/nodes/7')>=0,'③ 点删除 → 发出 DELETE /api/org/nodes/7',{calls:calls});

    /* ④ 中心节点 → 直接拒绝，不弹窗 */
    clearMask();calls=[];
    removeWg(1);
    ok(masks()===0 && calls.length===0,'④ 中心节点不弹窗、不发请求',{masks:masks(),calls:calls});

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
    tmp = os.path.join(OPS, '.shots', 'probe_i114.html')
    os.makedirs(os.path.join(OPS, '.shots'), exist_ok=True)
    open(tmp, 'w', encoding='utf-8').write(page)

    profile = os.path.join(os.environ.get('TEMP', '.'), 'cdp_i114_%d' % PORT)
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
