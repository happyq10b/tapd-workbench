# -*- coding: utf-8 -*-
"""T-267i176 冒烟：筛选激活时，看板不再显示「无匹配事项」的板块。

做法（真实登录 admin，不改数据）：
  ① 选中「费用工作事项」看板，清空全部筛选 → 按接口数据 renderBoard → 统计板块行数 N0
  ② 用真实周数筛选（取一条事项的 week_no）→ 重新拉数据 → renderBoard → 统计 N1
  ③ 断言 N1 == 「该筛选结果里真正有事项的板块数」，且 N1 < N0（空板块被隐藏）
"""
import asyncio
import json
import os
import subprocess
import sys
import time
import urllib.request

PORT = 9587
CHROME = r"C:\Program Files\Google\Chrome\Application\chrome.exe"
BASE = 'http://127.0.0.1:8100'
OPS = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(os.path.dirname(OPS), 'src'))
os.environ.setdefault('APP_SECRET', 'local-dev-secret-not-for-production')
from app.app import make_token  # noqa: E402

PROFILE = os.path.join(os.environ.get('TEMP', '.'), 'cdp_i176_%d' % PORT)

JS = r'''
(async ()=>{
  var out=[];
  function ok(c,m,d){out.push({ok:!!c,msg:m,detail:d===undefined?null:d});}
  var sleep=function(ms){return new Promise(function(r){setTimeout(r,ms);});};
  try{
    window.__errs=[];
    window.addEventListener('error',function(e){window.__errs.push(String(e.message||e));});
    await sleep(1500);
    var boards=(ME&&ME.boards)||[];
    var target=boards.filter(function(b){return b.board_name==='\u8d39\u7528\u5de5\u4f5c\u4e8b\u9879';})[0]||boards[0];
    ok(!!target,'① 选定看板',target?target.board_name:null);
    if(!target){return out;}
    curBoards=new Set([target.board_id]);
    curBoard=target.board_id;
    STATUS_SEL.clear();WEEK_SEL.clear();PERSON_SEL.clear();CC_SEL.clear();
    if(typeof COL_STATUS_SEL!=='undefined')COL_STATUS_SEL.clear();
    if(typeof ATTR_SEL!=='undefined')ATTR_SEL.clear();
    if(typeof CAT_SEL!=='undefined')CAT_SEL.clear();
    var d0=await api('/api/cards?'+buildFilterParams({page:1,size:500}));
    renderBoard(d0.cards||[],d0.columns||[],'','',d0.all_columns||[]);
    await sleep(250);
    var n0=document.querySelectorAll('.week-title').length;
    ok(n0>0,'② 无筛选时渲染板块数',n0);

    var wk='';
    (d0.cards||[]).forEach(function(c){
      if(!wk&&c.week_no&&String(c.week_no).indexOf(';')<0)wk=c.week_no;
    });
    if(!wk){ok(false,'③ 未找到可用周数');return out;}
    WEEK_SEL.add(wk);
    var d1=await api('/api/cards?'+buildFilterParams({page:1,size:500}));
    ok((d1.cards||[]).length>0,'③ 周数筛选命中事项',{week:wk,cards:(d1.cards||[]).length});
    renderBoard(d1.cards||[],d1.columns||[],'','',d1.all_columns||[]);
    await sleep(250);
    var n1=document.querySelectorAll('.week-title').length;

    var withCards={};
    (d1.cards||[]).forEach(function(c){var k=c.column_name||'\u672a\u5206\u7ec4';if(k!=='\u672a\u5206\u7ec4')withCards[k]=1;});
    var expect=Object.keys(withCards).length;
    ok(n1===expect,'④ 只渲染「有匹配事项」的板块',{n0:n0,n1:n1,expect:expect});
    ok(n1<n0,'④b 相比无筛选，板块数减少（空板块被隐藏）',{n0:n0,n1:n1});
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
                             '--no-proxy-server', 'about:blank'],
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
            await send('Network.enable')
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
                print('%-4s %s %s' % (mark, it['msg'], '' if it['detail'] is None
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
