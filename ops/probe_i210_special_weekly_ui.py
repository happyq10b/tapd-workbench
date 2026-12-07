"""T-267i210 专项小组周报：前端「视角」切换（组长 / 组员）

断言：
  ① kpl 打开周报 → 默认锚「组长 · 内控组」，顶栏出现「视角」下拉
  ② 下拉含「组长 · 统筹」（pick = group_leader@972296）
  ③ 切到统筹 → 上下文节点=统筹，下级出现 4 名专项成员
  ④ 切回内控组 → 下级只剩内控组成员
  ⑤ scj（预算组员 + 专项组员）→ 下拉含「组员 · 预算组 / 组员 · 统筹」，可切到统筹
"""
import asyncio
import json
import os
import subprocess
import sys
import time
import urllib.request

PORT = 10297
BASE = 'http://127.0.0.1:8100'
SP = 972296
CTRL = 971792
CHROME = r"C:\Program Files\Google\Chrome\Application\chrome.exe"
sys.path.insert(0, 'src')
os.environ.setdefault('APP_SECRET', 'local-dev-secret-not-for-production')
from app.app import make_token  # noqa: E402

PROFILE = os.path.join(os.environ.get('TEMP', '.'), 'cdp_i210_%d' % PORT)

JS_KPL = r"""
(async () => {
  var sleep=function(ms){return new Promise(function(r){setTimeout(r,ms);});};
  await sleep(1500);
  switchPage('weekly');
  await sleep(3200);
  var out={};
  function sel(){return document.getElementById('wkRoleSel');}
  var s=sel();
  out.hasSel=!!s;
  out.opts=s?[].slice.call(s.options).map(function(o){return {v:o.value,t:o.textContent};}):[];
  out.ctxNode=WK.info&&WK.info.ctx?WK.info.ctx.node_id:null;
  out.ctxRole=WK.info&&WK.info.ctx?WK.info.ctx.role_key:null;
  out.selected=s?s.value:null;
  out.children=(WK.info&&WK.info.children?WK.info.children:[]).map(function(c){return c.name;});
  // 切到统筹
  if(s){
    s.value='group_leader@__SP__';
    s.dispatchEvent(new Event('change'));
  }
  await sleep(2600);
  out.afterNode=WK.info&&WK.info.ctx?WK.info.ctx.node_id:null;
  out.afterRole=WK.info&&WK.info.ctx?WK.info.ctx.role_key:null;
  out.afterChildren=(WK.info&&WK.info.children?WK.info.children:[]).map(function(c){return c.name;});
  // 切回内控组
  var s2=sel();
  if(s2){s2.value='group_leader@__CTRL__';s2.dispatchEvent(new Event('change'));}
  await sleep(2400);
  out.backNode=WK.info&&WK.info.ctx?WK.info.ctx.node_id:null;
  out.backChildren=(WK.info&&WK.info.children?WK.info.children:[]).map(function(c){return c.name;});
  return JSON.stringify(out);
})()
"""

JS_SCJ = r"""
(async () => {
  var sleep=function(ms){return new Promise(function(r){setTimeout(r,ms);});};
  await sleep(2000);
  switchPage('weekly');
  await sleep(3200);
  var s=document.getElementById('wkRoleSel');
  var out={hasSel:!!s, opts:s?[].slice.call(s.options).map(function(o){return {v:o.value,t:o.textContent};}):[],
    ctxNode:WK.info&&WK.info.ctx?WK.info.ctx.node_id:null};
  if(s){s.value='member@__SP__';s.dispatchEvent(new Event('change'));}
  await sleep(2400);
  out.afterNode=WK.info&&WK.info.ctx?WK.info.ctx.node_id:null;
  out.afterRole=WK.info&&WK.info.ctx?WK.info.ctx.role_key:null;
  return JSON.stringify(out);
})()
"""


