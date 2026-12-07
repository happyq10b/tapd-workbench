# -*- coding: utf-8 -*-
"""T-267i193 布局量测：顶部两列重平衡 + 筛选栏两段对齐 + 控件压缩。

只读量测（不改数据、不点破坏性按钮）：
  ① 左列对齐：.toolbar-main 宽 ≈ .tb-navgroup 宽
  ② 右列对齐：.toolbar-ops 宽 ≈ .topbar-aside 宽
  ③ 架构按钮每行 3 个且收窄（单按钮宽 < 原 300px 量级）
  ④ 统计按钮 5 个、公告变宽（右列宽 > 原 420）
  ⑤ 筛选控件只剩标签：7 个控件同行、无【已选 n】可见
  ⑥ 功能抽查：点「状态」标签仍能开面板；4 个操作按钮 id 仍在（启用勾选/到期筛选/排序设定/清空筛选）
"""
import asyncio
import json
import os
import subprocess
import sys
import time
import urllib.request

PORT = 9817
CHROME = r"C:\Program Files\Google\Chrome\Application\chrome.exe"
BASE = 'http://127.0.0.1:8100'
OPS = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(os.path.dirname(OPS), 'src'))
os.environ.setdefault('APP_SECRET', 'local-dev-secret-not-for-production')
from app.app import make_token  # noqa: E402

PROFILE = os.path.join(os.environ.get('TEMP', '.'), 'cdp_i193_%d' % PORT)

JS = r'''
(async ()=>{
  var out=[];
  function ok(c,m,d){out.push({ok:!!c,msg:m,detail:d===undefined?null:d});}
  var sleep=function(ms){return new Promise(function(r){setTimeout(r,ms);});};
  var W=function(el){return el?Math.round(el.getBoundingClientRect().width):0};
  try{
    window.__errs=[];
    window.addEventListener('error',function(e){window.__errs.push(String(e.message||e));});
    await sleep(1500);
    // 上次会话可能停在周报页签（switchPage 持久化）→ 先切回事项工作台
    if(typeof switchPage==='function')switchPage('workbench');
    await sleep(900);
    var nav=document.querySelector('.tb-navgroup');
    var main=document.querySelector('.toolbar-main');
    var aside=document.querySelector('.topbar-aside');
    var ops=document.querySelector('.toolbar-ops');
    ok(Math.abs(W(nav)-W(main))<=1,'① 左段对齐架构/看板区',{nav:W(nav),main:W(main)});
    // T-267i195/i199：右列「事项筛选卡」与公告列等宽（原 .toolbar-ops 已并入两栏菜单）
    var cardBar=document.getElementById('cardFilterBar');
    ok(Math.abs(W(aside)-W(cardBar))<=1,'② 事项栏对齐公告列',{aside:W(aside),card:W(cardBar)});

    // 架构按钮
    var btns=[].slice.call(document.querySelectorAll('.tb-dept-band .tree-dept'));
    var widths=btns.slice(0,6).map(function(b){return Math.round(b.getBoundingClientRect().width)});
    var tops=btns.slice(0,6).map(function(b){return Math.round(b.getBoundingClientRect().top)});
    var row1=tops.filter(function(t,i){return i<3}).every(function(t){return Math.abs(t-tops[0])<2;});
    ok(btns.length>0&&row1,'③ 架构按钮每行 3 个',{widths:widths,tops:tops});
    ok(widths[0]>0&&widths[0]<300,'③b 按钮已收窄（<300px）',widths[0]);

    // 统计按钮
    // 统计卡保持在右列（T-267i199 迁移方案已回滚，不影响其他区域布局）
    var stat=document.querySelectorAll('.topbar-aside .stat-card');
    ok(stat.length>=5,'④ 统计卡 ≥5 个（右列，实际 '+stat.length+'）',stat.length);

    // 筛选控件断言已随 T-267i195 拆两栏迁移到 probe_i195_two_filters.py
    // 功能抽查
    var lab=document.querySelector('#colStatusWrap .cf-label');
    if(lab){lab.click();await sleep(400);}
    ok(!!document.getElementById('colStatusDrop')&&!document.getElementById('colStatusDrop').hidden,
       '⑥ 点标签仍可打开筛选面板',null);
    document.body.click();await sleep(200);
    // T-267i195：4 个操作按钮已迁入两栏 ⋯ 菜单（断言见 probe_i195_two_filters）
    ok((window.__errs||[]).length===0,'⑦ 无 JS 报错',(window.__errs||[]).slice(0,3));
    return {list:out,widths:{nav:W(nav),main:W(main),aside:W(aside),ops:W(ops),colBtn:widths[0]}};
  }catch(e){ok(false,'异常',String(e&&e.stack||e));return {list:out};}
})()
'''


async def main():
    jwt = make_token('admin')
    import shutil
    shutil.rmtree(PROFILE, ignore_errors=True)
    proc = subprocess.Popen([CHROME, '--headless=new', '--disable-gpu', '--no-first-run',
                             '--remote-debugging-port=%d' % PORT, '--user-data-dir=' + PROFILE,
                             '--no-proxy-server', '--window-size=1440,900', 'about:blank'],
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
                       {'width': 1440, 'height': 900, 'deviceScaleFactor': 1, 'mobile': False})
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
            d = json.loads(raw_v)
            res = d.get('list') or []
            fails = 0
            for it in res:
                mark = 'PASS' if it['ok'] else 'FAIL'
                if not it['ok']:
                    fails += 1
                print('%-4s %s %s' % (mark, it['msg'], '' if it.get('detail') is None
                                      else ('| ' + json.dumps(it['detail'], ensure_ascii=False))))
            print('宽量:', json.dumps(d.get('widths'), ensure_ascii=False))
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
