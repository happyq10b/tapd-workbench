# -*- coding: utf-8 -*-
"""T-267i89 视觉验证：工作台输入框右下角 n/N 徽标 + 超限标红"""
import asyncio, json, os, re, shutil, subprocess, time, urllib.request

PORT = 9443
CHROME = r"C:\Program Files\Google\Chrome\Application\chrome.exe"
BASE = 'http://127.0.0.1:8100'
OPS = os.path.dirname(os.path.abspath(__file__))

SETUP = r'''
(()=>{
  var host=document.getElementById('shotHost');
  host.innerHTML='<div style="display:flex;gap:20px;align-items:flex-start">'
    +'<div class="form-group" style="width:340px"><label>描述</label>'
    +'<textarea class="form-textarea" id="v_desc" style="min-height:120px">推进业财融合数据治理与口径统一工作，已完成数据口径梳理，正在推进系统对接与历史数据补齐。</textarea></div>'
    +'<div class="form-group" style="width:300px"><label>板块说明</label>'
    +'<textarea class="form-textarea" id="v_col" style="min-height:120px">本板块聚焦业财融合专项</textarea></div>'
    +'<div class="wp-item" style="width:340px"><div class="wp-item-top">'
    +'<span class="wp-week">2026年第48周</span>'
    +'<div class="wp-cell"><textarea rows="2">本周完成业财融合数据口径梳理，与业务负责人过了一遍口径。</textarea></div>'
    +'</div></div>'
    +'</div>';
  wklMount([{id:'v_desc',max:WKLEN.desc,label:'描述'},{id:'v_col',max:WKLEN.colDesc,label:'板块说明'}]);
  var wta=host.querySelector('.wp-cell textarea');
  var wc=document.createElement('span');wc.className='wkl-cnt';wc.dataset.max=String(WKLEN.wp);
  wta.parentNode.appendChild(wc);wklCntUpdate(wta);
  return 1;
})()
'''


async def main():
    html = urllib.request.urlopen(BASE + '/', timeout=15).read().decode('utf-8')
    styles = '\n'.join(re.findall(r'<style>([\s\S]*?)</style>', html))
    scripts = '\n'.join(re.findall(r'<script>([\s\S]*?)</script>', html))
    body = re.search(r'<body[^>]*>([\s\S]*?)</body>', html)
    raw = re.sub(r'<script[\s\S]*?</script>', '', body.group(1)) if body else ''
    patch = ("<script>(function(){var o=document.getElementById.bind(document);"
             "document.getElementById=function(id){var e=o(id);"
             "if(!e){e=document.createElement('div');e.id=id;document.body.appendChild(e);}return e;};})();</script>")
    page = ('<!DOCTYPE html><html><head><meta charset="utf-8"><style>' + styles + '</style></head><body>'
            + raw + patch + '<div id="shotHost" style="padding:20px"></div>'
            + '<script>' + scripts + '</script><script>' + SETUP + '</script></body></html>')
    tmp = os.path.join(OPS, '.shots', 'shot_i89.html')
    os.makedirs(os.path.join(OPS, '.shots'), exist_ok=True)
    open(tmp, 'w', encoding='utf-8').write(page)

    profile = os.path.join(os.environ.get('TEMP', '.'), 'cdp_i89s_%d' % PORT)
    shutil.rmtree(profile, ignore_errors=True)
    subprocess.Popen([CHROME, '--headless=new', '--disable-gpu', '--no-first-run',
                      '--remote-debugging-port=%d' % PORT, '--user-data-dir=' + profile,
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
        await send('Emulation.setDeviceMetricsOverride', {'width': 1200, 'height': 420, 'deviceScaleFactor': 2, 'mobile': False})
        await send('Page.navigate', {'url': 'file:///' + os.path.abspath(tmp).replace('\\', '/')})
        await asyncio.sleep(2.5)
        await send('Runtime.evaluate', {'expression': SETUP, 'returnByValue': True})
        await asyncio.sleep(0.8)
        await send('Runtime.evaluate', {
            'expression': "(function(){var n=0;document.querySelectorAll('div').forEach(function(d){"
                          "var t=(d.textContent||'');"
                          "if(t.indexOf('这个页面需要后端服务才能打开')>=0 && d.children.length<6){d.remove();n++;}"
                          "});return n})()", 'returnByValue': True})
        await asyncio.sleep(0.4)
        # 量测徽标位置
        r = await send('Runtime.evaluate', {
            'expression': "(function(){var o=[];document.querySelectorAll('.wkl-cnt').forEach(function(c){"
                          "var b=c.getBoundingClientRect(),p=c.parentElement.getBoundingClientRect();"
                          "o.push({txt:c.textContent,fromRight:Math.round(p.right-b.right),fromBottom:Math.round(p.bottom-b.bottom),w:Math.round(b.width)});});"
                          "return JSON.stringify(o);})()", 'returnByValue': True})
        print('徽标量测:', r.get('result', {}).get('value'))
        # 直接用 CDP clip（页面坐标）裁剪目标区域
        box = await send('Runtime.evaluate', {
            'expression': "(function(){var c=document.querySelector('.wkl-cnt');if(!c)return null;"
                          "var b=c.getBoundingClientRect();"
                          "return JSON.stringify({x:Math.max(0,b.left+window.scrollX-120),y:b.top+window.scrollY-70,"
                          "w:Math.min(1200,b.width+1400),h:170});})()",
            'returnByValue': True})
        clip = json.loads(box.get('result', {}).get('value') or '{}')
        if clip:
            sh = await send('Page.captureScreenshot', {'format': 'png', 'captureBeyondViewport': True,
                                                       'clip': {'x': clip['x'], 'y': clip['y'],
                                                                'width': clip['w'], 'height': clip['h'], 'scale': 1}})
            import base64
            p = os.path.join(OPS, '.shots', 'i89_counter.png')
            open(p, 'wb').write(base64.b64decode(sh['data']))
            print('cropped:', clip)
        print('shot:', os.path.join(OPS, '.shots', 'i89_counter.png'))


import base64
asyncio.run(main())
