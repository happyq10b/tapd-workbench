"""T-267i230 组长页集成后默认排序（看板 → 板块 → 来源）UI 探针（只读，不保存）

前置数据：费用组 zwt 为组长；2026 年第 48 周 llq / hym 周报均已审核可集成。
断言：
  ① 集成后表格行按「类别 → 看板 → 板块 → 来源」非降序排列
  ② 同一看板的行在类别内连续成块（不交叉）
  ③ 同一看板+板块内，来源人连续成块
  ④ 非组长（部门文书/中心文书）调用排序函数不改动顺序（有手动【排序】，不被集成打乱）
"""
import asyncio
import json
import os
import shutil
import subprocess
import sys
import time
import urllib.request

PORT = 10703
BASE = 'http://127.0.0.1:8100'
CHROME = r"C:\Program Files\Google\Chrome\Application\chrome.exe"
WEEK = '2026年第48周'
sys.path.insert(0, 'src')
os.environ.setdefault('APP_SECRET', 'local-dev-secret-not-for-production')
from app.app import make_token  # noqa: E402

PROFILE = os.path.join(os.environ.get('TEMP', '.'), 'cdp_i230_%d' % PORT)

JS = r"""
(async () => {
  var sleep=function(ms){return new Promise(function(r){setTimeout(r,ms);});};
  await sleep(1500);
  try{localStorage.removeItem('wkTmpDraft');}catch(e){}
  var mk=document.querySelector('.wx-dialog-mask'); if(mk)mk.remove();
  switchPage('weekly'); await sleep(6000);
  var out={};
  var rl=((WK.info&&WK.info.ctx&&WK.info.ctx.my_roles)||[]).filter(function(r){return r.role_key==='group_leader';})[0];
  if(!rl)return JSON.stringify({err:'NO_LEADER_ROLE',roles:(WK.info&&WK.info.ctx)?WK.info.ctx.my_roles:null});
  WK.role=rl.pick||'group_leader';
  WK.week='2026年第48周';
  wkLoadPage(); await sleep(5000);
  out.role=(WK.info&&WK.info.ctx)?WK.info.ctx.role_key:'';
  out.node=(WK.info&&WK.info.ctx)?WK.info.ctx.node_name:'';
  out.children=((WK.info&&WK.info.children)||[]).filter(function(c){return c.is_chain;})
      .map(function(c){return c.account+':'+c.status;});
  /* 真实集成（只读，不保存）：勾选两个已审核下级 */
  WK.asmSel={llq:true,hym:true};
  wkAssemble();
  await sleep(5000);
  var mk2=document.querySelector('.wx-dialog-mask');
  out.dialog=mk2?(mk2.textContent||'').replace(/\s+/g,' ').slice(0,60):'';
  if(mk2){var ok=mk2.querySelector('[data-act=ok]');if(ok)ok.click();await sleep(2500);}
  var _co={};WK_CATS.forEach(function(c,i){_co[c]=i;});
  out.rows=(WK.rows||[]).map(function(r){
    var bns=(typeof _wkBoardsOf==='function')?_wkBoardsOf(r):[];
    return {ci:(_co[r.category]===undefined?99:_co[r.category]),c:r.category||'',
            b:r.board||'',bn:bns[0]||'',s:r.src_name||'',g:r._grp||''};
  });
  /* ④ 角色门控：非组长调用排序不改顺序 */
  var orig=WK.info.ctx.role_key;
  WK.info.ctx.role_key='dept_clerk';
  var probe=[{category:'年度重点工作',board:'Z',src_name:'甲'},{category:'年度重点工作',board:'A',src_name:'乙'},
             {category:'日常重点工作',board:'B',src_name:'丙'}];
  out.clerkOrder=_wkSortByBoardSrc(probe).map(function(r){return r.board;});
  WK.info.ctx.role_key='group_leader';
  out.leaderOrder=_wkSortByBoardSrc(probe).map(function(r){return r.board;});
  WK.info.ctx.role_key=orig;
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
            await send('Network.setCookie', {'name': 'tk', 'value': make_token('zwt'),
                                             'domain': '127.0.0.1', 'path': '/',
                                             'httpOnly': False, 'sameSite': 'Lax'})
            await send('Page.navigate', {'url': BASE + '/?v=%d' % int(time.time() * 1000)})
            await asyncio.sleep(6)
            r = await send('Runtime.evaluate', {'expression': JS, 'returnByValue': True,
                                                'awaitPromise': True})
            if r.get('exceptionDetails'):
                print('JS ERROR:', json.dumps(r['exceptionDetails'], ensure_ascii=False)[:600])
            d = json.loads((r.get('result') or {}).get('value') or '{}')
            if d.get('err'):
                ok(False, '组长视角准备失败', d)
            else:
                ok(d.get('role') == 'group_leader', '组长视角加载',
                   {'role': d.get('role'), 'node': d.get('node'), 'children': d.get('children')})
                rows = d.get('rows') or []
                ok(len(rows) >= 5, '① 集成产出多行', {'n': len(rows), 'dialog': d.get('dialog')})
                bad = []
                prev = None
                for i, x in enumerate(rows):
                    k = (x['ci'], x['bn'], x['b'], x['s'])
                    if prev and k < prev:
                        bad.append({'i': i, 'prev': prev, 'cur': k})
                    prev = k
                ok(not bad, '①b 行序 = 类别→看板→板块→来源 非降序', bad[:3] or rows)
                # ② 同类别内看板成块
                blocks, seenb = [], {}
                for x in rows:
                    key = (x['c'], x['bn'])
                    if not blocks or blocks[-1] != key:
                        blocks.append(key)
                ok(len(blocks) == len(set(blocks)), '② 看板在类别内连续成块', blocks)
                # ③ 同看板+板块内来源成块
                sb, seen2 = [], {}
                for x in rows:
                    key = (x['c'], x['bn'], x['b'], x['s'])
                    if not sb or sb[-1] != key:
                        sb.append(key)
                ok(len(sb) == len(set(sb)), '③ 来源在同看板同板块内连续成块', sb)
                ok(d.get('clerkOrder') == ['Z', 'A', 'B'],
                   '④ 非组长调用排序不改顺序', d.get('clerkOrder'))
                ok(d.get('leaderOrder') == ['A', 'Z', 'B'],
                   '④b 组长按看板重排（跨类别不串）', d.get('leaderOrder'))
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
