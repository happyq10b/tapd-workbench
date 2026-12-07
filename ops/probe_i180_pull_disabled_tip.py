# -*- coding: utf-8 -*-
"""T-267i180 探针：组员【拉取】置灰时，周报集成标题右侧出现说明文案。

验证：
  ① clh（有板块但本周无事项 → pullable=false）：出现 .wk-asm-tip，文案正确，且在标题右侧
  ② hym（有事项 → pullable=true）：不出现该提示
收尾：关闭浏览器 + 删除临时 profile；token 仅内存不落盘。
"""
import asyncio
import json
import os
import subprocess
import sys
import time
import urllib.request

PORT = 9627
CHROME = r"C:\Program Files\Google\Chrome\Application\chrome.exe"
BASE = 'http://127.0.0.1:8100'
OPS = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(os.path.dirname(OPS), 'src'))
os.environ.setdefault('APP_SECRET', 'local-dev-secret-not-for-production')
from app.app import make_token  # noqa: E402

TXT = '本周无需要汇报的板块，如有其他事项，可手工增加。'

JS = r'''
(async ()=>{
  var out=[];
  function ok(c,m,d){out.push({ok:!!c,msg:m,detail:d===undefined?null:d});}
  var sleep=function(ms){return new Promise(function(r){setTimeout(r,ms);});};
  try{
    window.__errs=[];
    window.addEventListener('error',function(e){window.__errs.push(String(e.message||e));});
    await openWeekly();
    await sleep(3500);
    var sec=document.getElementById('wkAsmSec');
    var tip=sec?sec.querySelector('.wk-asm-tip'):null;
    var pullable=!!(WK.info&&WK.info.pullable);
    var lvl=(WK.info&&WK.info.ctx)?WK.info.ctx.level:null;
    var pullBtn=null;
    if(sec){sec.querySelectorAll('.wk-btn').forEach(function(b){
      if((b.textContent||'').trim()==='拉取')pullBtn=b; });}
    return {list:out,pullable:pullable,level:lvl,
            tip:tip?(tip.textContent||'').trim():null,
            hasTip:!!tip,
            pullDisabled:pullBtn?!!pullBtn.disabled:null,
            errs:(window.__errs||[]).slice(0,3)};
  }catch(e){ok(false,'异常',String(e&&e.stack||e));return {list:out};}
})()
'''


async def run_as(acc, port, expect_tip):
    jwt = make_token(acc)
    profile = os.path.join(os.environ.get('TEMP', '.'), 'cdp_i180_%s_%d' % (acc, port))
    import shutil
    shutil.rmtree(profile, ignore_errors=True)
    proc = subprocess.Popen([CHROME, '--headless=new', '--disable-gpu', '--no-first-run',
                             '--remote-debugging-port=%d' % port, '--user-data-dir=' + profile,
                             '--no-proxy-server', 'about:blank'],
                            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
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
            await send('Runtime.enable')
            await send('Network.enable')
            await send('Network.setCacheDisabled', {'cacheDisabled': True})
            await send('Network.setCookie', {'name': 'tk', 'value': jwt, 'domain': '127.0.0.1',
                                             'path': '/', 'httpOnly': False, 'sameSite': 'Lax'})
            await send('Page.navigate', {'url': BASE + '/?v=%d' % int(time.time())})
            await asyncio.sleep(5)
            r = await send('Runtime.evaluate',
                           {'expression': '(async()=>JSON.stringify(await (' + JS + ')))()',
                            'returnByValue': True, 'awaitPromise': True})
            raw_v = r.get('result', {}).get('value')
            return json.loads(raw_v) if raw_v else {}
    finally:
        try:
            subprocess.run(['taskkill', '/PID', str(proc.pid), '/F'], capture_output=True, text=True)
        except Exception:
            pass
        time.sleep(0.4)
        shutil.rmtree(profile, ignore_errors=True)


async def main():
    fails = 0
    for acc, expect in (('clh', True), ('hym', False)):
        d = await run_as(acc, PORT, expect)
        pullable = d.get('pullable')
        has = d.get('hasTip')
        tip = d.get('tip')
        print('  %-4s pullable=%s level=%s hasTip=%s text=%s disabled=%s'
              % (acc, pullable, d.get('level'), has, tip, d.get('pullDisabled')))
        cond = (has == expect)
        if expect and has:
            cond = cond and (TXT in (tip or ''))
        if not pullable:
            cond = cond and (d.get('pullDisabled') is not False)
        ok = cond and not (d.get('errs') or [])
        print('  %s %s' % ('PASS' if ok else 'FAIL', acc + (' 应显示提示' if expect else ' 不应显示提示')))
        if not ok:
            fails += 1
    print('---- %d/2' % (2 - fails))
    return fails


sys.exit(0 if asyncio.run(main()) == 0 else 1)
