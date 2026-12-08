"""T-267i215 组员不得合并周报（跨看板分流保护）

用户口径（2026-12-08）：一个人可能是不同看板的小组组员，周报要按「事项链接」分流到
不同看板组长 —— 因此**组员不能执行合并**（合并会把跨看板事项揉成一行）。

断言：
  ① 组员（llq）勾选态：类别标题**没有【合并】按钮**
  ② 直接调用合并入口 → 提示「组员不支持合并」，行数不变
  ③ 组长（kpl）勾选态：类别标题**有【合并】按钮**
（纯前端校验：行集直接注入编辑区，不写库）
"""
import asyncio
import json
import os
import subprocess
import sys
import time
import urllib.request

PORT = 10367
BASE = 'http://127.0.0.1:8100'
CHROME = r"C:\Program Files\Google\Chrome\Application\chrome.exe"
sys.path.insert(0, 'src')
os.environ.setdefault('APP_SECRET', 'local-dev-secret-not-for-production')
from app.app import make_token  # noqa: E402

WEEK = '2024年第12周'
PROFILE = os.path.join(os.environ.get('TEMP', '.'), 'cdp_i215_%d' % PORT)

JS = r"""
(async () => {
  var sleep=function(ms){return new Promise(function(r){setTimeout(r,ms);});};
  await sleep(1500); switchPage('weekly'); await sleep(2800);
  WK.week='__WEEK__'; WK.role='__ROLE__'; WK.rows=[]; wkLoadPage();
  await sleep(2400);
  WK.rows=[
    {category:'日常',board:'同业对标研究',item:'同业毛利率对比分析',progress:'进展 a',src_card:'1162069799900000061',_grp:'p1'},
    {category:'日常',board:'月度经营分析',item:'5月经营指标汇总与偏差分析',progress:'进展 b',src_card:'1162069799000068968',_grp:'p1'}
  ];
  if(typeof wkRefreshRows==='function')wkRefreshRows();
  await sleep(400);
  var before=WK.rows.length;
  if(typeof wkPickEnter==='function')wkPickEnter();
  await sleep(500);
  var mergeBtns=[].slice.call(document.querySelectorAll('.wk-catbtns button')).filter(function(b){return b.textContent.trim()==='合并';});
  var t=document.getElementById('toast');
  if(typeof wkPickToggle==='function'){wkPickToggle(0,true);wkPickToggle(1,true);}
  await sleep(150);
  try{ wkMergeRows('日常'); }catch(e){}
  await sleep(500);
  return JSON.stringify({before:before, after:WK.rows.length, mergeBtns:mergeBtns.length,
    toast:t?t.textContent:'', role:WK.info&&WK.info.ctx?WK.info.ctx.role_key:null});
})()
"""


async def main():
    import shutil
    import websockets

    fails = 0
    total = [0]

    def ok(cond, label, extra=None):
        nonlocal fails
        total[0] += 1
        print(('PASS ' if cond else 'FAIL ') + label
              + ((' | ' + json.dumps(extra, ensure_ascii=False)) if extra is not None else ''))
        if not cond:
            fails += 1

    shutil.rmtree(PROFILE, ignore_errors=True)
    proc = subprocess.Popen(
        [CHROME, '--headless=new', '--disable-gpu', '--no-first-run',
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

            await load_as('llq')
            r = await send('Runtime.evaluate',
                           {'expression': JS.replace('__WEEK__', WEEK).replace('__ROLE__', 'member'),
                            'returnByValue': True, 'awaitPromise': True})
            d = json.loads(r.get('result', {}).get('value') or '{}')
            ok(d.get('role') == 'member', '① 组员视角', d.get('role'))
            ok(d.get('mergeBtns') == 0, '①b 组员勾选态无【合并】按钮', d)
            ok('组员不支持合并' in (d.get('toast') or ''), '② 直接调合并被拦截并提示', d.get('toast'))
            ok(d.get('before') == 2 and d.get('after') == 2, '②b 行数未变化', d)

            await load_as('kpl')
            r = await send('Runtime.evaluate',
                           {'expression': JS.replace('__WEEK__', WEEK).replace('__ROLE__', 'group_leader'),
                            'returnByValue': True, 'awaitPromise': True})
            d2 = json.loads(r.get('result', {}).get('value') or '{}')
            ok(d2.get('role') == 'group_leader' and d2.get('mergeBtns') >= 1,
               '③ 组长勾选态有【合并】按钮', d2)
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
