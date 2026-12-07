"""T-267i204 周报「周数」下拉支持全年（1..52/53）

用户反馈（2026-12-07）：「周数筛选应该支持全年的」——原下拉当年只给近 12 周、
往年只给最后 6 周（截图里到第 39 周就到底）。

断言：
  ① 2026 年（ISO 53 周）下拉共 53 项
  ② 首项 = 第53周、末项 = 第1周（降序全量）
  ③ 当前周（按今天算）在选项内且为默认选中
  ④ 选到第1周 → WK.week=2026年第1周、页面无报错
  ⑤ 选回当前周 → 恢复正常
"""
import asyncio
import json
import os
import subprocess
import sys
import time
import urllib.request

PORT = 10167
BASE = 'http://127.0.0.1:8100'
CHROME = r"C:\Program Files\Google\Chrome\Application\chrome.exe"
sys.path.insert(0, 'src')
os.environ.setdefault('APP_SECRET', 'local-dev-secret-not-for-production')
from app.app import make_token  # noqa: E402

PROFILE = os.path.join(os.environ.get('TEMP', '.'), 'cdp_i204_%d' % PORT)

JS = r"""
(async () => {
  var sleep=function(ms){return new Promise(function(r){setTimeout(r,ms);});};
  await sleep(1500);
  switchPage('weekly');
  await sleep(2600);
  var sel=document.getElementById('wkWeek');
  var ysel=document.getElementById('wkYearSel');
  if(!sel)return JSON.stringify({err:'#wkWeek 不存在'});
  var opts=[].slice.call(sel.options).map(function(o){return {v:o.value,t:o.textContent};});
  var curWeek=(function(){
    var t=new Date();t.setHours(0,0,0,0);
    t.setDate(t.getDate()+3-((t.getDay()+6)%7));
    var w1=new Date(t.getFullYear(),0,4);
    var wk=1+Math.round(((t-w1)/86400000-3+((w1.getDay()+6)%7))/7);
    return t.getFullYear()+'年第'+wk+'周';
  })();
  var out={count:opts.length,first:opts[0],last:opts[opts.length-1],
    year:ysel?ysel.value:null,curWeek:curWeek,selected:sel.value,hasCur:opts.some(function(o){return o.v===curWeek;})};
  // 选第 1 周
  sel.value=opts[opts.length-1].v;
  if(typeof wkReload==='function')wkReload();
  await sleep(1500);
  out.afterFirst={wk:WK.week,sel:document.getElementById('wkWeek').value,
    body:!!document.getElementById('wkBody')||!!document.querySelector('#pageWeekly')};
  // 选回当前周
  var s2=document.getElementById('wkWeek');
  s2.value=curWeek;
  if(typeof wkReload==='function')wkReload();
  await sleep(1200);
  out.back={wk:WK.week,sel:document.getElementById('wkWeek').value};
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
            r = await send('Runtime.evaluate', {'expression': JS, 'returnByValue': True,
                                                'awaitPromise': True})
            raw = r.get('result', {}).get('value')
            d = json.loads(raw) if raw else {}
            if d.get('err'):
                print('FAIL 探针执行失败:', d['err']); fails += 1
                return fails

            year = d.get('year') or '2026'
            expect = 53 if year in ('2020', '2026') else 52
            ok(d.get('count') == expect, '① %s 年共 %d 周' % (year, expect), d.get('count'))
            ok((d.get('first') or {}).get('t') == '第%d周' % expect, '② 首项=第%d周' % expect, d.get('first'))
            ok((d.get('last') or {}).get('t') == '第1周', '②b 末项=第1周', d.get('last'))
            ok(d.get('hasCur') and d.get('selected') == d.get('curWeek'),
               '③ 当前周在选项内且默认选中', {'cur': d.get('curWeek'), 'sel': d.get('selected')})
            ok((d.get('afterFirst') or {}).get('wk') == year + '年第1周',
               '④ 选第1周生效', d.get('afterFirst'))
            ok((d.get('back') or {}).get('wk') == d.get('curWeek'),
               '⑤ 选回当前周生效', d.get('back'))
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
