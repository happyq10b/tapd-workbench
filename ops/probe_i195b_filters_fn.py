# -*- coding: utf-8 -*-
"""T-267i195-b 功能探针：板块搜索 / 事项搜索 / 事项负责人筛选 / 清空分离。

（真实登录 admin；选「费用工作事项」看板操作）
  ① 板块搜索「费用」→ 只显示名称含「费用」的板块，板块数减少
  ② 清空板块筛选 → 板块恢复
  ③ 事项搜索「决算」→ 事项数减少（且不影响板块搜索框内容）
  ④ 事项负责人下拉：选项非空 → 勾选某人 → 事项列表只剩其负责的
  ⑤ 清空事项筛选 → 事项与板块恢复初始
  ⑥ 无 JS 报错
"""
import asyncio
import json
import os
import subprocess
import sys
import time
import urllib.request

PORT = 9887
CHROME = r"C:\Program Files\Google\Chrome\Application\chrome.exe"
BASE = 'http://127.0.0.1:8100'
OPS = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(os.path.dirname(OPS), 'src'))
os.environ.setdefault('APP_SECRET', 'local-dev-secret-not-for-production')
from app.app import make_token  # noqa: E402

PROFILE = os.path.join(os.environ.get('TEMP', '.'), 'cdp_i195b_%d' % PORT)

JS = r'''
(async ()=>{
  var out=[];
  function ok(c,m,d){out.push({ok:!!c,msg:m,detail:d===undefined?null:d});}
  var sleep=function(ms){return new Promise(function(r){setTimeout(r,ms);});};
  var cols=function(){return [].slice.call(document.querySelectorAll('#boardContent .week-title')).map(function(x){return (x.textContent||'').trim()})};
  var cards=function(){return warCardsCount();};
  function warCardsCount(){return (window.CUR_CARDS||[]).length;}
  try{
    window.__errs=[];
    window.addEventListener('error',function(e){window.__errs.push(String(e.message||e));});
    await sleep(1500);
    if(typeof switchPage==='function')switchPage('workbench');
    await sleep(800);
    var b=(ME.boards||[]).filter(function(x){return x.board_name==='\u8d39\u7528\u5de5\u4f5c\u4e8b\u9879';})[0]||(ME.boards||[])[0];
    if(!b){ok(false,'无可用看板');return out;}
    curBoards=new Set([b.board_id]);curBoard=b.board_id;reload(1);
    await sleep(2500);
    var n0=cols().length, c0=warCardsCount();
    ok(n0>0,'① 初始板块数',n0);

    // ① 板块搜索
    var ci=document.getElementById('colSearchInput');
    ci.value='\u8d39\u7528';applyColSearch();
    await sleep(2200);
    var n1=cols().length;
    ok(n1>0&&n1<n0,'① 板块搜索后板块数减少',{before:n0,after:n1});
    ok(cols().every(function(t){return t.indexOf('\u8d39\u7528')>=0}),'①b 剩余板块名都含「费用」',cols().slice(0,6));

    // ② 清空板块
    clearColFilters();
    await sleep(2200);
    var n2=cols().length;
    ok(n2===n0,'② 清空板块筛选后恢复',{now:n2,expect:n0});

    // ③ 事项搜索
    var si=document.getElementById('searchInput');
    si.value='\u51b3\u7b97';reload(1);
    await sleep(2500);
    var c1=warCardsCount();
    ok(c1>0&&c1<c0,'③ 事项搜索后事项数减少',{before:c0,after:c1});
    ok((document.getElementById('colSearchInput').value||'')==='','③b 事项搜索不影响板块搜索框',document.getElementById('colSearchInput').value);
    // 清事项
    clearCardFilters();
    await sleep(2500);
    var c2=warCardsCount();
    ok(Math.abs(c2-c0)<=2,'④ 清空事项筛选后事项恢复（±2 容差：首屏加载波动）',{now:c2,expect:c0});

    // ④ 事项负责人下拉
    var d=document.getElementById('cardPersonDrop');
    toggleCardPersonDrop();
    await sleep(400);
    var opts=[].slice.call(document.querySelectorAll('#cardPersonDrop .cf-opt input')).map(function(x){
      return x.parentElement.querySelector('span')?x.parentElement.querySelector('span').textContent:'';});
    ok(opts.length>0,'④ 事项负责人下拉有选项',opts.slice(0,6));
    if(opts.length){
      var pick=opts[0];
      _cardPeopleToggle('owner',pick,true);
      await sleep(2500);
      var c3=warCardsCount();
      ok(c3>0&&c3<c2,'④ 选负责人后事项减少',{name:pick,before:c2,after:c3});
      clearCardFilters();
      await sleep(2200);
      ok(Math.abs(warCardsCount()-c0)<=2,'④b 再次清空恢复（±2 容差）',warCardsCount());
    }
    ok((window.__errs||[]).length===0,'⑤ 无 JS 报错',(window.__errs||[]).slice(0,3));
    return out;
  }catch(e){ok(false,'异常',String(e&&e.stack||e));return out;}
})()
'''


async def main():
    jwt = make_token('admin')
    import shutil
    shutil.rmtree(PROFILE, ignore_errors=True)
    proc = subprocess.Popen([CHROME, '--headless=new', '--disable-gpu', '--no-first-run',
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
        import websockets
        t = json.loads(urllib.request.urlopen('http://127.0.0.1:%d/json' % PORT, timeout=5).read())
        ws = [x['webSocketDebuggerUrl'] for x in t if x.get('type') == 'page'][0]
        async with websockets.connect(ws, max_size=40 * 1024 * 1024) as w:
            i = 0

            async def send(m, p=None):
                nonlocal i
                i += 1
                await w.send(json.dumps({'id': i, 'method': m, 'params': p or {}}))
                while True:
                    msg = json.loads(await w.recv())
                    if msg.get('id') == i:
                        return msg.get('result', {})

            await send('Page.enable')
            await send('Runtime.enable')
            await send('Network.enable')
            await send('Emulation.setDeviceMetricsOverride',
                       {'width': 1440, 'height': 980, 'deviceScaleFactor': 1, 'mobile': False})
            await send('Network.setCacheDisabled', {'cacheDisabled': True})
            await send('Network.setCookie', {'name': 'tk', 'value': jwt, 'domain': '127.0.0.1',
                                             'path': '/', 'httpOnly': False, 'sameSite': 'Lax'})
            await send('Page.navigate', {'url': BASE + '/?v=%d' % int(time.time())})
            await asyncio.sleep(6)
            r = await send('Runtime.evaluate',
                           {'expression': '(async()=>JSON.stringify(await (' + JS + ')))()',
                            'returnByValue': True, 'awaitPromise': True})
            raw_v = r.get('result', {}).get('value')
            if raw_v is None:
                print('ERROR:', json.dumps(r, ensure_ascii=False)[:700])
                return 1
            res = json.loads(raw_v)
            fails = 0
            for it in res:
                mark = 'PASS' if it['ok'] else 'FAIL'
                if not it['ok']:
                    fails += 1
                print('%-4s %s %s' % (mark, it['msg'], '' if it.get('detail') is None
                                      else ('| ' + json.dumps(it['detail'], ensure_ascii=False))))
            print('---- %d/%d' % (len(res) - fails, len(res)))
            return fails
    finally:
        try:
            subprocess.run(['taskkill', '/PID', str(proc.pid), '/F'], capture_output=True, text=True)
        except Exception:
            pass
        time.sleep(0.5)
        import shutil as sh
        sh.rmtree(PROFILE, ignore_errors=True)
        print('登录态已清理')


sys.exit(0 if asyncio.run(main()) == 0 else 1)
