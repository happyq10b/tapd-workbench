"""T-267i242 看板管理「绑定情况」筛选探针（只读）

用户 2026-12-09：批量栏右侧不是要计数，要的是**筛选** —— 【常规 / 专项 / 闲置】可点选过滤列表。

断言：
  ① 批量栏无「已选」计数、筛选按钮内无数字（不是计数）
  ② 三个筛选按钮：常规 / 专项 / 闲置，默认均未选中
  ③ 点【闲置】→ 列表 5 个，全部带闲置徽标，按钮为选中态
  ④ 再点【常规】→ 多选并集 23 个（18+5）
  ⑤ 再点【常规】→ 取消该项，回到 5 个（仅闲置）
  ⑥ 再点【闲置】→ 回到全部 25 个，无按钮选中
  ⑦ 与归属部门筛选叠加：闲置 + 财务中心 → 只留同时满足者
  ⑧ 三个按钮同一行、右对齐、无换行
  ⑨ 全选按筛选结果生效（勾选数 = 当前列表数）
"""
import asyncio
import json
import os
import shutil
import subprocess
import sys
import time
import urllib.request

PORT = 10724
BASE = 'http://127.0.0.1:8100'
CHROME = r"C:\Program Files\Google\Chrome\Application\chrome.exe"
sys.path.insert(0, 'src')
os.environ.setdefault('APP_SECRET', 'local-dev-secret-not-for-production')
from app.app import make_token  # noqa: E402

PROFILE = os.path.join(os.environ.get('TEMP', '.'), 'cdp_i242_%d' % PORT)

JS = r"""
(async () => {
  var sleep=function(ms){return new Promise(function(r){setTimeout(r,ms);});};
  await sleep(2200);
  await bandBoardManage(); await sleep(2600);
  var out={};
  var snap=function(){
    var items=[].slice.call(document.querySelectorAll('#bcList .bc-item')).map(function(el){
      return {name:(el.querySelector('.bc-name')||{}).textContent||'',
              idle:!!el.querySelector('.bc-idle-pill'),
              attr:(el.querySelector('.bc-attr-pill')||{}).textContent||''};
    });
    return {n:items.length, names:items.map(function(x){return x.name;}),
            idleCount:items.filter(function(x){return x.idle;}).length,
            normalCount:items.filter(function(x){return x.attr==='常规';}).length,
            specialCount:items.filter(function(x){return x.attr==='专项';}).length,
            attrCount:items.filter(function(x){return !!x.attr;}).length,
            count:(document.getElementById('bcLeftCount')||{}).textContent||'',
            on:[].slice.call(document.querySelectorAll('#bcBindFilter .bc-bf.on')).map(function(b){return b.getAttribute('data-bind');}),
            sel:BC_SEL.size};
  };
  var click=function(v){var b=document.querySelector('.bc-bf[data-bind="'+v+'"]'); if(b)b.click();};
  var opbar=document.querySelector('.bc-opbar');
  out.opbarText=opbar?(opbar.textContent||'').replace(/\s+/g,' ').trim():'';
  var grp=document.getElementById('bcBindFilter');
  out.chips=grp?[].slice.call(grp.querySelectorAll('.bc-bf')).map(function(b){return (b.textContent||'').trim();}):[];
  out.chipDigits=grp?(grp.textContent||'').replace(/\D+/g,'') : '';
  /* 布局 */
  var barR=opbar?opbar.getBoundingClientRect():null;
  var gR=grp?grp.getBoundingClientRect():null;
  out.sameRow=!!(gR&&barR)&&Math.abs((gR.top+gR.height/2)-(barR.top+barR.height/2))<barR.height/2;
  out.rightGap=gR?Math.round(barR.right-gR.right):null;
  out.groupH=gR?Math.round(gR.height):null;
  out.base=snap();
  click('闲置'); await sleep(400); out.onlyIdle=snap();
  click('常规'); await sleep(400); out.idlePlusNormal=snap();
  click('常规'); await sleep(400); out.backToIdle=snap();
  click('闲置'); await sleep(400); out.cleared=snap();
  /* 与部门筛选叠加 */
  click('闲置'); await sleep(300);
  bcFilterChange('dept','财务中心'); await sleep(400); out.idleFinance=snap();
  bcFilterChange('dept',''); await sleep(300);
  /* 全选按筛选结果 */
  bcTogglePickAll(); await sleep(300); out.pickAll=snap();
  bcTogglePickAll(); await sleep(200);
  click('闲置'); await sleep(300);   // 复位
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

            ok('已选' not in (d.get('opbarText') or '') and not (d.get('chipDigits') or ''),
               '① 无计数（已选/数字）', {'bar': d.get('opbarText'), 'digits': d.get('chipDigits')})
            ok(d.get('chips') == ['常规', '专项', '闲置'], '② 三个筛选按钮', d.get('chips'))
            ok((d.get('base') or {}).get('on') == [], '②b 默认未选中', (d.get('base') or {}).get('on'))
            base = d.get('base') or {}
            bn, bi_n, bn_n = base.get('n') or 0, base.get('idleCount') or 0, base.get('normalCount') or 0
            ok(bn > 0, '②c 默认显示全部看板', bn)

            oi = d.get('onlyIdle') or {}
            ok(oi.get('n') == bi_n and oi.get('idleCount') == bi_n and oi.get('attrCount') == 0
               and oi.get('on') == ['闲置'],
               '③ 点【闲置】→ 只剩闲置（%d 个）' % bi_n,
               {'n': oi.get('n'), 'idle': oi.get('idleCount'), 'attr': oi.get('attrCount'),
                'on': oi.get('on')})

            ipn = d.get('idlePlusNormal') or {}
            ok(ipn.get('n') == bi_n + bn_n and ipn.get('idleCount') == bi_n
               and ipn.get('normalCount') == bn_n and sorted(ipn.get('on') or []) == ['常规', '闲置'],
               '④ 多选并集（常规+闲置=%d）' % (bi_n + bn_n),
               {'n': ipn.get('n'), 'idle': ipn.get('idleCount'), 'normal': ipn.get('normalCount'),
                'on': ipn.get('on')})

            bi = d.get('backToIdle') or {}
            ok(bi.get('n') == bi_n and bi.get('on') == ['闲置'], '⑤ 取消【常规】→ 回到闲置集',
               {'n': bi.get('n'), 'on': bi.get('on')})

            cl = d.get('cleared') or {}
            ok(cl.get('n') == bn and cl.get('on') == [], '⑥ 全部取消 → 恢复全部',
               {'n': cl.get('n'), 'on': cl.get('on')})

            fi = d.get('idleFinance') or {}
            ok(fi.get('n') is not None and fi.get('n') == fi.get('idleCount')
               and fi.get('n') <= bi_n and '闲置' in (fi.get('on') or []),
               '⑦ 与部门筛选叠加（闲置∩财务中心）',
               {'n': fi.get('n'), 'idle': fi.get('idleCount'), 'names': fi.get('names')})

            ok(d.get('sameRow') and d.get('rightGap') is not None and abs(d.get('rightGap')) <= 2
               and (d.get('groupH') or 99) <= 26,
               '⑧ 同一行右对齐且未换行', {'sameRow': d.get('sameRow'), 'gap': d.get('rightGap'),
                                          'h': d.get('groupH')})

            pa = d.get('pickAll') or {}
            ok(pa.get('sel') == pa.get('n') and (pa.get('n') or 0) > 0,
               '⑨ 全选按筛选结果生效', {'sel': pa.get('sel'), 'n': pa.get('n')})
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
