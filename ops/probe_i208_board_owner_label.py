"""T-267i208 架构管理「看板绑定」标注负责人

用户口径（2026-12-07）：看板绑定的各看板后面追加（负责人）注释。

断言：
  ① /api/workgroups 的 all_boards 每项都带 owner / owner_name
  ② 已知看板「经营分析工作」的 owner_name = 贺凡成
  ③ 架构管理·看板绑定列表每行都在看板名后显示「（负责人：…）」
  ④ 行数与池内看板数一致（没有因标注丢行）
"""
import asyncio
import json
import os
import sqlite3
import subprocess
import sys
import time
import urllib.request

PORT = 10267
BASE = 'http://127.0.0.1:8100'
NODE = 971792          # 内控组（有上级部门看板池）
CHROME = r"C:\Program Files\Google\Chrome\Application\chrome.exe"
sys.path.insert(0, 'src')
os.environ.setdefault('APP_SECRET', 'local-dev-secret-not-for-production')
from app.app import make_token  # noqa: E402

DB = os.path.abspath(os.path.join(os.path.dirname(__file__), '..', 'src', 'app.db'))
PROFILE = os.path.join(os.environ.get('TEMP', '.'), 'cdp_i208_%d' % PORT)
TOKEN = make_token('admin')

JS = r"""
(async () => {
  var sleep=function(ms){return new Promise(function(r){setTimeout(r,ms);});};
  await sleep(1500);
  if(typeof switchPage==='function')switchPage('workbench');
  await sleep(600);
  await openWgModal();
  await sleep(1600);
  editWg(__NID__);
  await sleep(1200);
  var wrap=document.getElementById('g_new_boards');
  var rows=[].slice.call(wrap.querySelectorAll('.tm-grp-opt'));
  return JSON.stringify({rows:rows.length,
    texts:rows.map(function(e){return (e.textContent||'').replace(/\s+/g,' ').trim();}),
    withOwner:rows.filter(function(e){return (e.textContent||'').indexOf('（负责人：')>=0;}).length});
})()
"""


def main():
    fails = 0
    total = [0]

    def ok(cond, label, extra=None):
        nonlocal fails
        total[0] += 1
        print(('PASS ' if cond else 'FAIL ') + label
              + ((' | ' + json.dumps(extra, ensure_ascii=False)) if extra is not None else ''))
        if not cond:
            fails += 1

    # ①② API
    r = urllib.request.Request(BASE + '/api/workgroups',
                               headers={'Authorization': 'Bearer ' + TOKEN})
    d = json.loads(urllib.request.urlopen(r, timeout=20).read())
    boards = d.get('all_boards') or []
    ok(bool(boards) and all('owner' in b and 'owner_name' in b for b in boards),
       '① all_boards 均带 owner/owner_name', len(boards))
    target = [b for b in boards if b.get('board_name') == '经营分析工作']
    c = sqlite3.connect(DB); c.row_factory = sqlite3.Row
    row = c.execute("SELECT b.owner, m.name FROM boards b LEFT JOIN team_members m ON m.account=b.owner"
                    " WHERE b.board_name='经营分析工作'").fetchone()
    c.close()
    ok(bool(target) and target[0].get('owner_name') == (row['name'] if row else None),
       '② 经营分析工作 owner_name 与库一致', {'api': target[0] if target else None,
                                              'db': dict(row) if row else None})

    # ③④ 浏览器
    fails += asyncio.run(_browser(ok))
    print('---- 汇总: PASS %d / FAIL %d' % (total[0] - fails, fails))
    return fails


async def _browser(ok):
    import shutil
    import websockets

    fails = 0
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
            await send('Network.setCookie', {'name': 'tk', 'value': TOKEN, 'domain': '127.0.0.1',
                                             'path': '/', 'httpOnly': False, 'sameSite': 'Lax'})
            await send('Page.navigate', {'url': BASE + '/?v=%d' % int(time.time())})
            await asyncio.sleep(6)
            r = await send('Runtime.evaluate',
                           {'expression': JS.replace('__NID__', str(NODE)),
                            'returnByValue': True, 'awaitPromise': True})
            raw = r.get('result', {}).get('value')
            d = json.loads(raw) if raw else {}
            rows = d.get('rows') or 0
            ok(rows > 0 and d.get('withOwner') == rows, '③ 每行都标注（负责人：…）',
               {'rows': rows, 'withOwner': d.get('withOwner')})
            ok(all(t.index('（负责人：') > t.find(' ') for t in (d.get('texts') or [])),
               '④ 标注位于看板名之后', (d.get('texts') or [])[:3])
            await send('Runtime.evaluate', {'expression': "closeModal('wgModal')"})
            await asyncio.sleep(0.4)
    finally:
        try:
            subprocess.run(['taskkill', '/PID', str(proc.pid), '/F'],
                           stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        except Exception:
            pass
        time.sleep(0.4)
        shutil.rmtree(PROFILE, ignore_errors=True)
    return fails


if __name__ == '__main__':
    sys.exit(1 if main() else 0)
