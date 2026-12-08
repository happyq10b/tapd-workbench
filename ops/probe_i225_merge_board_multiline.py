"""T-267i225 组长页合并后【看板】列换行拼接

用户口径（2026-12-08）：「注意组长页的合并功能，看板列合并就直接换行拼接就行」。

断言：
  ① 合并后行上的 board_name 含两个看板（换行分隔）
  ② 渲染出的【看板】单元格有 2 个 .wk-bn-line 行（不是「甲、乙」一行）
  ③ 两个看板名与来源行一致
  ④ 部门文书页不渲染看板列（角色范围未回退）
"""
import asyncio
import json
import os
import subprocess
import sys
import time
import urllib.request

PORT = 10617
BASE = 'http://127.0.0.1:8100'
CHROME = r"C:\Program Files\Google\Chrome\Application\chrome.exe"
sys.path.insert(0, 'src')
os.environ.setdefault('APP_SECRET', 'local-dev-secret-not-for-production')
from app.app import make_token  # noqa: E402

PROFILE = os.path.join(os.environ.get('TEMP', '.'), 'cdp_i225_%d' % PORT)

JS = r"""
(async () => {
  var sleep=function(ms){return new Promise(function(r){setTimeout(r,ms);});};
  await sleep(1500); switchPage('weekly'); await sleep(2600);
  // 直接构造两行（不同看板）→ 进入勾选态 → 合并
  WK.info={ctx:{role_key:'group_leader',level:2,role_name:'组长'},my:null,children:[]};
  WK.week='2026年第44周'; WK.pickAll=true; WK.role='group_leader';
  var r1={category:'年度重点工作',board:'案例',item:'',progress:'1. 事项甲。进展甲',
          src_card:'NC1794983700334',src_name:'贺凡成',board_name:'展示案例',_grp:'m'};
  var r2={category:'年度重点工作',board:'月度经营分析',item:'',progress:'2. 事项乙。进展乙',
          src_card:'1162069799000068969',src_name:'贺凡成',board_name:'经营分析工作',_grp:'m'};
  WK.rows=[r1,r2];
  WK.pickSel=[r1,r2]; WK.pickCat='年度重点工作';
  var out={};
  try{ wkMergeRows('年度重点工作'); }catch(e){ out.err=String(e); }
  await sleep(600);
  out.rows=WK.rows.length;
  out.boardName=String((WK.rows[0]||{}).board_name||'');
  var cell=document.querySelector('#wkRows .wk-tbl td.wk-boardname');
  out.lines=cell?[].slice.call(cell.querySelectorAll('.wk-bn-line')).map(function(e){return e.textContent.trim();}):[];
  out.cellText=cell?cell.textContent.trim():null;
  // 部门文书页不显示
  WK.info={ctx:{role_key:'dept_clerk',level:3},my:null,children:[]};
  var html='';try{html=wkRowsHtml();}catch(e){}
  out.clerkHasBoard=(html.indexOf('>看板</th>')>=0);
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
            await send('Network.setCookie', {'name': 'tk', 'value': make_token('kpl'),
                                             'domain': '127.0.0.1', 'path': '/',
                                             'httpOnly': False, 'sameSite': 'Lax'})
            await send('Page.navigate', {'url': BASE + '/?v=%d' % int(time.time())})
            await asyncio.sleep(6)
            r = await send('Runtime.evaluate', {'expression': JS, 'returnByValue': True,
                                                'awaitPromise': True})
            d = json.loads(r.get('result', {}).get('value') or '{}')
            if not d:
                ok(False, '探针无返回', r.get('exceptionDetails'))
            else:
                ok(not d.get('err'), '合并执行无异常', d.get('err'))
                ok(d.get('rows') == 1, '① 两行合并为一行', d.get('rows'))
                bn = str(d.get('boardName') or '')
                ok('\n' in bn and len([x for x in bn.split('\n') if x.strip()]) == 2,
                   '①b 合并行看板名换行分隔', bn.replace('\n', '\\n'))
                ok(d.get('lines') == ['展示案例', '经营分析工作'],
                   '② 看板列渲染为两行', d.get('lines'))
                ok(d.get('clerkHasBoard') is False, '④ 部门文书页仍无看板列')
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
