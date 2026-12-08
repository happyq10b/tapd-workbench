"""T-267i224 【看板】列范围：组员 + 组长有，部门文书及以上没有

用户口径（2026-12-08）：「也给组长页赋予看板列，但到部门文书，就不能再有了！」

断言：
  ① 组员（hfc）表格首列 = 看板
  ② 组长（kpl）表格首列 = 看板（且行内/表头一致）
  ③ 部门文书 / 部门长 / 中心文书 / 中心负责人 / 总经理 → 表头**没有**看板列
  ④ 后端 _wk_items_with_board 与集成行都能给出 board_name
"""
import asyncio
import json
import os
import subprocess
import sys
import time
import urllib.request

PORT = 10597
BASE = 'http://127.0.0.1:8100'
CHROME = r"C:\Program Files\Google\Chrome\Application\chrome.exe"
sys.path.insert(0, 'src')
os.environ.setdefault('APP_SECRET', 'local-dev-secret-not-for-production')
from app.app import make_token  # noqa: E402
import app.app as A  # noqa: E402

PROFILE = os.path.join(os.environ.get('TEMP', '.'), 'cdp_i224_%d' % PORT)

JS = r"""
(async () => {
  var sleep=function(ms){return new Promise(function(r){setTimeout(r,ms);});};
  await sleep(1500); switchPage('weekly'); await sleep(3000);
  WK.week='2026年第44周'; WK.role='__ROLE__'; WK.rows=[]; wkLoadPage();
  await sleep(3000);
  if('__ROLE__'==='member'){ try{ await wkPull('owner'); }catch(e){} await sleep(2200); }
  var out={role:(WK.info&&WK.info.ctx)?WK.info.ctx.role_key:''};
  var ths=[].slice.call(document.querySelectorAll('#wkRows .wk-tbl th')).map(function(e){return (e.textContent||'').trim();});
  out.ths=ths;
  // 角色矩阵（不依赖真实账号）：临时替换 ctx 渲染一次表头
  out.roleHasBoard={};
  var bak=WK.info;
  ['member','group_leader','dept_clerk','dept_head','center_clerk','center_head','gm'].forEach(function(rk){
    WK.info={ctx:{role_key:rk,level:1},my:null,children:[]};
    var html='';
    try{ html=wkRowsHtml(); }catch(e){ html=''; }
    out.roleHasBoard[rk]=(html.indexOf('>看板</th>')>=0);
  });
  WK.info=bak;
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

    # ④ 后端补看板名
    try:
        items = [{'src_card': 'NC1796697129751'}]     # 统筹事项 / 工作事项2
        A._wk_items_with_board(items)
        ok(items[0].get('board_name') == '统筹事项', '④ _wk_items_with_board 反查看板名',
           items[0].get('board_name'))
        m = A._wk_board_name_map(['NC1796697129751;1162069799000068968'])
        ok(bool(m), '④b 多链接批量反查', list(m.values())[:3])
    except Exception as e:
        ok(False, '④ 后端检查异常', str(e))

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

            d = await run_as('hfc', 'member')
            ok((d.get('ths') or [''])[0] == '看板', '① 组员首列=看板', (d.get('ths') or [])[:6])

            d2 = await run_as('kpl', 'group_leader')
            ok((d2.get('ths') or [''])[0] == '看板', '② 组长首列=看板', (d2.get('ths') or [])[:6])
            matrix = d2.get('roleHasBoard') or {}
            ok(matrix.get('member') is True and matrix.get('group_leader') is True,
               '②b 组员/组长均有看板列', matrix)
            bad = [r for r in ('dept_clerk', 'dept_head', 'center_clerk', 'center_head', 'gm')
                   if matrix.get(r)]
            ok(not bad, '③ 部门文书及以上没有看板列', {'has': bad, 'matrix': matrix})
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
