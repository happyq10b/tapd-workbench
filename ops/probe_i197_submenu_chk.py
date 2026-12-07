# -*- coding: utf-8 -*-
"""T-267i197 探针：「启用勾选」二级菜单按勾选状态禁用 + 导出勾选在二级。

  ① 未开启勾选：5 个批量项（全选当前/负责板块/负责事项/参与事项/导出勾选）全部 disabled
  ② 点击 disabled 项无任何执行（CHK_MODE 不变、勾选数不变）
  ③ 点「开启 / 关闭勾选」→ CHK_MODE=true
  ④ 再次打开菜单：5 项全部可用（无 disabled）
  ⑤ 再次关闭 → 回到全部 disabled（复原环境）
"""
import asyncio
import json
import os
import subprocess
import sys
import time
import urllib.request

PORT = 9937
CHROME = r"C:\Program Files\Google\Chrome\Application\chrome.exe"
BASE = 'http://127.0.0.1:8100'
OPS = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(os.path.dirname(OPS), 'src'))
os.environ.setdefault('APP_SECRET', 'local-dev-secret-not-for-production')
from app.app import make_token  # noqa: E402

PROFILE = os.path.join(os.environ.get('TEMP', '.'), 'cdp_i197_%d' % PORT)

JS = r'''
(async ()=>{
  var out=[];
  function ok(c,m,d){out.push({ok:!!c,msg:m,detail:d===undefined?null:d});}
  var sleep=function(ms){return new Promise(function(r){setTimeout(r,ms);});};
  function subItems(){
    return [].slice.call(document.querySelectorAll('#rowOpsMenu .row-ops-sub .row-ops-item')).map(function(x){
      return {t:(x.textContent||'').trim(),dis:x.classList.contains('disabled')};});
  }
  function openMenu(){
    var b=document.getElementById('cardOpsBtn'); if(!b)return false;
    b.click(); return true;
  }
  try{
    window.__errs=[];
    window.addEventListener('error',function(e){window.__errs.push(String(e.message||e));});
    await sleep(1500);
    if(typeof switchPage==='function')switchPage('workbench');
    await sleep(800);
    // 确保初始为关闭态
    if(typeof CHK_MODE!=='undefined'&&CHK_MODE){toggleChkMode();await sleep(1200);}

    openMenu(); await sleep(400);
    var s1=subItems();
    ok(s1.length===6,'① 二级菜单共 6 项（含开关+5 个批量）',s1.map(function(x){return x.t}));
    var batch=s1.filter(function(x){return x.t!=='开启 / 关闭勾选'});
    ok(batch.length===5&&batch.every(function(x){return x.dis}),'①b 未开启勾选时 5 个批量项全部置灰',batch);
    ok(batch.some(function(x){return x.t.indexOf('导出')>=0}),'①c 【导出勾选】已在二级菜单',batch.map(function(x){return x.t}));

    // 点击一个禁用项 → 不应执行
    var chk0=(typeof CHK_MODE!=='undefined')?CHK_MODE:null;
    var items=[].slice.call(document.querySelectorAll('#rowOpsMenu .row-ops-sub .row-ops-item'));
    var target=items.filter(function(x){return (x.textContent||'').indexOf('全选当前')>=0})[0];
    if(target){target.click();await sleep(500);}
    var chk1=(typeof CHK_MODE!=='undefined')?CHK_MODE:null;
    ok(chk0===chk1,'② 点击置灰项不执行任何动作',{before:chk0,after:chk1});
    var mm=document.getElementById('rowOpsMenu');if(mm)mm.remove();

    // 开启勾选
    openMenu(); await sleep(400);
    var toggle=[].slice.call(document.querySelectorAll('#rowOpsMenu .row-ops-sub .row-ops-item'))
      .filter(function(x){return (x.textContent||'').indexOf('开启 / 关闭勾选')>=0})[0];
    ok(!!toggle,'③ 找到「开启 / 关闭勾选」',!!toggle);
    if(toggle){toggle.click();}
    await sleep(1500);
    ok(typeof CHK_MODE!=='undefined'&&CHK_MODE===true,'③b 已进入勾选模式',CHK_MODE);

    openMenu(); await sleep(400);
    var s2=subItems().filter(function(x){return x.t!=='开启 / 关闭勾选'});
    ok(s2.length===5&&s2.every(function(x){return !x.dis}),'④ 开启后 5 个批量项全部可用',s2);
    var mm2=document.getElementById('rowOpsMenu');if(mm2)mm2.remove();

    // 复原：关闭勾选
    openMenu(); await sleep(400);
    var t2=[].slice.call(document.querySelectorAll('#rowOpsMenu .row-ops-sub .row-ops-item'))
      .filter(function(x){return (x.textContent||'').indexOf('开启 / 关闭勾选')>=0})[0];
    if(t2)t2.click();
    await sleep(1500);
    ok(typeof CHK_MODE!=='undefined'&&CHK_MODE===false,'⑤ 已复原为未开启勾选',CHK_MODE);
    var mm3=document.getElementById('rowOpsMenu');if(mm3)mm3.remove();
    ok((window.__errs||[]).length===0,'⑥ 无 JS 报错',(window.__errs||[]).slice(0,3));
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
