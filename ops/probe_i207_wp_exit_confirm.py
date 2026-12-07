"""T-267i207 每周进展「退出编辑」+ 未保存确认（用户 2026-12-07）

需求：
  ① 按钮文案从「完成编辑」改为「退出编辑」
  ② 有输入但未保存 → 弹窗确认（取消=留在编辑态；确定=丢弃并退出）

断言：
  ① 未编辑时按钮=「编辑」；进入编辑后=「退出编辑」
  ② 输入未保存 → 点退出 → 出现确认弹窗（文案含“未保存”）
  ③ 取消 → 仍在编辑态、输入内容保留
  ④ 确认「丢弃并退出」→ 退出编辑、本地草稿清空、输入框回到已保存内容
  ⑤ 无未保存内容 → 点退出直接退出、不弹窗
"""
import asyncio
import json
import os
import subprocess
import sys
import time
import urllib.request

PORT = 10227
BASE = 'http://127.0.0.1:8100'
CARD = '1162069799000068971'
CHROME = r"C:\Program Files\Google\Chrome\Application\chrome.exe"
sys.path.insert(0, 'src')
os.environ.setdefault('APP_SECRET', 'local-dev-secret-not-for-production')
from app.app import make_token  # noqa: E402

PROFILE = os.path.join(os.environ.get('TEMP', '.'), 'cdp_i207_%d' % PORT)

JS = r"""
(async () => {
  var sleep=function(ms){return new Promise(function(r){setTimeout(r,ms);});};
  await sleep(1500);
  if(typeof switchPage==='function')switchPage('workbench');
  await sleep(700);
  await openDetail('__CARD__');
  await sleep(2200);
  var out={};
  var btn=document.getElementById('d_wp_edit');
  out.textIdle=btn.textContent;
  btn.click(); await sleep(900);
  out.textEditing=document.getElementById('d_wp_edit').textContent;
  var ta=document.querySelector('#d_wp_list textarea[data-wp-week]');
  out.week=ta?ta.getAttribute('data-wp-week'):null;
  out.original=ta?ta.value:null;
  if(ta){ta.value='__probe_i207_dirty__'; onWpInput(ta);}
  await sleep(250);
  // 点退出 → 应弹确认
  document.getElementById('d_wp_edit').click(); await sleep(600);
  var dlg=document.querySelector('.wx-dialog-mask .wx-dialog');
  out.dialog={shown:!!dlg, text:dlg?dlg.textContent.replace(/\s+/g,' ').trim():null};
  if(dlg){dlg.querySelector('[data-act=cancel]').click();}
  await sleep(450);
  out.afterCancel={editing:WP_EDITING, value:ta.value};
  // 再点退出 → 确认丢弃
  document.getElementById('d_wp_edit').click(); await sleep(600);
  var dlg2=document.querySelector('.wx-dialog-mask .wx-dialog');
  if(dlg2){dlg2.querySelector('[data-act=ok]').click();}
  await sleep(800);
  var ta2=document.querySelector('#d_wp_list textarea[data-wp-week="'+out.week+'"]');
  out.afterOk={editing:WP_EDITING, value:ta2?ta2.value:null,
    btn:document.getElementById('d_wp_edit').textContent,
    localKeys:Object.keys(WP_STATE.local).length};
  // 无脏内容直接退出
  document.getElementById('d_wp_edit').click(); await sleep(800);     // 进入编辑
  var dirty0=wpHasDirty();
  document.getElementById('d_wp_edit').click(); await sleep(700);     // 退出
  out.cleanExit={dirty:dirty0, dialogShown:!!document.querySelector('.wx-dialog-mask'),
    editing:WP_EDITING};
  closeModal('detailModal');
  await sleep(300);
  return JSON.stringify(out);
})()
"""


async def main():
    import shutil
    import websockets

    jwt = make_token('admin')
    shutil.rmtree(PROFILE, ignore_errors=True)
    proc = subprocess.Popen(
        [CHROME, '--headless=new', '--disable-gpu', '--no-first-run',
         '--remote-debugging-port=%d' % PORT, '--user-data-dir=' + PROFILE,
         '--no-proxy-server', '--window-size=1440,980', 'about:blank'],
        stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    fails = 0
    total = [0]

    def ok(cond, label, extra=None):
        nonlocal fails
        total[0] += 1
        print(('PASS ' if cond else 'FAIL ') + label
              + ((' | ' + json.dumps(extra, ensure_ascii=False)) if extra is not None else ''))
        if not cond:
            fails += 1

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
            await send('Network.setCookie', {'name': 'tk', 'value': jwt, 'domain': '127.0.0.1',
                                             'path': '/', 'httpOnly': False, 'sameSite': 'Lax'})
            await send('Page.navigate', {'url': BASE + '/?v=%d' % int(time.time())})
            await asyncio.sleep(6)
            r = await send('Runtime.evaluate',
                           {'expression': JS.replace('__CARD__', CARD),
                            'returnByValue': True, 'awaitPromise': True})
            raw = r.get('result', {}).get('value')
            d = json.loads(raw) if raw else {}
            if not d:
                ok(False, '探针无返回'); return 1

            ok(d.get('textIdle') == '编辑', '① 未编辑时按钮=编辑', d.get('textIdle'))
            ok(d.get('textEditing') == '退出编辑', '①b 编辑中按钮=退出编辑', d.get('textEditing'))
            dlg = d.get('dialog') or {}
            ok(dlg.get('shown') is True, '② 有未保存输入 → 点退出弹确认', dlg.get('shown'))
            ok('未保存' in (dlg.get('text') or ''), '②b 弹窗文案含「未保存」', dlg.get('text'))
            ac = d.get('afterCancel') or {}
            ok(ac.get('editing') is True, '③ 取消 → 仍在编辑态', ac.get('editing'))
            ok(ac.get('value') == '__probe_i207_dirty__', '③b 取消 → 输入保留', ac.get('value'))
            ao = d.get('afterOk') or {}
            ok(ao.get('editing') is False, '④ 确认 → 已退出编辑', ao.get('editing'))
            ok(ao.get('value') == d.get('original'), '④b 输入回到已保存内容', 
               {'now': ao.get('value'), 'orig': d.get('original')})
            ok(ao.get('localKeys') == 0, '④c 本地草稿已清空', ao.get('localKeys'))
            ok(ao.get('btn') == '编辑', '④d 按钮回到「编辑」', ao.get('btn'))
            ce = d.get('cleanExit') or {}
            ok(ce.get('dirty') is False, '⑤ 再次进入编辑时无脏内容', ce.get('dirty'))
            ok(ce.get('dialogShown') is False, '⑤b 无脏内容点退出不弹窗', ce)
            ok(ce.get('editing') is False, '⑤c 无脏内容直接退出', ce.get('editing'))
    finally:
        try:
            subprocess.run(['taskkill', '/PID', str(proc.pid), '/F'],
                           stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        except Exception:
            pass
        time.sleep(0.4)
        import shutil as sh
        sh.rmtree(PROFILE, ignore_errors=True)
    print('---- 汇总: PASS %d / FAIL %d' % (total[0] - fails, fails))
    return fails


if __name__ == '__main__':
    sys.exit(1 if asyncio.run(main()) else 0)
