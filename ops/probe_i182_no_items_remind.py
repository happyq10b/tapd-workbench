# -*- coding: utf-8 -*-
"""T-267i182 探针：组员当周无汇报事项 → 行内提示 + 无催促按钮 + 一键催促剔除。

验证（真实登录 zss = 税务组组长，2026年第50周）：
  ① 子成员行中，no_items 的成员显示「该成员当周无汇报事项」
  ② 这些行没有【催促】按钮；有事项的成员仍有【催促】
  ③ 一键催促按钮的 targets 不含 no_items 成员
  ④ 无 JS 报错
只读：不点击催促（不发通知）。
"""
import asyncio
import json
import os
import subprocess
import sys
import time
import urllib.request

PORT = 9657
CHROME = r"C:\Program Files\Google\Chrome\Application\chrome.exe"
BASE = 'http://127.0.0.1:8100'
OPS = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(os.path.dirname(OPS), 'src'))
os.environ.setdefault('APP_SECRET', 'local-dev-secret-not-for-production')
from app.app import make_token  # noqa: E402

PROFILE = os.path.join(os.environ.get('TEMP', '.'), 'cdp_i182_%d' % PORT)

JS = r'''
(async ()=>{
  var out=[];
  function ok(c,m,d){out.push({ok:!!c,msg:m,detail:d===undefined?null:d});}
  var sleep=function(ms){return new Promise(function(r){setTimeout(r,ms);});};
  try{
    window.__errs=[];
    window.addEventListener('error',function(e){window.__errs.push(String(e.message||e));});
    await openWeekly();
    await sleep(3200);
    WK.role='group_leader';
    await wkLoadPage();
    await sleep(2800);
    var info=WK.info||{};
    var kids=(info.children||[]).filter(function(c){return c.is_chain;});
    var noItems=kids.filter(function(c){return c.no_items;});
    var withItems=kids.filter(function(c){return !c.no_items&&c.role_key==='member';});
    ok(kids.length>0,'① 有下级成员',kids.length);
    ok(noItems.length>0,'①b 存在「当周无汇报事项」的成员',noItems.map(function(c){return c.name;}));

    var rows=[].slice.call(document.querySelectorAll('#wkChildrenBrief .wk-child'));
    var tipRows=rows.filter(function(r){return !!r.querySelector('.wk-noitem');});
    ok(tipRows.length===noItems.length,'② 行内提示数量与 no_items 成员一致',
       {rows:tipRows.length,expect:noItems.length});
    ok(tipRows.every(function(r){return (r.textContent||'').indexOf('\u8be5\u6210\u5458\u5f53\u5468\u65e0\u6c47\u62a5\u4e8b\u9879')>=0;}),
       '②b 提示文案正确',tipRows.map(function(r){return (r.querySelector('.wk-noitem')||{}).textContent;}));

    // 无事项行不得出现【催促】；有事项的成员仍应有
    var remindRows=rows.filter(function(r){
      var btns=[].slice.call(r.querySelectorAll('button'));
      return btns.some(function(b){return (b.textContent||'').trim()==='\u50ac\u4fc3';});
    });
    var remindNames=remindRows.map(function(r){
      var b=r.querySelector('.wk-name');return b?(b.textContent||'').trim():'';
    });
    var noItemsNames=noItems.map(function(c){return c.name;});
    var bad=remindNames.filter(function(n){return noItemsNames.indexOf(n)>=0;});
    ok(bad.length===0,'③ 无汇报事项的成员没有【催促】按钮',bad);
    if(withItems.length){
      var names=withItems.map(function(c){return c.name;});
      var has=remindNames.filter(function(n){return names.indexOf(n)>=0;});
      ok(has.length>0,'③b 有事项的成员仍有【催促】',remindNames);
    }

    // 一键催促 targets 不含 no_items
    var bar=document.querySelector('#wkAsmSec .wx-alert.warn');
    var remBtn=null;
    if(bar)[].slice.call(bar.querySelectorAll('button')).forEach(function(b){
      if((b.textContent||'').trim()==='\u4e00\u952e\u50ac\u4fc3')remBtn=b;});
    if(remBtn){
      var oc=remBtn.getAttribute('onclick')||'';
      var misses=noItems.filter(function(c){return oc.indexOf(c.account)>=0;});
      ok(misses.length===0,'④ 一键催促已剔除无汇报事项成员',misses.map(function(c){return c.account;}));
    }else{
      ok(true,'④ 无「一键催促」按钮（可能全部无事项）',null);
    }
    ok((window.__errs||[]).length===0,'⑤ 无 JS 报错',(window.__errs||[]).slice(0,3));
    return out;
  }catch(e){ok(false,'异常',String(e&&e.stack||e));return out;}
})()
'''


async def main():
    jwt = make_token('zss')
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
