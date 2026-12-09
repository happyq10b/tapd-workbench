"""T-267i241 看板管理「绑定情况」汇总探针（只读）

用户 2026-12-09：批量操作栏右侧的「已选 N 个」计数取消，改为绑定情况【常规 / 专项 / 闲置】。

断言：
  ① 批量栏不再出现「已选」文案（原计数已移除）
  ② 汇总文本 = 常规 18 / 专项 2 / 闲置 5（= 25 个看板，与左侧计数一致）
  ③ 三个色点颜色互不相同（常规蓝 / 专项紫 / 闲置琥珀）
  ④ 汇总与按钮同排（单行、未换行、右缘贴齐操作栏右侧）
  ⑤ 筛选后随当前列表刷新：状态=未配置 时三项之和 = 列表计数
  ⑥ 取消计数不影响勾选功能：全选后【删除所选】可用
"""
import asyncio
import json
import os
import shutil
import subprocess
import sys
import time
import urllib.request

PORT = 10722
BASE = 'http://127.0.0.1:8100'
CHROME = r"C:\Program Files\Google\Chrome\Application\chrome.exe"
sys.path.insert(0, 'src')
os.environ.setdefault('APP_SECRET', 'local-dev-secret-not-for-production')
from app.app import make_token  # noqa: E402

PROFILE = os.path.join(os.environ.get('TEMP', '.'), 'cdp_i241_%d' % PORT)

JS = r"""
(async () => {
  var sleep=function(ms){return new Promise(function(r){setTimeout(r,ms);});};
  await sleep(2200);
  await bandBoardManage(); await sleep(2600);
  var out={};
  var opbar=document.querySelector('.bc-opbar');
  out.opbarText=opbar?(opbar.textContent||'').replace(/\s+/g,' ').trim():'';
  out.hasPickCount=!!document.getElementById('bcPickCount');
  var st=document.getElementById('bcBindStat');
  out.statText=st?(st.textContent||'').replace(/\s+/g,' ').trim():'';
  out.parts=[].slice.call(st?st.querySelectorAll('.bs'):[]).map(function(x){
    return {t:(x.textContent||'').replace(/\s+/g,' ').trim(),
            dot:getComputedStyle(x.querySelector('i')).backgroundColor};
  });
  out.leftCount=(document.getElementById('bcLeftCount')||{}).textContent||'';
  /* 布局：汇总与按钮同一行、右缘贴齐 */
  var bar=document.querySelector('.bc-opbar');
  var barR=bar?bar.getBoundingClientRect():null;
  var stR=st?st.getBoundingClientRect():null;
  out.sameRow=!!(stR&&barR)&&Math.abs((stR.top+stR.height/2)-(barR.top+barR.height/2))<barR.height/2;
  out.rightGap=stR?Math.round(barR.right-stR.right):null;
  /* 筛选联动：归属部门=商务部（非空子集） */
  bcFilterChange('dept','商务部'); await sleep(600);
  var st2=document.getElementById('bcBindStat');
  out.statTextFiltered=st2?(st2.textContent||'').replace(/\s+/g,' ').trim():'';
  out.leftCountFiltered=(document.getElementById('bcLeftCount')||{}).textContent||'';
  bcFilterChange('dept',''); await sleep(500);
  /* 勾选功能不受影响 */
  bcTogglePickAll(); await sleep(300);
  out.pickAllText=(document.getElementById('bcPickAllBtn')||{}).textContent||'';
  out.delDisabled=(document.getElementById('bcDelBtn')||{}).disabled;
  bcTogglePickAll(); await sleep(200);
  return JSON.stringify(out);
})()
"""


async def main():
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
         '--no-proxy-server', '--window-size=1500,1000', 'about:blank'],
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
                       {'width': 1500, 'height': 1000, 'deviceScaleFactor': 1, 'mobile': False})
            await send('Network.setCacheDisabled', {'cacheDisabled': True})
            await send('Network.setCookie', {'name': 'tk', 'value': make_token('admin'),
                                             'domain': '127.0.0.1', 'path': '/',
                                             'httpOnly': False, 'sameSite': 'Lax'})
            await send('Page.navigate', {'url': BASE + '/?v=%d' % int(time.time() * 1000)})
            await asyncio.sleep(7)
            r = await send('Runtime.evaluate', {'expression': JS, 'returnByValue': True,
                                               'awaitPromise': True})
            if r.get('exceptionDetails'):
                print('JS ERROR:', json.dumps(r['exceptionDetails'], ensure_ascii=False)[:500])
            d = json.loads((r.get('result') or {}).get('value') or '{}')

            ok('已选' not in (d.get('opbarText') or '') and not d.get('hasPickCount'),
               '① 原「已选 N 个」计数已移除', d.get('opbarText'))
            import re as _re
            _n = [int(x) for x in _re.findall(r'\d+', d.get('statText') or '')]
            ok(_n == [18, 2, 5] and '常规' in (d.get('statText') or '')
               and '专项' in (d.get('statText') or '') and '闲置' in (d.get('statText') or ''),
               '② 汇总=常规18/专项2/闲置5', d.get('statText'))
            ok(d.get('leftCount') == '25', '②b 与左侧总数一致', d.get('leftCount'))
            parts = d.get('parts') or []
            ok(len(parts) == 3 and len({p['dot'] for p in parts}) == 3,
               '③ 三个色点颜色互不相同', [p['dot'] for p in parts])
            ok(d.get('sameRow') and d.get('rightGap') is not None and abs(d.get('rightGap')) <= 2,
               '④ 与按钮同排且右对齐', {'sameRow': d.get('sameRow'), 'gap': d.get('rightGap')})
            ft = d.get('statTextFiltered') or ''
            import re as _re2
            nums = [int(x) for x in _re2.findall(r'\d+', ft)]
            ok(ft and sum(nums) == int(d.get('leftCountFiltered') or -1),
               '⑤ 筛选后汇总随列表刷新', {'stat': ft, 'cnt': d.get('leftCountFiltered')})
            ok(d.get('pickAllText') == '取消全选' and d.get('delDisabled') is False,
               '⑥ 勾选功能不受影响', {'all': d.get('pickAllText'), 'del': d.get('delDisabled')})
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
