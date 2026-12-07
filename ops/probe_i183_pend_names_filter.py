# -*- coding: utf-8 -*-
"""T-267i183 探针：「本周尚未提交」名单剔除当周无汇报事项的成员。

验证（真实登录 lsy = 成本组组长，2026年第50周）：
  ① 黄条文案不含无汇报事项成员（刘自琴/周青青/林冰妹/郑超芳/陈莉红）
  ② 黄条文案仍含需要催促的成员（孙姗娜）
  ③ 一键催促按钮 targets 与名单同口径
  ④ 无 JS 报错
只读：不点催促。
"""
import asyncio
import json
import os
import subprocess
import sys
import time
import urllib.request

PORT = 9677
CHROME = r"C:\Program Files\Google\Chrome\Application\chrome.exe"
BASE = 'http://127.0.0.1:8100'
OPS = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(os.path.dirname(OPS), 'src'))
os.environ.setdefault('APP_SECRET', 'local-dev-secret-not-for-production')
from app.app import make_token  # noqa: E402

PROFILE = os.path.join(os.environ.get('TEMP', '.'), 'cdp_i183_%d' % PORT)

JS = r'''
(async ()=>{
  var out=[];
  function ok(c,m,d){out.push({ok:!!c,msg:m,detail:d===undefined?null:d});}
  var sleep=function(ms){return new Promise(function(r){setTimeout(r,ms);});};
  try{
    window.__errs=[];
    window.addEventListener('error',function(e){window.__errs.push(String(e.message||e));});
    await openWeekly();
    await sleep(3000);
    WK.role='group_leader';
    await wkLoadPage();
    await sleep(2800);
    var info=WK.info||{};
    var noItems=(info.children||[]).filter(function(c){return c.no_items;}).map(function(c){return c.name;});
    var need=(info.children||[]).filter(function(c){return !c.no_items&&['','draft','rejected'].indexOf(c.status)>=0;})
      .map(function(c){return c.name;});
    ok(noItems.length>0,'① 存在无汇报事项成员',noItems);

    var bar=document.querySelector('#wkAsmSec .wx-alert.warn');
    var txt=bar?(bar.textContent||''):'';
    ok(!!bar,'② 存在「本周尚未提交」提示条',!!bar);
    var leaked=noItems.filter(function(n){return txt.indexOf(n)>=0;});
    ok(leaked.length===0,'②b 名单不含无汇报事项成员',leaked);
    var shown=need.filter(function(n){return txt.indexOf(n)>=0;});
    ok(shown.length===need.length,'②c 需要催促的成员仍在名单',{need:need,shown:shown});

    var rb=null;
    if(bar)[].slice.call(bar.querySelectorAll('button')).forEach(function(b){
      if((b.textContent||'').trim()==='\u4e00\u952e\u50ac\u4fc3')rb=b;});
    if(rb){
      var oc=rb.getAttribute('onclick')||'';
      var bad=noItems.filter(function(n){return false;});  // 账号口径见下
      var accs=(info.children||[]).filter(function(c){return c.no_items;}).map(function(c){return c.account;});
      var leak2=accs.filter(function(a){return oc.indexOf(a)>=0;});
      ok(leak2.length===0,'③ 一键催促 targets 不含无事项成员',leak2);
    }else{
      ok(need.length===0,'③ 无「一键催促」按钮（名单已空）',need);
    }
    ok((window.__errs||[]).length===0,'④ 无 JS 报错',(window.__errs||[]).slice(0,3));
    return out;
  }catch(e){ok(false,'异常',String(e&&e.stack||e));return out;}
})()
'''


async def main():
    jwt = make_token('lsy')
    import shutil
    shutil.rmtree(PROFILE, ignore_errors=True)
    proc = subprocess.Popen([CHROME, '--headless=new', '--disable-gpu', '--no-first-run',
                             '--remote-debugging-port=%d' % PORT, '--user-data-dir=' + PROFILE,
                             '--no-proxy-server', 'about:blank'],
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
