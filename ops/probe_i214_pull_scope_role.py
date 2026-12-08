"""T-267i214 拉取按角色限定 + 文书无【我】

用户口径（2026-12-08）：
  · 组员拉取只限「本人不是看板负责人」的看板下的板块；
  · 组长只拉「本人是看板负责人」的看板（避免同一人在组员/组长节点重复拉取）；
  · 文书角色不出现【我】勾选项。

断言：
  ① hfc 组员拉取 = 经营分析工作的两个板块（他不是该看板负责人）
  ② hfc 组长拉取 = 空（他不是任何看板负责人）→ 与组员无重叠
  ③ kpl 组长拉取 = 她负责的看板下的板块（含经营分析工作 3 个板块）
  ④ 接口 /api/weekly/pull?role=member：hfc 第36周拉到 3 条；role=group_leader 为空
  ⑤ UI：kpl 默认组长视角有【我】行；切到部门文书后【我】行消失、hasMe=false
"""
import asyncio
import json
import os
import subprocess
import sys
import time
import urllib.parse
import urllib.request

PORT = 10357
BASE = 'http://127.0.0.1:8100'
CHROME = r"C:\Program Files\Google\Chrome\Application\chrome.exe"
sys.path.insert(0, 'src')
os.environ.setdefault('APP_SECRET', 'local-dev-secret-not-for-production')
from app.app import make_token  # noqa: E402

PROFILE = os.path.join(os.environ.get('TEMP', '.'), 'cdp_i214_%d' % PORT)

JS = r"""
(async () => {
  var sleep=function(ms){return new Promise(function(r){setTimeout(r,ms);});};
  await sleep(1500); switchPage('weekly'); await sleep(3000);
  function hasMe(){return [].slice.call(document.querySelectorAll('#wkChildrenBrief .wk-name')).some(function(e){return e.textContent.trim()==='我';});}
  var out={leaderHasMe:hasMe(), leaderRole:WK.info&&WK.info.ctx?WK.info.ctx.role_key:null};
  // 切到部门文书（流程条点击）
  if(typeof wkSetRole==='function')wkSetRole('dept_clerk');
  await sleep(2800);
  out.clerkRole=WK.info&&WK.info.ctx?WK.info.ctx.role_key:null;
  out.clerkHasMe=hasMe();
  out.clerkHasMeFlag=_wkIntSel().hasMe;
  return JSON.stringify(out);
})()
"""


def pull(acc, week, role):
    q = '?week=%s&role=%s' % (urllib.parse.quote(week), urllib.parse.quote(role))
    r = urllib.request.Request(BASE + '/api/weekly/pull' + q,
                               headers={'Authorization': 'Bearer ' + make_token(acc)})
    return json.loads(urllib.request.urlopen(r, timeout=30).read())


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

    # ①~④ API
    hf_m = pull('hfc', '2026年第36周', 'member')
    hf_l = pull('hfc', '2026年第36周', 'group_leader')
    ok(len(hf_m.get('rows') or []) == 3, '① hfc 组员拉取 3 条（经营分析工作）',
       [(x.get('board'), x.get('item')) for x in (hf_m.get('rows') or [])])
    _bnames = sorted({x.get('board_name') for x in (hf_m.get('rows') or [])})
    ok(_bnames == ['经营分析工作'], '①b 只来自本人非负责人的看板', _bnames)
    ok((hf_l.get('rows') or []) == [], '② hfc 组长拉取为空（非任何看板负责人）',
       hf_l.get('rows'))
    kp_l = pull('kpl', '2026年第44周', 'group_leader')
    cols = {x.get('board') for x in (kp_l.get('rows') or [])}
    ok('同业对标研究' in cols, '③ kpl 组长可拉到经营分析工作的板块', sorted(cols))
    ok(kp_l.get('is_column_owner') is not False, '③b kpl 组长 is_column_owner=true',
       kp_l.get('is_column_owner'))

    # ⑤ UI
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
            ok(d.get('leaderHasMe') is True, '⑤ 组长视角有【我】行', d.get('leaderRole'))
            ok(d.get('clerkRole') == 'dept_clerk', '⑤b 已切到部门文书', d.get('clerkRole'))
            ok(d.get('clerkHasMe') is False, '⑤c 文书视角无【我】行', d.get('clerkHasMe'))
            ok(d.get('clerkHasMeFlag') is False, '⑤d 文书 hasMe=false（不会触发拉取）',
               d.get('clerkHasMeFlag'))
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
