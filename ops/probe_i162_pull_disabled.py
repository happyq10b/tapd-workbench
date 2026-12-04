# -*- coding: utf-8 -*-
"""T-267i162 探针：组员【拉取/追加】在无板块负责/当周无事项时置灰不可按。

用户口径（2026-12-04）：不是任何板块负责人，或当周负责的板块无事项 → 【拉取】灰掉。
验证（真实登录）：
  A. hym（有可拉取事项）→ 拉取/追加 enabled
  B. clh（有板块但本周无事项）→ disabled，title 含「本周没有事项」
  C. wxf（不是任何板块负责人）→ disabled，title 含「不是任何板块的负责人」
  D. lsy（组长）→ 集成按钮不受影响（enabled）
收尾：关闭浏览器 + 删除临时 profile；token 仅内存不落盘。
"""
import asyncio
import json
import os
import subprocess
import sys
import time
import urllib.request

PORT = 9499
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
    window.__errs=[];
    window.addEventListener('error',function(e){window.__errs.push(String(e.message||e));});
    if(typeof ME==='undefined'||!ME||!ME.username){ok(false,'登录态未就绪');return out;}
    await openWeekly();
    await sleep(3500);
    if(__LV__===2){                       /* 多角色默认锚定最低岗（组员）→ 显式切组长视角 */
      WK.role='group_leader'; wkLoadPage();
      await sleep(3500);
    }
    var lv=(WK.info&&WK.info.ctx)?WK.info.ctx.level:0;
    ok(lv===__LV__,'① 视角 level=__LV__',{lv:lv,acc:ME.username});
    var sec=document.getElementById('wkAsmSec');
    var btns=sec?[].slice.call(sec.querySelectorAll('button')):[];
    var pull=btns.filter(function(b){return ['\u62c9\u53d6','\u96c6\u6210'].indexOf(b.textContent.trim())>=0;})[0];
    var add=btns.filter(function(b){return b.textContent.trim()==='\u8ffd\u52a0';})[0];
    ok(!!pull,'② 主按钮存在',{label:pull?pull.textContent.trim():null});
    if(__LV__===1){
      ok(pull&&pull.textContent.trim()==='\u62c9\u53d6','③ 组员按钮文案=拉取',pull?pull.textContent.trim():null);
      ok(!!pull&&pull.disabled===__DIS__,'④ 拉取按钮 disabled=__DIS__',{disabled:pull?pull.disabled:null});
      ok(!!add&&add.disabled===__DIS__,'⑤ 追加按钮 disabled=__DIS__',{disabled:add?add.disabled:null});
      if(__TITLE__){
        ok(!!pull&&(pull.title||'').indexOf(__TITLE__)>=0,'⑥ 置灰原因提示',{title:pull?pull.title:null});
      }
    }else{
      ok(pull&&pull.textContent.trim()==='\u96c6\u6210','③ 组长按钮=集成不受影响',pull?pull.textContent.trim():null);
      ok(!!pull&&!pull.disabled,'④ 组长集成按钮可用',{disabled:pull?pull.disabled:null});
    }
    ok((window.__errs||[]).length===0,'⑦ 无 JS 报错',(window.__errs||[]).slice(0,3));
    return out;
  }catch(e){ok(false,'探针异常',String(e&&e.stack||e));return out;}
})()
'''


async def run_as(acc, lv, disabled, title, port):
    jwt = make_token(acc)
    import shutil
    profile = os.path.join(os.environ.get('TEMP', '.'), 'cdp_i162_%s_%d' % (acc, port))
    shutil.rmtree(profile, ignore_errors=True)
    proc = subprocess.Popen([CHROME, '--headless=new', '--disable-gpu', '--no-first-run',
                             '--remote-debugging-port=%d' % port, '--user-data-dir=' + profile,
                             '--no-proxy-server', 'about:blank'],
                            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    js = (JS.replace('__LV__', str(lv)).replace('__DIS__', 'true' if disabled else 'false')
            .replace('__TITLE__', json.dumps(title, ensure_ascii=False) if title else 'null'))
    try:
        for _ in range(60):
            try:
                urllib.request.urlopen('http://127.0.0.1:%d/json/version' % port, timeout=2)
                break
            except Exception:
                time.sleep(0.5)
        import websockets
        t = json.loads(urllib.request.urlopen('http://127.0.0.1:%d/json' % port, timeout=5).read())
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
            await asyncio.sleep(4.5)
            r = await send('Runtime.evaluate',
                           {'expression': '(async()=>JSON.stringify(await (' + js + ')))()',
                            'returnByValue': True, 'awaitPromise': True})
            raw_v = r.get('result', {}).get('value')
            if raw_v is None:
                print('PROBE ERROR:', json.dumps(r, ensure_ascii=False)[:800])
                return 1
            res = json.loads(raw_v)
            fails = 0
            for it in res:
                mark = 'PASS' if it['ok'] else 'FAIL'
                if not it['ok']:
                    fails += 1
                print('%-4s %s %s' % (mark, it['msg'], '' if it['detail'] is None
                                      else ('| ' + json.dumps(it['detail'], ensure_ascii=False))))
            print('---- %s: %d/%d 通过' % (acc, len(res) - fails, len(res)))
            return fails
    finally:
        try:
            subprocess.run(['taskkill', '/PID', str(proc.pid), '/F'], capture_output=True, text=True)
        except Exception:
            pass
        time.sleep(0.5)
        import shutil as sh
        sh.rmtree(profile, ignore_errors=True)


async def main():
    fails = 0
    for acc, lv, dis, title in [
        ('hym', 1, False, ''),
        ('clh', 1, True, '本周没有事项'),
        ('wxf', 1, True, '不是任何板块的负责人'),
        ('lsy', 2, False, ''),
    ]:
        print('\n== %s（level=%d） ==' % (acc, lv))
        fails += await run_as(acc, lv, dis, title, PORT)
        PORT_ = PORT
    print('\n登录态已清理（浏览器关闭 + profile 删除）')
    return fails


sys.exit(0 if asyncio.run(main()) == 0 else 1)
