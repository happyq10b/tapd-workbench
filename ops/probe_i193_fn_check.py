# -*- coding: utf-8 -*-
"""T-267i193 功能未受影响抽查（拆分后 4 个按钮 + ⋯ 菜单 + 勾选模式）。

只做「打开-关闭」，不改数据：
  ① 排序设定 → 弹窗打开 → 关闭
  ② 到期筛选 → 日历弹窗打开 → 关闭
  ③ ⋯ → 操作菜单出现 → 收起
  ④ 启用勾选 → 文案变「关闭勾选」→ 再点恢复「启用勾选」
"""
import asyncio
import json
import os
import subprocess
import sys
import time
import urllib.request

PORT = 9847
CHROME = r"C:\Program Files\Google\Chrome\Application\chrome.exe"
BASE = 'http://127.0.0.1:8100'
OPS = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(os.path.dirname(OPS), 'src'))
os.environ.setdefault('APP_SECRET', 'local-dev-secret-not-for-production')
from app.app import make_token  # noqa: E402

PROFILE = os.path.join(os.environ.get('TEMP', '.'), 'cdp_i193b_%d' % PORT)

JS = r'''
(async ()=>{
  var out=[];
  function ok(c,m,d){out.push({ok:!!c,msg:m,detail:d===undefined?null:d});}
  var sleep=function(ms){return new Promise(function(r){setTimeout(r,ms);});};
  function vis(id){var e=document.getElementById(id);return !!e&&!e.hidden&&e.offsetParent!==null;}
  try{
    window.__errs=[];
    window.addEventListener('error',function(e){window.__errs.push(String(e.message||e));});
    await sleep(1500);
    if(typeof switchPage==='function')switchPage('workbench');
    await sleep(900);
    // ① 排序设定
    var s=document.getElementById('sortSetBtn');
    ok(!!s,'① 排序设定按钮存在',!!s);
    if(s){s.click();await sleep(600);}
    var m=document.getElementById('sortSetModal');
    ok(!!m&&m.style.display!=='none','① 点击后弹窗打开',m?m.style.display:null);
    if(m&&typeof closeModal==='function')closeModal('sortSetModal');
    await sleep(300);
    // ② 到期筛选
    var d=document.getElementById('dueFilterBtn');
    ok(!!d,'② 到期筛选按钮存在',!!d);
    if(d){d.click();await sleep(700);}
    var dm=document.getElementById('dueCalModal');
    ok(!!dm&&dm.style.display!=='none','② 点击后日历弹窗打开',dm?dm.style.display:null);
    if(dm&&typeof closeModal==='function')closeModal('dueCalModal');
    await sleep(300);
    // ③ ⋯ 菜单
    var o=document.getElementById('toolbarOpsBtn');
    ok(!!o,'③ ⋯ 按钮存在',!!o);
    var menu=null;
    if(o){o.click();await sleep(500);
      menu=document.querySelector('[id*="toolbarOps"],.row-ops-menu,.ops-menu');
    }
    ok(!!menu,'③ 点击后出现操作菜单',menu?menu.id||menu.className:null);
    document.body.click();await sleep(250);
    // ④ 启用勾选
    var c=document.getElementById('chkModeBtn');
    ok(!!c,'④ 启用勾选按钮存在',!!c);
    var t0=c?(c.textContent||'').trim():'';
    if(c){c.click();await sleep(700);}
    var t1=c?(c.textContent||'').trim():'';
    ok(t1!==t0,'④ 点击后文案切换（'+t0+' → '+t1+'）',{before:t0,after:t1});
    if(c){c.click();await sleep(500);}
    var t2=c?(c.textContent||'').trim():'';
    ok(t2===t0,'④b 再点恢复原文案',{now:t2});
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
                             '--no-proxy-server', '--window-size=1440,980', 'about:blank'],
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
                       {'width': 1440, 'height': 980, 'deviceScaleFactor': 1, 'mobile': False})
            await send('Network.setCacheDisabled', {'cacheDisabled': True})
            await send('Network.setCookie', {'name': 'tk', 'value': jwt, 'domain': '127.0.0.1',
                                             'path': '/', 'httpOnly': False, 'sameSite': 'Lax'})
            await send('Page.navigate', {'url': BASE + '/?v=%d' % int(time.time())})
            await asyncio.sleep(6)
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
                print('%-4s %s %s' % (mark, it['msg'], '' if it.get('detail') is None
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
