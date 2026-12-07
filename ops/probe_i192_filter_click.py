# -*- coding: utf-8 -*-
"""T-267i192 探针：筛选控件整块可点（点左侧标签也能打开筛选面板）。

验证（真实登录 admin）：
  ① 点「状态」标签（左侧）→ 状态下拉面板打开
  ② 点「性质」「类别」标签 → 各自下拉打开
  ③ 点「负责人」标签 → 人员树面板打开（TREE_PICK 出现）
  ④ 控件容器有 cursor:pointer（视觉提示）
  ⑤ 无 JS 报错
收尾：关闭所有面板。
"""
import asyncio
import json
import os
import subprocess
import sys
import time
import urllib.request

PORT = 9787
CHROME = r"C:\Program Files\Google\Chrome\Application\chrome.exe"
BASE = 'http://127.0.0.1:8100'
OPS = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(os.path.dirname(OPS), 'src'))
os.environ.setdefault('APP_SECRET', 'local-dev-secret-not-for-production')
from app.app import make_token  # noqa: E402

PROFILE = os.path.join(os.environ.get('TEMP', '.'), 'cdp_i192_%d' % PORT)

JS = r'''
(async ()=>{
  var out=[];
  function ok(c,m,d){out.push({ok:!!c,msg:m,detail:d===undefined?null:d});}
  var sleep=function(ms){return new Promise(function(r){setTimeout(r,ms);});};
  function vis(el){return !!(el&&!el.hidden&&el.offsetParent!==null&&el.getBoundingClientRect().height>0);}
  try{
    window.__errs=[];
    window.addEventListener('error',function(e){window.__errs.push(String(e.message||e));});
    await sleep(1500);
    // ① 状态：点左侧标签
    var lab=document.querySelector('#colStatusWrap .cf-label');
    ok(!!lab,'① 找到状态标签',!!lab);
    if(lab){lab.click();await sleep(400);}
    ok(vis(document.getElementById('colStatusDrop')),'① 点标签即可打开状态下拉',!!document.getElementById('colStatusDrop'));
    // 关闭
    document.body.click();await sleep(200);
    // ② 性质 / 类别
    var l2=document.querySelector('#attrFilterWrap .cf-label');
    if(l2){l2.click();await sleep(400);}
    ok(vis(document.getElementById('attrFilterDrop')),'② 点「性质」标签打开下拉',!!document.getElementById('attrFilterDrop'));
    document.body.click();await sleep(200);
    var l3=document.querySelector('#catFilterWrap .cf-label');
    if(l3){l3.click();await sleep(400);}
    ok(vis(document.getElementById('catFilterDrop')),'②b 点「类别」标签打开下拉',!!document.getElementById('catFilterDrop'));
    document.body.click();await sleep(200);
    // ③ 负责人 → 架构树面板（需先选看板，否则候选为空会直接 toast 返回）
    var b=(ME.boards||[]).filter(function(x){return x.board_name==='费用工作事项';})[0]||(ME.boards||[])[0];
    if(b){curBoards=new Set([b.board_id]);curBoard=b.board_id;reload(1);await sleep(2200);}
    var l4=document.querySelector('#personFilterWrap .cf-label');
    if(l4){l4.click();}
    await sleep(2600);   // 人员树需拉架构数据（ensureOrgTree），异步较慢
    var tp=document.querySelector('.tree-pick');
    ok(!!tp,'③ 点「负责人」标签打开人员树',!!tp);
    if(tp&&typeof closeTreePick==='function')closeTreePick();
    await sleep(200);
    // ④ cursor 提示
    var wrap=document.querySelector('#colStatusWrap');
    var cs=wrap?getComputedStyle(wrap).cursor:'';
    ok(cs==='pointer','④ 控件光标为手型',cs);
    ok((window.__errs||[]).length===0,'⑤ 无 JS 报错',(window.__errs||[]).slice(0,3));
    return out;
  }catch(e){ok(false,'异常',String(e&&e.stack||e));return out;}
})()
'''


async def main():
    jwt = make_token('admin')
    import shutil
    shutil.rmtree(PROFILE, ignore_errors=True)
    proc = subprocess.Popen([CHROME, '--headless=new', '--disable-gpu', '--no-first-run',
                             '--remote-debugging-port=%d' % PORT, '--user-data-dir=' + PROFILE,
                             '--no-proxy-server', '--window-size=1400,900', 'about:blank'],
                            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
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
            await send('Emulation.setDeviceMetricsOverride',
                       {'width': 1400, 'height': 900, 'deviceScaleFactor': 1, 'mobile': False})
            await send('Network.setCacheDisabled', {'cacheDisabled': True})
            await send('Network.setCookie', {'name': 'tk', 'value': jwt, 'domain': '127.0.0.1',
                                             'path': '/', 'httpOnly': False, 'sameSite': 'Lax'})
            await send('Page.navigate', {'url': BASE + '/?v=%d' % int(time.time())})
            await asyncio.sleep(5)
            r = await send('Runtime.evaluate',
                           {'expression': '(async()=>JSON.stringify(await (' + JS + ')))()',
                            'returnByValue': True, 'awaitPromise': True})
            raw_v = r.get('result', {}).get('value')
            if raw_v is None:
                print('ERROR:', json.dumps(r, ensure_ascii=False)[:700])
                return 1
            res = json.loads(raw_v)
            fails = 0
            for it in res:
                mark = 'PASS' if it['ok'] else 'FAIL'
                if not it['ok']:
                    fails += 1
                print('%-4s %s %s' % (mark, it['msg'], '' if it['detail'] is None
                                      else ('| ' + json.dumps(it['detail'], ensure_ascii=False))))
            print('---- %d/%d' % (len(res) - fails, len(res)))
            return fails
    finally:
        try:
            subprocess.run(['taskkill', '/PID', str(proc.pid), '/F'], capture_output=True, text=True)
        except Exception:
            pass
        time.sleep(0.5)
        import shutil as sh
        sh.rmtree(PROFILE, ignore_errors=True)
        print('登录态已清理')


sys.exit(0 if asyncio.run(main()) == 0 else 1)
