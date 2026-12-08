"""T-267i219 看板管理左侧筛选栏追加「参与人」筛选（参照负责人）

用户口径（2026-12-08 截图）：在「负责人」右侧的空位追加「参与人」筛选。

断言：
  ① 筛选栏出现「参与人」，与「负责人」同一行、位于其右侧
  ② 默认显示「全部」；控件为与负责人同款的原生 select 外观
  ③ 选参与人 kpl → 列表只剩 participants 含 kpl 的看板（展示案例 / 统筹事项）
  ④ 选中后按钮显示人名；清空恢复全量
  ⑤ 点击控件可打开组织架构树（bcPickPartFilter）
  ⑥ 负责人筛选仍正常（互不影响）
"""
import asyncio
import json
import os
import sqlite3
import subprocess
import sys
import time
import urllib.request

PORT = 10477
BASE = 'http://127.0.0.1:8100'
CHROME = r"C:\Program Files\Google\Chrome\Application\chrome.exe"
sys.path.insert(0, 'src')
os.environ.setdefault('APP_SECRET', 'local-dev-secret-not-for-production')
from app.app import make_token  # noqa: E402

PROFILE = os.path.join(os.environ.get('TEMP', '.'), 'cdp_i219_%d' % PORT)
BID = 'B1796367023091'

JS = r"""
(async () => {
  var sleep=function(ms){return new Promise(function(r){setTimeout(r,ms);});};
  await sleep(1500); switchPage('workbench'); await sleep(500);
  var out={};
  await openBoardConfigModalFor('__BID__'); await sleep(1500);
  out.labels=[].slice.call(document.querySelectorAll('#bcFilter .lab')).map(function(e){return e.textContent.trim();});
  var boxO=document.getElementById('bcf_owner_box'), boxP=document.getElementById('bcf_part_box');
  out.hasPartBox=!!boxP;
  var lo=boxO?boxO.closest('.bc-filter-row').querySelector('.lab'):null;
  var lp=boxP?boxP.closest('.bc-filter-row').querySelector('.lab'):null;
  if(lo&&lp){
    var ro=lo.getBoundingClientRect(), rp=lp.getBoundingClientRect();
    out.sameRow=Math.abs(ro.top-rp.top)<2;
    out.rightOf=rp.left>ro.left+40;
  }
  var p=document.getElementById('bcf_part');
  out.hasPartSel=!!p;
  out.defaultText=p?p.options[p.selectedIndex].text:null;
  out.totalRows=document.querySelectorAll('#bcList .bc-item').length;

  // ③ 参与人 = 柯培琳（kpl）
  BC_FILTER.part='kpl'; renderPartFilterBtn(); renderBoardList(); await sleep(400);
  var items=[].slice.call(document.querySelectorAll('#bcList .bc-item'));
  out.kplRows=items.length;
  out.kplNames=items.map(function(e){
    var n=e.querySelector('.bc-name, .bc-item-name, div');
    return (e.textContent||'').replace(/\s+/g,' ').slice(0,24);
  });
  var p2=document.getElementById('bcf_part');
  out.labelAfter=p2?p2.options[0].text:null;

  // ④ 清空恢复
  BC_FILTER.part=''; renderPartFilterBtn(); renderBoardList(); await sleep(400);
  out.backRows=document.querySelectorAll('#bcList .bc-item').length;

  // ⑥ 负责人筛选仍正常
  BC_FILTER.owner='dsy'; renderOwnerFilterBtn(); renderBoardList(); await sleep(400);
  out.ownerRows=document.querySelectorAll('#bcList .bc-item').length;
  BC_FILTER.owner=''; renderOwnerFilterBtn(); renderBoardList(); await sleep(300);

  // ⑤ 树弹窗可打开
  await bcPickPartFilter(document.getElementById('bcf_part')); await sleep(900);
  out.treeOpen=!!(window.TREE_PICK&&TREE_PICK.panel);
  if(out.treeOpen)closeTreePick();
  await sleep(200);
  closeModal('boardConfigModal');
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

    # 期望值直接从库里算（管理员看全部看板）
    c = sqlite3.connect('src/app.db')
    all_n = c.execute("SELECT COUNT(*) FROM boards").fetchone()[0]
    kpl_n = c.execute("SELECT COUNT(*) FROM boards WHERE participants LIKE '%kpl%'").fetchone()[0]
    dsy_n = c.execute("SELECT COUNT(*) FROM boards WHERE owner='dsy'").fetchone()[0]
    c.close()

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
                           {'expression': JS.replace('__BID__', BID),
                            'returnByValue': True, 'awaitPromise': True})
            d = json.loads(r.get('result', {}).get('value') or '{}')
            if not d:
                ok(False, '探针无返回', r.get('exceptionDetails'))
            else:
                ok('参与人' in (d.get('labels') or []), '① 筛选栏出现「参与人」', d.get('labels'))
                ok(d.get('sameRow') is True and d.get('rightOf') is True,
                   '①b 与负责人同一行、位于其右侧', {'sameRow': d.get('sameRow'), 'right': d.get('rightOf')})
                ok(d.get('hasPartSel') is True and d.get('defaultText') == '全部',
                   '② 默认「全部」', d.get('defaultText'))
                ok(d.get('kplRows') == kpl_n, '③ 参与人=kpl 过滤命中',
                   {'got': d.get('kplRows'), 'want': kpl_n, 'names': d.get('kplNames')})
                ok(d.get('labelAfter') == '柯培琳', '④ 选中后显示人名', d.get('labelAfter'))
                ok(d.get('backRows') == all_n, '④b 清空恢复全量',
                   {'got': d.get('backRows'), 'want': all_n})
                ok(d.get('ownerRows') == dsy_n, '⑥ 负责人筛选不受影响',
                   {'got': d.get('ownerRows'), 'want': dsy_n})
                ok(d.get('treeOpen') is True, '⑤ 点击可打开组织架构树')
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
