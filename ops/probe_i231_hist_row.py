"""T-267i231 周报历史行布局探针（只读）

问题（用户 2026-12-08）：T-267i227 给组员行加了「小组标签」栅格子项后，行模板仍是 7 列 →
操作列被挤到第二行行首（截图里【查看内容】跑到左侧），已提交行看起来"没有按钮"。

断言（组员 hfc 44 周 = 本人行；组长 zwt 48 周 = 下级行 + 本人组长行）：
  ① 每条历史行 8 个子项，末项为 .hk-acts
  ② 操作列与行同高（top 差 < 行高一半）→ 未被换行到第二行
  ③ 操作列右缘贴近行右缘（右对齐），且按钮文字非空
  ④ 无小组标签的行：标签占位不可见（visibility:hidden），列仍对齐
"""
import asyncio
import json
import os
import shutil
import subprocess
import sys
import time
import urllib.request

PORT = 10706
BASE = 'http://127.0.0.1:8100'
CHROME = r"C:\Program Files\Google\Chrome\Application\chrome.exe"
sys.path.insert(0, 'src')
os.environ.setdefault('APP_SECRET', 'local-dev-secret-not-for-production')
from app.app import make_token  # noqa: E402

PROFILE = os.path.join(os.environ.get('TEMP', '.'), 'cdp_i231_%d' % PORT)

JS = r"""
(async () => {
  var sleep=function(ms){return new Promise(function(r){setTimeout(r,ms);});};
  await sleep(1500); switchPage('weekly'); await sleep(3000);
  document.getElementById('wktHis').click(); await sleep(2600);
  WK_H.yearSel={'2026':true};
  Object.keys(WK_H.sel||{}).forEach(function(k){delete WK_H.sel[k];});
  WK_H.sel['__WEEK__']=true; wkHistRender(); await sleep(1400);
  var out={rows:[]};
  [].slice.call(document.querySelectorAll('#histBody .wk-hrow')).forEach(function(r){
    var acts=r.querySelector('.hk-acts');
    var rc=r.getBoundingClientRect();
    var ar=acts?acts.getBoundingClientRect():null;
    var tag=r.querySelector('.wk-node-tag');
    var tg=null;
    if(tag&&(tag.textContent||'').trim()){
      var tb=tag.getBoundingClientRect();
      var rg=document.createRange();rg.selectNodeContents(tag);
      var tr=rg.getBoundingClientRect();
      tg={l:Math.round(tr.left-tb.left),r:Math.round(tb.right-tr.right),
          t:Math.round(tr.top-tb.top),b:Math.round(tb.bottom-tr.bottom)};
    }
    var tt=r.querySelector('.hk-t');
    out.rows.push({
      title:tt?(tt.textContent||'').trim():'',
      tagBox:tg,
      n:r.children.length,
      lastIsActs:!!(r.lastElementChild&&r.lastElementChild.classList.contains('hk-acts')),
      sameLine:!!ar&&Math.abs((ar.top+ar.height/2)-(rc.top+rc.height/2))<rc.height/2,
      rightGap:ar?Math.round(rc.right-ar.right):null,
      text:acts?(acts.textContent||'').trim():'',
      tagVis:tag?getComputedStyle(tag).visibility:'',
      tagText:tag?(tag.textContent||'').trim():''
    });
  });
  out.ownTitles=[_hkOwnTitle({week:'2026年第48周',title:'2026年第48周-草稿2',status:'draft'},0),
                 _hkOwnTitle({week:'2026年第44周',title:'2026年第44周',status:'rejected'},2),
                 _hkOwnTitle({week:'2026年第44周',title:'2026年第44周',status:'submitted'},0)];
  return JSON.stringify(out);
})()
"""


async def run_page(send, token, week):
    await send('Network.setCookie', {'name': 'tk', 'value': token, 'domain': '127.0.0.1',
                                     'path': '/', 'httpOnly': False, 'sameSite': 'Lax'})
    await send('Page.navigate', {'url': BASE + '/?v=%d' % int(time.time() * 1000)})
    await asyncio.sleep(6)
    r = await send('Runtime.evaluate', {'expression': JS.replace('__WEEK__', week),
                                       'returnByValue': True, 'awaitPromise': True})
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

            for who, wk, label in (('hfc', '2026年第44周', '组员本人行'),
                                   ('zwt', '2026年第48周', '组长：下级行+本人行')):
                d = await run_page(send, make_token(who), wk)
                rows = d.get('rows') or []
                ok(len(rows) >= 1, '%s 有历史行' % label, len(rows))
                ok(all(x['n'] == 8 and x['lastIsActs'] for x in rows),
                   '%s ① 8 列且操作列在末位' % label,
                   [(x['n'], x['lastIsActs']) for x in rows])
                ok(all(x['sameLine'] for x in rows), '%s ② 操作列与行同高（未换行）' % label,
                   [x['sameLine'] for x in rows])
                ok(all(x['rightGap'] is not None and 0 <= x['rightGap'] <= 24 for x in rows),
                   '%s ③ 操作列右对齐' % label, [x['rightGap'] for x in rows])
                ok(all(x['text'] for x in rows), '%s ③b 操作列有按钮' % label,
                   [x['text'] for x in rows])
                if who == 'hfc':
                    ok(d.get('ownTitles') == ['我的周报 · 草稿2', '我的周报 · 打回2', '我的周报'],
                       '⑤c 草稿/打回编号保留', d.get('ownTitles'))
                    ok(all(x['title'].startswith('我的周报') for x in rows),
                       '⑤ 本人提交行主体=我的周报（含打回编号）', [x['title'] for x in rows])
                boxes = [x['tagBox'] for x in rows if x.get('tagBox')]
                ok(boxes and all(abs(b['l']-b['r']) <= 2 for b in boxes),
                   '%s ⑥ 小组标签文字水平居中' % label, boxes)
                ok(boxes and all(abs(b['t']-b['b']) <= 2 for b in boxes),
                   '%s ⑥b 小组标签文字垂直居中' % label, boxes)
                if who == 'zwt':
                    ok(any(x['title'].startswith('我的周报') for x in rows),
                       '⑤b 组长本人行主体=我的周报', [x['title'] for x in rows])
                    noTag = [x for x in rows if not x['tagText']]
                    ok(noTag and all(x['tagVis'] == 'hidden' for x in noTag),
                       '④ 无小组标签行占位隐藏', [(x['tagText'], x['tagVis']) for x in rows])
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
