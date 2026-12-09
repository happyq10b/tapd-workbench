"""T-267i211 周报：组长视角合并两组成员 + 姓名后「小组」列；移除顶栏「视角」下拉

用户口径（2026-12-08）：顶栏「视角」下拉与流程条切换冲突 → 去掉；组长直接展示两组成员，
组员名字后加一列小组名称（「我」行不加）。

断言：
  ① 顶栏不再出现「视角」下拉
  ② 组长（kpl）集成列表 = 5 名下级（内控组 1 + 统筹 4）
  ③ 每名下级的小组列 = 内控组 / 统筹
  ④ 【我】行小组列为空
  ⑤ 流程条仍可切换「我·组长 / 我·部门文书 / 我·中心文书」
"""
import asyncio
import json
import os
import subprocess
import sys
import time
import urllib.request

PORT = 10327
BASE = 'http://127.0.0.1:8100'
CHROME = r"C:\Program Files\Google\Chrome\Application\chrome.exe"
sys.path.insert(0, 'src')
os.environ.setdefault('APP_SECRET', 'local-dev-secret-not-for-production')
from app.app import make_token  # noqa: E402

PROFILE = os.path.join(os.environ.get('TEMP', '.'), 'cdp_i211_%d' % PORT)

JS = r"""
(async () => {
  var sleep=function(ms){return new Promise(function(r){setTimeout(r,ms);});};
  await sleep(1500);
  switchPage('weekly');
  await sleep(3200);
  var out={};
  out.hasRoleSel=!!document.getElementById('wkRoleSel');
  /* T-267i247-fix（2026-12-09）：周报默认视角=**最高层级岗位**（kpl=中心文书，下级=各部门长）——
     本探针断言的是「组长视角」的下级名单，需先点流程条「我·组长」切换视角（与 _weekly_context 默认口径一致）。 */
  var steps=[].slice.call(document.querySelectorAll('#wkTopFlow .wx-step.mine'));
  var gl=steps.filter(function(e){return (e.textContent||'').indexOf('组长')>=0;})[0];
  out.glStep=gl?gl.textContent.trim():null;
  if(gl){gl.click(); await sleep(3000);}
  var rows=[].slice.call(document.querySelectorAll('#wkChildrenBrief .wk-child.wk-grid'));
  out.rows=rows.map(function(r){
    var n=r.querySelector('.wk-name');
    var g=r.querySelector('.wk-grp');
    return {name:n?n.textContent.trim():'', grp:g?g.textContent.trim():null};
  });
  // 流程条上的「我」环节
  out.chain=[].slice.call(document.querySelectorAll('#wkTopFlow .wx-step.mine, #wkTopFlow .wx-step.now'))
    .map(function(e){return e.textContent.trim();});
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

            await send('Page.enable'); await send('Runtime.enable'); await send('Network.enable')
            await send('Emulation.setDeviceMetricsOverride',
                       {'width': 1440, 'height': 980, 'deviceScaleFactor': 1, 'mobile': False})
            await send('Network.setCacheDisabled', {'cacheDisabled': True})
            await send('Network.setCookie', {'name': 'tk', 'value': make_token('kpl'),
                                             'domain': '127.0.0.1', 'path': '/',
                                             'httpOnly': False, 'sameSite': 'Lax'})
            await send('Page.navigate', {'url': BASE + '/?v=%d' % int(time.time())})
            await asyncio.sleep(6)
            r = await send('Runtime.evaluate', {'expression': JS, 'returnByValue': True,
                                                'awaitPromise': True})
            d = json.loads(r.get('result', {}).get('value') or '{}')

            rows = d.get('rows') or []
            subs = [x for x in rows if x.get('name') != '我']
            me = [x for x in rows if x.get('name') == '我']
            ok(d.get('hasRoleSel') is False, '① 顶栏无「视角」下拉', d.get('hasRoleSel'))
            ok(len(subs) == 5, '② 组长集成列表=5 名下级', [x.get('name') for x in subs])
            ok({(x.get('name'), x.get('grp')) for x in subs} ==
               {('施志娴', '内控组'), ('苏春景', '统筹'), ('杜诗煜', '统筹'),
                ('张珊珊', '统筹'), ('贺凡成', '统筹')},
               '③ 每行小组名称正确', [(x.get('name'), x.get('grp')) for x in subs])
            ok(bool(me) and (me[0].get('grp') or '') == '', '④ 【我】行小组列为空', me)
            ok(any('我' in c for c in (d.get('chain') or [])), '⑤ 流程条仍显示可切换的「我」环节',
               d.get('chain'))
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
