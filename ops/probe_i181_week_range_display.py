# -*- coding: utf-8 -*-
"""T-267i181 探针：事项详情里连续周数显示为区间（2026年第3周-2026年第53周）。

验证（真实登录 admin，只读打开详情，不改数据）：
  ① 找到「跟进新船管业财系统对接事项」并打开详情
  ② 周数显示为「YYYY年第N周-YYYY年第M周」区间
  ③ data-wxc-items 仍是全量周数（>10 项）—— 仅显示层压缩
  ④ 点展开 → 显示全量（含「、」多项）+「收起」
  ⑤ 再收起 → 回到区间
  ⑥ 无 JS 报错
"""
import asyncio
import json
import os
import subprocess
import sys
import time
import urllib.request

PORT = 9647
CHROME = r"C:\Program Files\Google\Chrome\Application\chrome.exe"
BASE = 'http://127.0.0.1:8100'
OPS = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(os.path.dirname(OPS), 'src'))
os.environ.setdefault('APP_SECRET', 'local-dev-secret-not-for-production')
from app.app import make_token  # noqa: E402

PROFILE = os.path.join(os.environ.get('TEMP', '.'), 'cdp_i181_%d' % PORT)

JS = r'''
(async ()=>{
  var out=[];
  function ok(c,m,d){out.push({ok:!!c,msg:m,detail:d===undefined?null:d});}
  var sleep=function(ms){return new Promise(function(r){setTimeout(r,ms);});};
  var RANGE=/\d{4}\u5e74\u7b2c\d{1,2}\u5468-\d{4}\u5e74\u7b2c\d{1,2}\u5468/;
  try{
    window.__errs=[];
    window.addEventListener('error',function(e){window.__errs.push(String(e.message||e));});
    await sleep(1200);
    var d=await api('/api/cards?q='+encodeURIComponent('\u65b0\u8239\u7ba1\u4e1a\u8d22')+'&size=50');
    var cards=(d&&d.cards)||[];
    var c=cards.filter(function(x){return (x.card_name||'').indexOf('\u65b0\u8239\u7ba1\u4e1a\u8d22')>=0;})[0];
    ok(!!c,'① 找到目标事项',c?c.card_name:null);
    if(!c)return out;
    await openDetail(c.card_id);
    await sleep(1500);
    var el=document.querySelector('#d_meta .wxc');
    ok(!!el,'② 详情元信息含周数控件',!!el);
    if(!el)return out;
    var t=(el.textContent||'').trim();
    ok(RANGE.test(t),'②b 周数显示为区间',t);
    var items=String(el.getAttribute('data-wxc-items')||'').split('\u0001').filter(Boolean);
    ok(items.length>10,'③ 字段仍为全量周数（data-wxc-items）',items.length);

    WXC.toggle(el);await sleep(200);
    var t2=(el.textContent||'').trim();
    var more=el.querySelector('.wxc-more');
    ok(t2.indexOf('\u3001')>=0&&!!more,'④ 展开显示全量 + 「收起」',{len:t2.length,more:more?more.textContent:null});

    WXC.toggle(el);await sleep(200);
    var t3=(el.textContent||'').trim();
    ok(RANGE.test(t3),'⑤ 收起回到区间',t3);

    // 关闭详情弹窗
    if(typeof closeModal==='function'){try{closeModal('detailModal');}catch(e){}}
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
