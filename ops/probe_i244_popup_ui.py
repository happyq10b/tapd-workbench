"""T-267i244 UI 探针：看板管理弹窗固定尺寸 + 通知弹窗（协同邀请审批 / 上级@）

用户 2026-12-09：
  ① 固定看板管理弹窗大小，未选中看板时不压缩；
  ②③ 邀请审批 / 邀请结果 登录即弹窗（不是只躺在通知里）；
  ④ 总经理 / 中心负责人的 @ 也要弹窗。

断言：
  A. 管理员：未选中 / 选中看板 / 切换筛选，弹窗高度宽度完全一致，且 = min(90vh,860)
  B. 组员 llq：登录后自动弹「跨组协同邀请」窗（含 同意/拒绝/稍后处理），点同意后该窗关闭
  C. 接着弹「上级提及」窗（含 知道了/查看事项），点知道了后无残留
临时数据（看板/邀请/消息）测试后全部清理。
"""
import asyncio
import json
import os
import shutil
import subprocess
import sys
import time
import urllib.request

PORT = 10731
BASE = 'http://127.0.0.1:8100'
CHROME = r"C:\Program Files\Google\Chrome\Application\chrome.exe"
sys.path.insert(0, 'src')
os.environ.setdefault('APP_SECRET', 'local-dev-secret-not-for-production')
from app.app import make_token  # noqa: E402
import app.app as A  # noqa: E402

PROFILE = os.path.join(os.environ.get('TEMP', '.'), 'cdp_i244_%d' % PORT)
BID = '__t267i244_ui'

JS_ADMIN = r"""
(async()=>{var s=function(ms){return new Promise(function(r){setTimeout(r,ms);});};
await s(2200); await bandBoardManage(); await s(2600);
var H=function(){var m=document.querySelector('#boardConfigModal .modal');
  var r=m.getBoundingClientRect(); return {h:Math.round(r.height),w:Math.round(r.width),
    top:Math.round(r.top),bottom:Math.round(r.bottom)};};
var out={};
out.vh=window.innerHeight;
out.none=H();
bcSelect('1162069797001000245'); await s(1200); out.selected=H();
document.querySelector('.bc-bf[data-bind="闲置"]').click(); await s(700); out.filtered=H();
return JSON.stringify(out);})()
"""

JS_LLQ = r"""
(async()=>{var s=function(ms){return new Promise(function(r){setTimeout(r,ms);});};
await s(3200);
var out={};
var readPop=function(){
  var m=document.getElementById('popMask');
  if(!m)return null;
  return {title:(m.querySelector('.pop-hd')||{}).textContent||'',
          text:(m.querySelector('.pop-bd')||{}).textContent||'',
          btns:[].slice.call(m.querySelectorAll('.pop-btn')).map(function(b){return b.textContent;}),
          hasSub:!!m.querySelector('.pop-sub')};
};
var click=function(label){
  var m=document.getElementById('popMask'); if(!m)return false;
  var b=[].slice.call(m.querySelectorAll('.pop-btn')).filter(function(x){return x.textContent===label;})[0];
  if(!b)return false; b.click(); return true;
};
out.first=readPop();
out.clickedApprove=click('同意'); await s(1500);
out.afterApprove=readPop();
out.clickedOk=click('知道了'); await s(800);
out.afterOk=readPop();
out.maskLeft=!!document.getElementById('popMask');
return JSON.stringify(out);})()
"""


