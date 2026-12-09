"""T-267i240 看板管理【闲置】状态 + 看板带入口改【看板管理】探针（只读）

用户 2026-12-09：
  ① 未被绑定的看板追加状态【闲置】，位置=名称右侧（原「常规/专项」徽标槽位）；
  ② 看板带【新建看板】按钮改为【看板管理】，点击直接进入看板管理（不再叠加新建弹窗）。

断言：
  ① 管理员：入口文案=看板管理；点击后看板管理弹窗打开、新建看板弹窗未打开
  ② 管理员：闲置徽标数=5（=库内未绑定小组看板数），名称集合一致；文案=闲置
  ③ 管理员：已绑定看板有【常规/专项】属性徽标；无任何看板同时具备属性与闲置
  ④ 管理员：闲置徽标与看板名同一行（垂直居中对齐），且排在【结存】按钮左侧
  ⑤ 组员（llq，无看板管理权限）：入口隐藏
  ⑥ 组长（zwt，架构负责人）：入口可见（准入=看板管理口径，不再只看新建权限）
"""
import asyncio
import json
import os
import shutil
import subprocess
import sys
import time
import urllib.request

PORT = 10720
BASE = 'http://127.0.0.1:8100'
CHROME = r"C:\Program Files\Google\Chrome\Application\chrome.exe"
sys.path.insert(0, 'src')
os.environ.setdefault('APP_SECRET', 'local-dev-secret-not-for-production')
from app.app import make_token  # noqa: E402

PROFILE = os.path.join(os.environ.get('TEMP', '.'), 'cdp_i240_%d' % PORT)

# 库内未绑定小组的看板（预期显示【闲置】）
EXPECT_IDLE = ['T260owner校验测试板块', '商务测试', '展示案例', '海南工作专项', '综合工作事项']

JS = r"""
(async () => {
  var sleep=function(ms){return new Promise(function(r){setTimeout(r,ms);});};
  await sleep(2200);
  var out={};
  var entry=document.getElementById('boardNewEntry');
  var btn=document.getElementById('bandNewBoardBtn');
  out.entryVisible=!!entry&&getComputedStyle(entry).display!=='none';
  out.btnText=btn?(btn.textContent||'').trim():'';
  if(!out.entryVisible)return JSON.stringify(out);
  /* 点击入口：应只进看板管理 */
  await bandBoardManage(); await sleep(2600);
  out.bcModalOpen=!!document.getElementById('boardConfigModal')&&
                  getComputedStyle(document.getElementById('boardConfigModal')).display!=='none';
  var nb=document.getElementById('boardModal');
  out.newModalOpen=!!nb&&getComputedStyle(nb).display!=='none';
  /* 列表：闲置 / 属性 / 位置 */
  var items=[].slice.call(document.querySelectorAll('#bcList .bc-item')).map(function(el){
    var nm=el.querySelector('.nm');
    var nameEl=el.querySelector('.bc-name');
    var idle=el.querySelector('.bc-idle-pill');
    var attr=el.querySelector('.bc-attr-pill');
    var seal=el.querySelector('[data-seal-bid]');
    var nb=nm?nm.getBoundingClientRect():null;
    var ib=idle?idle.getBoundingClientRect():null;
    var sb=seal?seal.getBoundingClientRect():null;
    return {
      name:nameEl?(nameEl.textContent||'').trim():'',
      idle:idle?(idle.textContent||'').trim():null,
      idleSameRow:!!(ib&&nb)&&Math.abs((ib.top+ib.height/2)-(nb.top+nb.height/2))<nb.height/2,
      idleLeftOfSeal:!!(ib&&sb)?(ib.left<sb.left):null,
      attr:attr?(attr.textContent||'').trim():null
    };
  });
  out.items=items;
  out.idleNames=items.filter(function(x){return x.idle;}).map(function(x){return x.name;}).sort();
  out.idleTexts=[].slice.call(document.querySelectorAll('#bcList .bc-idle-pill')).map(function(x){return (x.textContent||'').trim();});
  out.attrNames=items.filter(function(x){return x.attr;}).map(function(x){return x.name;});
  out.both=items.filter(function(x){return x.idle&&x.attr;}).map(function(x){return x.name;});
  return JSON.stringify(out);
})()
"""


async def run_page(send, token):
    await send('Network.setCookie', {'name': 'tk', 'value': token, 'domain': '127.0.0.1',
                                     'path': '/', 'httpOnly': False, 'sameSite': 'Lax'})
    await send('Page.navigate', {'url': BASE + '/?v=%d' % int(time.time() * 1000)})
    await asyncio.sleep(6)
    r = await send('Runtime.evaluate', {'expression': JS, 'returnByValue': True,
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

            d = await run_page(send, make_token('admin'))
            ok(d.get('btnText') == '看板管理', '① 看板带入口文案=看板管理', d.get('btnText'))
            ok(d.get('entryVisible') and d.get('bcModalOpen') and not d.get('newModalOpen'),
               '①b 点击进入看板管理（不叠加新建弹窗）',
               {'vis': d.get('entryVisible'), 'bc': d.get('bcModalOpen'), 'new': d.get('newModalOpen')})
            ok(sorted(d.get('idleNames') or []) == sorted(EXPECT_IDLE),
               '② 闲置看板集合=库内未绑定看板', d.get('idleNames'))
            ok(all(t == '闲置' for t in (d.get('idleTexts') or [])) and d.get('idleTexts'),
               '②b 闲置徽标文案', d.get('idleTexts'))
            ok(not (d.get('both') or []), '③ 属性/闲置互斥', d.get('both'))
            ok(len(d.get('attrNames') or []) == 20, '③b 已绑定看板均有常规/专项属性',
               len(d.get('attrNames') or []))
            items = d.get('items') or []
            ok(all(x['idleSameRow'] for x in items if x['idle']),
               '④ 闲置徽标与看板名同行', [x['name'] for x in items if x['idle'] and not x['idleSameRow']])
            ok(all(x['idleLeftOfSeal'] for x in items if x['idle'] and x['idleLeftOfSeal'] is not None),
               '④b 闲置徽标在【结存】左侧',
               [x['name'] for x in items if x['idle'] and x['idleLeftOfSeal'] is False])

            d2 = await run_page(send, make_token('llq'))
            ok(not d2.get('entryVisible'), '⑤ 组员无看板管理权限 → 入口隐藏', d2.get('entryVisible'))

            d3 = await run_page(send, make_token('zwt'))
            ok(d3.get('entryVisible') and d3.get('btnText') == '看板管理',
               '⑥ 组长（架构负责人）入口可见', {'vis': d3.get('entryVisible'), 'txt': d3.get('btnText')})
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
