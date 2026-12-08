"""T-267i226 周报历史【当前节点】按整条链计算（组长未提交不得显示部门文书）

用户反馈（2026-12-08 截图）：kpl 作为组长还没提交，历史行却显示「部门文书」。

根因：_hkFlowNode 按**单行** status 推层级（reviewed 再 +1），组员报告被组长审核后
直接显示「部门文书」；但组长自己的周报还没提交，链实际停在组长。
修复：按本周全部可见周报取「已到达的最高层级」，下一个层级才是当前节点。

断言：
  ① 真实页面：kpl 第44周两行（贺凡成/苏春景，组员已审核）当前节点 = 组长
  ② _wkWeekNode 单测：组员已审 → 组长；组长已提交 → 部门文书；部门文书已审 → 部门长
  ③ 只有草稿/打回 → 撰写中
"""
import asyncio
import json
import os
import subprocess
import sys
import time
import urllib.request

PORT = 10657
BASE = 'http://127.0.0.1:8100'
CHROME = r"C:\Program Files\Google\Chrome\Application\chrome.exe"
sys.path.insert(0, 'src')
os.environ.setdefault('APP_SECRET', 'local-dev-secret-not-for-production')
from app.app import make_token  # noqa: E402

PROFILE = os.path.join(os.environ.get('TEMP', '.'), 'cdp_i226_%d' % PORT)

JS = r"""
(async () => {
  var sleep=function(ms){return new Promise(function(r){setTimeout(r,ms);});};
  await sleep(1500); switchPage('weekly'); await sleep(3000);
  // kpl 现在兼任统筹2组员 → 自动锚到最低岗位（组员）；本用例要看**组长视角**
  WK.role='group_leader@972296'; WK.rows=[]; wkLoadPage(); await sleep(2800);
  document.getElementById('wktHis').click(); await sleep(3000);
  WK_H.yearSel={'2026':true};
  Object.keys(WK_H.sel||{}).forEach(function(k){delete WK_H.sel[k];});
  WK_H.sel['2026年第44周']=true;
  wkHistRender(); await sleep(900);
  var out={};
  out.rows=[].slice.call(document.querySelectorAll('#histBody .wk-hrow')).map(function(e){
    return (e.textContent||'').replace(/\s+/g,' ').trim();
  });
  // 单测
  out.unit={
    memberReviewed:_wkWeekNode([{role_key:'member',status:'reviewed'}]),
    memberSubmitted:_wkWeekNode([{role_key:'member',status:'submitted'}]),
    leaderSubmitted:_wkWeekNode([{role_key:'member',status:'reviewed'},{role_key:'group_leader',status:'submitted'}]),
    clerkReviewed:_wkWeekNode([{role_key:'member',status:'reviewed'},{role_key:'group_leader',status:'reviewed'},{role_key:'dept_clerk',status:'reviewed'}]),
    draftOnly:_wkWeekNode([{role_key:'member',status:'draft'}]),
    rejectedOnly:_wkWeekNode([{role_key:'member',status:'rejected'}])
  };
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
            await send('Network.setCookie', {'name': 'tk', 'value': make_token('kpl'),
                                             'domain': '127.0.0.1', 'path': '/',
                                             'httpOnly': False, 'sameSite': 'Lax'})
            await send('Page.navigate', {'url': BASE + '/?v=%d' % int(time.time())})
            await asyncio.sleep(6)
            r = await send('Runtime.evaluate', {'expression': JS, 'returnByValue': True,
                                                'awaitPromise': True})
            d = json.loads(r.get('result', {}).get('value') or '{}')
            rows = d.get('rows') or []
            w44 = [x for x in rows if x.startswith('贺凡成') or x.startswith('苏春景')]
            ok(bool(w44), '① 页面有第44周下级行', rows[:3])
            ok(w44 and all('组长' in x for x in w44) and not any('部门文书' in x for x in w44),
               '①b 当前节点 = 组长（不是部门文书）', w44)
            u = d.get('unit') or {}
            ok(u.get('memberReviewed') == '组长', '② 组员已审 → 组长', u.get('memberReviewed'))
            ok(u.get('memberSubmitted') == '组长', '②b 组员已提交 → 组长', u.get('memberSubmitted'))
            ok(u.get('leaderSubmitted') == '部门文书', '②c 组长已提交 → 部门文书',
               u.get('leaderSubmitted'))
            ok(u.get('clerkReviewed') == '部门长', '②d 部门文书已审 → 部门长',
               u.get('clerkReviewed'))
            ok(u.get('draftOnly') == '撰写中' and u.get('rejectedOnly') == '撰写中',
               '③ 草稿/打回不推进', {'draft': u.get('draftOnly'), 'rej': u.get('rejectedOnly')})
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
