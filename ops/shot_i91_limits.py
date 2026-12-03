# -*- coding: utf-8 -*-
"""T-267i91：拍下【字数限制】配置页的真实渲染（视觉验证）。"""
import asyncio, base64, json, os, re, shutil, subprocess, sys, time, urllib.request

BASE = 'http://127.0.0.1:8100'
OPS = os.path.join(os.path.dirname(os.path.abspath(__file__)))
CHROME = r"C:\Program Files\Google\Chrome\Application\chrome.exe"
PORT = 9425

SETUP = r'''
(function(){
  var reg=window.TEXT_FIELDS||[];
  var TL=window.TEXT_LIMIT_CFG;
  TL.data={fields:reg.map(function(f){return {key:f.key,name:f.name,module:f.module,page:f.page,
      loc:f.loc,hint:f.hint,
      max:f.max,min:f.min,default_max:f.max,default_min:f.min,storage:f.storage,changed:false};}),
      ceiling:200000};
  TL.byKey={};TL.orig={};TL.draft={};
  TL.data.fields.forEach(function(f){TL.byKey[f.key]=f;TL.orig[f.key]={max:f.max,min:f.min};TL.draft[f.key]={max:f.max,min:f.min};});
  var h=document.getElementById('tlPage');
  h.style.display='block';
  document.body.style.overflow='hidden';
  window.__tlRender();
  // 模拟两处改动，便于观察「已改动」标记
  window.tlSet('wk_done','max',6000);
  window.tlSet('card_desc','max',12000);
  return 1;
})()
'''

async def main():
    html = urllib.request.urlopen(BASE + '/', timeout=20).read().decode('utf-8')
    styles = '\n'.join(re.findall(r'<style>([\s\S]*?)</style>', html))
    scripts = '\n'.join(re.findall(r'<script>([\s\S]*?)</script>', html))
    body = re.search(r'<body[^>]*>([\s\S]*?)</body>', html)
    raw = re.sub(r'<script[\s\S]*?</script>', '', body.group(1) if body else '')
    patch = """<script>(function(){var orig=document.getElementById.bind(document);
document.getElementById=function(id){var el=orig(id);if(!el){el=document.createElement('div');el.id=id;document.body.appendChild(el);}return el;};})();</script>"""
    page = ('<!DOCTYPE html><html><head><meta charset="utf-8"><style>' + styles + '</style></head><body>'
            + raw + patch + '<div id="tlPage"></div><script>' + scripts + '</script></body></html>')
    tmp = os.path.join(OPS, '.shots', 'shot_i91.html')
    os.makedirs(os.path.join(OPS, '.shots'), exist_ok=True)
    open(tmp, 'w', encoding='utf-8').write(page)

    prof = os.path.join(os.environ.get('TEMP', '.'), 'cdp_i91s%d' % PORT)
    shutil.rmtree(prof, ignore_errors=True)
    subprocess.Popen([CHROME, '--headless=new', '--disable-gpu', '--no-first-run',
                      '--remote-debugging-port=%d' % PORT, '--user-data-dir=' + prof,
                      '--no-proxy-server', 'about:blank'],
                     stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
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
        await send('Emulation.setDeviceMetricsOverride',
                   {'width': 1680, 'height': 1050, 'deviceScaleFactor': 1, 'mobile': False})
        await send('Page.navigate', {'url': 'file:///' + os.path.abspath(tmp).replace('\\', '/')})
        await asyncio.sleep(2.5)
        await send('Runtime.evaluate', {'expression': SETUP, 'returnByValue': True})
        await asyncio.sleep(0.5)
        # 移除 file:// 环境的「需要后端服务」浮层（遮挡视觉验证）
        _rm = ("(function(){var g=document.getElementById('fileGuard');if(g){g.remove();return 'removed';}return 'none';})()")
        await send('Runtime.evaluate', {'expression': _rm, 'returnByValue': True})
        await asyncio.sleep(0.5)
        sh = await send('Page.captureScreenshot', {'format': 'png'})
        out = os.path.join(OPS, '.shots', 'i91_page.png')
        open(out, 'wb').write(base64.b64decode(sh['data']))
        print('shot:', out)
        # 量测：列宽、卡片数、行数
        m = await send('Runtime.evaluate', {'expression': """(function(){
          var h=document.getElementById('tlPage');
          var tbl=h.querySelector('.tl-tbl');
          var ths=tbl?[].slice.call(tbl.querySelectorAll('thead th')).map(function(x){return x.textContent.trim()+':'+Math.round(x.getBoundingClientRect().width);}):[];
          return JSON.stringify({cards:h.querySelectorAll('.tl-card').length,
            rows:h.querySelectorAll('.tl-tbl tbody tr').length,
            cols:ths, chips:h.querySelectorAll('.tl-chip').length,
            dots:h.querySelectorAll('.tl-dot').length,
            foot:(h.querySelector('.tl-foot-l')||{}).textContent});
        })()""", 'returnByValue': True})
        print('量测:', m.get('result', {}).get('value'))

asyncio.run(main())
