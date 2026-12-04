# -*- coding: utf-8 -*-
"""T-267i111 探针：周报「退出编辑」保存提示（DOM 断言）。

用户要求（2026-12-04）：编辑过程中直接点【退出编辑】，要弹出**保存提示**。
原实现只弹「退出前将自动临时保存，确定退出？」——用户无法选择是否保存。

断言：
  ① 无未保存改动 → 不弹窗，直接退出
  ② 有未保存改动 → 弹出保存提示，三个按钮：取消 / 暂存并退出 / 保存并退出
  ③ 点「取消」→ 弹窗关闭、留在编辑态（不退出）
  ④ 点「暂存并退出」→ 调 wkTmpSave 后退出
  ⑤ 点「保存并退出」→ 调 wkSave，**保存成功后才退出**
  ⑥ 保存失败（wkSave 未回调 onDone）→ 不退出

用真实页面脚本 + file:// 夹具（与 probe_i96 同款）。重活（loadPage/tmpSave/save）全部 stub。
"""
import asyncio, json, os, re, shutil, subprocess, time, urllib.request

PORT = 9447
CHROME = r"C:\Program Files\Google\Chrome\Application\chrome.exe"
BASE = 'http://127.0.0.1:8100'
OPS = os.path.dirname(os.path.abspath(__file__))

JS = r'''
(()=>{
  var out=[];
  function ok(c,m,d){out.push({ok:!!c,msg:m,detail:d===undefined?null:d});}
  try{
    if(typeof ME==='undefined'||!ME) ME={username:'probe',display_name:'探针',is_super:false};

    /* ---- stub：退出路径上的重活，只统计调用次数 ---- */
    var calls={loadPage:0,tmpSave:0,save:0};
    window.wkLoadPage=function(){calls.loadPage++;};
    window.wkTmpSave=function(){calls.tmpSave++;};
    window.wkTmpClear=function(){};
    window.wkHistReset=function(){};
    window.wkSave=function(onDone){calls.save++;if(typeof onDone==='function')onDone();};
    window.WK_VIEW='int';

    function reset(n){
      calls={loadPage:0,tmpSave:0,save:0};
      [].slice.call(document.querySelectorAll('.wx-dialog-mask')).forEach(function(m){m.remove();});
      WK.rows=[{category:'年度重点工作',board:'B',item:'',progress:'P'+n,src_card:'c1',src_name:'',_grp:'m'}];
      WK.editRid=1;WK.editTitle='t';WK.editStatus='draft';
      WK.baseline=_wkSnap();          // 建立干净基线
    }
    function byText(t){
      return [].slice.call(document.querySelectorAll('.wx-dialog-mask .wk-btn'))
        .filter(function(b){return b.textContent.trim()===t;})[0];
    }
    function masks(){return document.querySelectorAll('.wx-dialog-mask').length;}

    /* ① 无改动 → 不弹窗，直接退出 */
    reset(1);
    wkExitEdit();
    ok(masks()===0,'① 无未保存改动 → 不弹窗',{masks:masks()});
    ok(calls.loadPage===1,'①b 直接退出（loadPage 调用 1 次）',calls);

    /* ② 有改动 → 弹窗 + 三按钮 */
    reset(2);
    WK.rows[0].progress='P2-edited';
    ok(_wkDirty()===true,'② 改动后脏检查为 true',{dirty:_wkDirty()});
    wkExitEdit();
    ok(masks()===1,'② 有未保存改动 → 弹出保存提示',{masks:masks()});
    var btns=[].slice.call(document.querySelectorAll('.wx-dialog-mask .wk-btn')).map(function(b){return b.textContent.trim();});
    ok(btns.join('/')==='取消/暂存并退出/保存并退出','②b 按钮为 取消 / 暂存并退出 / 保存并退出',btns);
    ok(calls.loadPage===0 && WK.rows.length===1,'②c 弹窗期间未退出、内容保留',calls);
    var h3=(document.querySelector('.wx-dialog-mask h3')||{}).textContent||'';
    ok(h3==='退出编辑','②d 弹窗标题为「退出编辑」',h3);

    /* ③ 取消 → 关闭且不退出 */
    byText('取消').click();
    ok(masks()===0,'③ 点取消 → 弹窗关闭',{masks:masks()});
    ok(calls.loadPage===0,'③b 取消后仍留在编辑态（未退出）',calls);

    /* ④ 暂存并退出 */
    wkExitEdit();
    byText('暂存并退出').click();
    ok(calls.tmpSave===1,'④ 暂存并退出 → 调用临时保存',calls);
    ok(calls.loadPage===1,'④b 暂存后退出编辑',calls);

    /* ⑤ 保存并退出（保存成功 → 自动退出） */
    reset(5);
    WK.rows[0].progress='P5-edited';
    wkExitEdit();
    byText('保存并退出').click();
    ok(calls.save===1,'⑤ 保存并退出 → 调用 wkSave',calls);
    ok(calls.loadPage===1,'⑤b 保存成功后自动退出',calls);

    /* ⑥ 保存失败（不回调 onDone）→ 不退出 */
    reset(6);
    WK.rows[0].progress='P6-edited';
    window.wkSave=function(onDone){calls.save++;};   // 模拟失败：不调 onDone
    wkExitEdit();
    byText('保存并退出').click();
    ok(calls.save===1 && calls.loadPage===0,'⑥ 保存失败 → 不退出（留在编辑态）',calls);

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
    tmp = os.path.join(OPS, '.shots', 'probe_i111.html')
    os.makedirs(os.path.join(OPS, '.shots'), exist_ok=True)
    open(tmp, 'w', encoding='utf-8').write(page)

    profile = os.path.join(os.environ.get('TEMP', '.'), 'cdp_i111_%d' % PORT)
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
