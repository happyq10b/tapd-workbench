# -*- coding: utf-8 -*-
"""T-267i178 探针：架构带按钮选中态上边框不再被裁剪。

阶段（真实登录 admin）：
  A. 确保一个部门被选中 → 量容器 padding-top、选中项相对容器顶部的间距、box-shadow
  B. 用 CDP 真实鼠标事件悬停该选中项
  C. 复核：悬停后位置不变（transform 无位移），上边框仍完整
收尾：若原本未选中则取消选中；关闭浏览器 + 删除临时 profile；token 仅内存不落盘。
"""
import asyncio
import json
import os
import subprocess
import sys
import time
import urllib.request

PORT = 9607
CHROME = r"C:\Program Files\Google\Chrome\Application\chrome.exe"
BASE = 'http://127.0.0.1:8100'
OPS = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(os.path.dirname(OPS), 'src'))
os.environ.setdefault('APP_SECRET', 'local-dev-secret-not-for-production')
from app.app import make_token  # noqa: E402

PROFILE = os.path.join(os.environ.get('TEMP', '.'), 'cdp_i178_%d' % PORT)

JS_A = r'''
(async ()=>{
  var out=[];
  function ok(c,m,d){out.push({ok:!!c,msg:m,detail:d===undefined?null:d});}
  var sleep=function(ms){return new Promise(function(r){setTimeout(r,ms);});};
  try{
    window.__errs=[];
    window.addEventListener('error',function(e){window.__errs.push(String(e.message||e));});
    await sleep(1200);
    var grid=document.querySelector('.tb-dept-band .tb-grid');
    ok(!!grid,'① 架构带存在',!!grid);
    if(!grid){return {list:out};}
    var padTop=parseFloat(getComputedStyle(grid).paddingTop||'0');
    ok(padTop>=2,'①b 容器顶部留白 ≥2px',padTop);
    var hadSel=!!grid.querySelector('.tree-dept.sel');
    if(!hadSel){var f=grid.querySelector('.tree-dept');if(f){f.click();await sleep(700);}}
    var it=grid.querySelector('.tree-dept.sel')||grid.querySelector('.tree-dept');
    ok(!!it,'② 有可量测的部门按钮',!!it);
    if(!it){return {list:out};}
    var g=grid.getBoundingClientRect(), b=it.getBoundingClientRect();
    var bs=getComputedStyle(it).boxShadow||'none';
    ok((b.top-g.top)>=1.5,'②b 上边框在裁剪区内（可见）',{gap:+(b.top-g.top).toFixed(2),pad:padTop});
    ok(bs==='none','③ 选中/默认态无外阴影（裁剪区里会像缺边）',bs);
    return {list:out,hadSel:hadSel,x:b.left+b.width/2,y:b.top+b.height/2,top:+b.top.toFixed(2)};
  }catch(e){ok(false,'异常',String(e&&e.stack||e));return {list:out};}
})()
'''

JS_C = r'''
(async ()=>{
  var out=[];
  function ok(c,m,d){out.push({ok:!!c,msg:m,detail:d===undefined?null:d});}
  var sleep=function(ms){return new Promise(function(r){setTimeout(r,ms);});};
  try{
    await sleep(200);
    var grid=document.querySelector('.tb-dept-band .tb-grid');
    var it=grid?grid.querySelector('.tree-dept.sel,.tree-dept'):null;
    if(!it){ok(false,'④ 未找到按钮');return {list:out};}
    var b=it.getBoundingClientRect(), g=grid.getBoundingClientRect();
    var tf=getComputedStyle(it).transform||'none';
    ok((b.top-g.top)>=1.5,'④ 悬停后上边框仍完整',{gap:+(b.top-g.top).toFixed(2)});
    ok(tf==='none'||tf==='matrix(1, 0, 0, 1, 0, 0)','④b 悬停不产生位移（transform 无 translateY）',tf);
    if(window.__hadSel===false&&it){it.click();await sleep(300);}
    ok((window.__errs||[]).length===0,'⑤ 无 JS 报错',(window.__errs||[]).slice(0,3));
    return {list:out,top:+b.top.toFixed(2)};
  }catch(e){ok(false,'异常',String(e&&e.stack||e));return {list:out};}
})()
'''


async def main():
    jwt = make_token('admin')
    import shutil
    shutil.rmtree(PROFILE, ignore_errors=True)
    proc = subprocess.Popen([CHROME, '--headless=new', '--disable-gpu', '--no-first-run',
                             '--remote-debugging-port=%d' % PORT, '--user-data-dir=' + PROFILE,
                             '--no-proxy-server', 'about:blank'],
                            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    fails = 0
    printed = []
    try:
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
            await send('Runtime.enable')
            await send('Network.enable')
            await send('Network.setCacheDisabled', {'cacheDisabled': True})
            await send('Network.setCookie', {'name': 'tk', 'value': jwt, 'domain': '127.0.0.1',
                                             'path': '/', 'httpOnly': False, 'sameSite': 'Lax'})
            await send('Page.navigate', {'url': BASE + '/?v=%d' % int(time.time())})
            await asyncio.sleep(5)

            r = await send('Runtime.evaluate',
                           {'expression': '(async()=>JSON.stringify(await (' + JS_A + ')))()',
                            'returnByValue': True, 'awaitPromise': True})
            raw = r.get('result', {}).get('value')
            if raw is None:
                print('ERROR:', json.dumps(r, ensure_ascii=False)[:700])
                return 1
            a = json.loads(raw)
            printed += a.get('list') or []
            # 记录初始是否已选中（供 C 阶段判断是否需要复原）
            await send('Runtime.evaluate', {'expression': 'window.__hadSel=%s;' % ('true' if a.get('hadSel') else 'false')})

            # B. 真实鼠标悬停
            if a.get('x') is not None:
                await send('Input.dispatchMouseEvent', {'type': 'mouseMoved', 'x': a['x'], 'y': a['y'], 'button': 'none'})
                await asyncio.sleep(0.3)

            # C. 复核
            r2 = await send('Runtime.evaluate',
                            {'expression': '(async()=>JSON.stringify(await (' + JS_C + ')))()',
                             'returnByValue': True, 'awaitPromise': True})
            raw2 = r2.get('result', {}).get('value')
            if raw2 is None:
                print('ERROR:', json.dumps(r2, ensure_ascii=False)[:700])
                return 1
            c = json.loads(raw2)
            printed += c.get('list') or []
            # 悬停前后位置一致性
            same = (a.get('top') is not None and c.get('top') is not None
                    and abs(a['top'] - c['top']) < 0.6)
            printed.append({'ok': same, 'msg': '⑥ 悬停前后位置一致（无位移）',
                            'detail': {'before': a.get('top'), 'after': c.get('top')}})
    finally:
        try:
            subprocess.run(['taskkill', '/PID', str(proc.pid), '/F'], capture_output=True, text=True)
        except Exception:
            pass
        time.sleep(0.5)
        import shutil as sh
        sh.rmtree(PROFILE, ignore_errors=True)
        print('登录态已清理')

    for it in printed:
        mark = 'PASS' if it['ok'] else 'FAIL'
        if not it['ok']:
            fails += 1
        print('%-4s %s %s' % (mark, it['msg'], '' if it.get('detail') is None
                              else ('| ' + json.dumps(it['detail'], ensure_ascii=False))))
    print('---- %d/%d' % (len(printed) - fails, len(printed)))
    return fails


sys.exit(0 if asyncio.run(main()) == 0 else 1)
