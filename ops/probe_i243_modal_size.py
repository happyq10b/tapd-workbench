"""T-267i243 / T-267i244 看板管理「弹窗尺寸固定」探针（只读）

用户 2026-12-09：切换绑定情况筛选后弹窗整体变小/变大 —— 尺寸应保持不变。

T-267i244 起改为**弹窗固定高度**（height:min(90vh,860px)）：未选中看板、看板数量少、切换筛选
      都不再缩放；列表与右栏在固定高度内 flex 分配并各自滚动（不再锁定列表 min/max）。

断言：
  ① 默认（25 个）与各筛选态下，弹窗高度/宽度完全一致（±1px）
  ② 列表高度在各筛选态下一致（固定高度内 flex 分配）
  ③ 筛到 0 条（状态=未配置）时弹窗尺寸仍不变
  ④ 矮视口（1280x700）下同样不随筛选变化，且弹窗不超过视口 90vh
"""
import asyncio
import json
import os
import shutil
import subprocess
import sys
import time
import urllib.request

PORT = 10726
BASE = 'http://127.0.0.1:8100'
CHROME = r"C:\Program Files\Google\Chrome\Application\chrome.exe"
sys.path.insert(0, 'src')
os.environ.setdefault('APP_SECRET', 'local-dev-secret-not-for-production')
from app.app import make_token  # noqa: E402

PROFILE = os.path.join(os.environ.get('TEMP', '.'), 'cdp_i243_%d' % PORT)

JS = r"""
(async () => {
  var sleep=function(ms){return new Promise(function(r){setTimeout(r,ms);});};
  await sleep(2200);
  await bandBoardManage(); await sleep(2800);
  var H=function(){var m=document.querySelector('#boardConfigModal .modal');
    var r=m.getBoundingClientRect(); return {h:Math.round(r.height),w:Math.round(r.width)};};
  var L=function(){var b=document.getElementById('bcList');
    var r=b.getBoundingClientRect();
    return {h:Math.round(r.height),min:b.style.minHeight,max:b.style.maxHeight,
            n:document.querySelectorAll('#bcList .bc-item').length};};
  var snap=function(){
    var w=document.querySelector('.bc-wrap'), l=document.querySelector('.bc-left');
    var m=document.querySelector('#boardConfigModal .modal');
    var mr=m.getBoundingClientRect();
    return {modal:H(),list:L(),
      cnt:(document.getElementById('bcLeftCount')||{}).textContent||'',
      wrapOver:w?w.scrollHeight-w.clientHeight:null,
      leftOver:l?l.scrollHeight-l.clientHeight:null,
      inView:Math.round(mr.top)>=0&&Math.round(mr.bottom)<=window.innerHeight};};
  var click=function(v){var b=document.querySelector('.bc-bf[data-bind="'+v+'"]'); if(b)b.click();};
  var out={base:snap()};
  click('闲置'); await sleep(450); out.idle=snap();
  click('闲置'); click('专项'); await sleep(450); out.special=snap();
  click('专项'); click('常规'); await sleep(450); out.normal=snap();
  click('常规'); await sleep(450); out.cleared=snap();
  /* 筛到 0 条：状态=未配置（当前数据全部已配置） */
  bcFilterChange('status','未配置'); await sleep(450); out.empty=snap();
  bcFilterChange('status',''); await sleep(450); out.afterEmpty=snap();
  out.viewportH=window.innerHeight;
  return JSON.stringify(out);
})()
"""


async def measure(send, js):
    r = await send('Runtime.evaluate', {'expression': js, 'returnByValue': True,
                                       'awaitPromise': True})
    if r.get('exceptionDetails'):
        print('JS ERROR:', json.dumps(r['exceptionDetails'], ensure_ascii=False)[:500])
    return json.loads((r.get('result') or {}).get('value') or '{}')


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

            def check(d, tag):
                base = d.get('base') or {}
                bm = base.get('modal') or {}
                bl = base.get('list') or {}
                states = ['idle', 'special', 'normal', 'cleared', 'empty', 'afterEmpty']
                hs = [(d.get(k) or {}).get('modal', {}).get('h') for k in states]
                ws_ = [(d.get(k) or {}).get('modal', {}).get('w') for k in states]
                ls = [(d.get(k) or {}).get('list', {}).get('h') for k in states]
                ok(bm.get('h') and all(x is not None and abs(x - bm['h']) <= 1 for x in hs),
                   '%s ① 弹窗高度不随筛选变化' % tag, {'base': bm.get('h'), 'states': hs})
                ok(bm.get('w') and all(x is not None and abs(x - bm['w']) <= 1 for x in ws_),
                   '%s ①b 弹窗宽度不变' % tag, {'base': bm.get('w'), 'states': ws_})
                ok(bl.get('h') and all(x is not None and abs(x - bl['h']) <= 1 for x in ls),
                   '%s ② 列表高度不随筛选变化' % tag, {'base': bl.get('h'), 'states': ls})
                vh0 = d.get('viewportH') or 0
                ok(bm.get('h') == min(860, round(vh0 * 0.9)),
                   '%s ②b 弹窗高度 = min(90vh,860)' % tag,
                   {'h': bm.get('h'), 'want': min(860, round(vh0 * 0.9))})
                e = d.get('empty') or {}
                ok((e.get('list') or {}).get('n') == 0
                   and abs(((e.get('modal') or {}).get('h') or 0) - (bm.get('h') or 0)) <= 1,
                   '%s ③ 筛到 0 条尺寸不变' % tag,
                   {'n': (e.get('list') or {}).get('n'), 'h': (e.get('modal') or {}).get('h')})
                overs = [(d.get(k) or {}).get('wrapOver') for k in ['base']+states]
                ok(all(x is not None and x <= 1 for x in overs),
                   '%s ⑤ 左栏无溢出（内容未被裁切）' % tag, overs)
                ok(all((d.get(k) or {}).get('inView') for k in ['base']+states),
                   '%s ⑤b 弹窗完整在视口内' % tag,
                   [(d.get(k) or {}).get('inView') for k in ['base']+states])
                vh = d.get('viewportH') or 0
                ok(bm.get('h') and bm['h'] <= vh * 0.92, '%s ④ 不超出视口 90vh' % tag,
                   {'h': bm.get('h'), 'vh': vh})

            d1 = await measure(send, JS)
            check(d1, '1500x1000')

            # 矮视口：重新导航后按 1280x700 渲染
            await send('Emulation.setDeviceMetricsOverride',
                       {'width': 1280, 'height': 700, 'deviceScaleFactor': 1, 'mobile': False})
            await send('Page.navigate', {'url': BASE + '/?v=%d' % int(time.time() * 1000)})
            await asyncio.sleep(6)
            d2 = await measure(send, JS)
            check(d2, '1280x700')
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
