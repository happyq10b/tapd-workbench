# -*- coding: utf-8 -*-
"""T-267i138 探针：所有弹窗标题允许复制，且不影响拖动。

用户要求（2026-12-04）：所有弹窗的标题都要允许复制。
根因：`.modal-header` 为支持拖动设了 `user-select:none`，标题被一并禁用；
      拖动 handler 还对 header 内 mousedown 调 `preventDefault()`（阻止选字）。

断言：
  ① 所有带标题的弹窗，标题 computed user-select = text
  ② header 容器仍为 none（拖动时不误选整块）
  ③ 标题上 mousedown **不** preventDefault（能起选字）
  ④ 标题栏空白处 mousedown **仍** preventDefault（拖动可用）
  ⑤ 标题文字可被实际选中（Selection 非空）

收尾（HANDOFF §3.7）：结束后结束调试浏览器进程并删除临时 profile。
"""
import asyncio
import json
import os
import re
import shutil
import subprocess
import time
import urllib.request

PORT = 9479
CHROME = r"C:\Program Files\Google\Chrome\Application\chrome.exe"
BASE = 'http://127.0.0.1:8100'
OPS = os.path.dirname(os.path.abspath(__file__))
PROFILE = os.path.join(os.environ.get('TEMP', '.'), 'cdp_i138_%d' % PORT)

JS = r'''
(async ()=>{
  var out=[];
  function ok(c,m,d){out.push({ok:!!c,msg:m,detail:d===undefined?null:d});}
  try{
    var modals=[].slice.call(document.querySelectorAll('.modal-overlay .modal'));
    ok(modals.length>0,'① 页面存在弹窗',{n:modals.length});

    var bad=[],checked=0;
    modals.forEach(function(m){
      var h2=m.querySelector('.modal-header h2, .modal-header .modal-title');
      if(!h2)return;
      checked++;
      var cs=getComputedStyle(h2);
      if(cs.userSelect!=='text')bad.push({id:m.parentNode.id||'(no id)',
        text:(h2.textContent||'').slice(0,12),us:cs.userSelect});
    });
    ok(checked>0,'①b 检查了带标题的弹窗',{checked:checked});
    ok(bad.length===0,'①c 所有弹窗标题均为 user-select:text（可复制）',{bad:bad});

    var probe=modals.filter(function(m){return m.querySelector('.modal-header h2');})[0];
    if(!probe){ok(false,'② 找不到可测弹窗',{returned:true});return out;}
    var hdr=probe.querySelector('.modal-header');
    ok(getComputedStyle(hdr).userSelect==='none','② 标题栏容器仍 user-select:none（拖动不误选）',
       {us:getComputedStyle(hdr).userSelect});

    var h2=probe.querySelector('.modal-header h2');
    var ev=new MouseEvent('mousedown',{bubbles:true,button:0,cancelable:true});
    h2.dispatchEvent(ev);
    ok(ev.defaultPrevented===false,'③ 标题上按下**不**被 preventDefault（可以选中文字）',
       {prevented:ev.defaultPrevented});

    var ev2=new MouseEvent('mousedown',{bubbles:true,button:0,cancelable:true});
    hdr.dispatchEvent(ev2);
    ok(ev2.defaultPrevented===true,'④ 标题栏空白处按下仍启动拖动（preventDefault）',
       {prevented:ev2.defaultPrevented});

    /* 弹窗默认 display:none → 选区取不到文字，先让它可见再验证 */
    probe.parentNode.style.display='flex';
    h2.textContent='可复制标题测试';
    await new Promise(function(r){setTimeout(r,60);});
    var range=document.createRange();
    range.selectNodeContents(h2);
    var sel=window.getSelection();
    sel.removeAllRanges();sel.addRange(range);
    ok(String(sel).length>0,'⑤ 标题文字可被实际选中（可复制）',{selected:String(sel)});
    sel.removeAllRanges();

    return out;
  }catch(e){ok(false,'探针异常',String(e&&e.stack||e));return out;}
})()
'''


async def main():
    html = urllib.request.urlopen(BASE + '/', timeout=15).read().decode('utf-8')
    styles = '\n'.join(re.findall(r'<style>([\s\S]*?)</style>', html))
    scripts = '\n'.join(re.findall(r'<script>([\s\S]*?)</script>', html))
    body = re.search(r'<body[^>]*>([\s\S]*?)</body>', html)
    raw = re.sub(r'<script[\s\S]*?</script>', '', body.group(1)) if body else ''
    page = ('<!DOCTYPE html><html><head><meta charset="utf-8"><style>' + styles + '</style></head><body>'
            + raw + '<script>' + scripts + '</script><script>' + JS + '</script></body></html>')
    tmp = os.path.join(OPS, '.shots', 'probe_i138.html')
    os.makedirs(os.path.join(OPS, '.shots'), exist_ok=True)
    open(tmp, 'w', encoding='utf-8').write(page)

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
            await send('Emulation.setDeviceMetricsOverride', {'width': 1500, 'height': 950,
                                                             'deviceScaleFactor': 1, 'mobile': False})
            await send('Page.navigate', {'url': 'file:///' + os.path.abspath(tmp).replace('\\', '/')})
            await asyncio.sleep(2.5)
            r = await send('Runtime.evaluate',
                           {'expression': '(async()=>JSON.stringify(await (' + JS + ')))()',
                            'returnByValue': True, 'awaitPromise': True})
            raw_v = r.get('result', {}).get('value')
            if raw_v is None:
                print('PROBE ERROR:', json.dumps(r, ensure_ascii=False)[:800])
                return
            res = json.loads(raw_v)
            fails = 0
            for it in res:
                mark = 'PASS' if it['ok'] else 'FAIL'
                if not it['ok']:
                    fails += 1
                print('%-4s %s %s' % (mark, it['msg'], '' if it['detail'] is None
                                      else ('| ' + json.dumps(it['detail'], ensure_ascii=False))))
            print('---- %d/%d 通过' % (len(res) - fails, len(res)))
            if fails:
                raise SystemExit(1)
    finally:
        try:
            subprocess.run(['taskkill', '/PID', str(proc.pid), '/F'], capture_output=True, text=True)
        except Exception:
            pass
        time.sleep(0.5)
        shutil.rmtree(PROFILE, ignore_errors=True)


asyncio.run(main())