async def run_page(send, token, js):
    await send('Network.setCookie', {'name': 'tk', 'value': token, 'domain': '127.0.0.1',
                                     'path': '/', 'httpOnly': False, 'sameSite': 'Lax'})
    await send('Page.navigate', {'url': BASE + '/?v=%d' % int(time.time() * 1000)})
    await asyncio.sleep(6)
    r = await send('Runtime.evaluate', {'expression': js, 'returnByValue': True, 'awaitPromise': True})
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

    # 临时数据：看板 + 待审批邀请（llq 被邀请、zwt 组长、kpl 邀请人）+ 上级@消息
    inv_id = None
    mid = None
    try:
        A.dbe("""INSERT INTO boards (board_id, board_name, owner, participants, archived, creator)
                 VALUES (?,?,?,?,0,'__test')""", (BID, '__t267i244 UI 测试看板', 'kpl', ''))
        A.dbe("""INSERT INTO board_collab_invites (board_id, invitee, leader, inviter,
                  status_invitee, status_leader, created_at, updated_at)
                 VALUES (?,?,?,?, 'pending','pending',?,?)""",
              (BID, 'llq', 'zwt', 'kpl', A._wk_now(), A._wk_now()))
        inv_id = A.dbq('SELECT MAX(id) AS id FROM board_collab_invites')[0]['id']
        A.dbe("""INSERT INTO messages (receiver, sender, card_id, kind, content, need_popup)
                 VALUES (?,?,?,?,?,1)""",
              ('llq', 'yh', '', 'mention', 'T-267i244 UI：总经理提及了你，请查看事项'))
        mid = A.dbq('SELECT MAX(id) AS id FROM messages')[0]['id']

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

                # ── A. 管理员：弹窗固定尺寸 ──
                d = await run_page(send, make_token('admin'), JS_ADMIN)
                h0 = (d.get('none') or {}).get('h')
                h1 = (d.get('selected') or {}).get('h')
                h2 = (d.get('filtered') or {}).get('h')
                want = min(860, round((d.get('vh') or 0) * 0.9))
                ok(h0 and h0 == h1 == h2, 'A 弹窗高度固定（未选中/选中/筛选一致）',
                   {'none': h0, 'selected': h1, 'filtered': h2})
                ok(h0 == want, 'A② 高度 = min(90vh,860)', {'h': h0, 'want': want})
                ok((d.get('none') or {}).get('w') == (d.get('selected') or {}).get('w') ==
                   (d.get('filtered') or {}).get('w'), 'A③ 宽度固定',
                   [(d.get(k) or {}).get('w') for k in ('none', 'selected', 'filtered')])
                ok((d.get('none') or {}).get('top', -1) >= 0 and
                   (d.get('none') or {}).get('bottom', 9999) <= (d.get('vh') or 0),
                   'A④ 完整在视口内', d.get('none'))

                # ── B/C. 组员 llq：登录即弹通知 ──
                d2 = await run_page(send, make_token('llq'), JS_LLQ)
                first = d2.get('first') or {}
                ok('跨组协同邀请' in (first.get('title') or ''),
                   'B 登录后自动弹「跨组协同邀请」', first.get('title'))
                ok(set(first.get('btns') or []) == {'同意', '拒绝', '稍后处理'},
                   'B② 含 同意/拒绝/稍后处理', first.get('btns'))
                ok('测试看板' in (first.get('text') or '') and '柯培琳' in (first.get('text') or ''),
                   'B③ 文案含看板与邀请人', first.get('text'))
                ok(d2.get('clickedApprove'), 'B④ 可点击同意')
                second = d2.get('afterApprove') or {}
                ok('上级提及' in (second.get('title') or ''),
                   'C 同意后接着弹「上级提及」', second.get('title'))
                ok('知道了' in (second.get('btns') or []), 'C② 含知道了', second.get('btns'))
                ok(d2.get('clickedOk') and not d2.get('afterOk') and not d2.get('maskLeft'),
                   'C③ 关闭后无残留弹窗', {'ok': d2.get('clickedOk'), 'left': d2.get('maskLeft')})
        finally:
            try:
                subprocess.run(['taskkill', '/PID', str(proc.pid), '/F'],
                               stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            except Exception:
                pass
            time.sleep(0.4)
            shutil.rmtree(PROFILE, ignore_errors=True)
    finally:
        if inv_id:
            A.dbe('DELETE FROM board_collab_invites WHERE id=?', (inv_id,))
        if mid:
            A.dbe('DELETE FROM messages WHERE id=?', (mid,))
        A.dbe('DELETE FROM boards WHERE board_id=?', (BID,))
        left = A.dbq('SELECT COUNT(*) AS n FROM boards WHERE board_id=?', (BID,))[0]['n']
        lefti = A.dbq('SELECT COUNT(*) AS n FROM board_collab_invites WHERE board_id=?', (BID,))[0]['n']
        print('清理后残留：board=%d invite=%d' % (left, lefti))
    print('---- 汇总: PASS %d / FAIL %d' % (total[0] - fails, fails))
    return fails


if __name__ == '__main__':
    sys.exit(1 if asyncio.run(main()) else 0)
