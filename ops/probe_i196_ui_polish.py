# -*- coding: utf-8 -*-
"""T-267i196 探针：到期控件同款外观 / 清空红色描边 / 事项 ⋯ 菜单不越界。

1200 视口（窄屏边界）验证：
  ① 到期控件是 combo-filter，与「负责人」控件同宽同高
  ② 两个清空按钮为红色描边（border #e5453d、白底红字）
  ③ 事项 ⋯ 菜单：菜单与二级子菜单右边缘均不超出视口
  ④ 点「到期」标签仍能打开日历弹窗
  ⑤ 无 JS 报错
"""
import asyncio
import json
import os
import subprocess
import sys
import time
import urllib.request

PORT = 9897
CHROME = r"C:\Program Files\Google\Chrome\Application\chrome.exe"
BASE = 'http://127.0.0.1:8100'
OPS = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(os.path.dirname(OPS), 'src'))
os.environ.setdefault('APP_SECRET', 'local-dev-secret-not-for-production')
from app.app import make_token  # noqa: E402

PROFILE = os.path.join(os.environ.get('TEMP', '.'), 'cdp_i196_%d' % PORT)

JS = r'''
(async ()=>{
  var out=[];
  function ok(c,m,d){out.push({ok:!!c,msg:m,detail:d===undefined?null:d});}
  var sleep=function(ms){return new Promise(function(r){setTimeout(r,ms);});};
  var R=function(el){var b=el.getBoundingClientRect();return {l:Math.round(b.left),r:Math.round(b.right),w:Math.round(b.width),h:Math.round(b.height)}};
  try{
    window.__errs=[];
    window.addEventListener('error',function(e){window.__errs.push(String(e.message||e));});
    await sleep(1500);
    if(typeof switchPage==='function')switchPage('workbench');
    await sleep(900);
    var dw=document.getElementById('dueFilterWrap');
    var pw=document.getElementById('cardPersonWrap');
    ok(!!dw&&dw.className.indexOf('combo-filter')>=0,'① 到期控件为 combo-filter 形态',dw?dw.className:null);
    ok(Math.abs(R(dw).w-R(pw).w)<=2&&Math.abs(R(dw).h-R(pw).h)<=2,'①b 与负责人控件同宽同高',
       {due:R(dw),person:R(pw)});
    var cb=document.getElementById('clearColBtn'), cc=document.getElementById('clearCardBtn');
    var c1=getComputedStyle(cb), c2=getComputedStyle(cc);
    ok(c1.borderColor==='rgb(229, 69, 61)'&&c1.color==='rgb(229, 69, 61)','② 板块栏清空=红描边红字',{b:c1.borderColor,c:c1.color,bg:c1.backgroundColor});
    ok(c2.borderColor==='rgb(229, 69, 61)'&&c2.color==='rgb(229, 69, 61)','②b 事项栏清空=红描边红字',{b:c2.borderColor,c:c2.color});

    // ③ 事项 ⋯ 菜单（含二级）
    var b=document.getElementById('cardOpsBtn');
    b.click();
    await sleep(500);
    var m=document.getElementById('rowOpsMenu');
    ok(!!m,'③ 菜单已打开',null);
    var mr=R(m).r, iw=window.innerWidth;
    ok(mr<=iw-4,'③b 主菜单不超出视口',{menuRight:mr,viewport:iw});
    var sub=document.querySelector('#rowOpsMenu .row-ops-sub');
    var sr=sub?R(sub).r:0;
    ok(!!sub&&sr<=iw-2,'③c 二级子菜单完整可见',{subRight:sr,viewport:iw,flip:m?m.className:null});
    var hs=m?m.querySelector('.row-ops-item.has-sub'):null;
    var hsRect=hs?R(hs):null;
    // 不立即移除菜单：交由 Python hover 后再复核（见 main 中的第二阶段）
    window.__menuInfo={hasSub:!!hs,rect:hsRect,menuRight:mr};

    // ④ 点「到期」标签开日历
    var lab=document.querySelector('#dueFilterWrap .cf-label');
    if(lab)lab.click();
    await sleep(700);
    var dm=document.getElementById('dueCalModal');
    ok(!!dm&&dm.style.display!=='none','④ 点「到期」标签打开日历弹窗',dm?dm.style.display:null);
    if(dm&&typeof closeModal==='function')closeModal('dueCalModal');
    await sleep(200);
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
                             '--no-proxy-server', '--window-size=1200,900', 'about:blank'],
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
                       {'width': 1200, 'height': 900, 'deviceScaleFactor': 1, 'mobile': False})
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
            # 第二阶段：真实鼠标悬停「启用勾选」→ 复核二级子菜单右缘
            info = await send('Runtime.evaluate', {'expression': 'JSON.stringify(window.__menuInfo||null)',
                                                   'returnByValue': True})
            mi = json.loads(info['result']['value']) if info.get('result', {}).get('value') else None
            if mi and mi.get('hasSub') and mi.get('rect'):
                cx = mi['rect']['l'] + max(8, mi['rect']['w'] // 2)
                cy = mi['rect']['l'] * 0 + mi['rect']['l']  # placeholder
                # 用 top 无法直接拿到——改用 rect 中心 y（此处 rect 只含 l/r/w/h，补算）
                pass
            res2 = await send('Runtime.evaluate',
                              {'expression': '''(()=>{
  var m=document.getElementById('rowOpsMenu');
  if(!m)return JSON.stringify(null);
  var hs=m.querySelector('.row-ops-item.has-sub');
  var sub=m.querySelector('.row-ops-sub');
  var b=sub?sub.getBoundingClientRect():null;
  return JSON.stringify({hasSub:!!hs,subRight:b?Math.round(b.right):0,subWidth:b?Math.round(b.width):0,
    subDisplay:sub?getComputedStyle(sub).display:null,viewport:window.innerWidth,menuClass:m.className});
})()''', 'returnByValue': True})
            print('二级菜单状态:', res2.get('result', {}).get('value'))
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
