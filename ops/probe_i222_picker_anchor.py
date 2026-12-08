"""T-267i222 板块筛选「负责人 / 参与人」弹窗定位修复

用户反馈（2026-12-08 截图）：点负责人/参与人，人员树弹窗跑到页面左上角。

根因：板块筛选栏在 T-267i193 被压缩成「纯标签按钮」（`.toolbar-left .cf-field{display:none}`），
点击标签经事件委托转发给**隐藏的 input** → 锚点 rect 恒为 0×0 → openTreePick 把面板
定位到 (4,4)。修复：openTreePick 在锚点无尺寸时向上找第一个有尺寸的祖先
（.cf-field → .combo-filter 按钮）作为定位基准。

断言：
  ① 负责人弹窗水平对齐按钮（left 差 ≤ 12）、垂直紧贴按钮下方（top ≈ 按钮 bottom）
  ② 参与人弹窗同上
  ③ 两者都不在视口左上角（不是 (4,4)）
"""
import asyncio
import json
import os
import subprocess
import sys
import time
import urllib.request

PORT = 10557
BASE = 'http://127.0.0.1:8100'
CHROME = r"C:\Program Files\Google\Chrome\Application\chrome.exe"
sys.path.insert(0, 'src')
os.environ.setdefault('APP_SECRET', 'local-dev-secret-not-for-production')
from app.app import make_token  # noqa: E402

PROFILE = os.path.join(os.environ.get('TEMP', '.'), 'cdp_i222_%d' % PORT)
BOARD = 'B1796694404820'      # 统筹事项（板块「案例」有负责人/参与人，筛选候选非空）

JS = r"""
(async () => {
  var sleep=function(ms){return new Promise(function(r){setTimeout(r,ms);});};
  await sleep(2000); switchPage('workbench'); await sleep(1200);
  if(!curBoards.has('__BID__')) pickBoard('__BID__');
  await sleep(2500);
  var out={};
  function wrapRect(id){var w=document.getElementById(id);var r=w.getBoundingClientRect();
    return {l:Math.round(r.left),t:Math.round(r.top),w:Math.round(r.width),h:Math.round(r.height),b:Math.round(r.bottom)};}
  function panelRect(){var p=document.querySelector('.tree-pick');if(!p)return null;
    var r=p.getBoundingClientRect();return {l:Math.round(r.left),t:Math.round(r.top),w:Math.round(r.width),h:Math.round(r.height)};}
  var o=wrapRect('personFilterWrap'); out.ownerWrap=o;
  document.querySelector('#personFilterWrap .cf-label').click();
  await sleep(1600);
  out.ownerPanel=panelRect();
  if(window.TREE_PICK)closeTreePick(); await sleep(300);
  var c=wrapRect('ccFilterWrap'); out.ccWrap=c;
  document.querySelector('#ccFilterWrap .cf-label').click();
  await sleep(1600);
  out.ccPanel=panelRect();
  if(window.TREE_PICK)closeTreePick();
  return JSON.stringify(out);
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

            await send('Page.enable'); await send('Runtime.enable'); await send('Network.enable')
            await send('Emulation.setDeviceMetricsOverride',
                       {'width': 1440, 'height': 980, 'deviceScaleFactor': 1, 'mobile': False})
            await send('Network.setCacheDisabled', {'cacheDisabled': True})
            await send('Network.setCookie', {'name': 'tk', 'value': make_token('admin'),
                                             'domain': '127.0.0.1', 'path': '/',
                                             'httpOnly': False, 'sameSite': 'Lax'})
            await send('Page.navigate', {'url': BASE + '/?v=%d' % int(time.time())})
            await asyncio.sleep(6)
            r = await send('Runtime.evaluate',
                           {'expression': JS.replace('__BID__', BOARD),
                            'returnByValue': True, 'awaitPromise': True})
            d = json.loads(r.get('result', {}).get('value') or '{}')
            if not d:
                ok(False, '探针无返回', r.get('exceptionDetails'))
            else:
                for key, name in (('owner', '负责人'), ('cc', '参与人')):
                    wrap, panel = d.get(key + 'Wrap') or {}, d.get(key + 'Panel') or {}
                    ok(bool(panel), '① %s 弹窗已打开' % name, panel)
                    if not panel:
                        continue
                    ok(abs(panel.get('l', 0) - wrap.get('l', 0)) <= 12,
                       '① %s 弹窗水平对齐按钮' % name, {'panel': panel.get('l'), 'btn': wrap.get('l')})
                    ok(abs(panel.get('t', 0) - (wrap.get('b', 0) + 4)) <= 20,
                       '① %s 弹窗紧贴按钮下方' % name, {'panelTop': panel.get('t'), 'btnBottom': wrap.get('b')})
                    ok(panel.get('t', 0) > 100 and panel.get('l', 0) > 100,
                       '③ %s 弹窗不在视口左上角' % name, {'t': panel.get('t'), 'l': panel.get('l')})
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
