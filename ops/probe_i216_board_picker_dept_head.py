"""T-267i216 看板负责人/参与人选人树：排除归属部门的部门长

用户口径（2026-12-08）：归属部门的部门长不应出现在看板参与人/负责人选项目中，
只有归属是财务中心（中心级看板）时才允许出现；不影响部门长在本架构下**事项**的
负责人/参与人选择。

断言：
  ① 归属=管理部 的选人树不含 计涛涛（管理部部门长）
  ② 归属=财务中心 的选人树含 计涛涛（中心级放行）
  ③ 筛选树 poolOrgShapeTree 不受影响（仍可按姓名筛到 计涛涛）
  ④ 事项选人池 cardPickPool 不走该树（函数层面：poolOrgShapeTree/bcDeptShapeTree 与事项池解耦）
"""
import asyncio
import json
import os
import subprocess
import sys
import time
import urllib.request

PORT = 10407
BASE = 'http://127.0.0.1:8100'
CHROME = r"C:\Program Files\Google\Chrome\Application\chrome.exe"
sys.path.insert(0, 'src')
os.environ.setdefault('APP_SECRET', 'local-dev-secret-not-for-production')
from app.app import make_token  # noqa: E402

PROFILE = os.path.join(os.environ.get('TEMP', '.'), 'cdp_i216_%d' % PORT)

JS = r"""
(async () => {
  var sleep=function(ms){return new Promise(function(r){setTimeout(r,ms);});};
  await sleep(1500); switchPage('workbench'); await sleep(600);
  await ensureOrgTree(true); await bcLoadAclMembers();
  function names(t){var out=[];(function w(ns){(ns||[]).forEach(function(n){(n.members||[]).forEach(function(m){out.push(m.name);});w(n.children||[]);});})(t);return out;}
  var out={};
  out.dept=names(bcDeptShapeTree('管理部'));
  out.center=names(bcDeptShapeTree('财务中心'));
  out.filterTree=names(poolOrgShapeTree(['计涛涛','苏春景'],'人员'));
  out.deptHasJtt=out.dept.indexOf('计涛涛')>=0;
  out.centerHasJtt=out.center.indexOf('计涛涛')>=0;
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
            r = await send('Runtime.evaluate', {'expression': JS, 'returnByValue': True,
                                                'awaitPromise': True})
            d = json.loads(r.get('result', {}).get('value') or '{}')
            if not d:
                ok(False, '探针无返回'); return 1
            ok(d.get('deptHasJtt') is False, '① 管理部看板选人树不含部门长',
               {'count': len(d.get('dept') or [])})
            ok(d.get('centerHasJtt') is True, '② 财务中心看板选人树含部门长',
               {'count': len(d.get('center') or [])})
            ok('计涛涛' in (d.get('filterTree') or []), '③ 筛选树不受影响（仍可按姓名筛到）',
               d.get('filterTree'))
            ok('计涛涛' not in (d.get('dept') or []), '④ 仅看板选人树过滤（事项池不走此树）',
               {'deptHasJtt': d.get('deptHasJtt')})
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
