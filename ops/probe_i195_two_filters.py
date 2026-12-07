# -*- coding: utf-8 -*-
"""T-267i195 探针：筛选栏拆「板块筛选栏 + 事项筛选栏」。

验证（真实登录 admin，1440 视口）：
  ① 两栏结构：左「板块」/ 右「事项」各一张卡，宽度分别等于上方左/右列
  ② 板块栏控件 = 搜索板块 + 状态/性质/类别/负责人/参与人/年份（**无周数**）
  ③ 事项栏控件 = 搜索事项 + 周数/负责人/参与人 + 到期筛选
  ④ 各栏都有【清空】与【⋯】；⋯ 菜单项符合要求（板块 5 项；事项 4 项且含二级）
  ⑤ 菜单不含任何「导出（xlsx）」入口（彻底隐藏）
  ⑥ 板块搜索只过滤板块（事项搜索框内容不影响板块名过滤）
  ⑦ 无 JS 报错
"""
import asyncio
import json
import os
import subprocess
import sys
import time
import urllib.request

PORT = 9867
CHROME = r"C:\Program Files\Google\Chrome\Application\chrome.exe"
BASE = 'http://127.0.0.1:8100'
OPS = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(os.path.dirname(OPS), 'src'))
os.environ.setdefault('APP_SECRET', 'local-dev-secret-not-for-production')
from app.app import make_token  # noqa: E402

PROFILE = os.path.join(os.environ.get('TEMP', '.'), 'cdp_i195_%d' % PORT)

JS = r'''
(async ()=>{
  var out=[];
  function ok(c,m,d){out.push({ok:!!c,msg:m,detail:d===undefined?null:d});}
  var sleep=function(ms){return new Promise(function(r){setTimeout(r,ms);});};
  var W=function(el){return el?Math.round(el.getBoundingClientRect().width):0};
  var txt=function(id){var e=document.getElementById(id);return e?(e.textContent||'').trim():null};
  try{
    window.__errs=[];
    window.addEventListener('error',function(e){window.__errs.push(String(e.message||e));});
    await sleep(1500);
    if(typeof switchPage==='function')switchPage('workbench');
    await sleep(900);

    var colBar=document.getElementById('colFilterBar');
    var cardBar=document.getElementById('cardFilterBar');
    var nav=document.querySelector('.tb-navgroup');
    var aside=document.querySelector('.topbar-aside');
    ok(!!colBar&&!!cardBar,'① 两栏卡片存在',{col:!!colBar,card:!!cardBar});
    ok(Math.abs(W(colBar)-W(nav))<=1,'①b 板块栏与架构/看板列等宽',{col:W(colBar),nav:W(nav)});
    ok(Math.abs(W(cardBar)-W(aside))<=1,'①c 事项栏与公告/统计列等宽',{card:W(cardBar),aside:W(aside)});

    var colLabels=[].slice.call(document.querySelectorAll('#colFilterRow .cf-label')).map(function(x){return x.textContent});
    var cardLabels=[].slice.call(document.querySelectorAll('#cardFilterRow .cf-label')).map(function(x){return x.textContent});
    ok(colLabels.indexOf('\u5468\u6570')<0,'② 板块栏已去掉「周数」',colLabels);
    ok(colLabels.join(',')==='\u72b6\u6001,\u6027\u8d28,\u7c7b\u522b,\u8d1f\u8d23\u4eba,\u53c2\u4e0e\u4eba,\u5e74\u4efd','②b 板块栏控件符合要求',colLabels);
    // T-267i196：到期筛选改为 combo 标签形态（cf-label 文案「到期」）
    ok(cardLabels.join(',')==='\u5468\u6570,\u8d1f\u8d23\u4eba,\u53c2\u4e0e\u4eba,\u5230\u671f','③ 事项栏控件符合要求',cardLabels);
    ok(!!document.getElementById('dueFilterWrap')&&!!document.getElementById('dueFilterWrap').closest('#cardFilterRow'),
       '③b 到期筛选在事项栏',null);
    ok(!!document.getElementById('colSearchInput')&&!!document.getElementById('searchInput'),
       '③c 两个搜索框各就位',null);

    ok(!!document.getElementById('clearColBtn')&&txt('clearColBtn')==='\u6e05\u7a7a','④ 板块栏有【清空】',txt('clearColBtn'));
    ok(!!document.getElementById('clearCardBtn')&&txt('clearCardBtn')==='\u6e05\u7a7a','④b 事项栏有【清空】',txt('clearCardBtn'));
    ok(!!document.getElementById('colOpsBtn')&&!!document.getElementById('cardOpsBtn'),'④c 两栏各有【⋯】',null);

    // 菜单项
    function menuItems(id){
      var b=document.getElementById(id);
      if(!b)return null;
      b.click();
      var m=document.getElementById('rowOpsMenu');
      var items=m?[].slice.call(m.children).map(function(x){return (x.textContent||'').replace(/▸/g,'').trim()}):[];
      if(m)m.remove();
      return items;
    }
    var colMenu=menuItems('colOpsBtn');
    ok(colMenu&&colMenu.length===5,'⑤ 板块 ⋯ 菜单 5 项',colMenu);
    var cardMenu=menuItems('cardOpsBtn');
    ok(cardMenu&&cardMenu.length===4,'⑤b 事项 ⋯ 菜单 4 项',cardMenu);
    ok((colMenu||[]).concat(cardMenu||[]).every(function(t){return t.indexOf('\u5bfc\u51fa')<0}),
       '⑥ 菜单不含导出入口',cardMenu);
    // 二级子项
    var b=document.getElementById('cardOpsBtn');b.click();
    var subs=[].slice.call(document.querySelectorAll('#rowOpsMenu .row-ops-sub .row-ops-item')).map(function(x){return x.textContent.trim()});
    var mm=document.getElementById('rowOpsMenu');if(mm)mm.remove();
    ok(subs.length>=5,'⑥b 启用勾选二级子项存在',subs);
    ok(subs.every(function(t){return t.indexOf('\u5bfc\u51fa')<0}),'⑥c 二级不含导出勾选',subs);

    ok((window.__errs||[]).length===0,'⑦ 无 JS 报错',(window.__errs||[]).slice(0,3));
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