async def main():
    import shutil
    import websockets

    shutil.rmtree(PROFILE, ignore_errors=True)
    proc = subprocess.Popen(
        [CHROME, '--headless=new', '--disable-gpu', '--no-first-run',
         '--remote-debugging-port=%d' % PORT, '--user-data-dir=' + PROFILE,
         '--no-proxy-server', '--window-size=1440,980', 'about:blank'],
        stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    fails = 0
    total = [0]

    def ok(cond, label, extra=None):
        nonlocal fails
        total[0] += 1
        print(('PASS ' if cond else 'FAIL ') + label
              + ((' | ' + json.dumps(extra, ensure_ascii=False)) if extra is not None else ''))
        if not cond:
            fails += 1

    try:
        for _ in range(60):
            try:
                urllib.request.urlopen('http://127.0.0.1:%d/json/version' % PORT, timeout=2)
                break
            except Exception:
                time.sleep(0.5)
        targets = json.loads(urllib.request.urlopen('http://127.0.0.1:%d/json' % PORT, timeout=5).read())
        ws_url = [x['webSocketDebuggerUrl'] for x in targets if x.get('type') == 'page'][0]
        async with websockets.connect(ws_url, max_size=40 * 1024 * 1024) as ws:
            seq = 0

            async def send(method, params=None):
                nonlocal seq
                seq += 1
                await ws.send(json.dumps({'id': seq, 'method': method, 'params': params or {}}))
                while True:
                    msg = json.loads(await ws.recv())
                    if msg.get('id') == seq:
                        return msg.get('result', {})

            async def load_as(acc):
                await send('Network.setCookie', {'name': 'tk', 'value': make_token(acc),
                                                 'domain': '127.0.0.1', 'path': '/',
                                                 'httpOnly': False, 'sameSite': 'Lax'})
                await send('Page.navigate', {'url': BASE + '/?v=%d' % int(time.time())})
                await asyncio.sleep(6)

            await send('Page.enable'); await send('Runtime.enable'); await send('Network.enable')
            await send('Emulation.setDeviceMetricsOverride',
                       {'width': 1440, 'height': 980, 'deviceScaleFactor': 1, 'mobile': False})
            await send('Network.setCacheDisabled', {'cacheDisabled': True})

            await load_as('kpl')
            r = await send('Runtime.evaluate',
                           {'expression': JS_KPL.replace('__SP__', str(SP)).replace('__CTRL__', str(CTRL)),
                            'returnByValue': True, 'awaitPromise': True})
            d = json.loads(r.get('result', {}).get('value') or '{}')
            ok(d.get('hasSel') is True, '① 顶栏出现「视角」下拉', d.get('opts'))
            ok(d.get('ctxNode') == CTRL and d.get('ctxRole') == 'group_leader',
               '①b 默认锚组长·内控组', {'node': d.get('ctxNode'), 'role': d.get('ctxRole')})
            ok(any(o.get('v') == 'group_leader@%d' % SP for o in (d.get('opts') or [])),
               '② 下拉含「组长 · 统筹」', d.get('opts'))
            ok(d.get('afterNode') == SP and d.get('afterRole') == 'group_leader',
               '③ 切到统筹生效', {'node': d.get('afterNode')})
            ok(set(d.get('afterChildren') or []) == {'苏春景', '杜诗煜', '张珊珊', '贺凡成'},
               '③b 统筹下级=4 名专项成员', d.get('afterChildren'))
            ok(d.get('backNode') == CTRL and set(d.get('backChildren') or []) == {'施志娴'},
               '④ 切回内控组恢复', {'node': d.get('backNode'), 'c': d.get('backChildren')})

            await load_as('scj')
            r = await send('Runtime.evaluate',
                           {'expression': JS_SCJ.replace('__SP__', str(SP)),
                            'returnByValue': True, 'awaitPromise': True})
            d2 = json.loads(r.get('result', {}).get('value') or '{}')
            opts = d2.get('opts') or []
            ok(any(o.get('v') == 'member@%d' % SP for o in opts), '⑤ scj 下拉含「组员 · 统筹」', opts)
            ok(d2.get('afterNode') == SP and d2.get('afterRole') == 'member',
               '⑤b scj 可切到专项组员视角', {'node': d2.get('afterNode'), 'role': d2.get('afterRole')})
    finally:
        try:
            subprocess.run(['taskkill', '/PID', str(proc.pid), '/F'],
                           stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        except Exception:
            pass
        time.sleep(0.4)
        shutil.rmtree(PROFILE, ignore_errors=True)
    print('---- 汇总: PASS %d / FAIL %d' % (total[0] - fails, fails))
    return fails


if __name__ == '__main__':
    sys.exit(1 if asyncio.run(main()) else 0)
