"""T-267i223 组员周报编辑表格追加【看板】首列（其他角色不增加）

用户口径（2026-12-08）：给组员的周报编辑追加一列（看板）作为首列，仅组员界面有。

断言：
  ① 组员（hfc）第44周拉取后：表头首列为「看板」，其后为「主要事项（板块）」
  ② 组员行首单元格显示看板名（经营分析工作 / 统筹事项）
  ③ 组长（kpl）表头**没有**「看板」列（列序保持原样）
  ④ 接口 /api/weekly/items 的每一行都带 board_name（历史回填也能显示看板）
"""
import asyncio
import json
import os
import subprocess
import sys
import time
import urllib.request

PORT = 10567
BASE = 'http://127.0.0.1:8100'
CHROME = r"C:\Program Files\Google\Chrome\Application\chrome.exe"
sys.path.insert(0, 'src')
os.environ.setdefault('APP_SECRET', 'local-dev-secret-not-for-production')
from app.app import make_token  # noqa: E402

PROFILE = os.path.join(os.environ.get('TEMP', '.'), 'cdp_i223_%d' % PORT)

JS = r"""
(async () => {
  var sleep=function(ms){return new Promise(function(r){setTimeout(r,ms);});};
  await sleep(1500); switchPage('weekly'); await sleep(3000);
  WK.week='2026年第44周'; WK.role='__ROLE__'; WK.rows=[]; wkLoadPage();
  await sleep(3000);
  if('__ROLE__'==='member'){ try{ await wkPull('owner'); }catch(e){} await sleep(2200); }
  var out={role:'__ROLE__'};
  var ths=[].slice.call(document.querySelectorAll('#wkRows .wk-tbl th')).map(function(e){return (e.textContent||'').trim();});
  out.ths=ths;
  var trs=[].slice.call(document.querySelectorAll('#wkRows .wk-tbl tr'));
  if(trs.length>1){
    out.firstRow=[].slice.call(trs[1].querySelectorAll('td')).map(function(e){return (e.textContent||'').trim();});
  }
  out.rows=(WK.rows||[]).map(function(r){return {board:r.board,board_name:r.board_name||'',item:r.item};});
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

    # ④ 接口带 board_name
    try:
        r = urllib.request.Request(BASE + '/api/weekly/items?report_id=1745',
                                   headers={'Authorization': 'Bearer ' + make_token('admin')})
        d = json.loads(urllib.request.urlopen(r, timeout=20).read())
        items = d.get('items') or []
        ok(bool(items) and all('board_name' in x for x in items),
           '④ /api/weekly/items 每行带 board_name',
           {'n': len(items), 'sample': items[0].get('board_name') if items else None})
    except Exception as e:
        ok(False, '④ 接口检查异常', str(e))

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

            async def run_as(acc, role):
                await send('Network.setCookie', {'name': 'tk', 'value': make_token(acc),
                                                 'domain': '127.0.0.1', 'path': '/',
                                                 'httpOnly': False, 'sameSite': 'Lax'})
                await send('Page.navigate', {'url': BASE + '/?v=%d' % int(time.time())})
                await asyncio.sleep(6)
                r = await send('Runtime.evaluate',
                               {'expression': JS.replace('__ROLE__', role),
                                'returnByValue': True, 'awaitPromise': True})
                return json.loads(r.get('result', {}).get('value') or '{}')

            await send('Page.enable'); await send('Runtime.enable'); await send('Network.enable')
            await send('Emulation.setDeviceMetricsOverride',
                       {'width': 1440, 'height': 980, 'deviceScaleFactor': 1, 'mobile': False})
            await send('Network.setCacheDisabled', {'cacheDisabled': True})

            # ① 组员
            d = await run_as('hfc', 'member')
            ths = d.get('ths') or []
            ok(ths[:2] == ['看板', '主要事项（板块）'], '① 组员表头首列为「看板」', ths)
            row0 = d.get('firstRow') or []
            ok(bool(row0) and row0[0] in ('经营分析工作', '统筹事项'),
               '② 组员行首单元格显示看板名', row0[:3])
            boards = [x.get('board_name') for x in (d.get('rows') or [])]
            ok(len(boards) == len([b for b in boards if b]), '②b 每行都有看板名', boards)

            # ③ 组长
            d2 = await run_as('kpl', 'group_leader')
            ths2 = d2.get('ths') or []
            ok('看板' not in ths2, '③ 组长表头没有「看板」列', ths2)
            ok(ths2[:1] == ['主要事项（板块）'], '③b 组长列序保持原样', ths2)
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
