# -*- coding: utf-8 -*-
"""T-267i88 视觉验证：编辑提示行（标题 + 徽标 + 退出编辑）——按钮布局放宽 + 末尾竖杠已删"""
import asyncio, json, os, re, shutil, subprocess, time, urllib.request

PORT = 9435
CHROME = r"C:\Program Files\Google\Chrome\Application\chrome.exe"
BASE = 'http://127.0.0.1:8100'
OPS = os.path.dirname(os.path.abspath(__file__))

SETUP = r'''
(()=>{
  try{
    if(typeof WK_ROLES==='undefined'||!WK_ROLES) WK_ROLES={member:'组员',group_leader:'组长'};
    if(typeof WK_ST==='undefined'||!WK_ST) WK_ST={draft:['未提交',0],rejected:['打回',1],submitted:['已提交',2],reviewed:['已审核',3],archived:['已归档',4]};
  }catch(e){}
  var host=document.getElementById('shotHost');
  var info={ctx:{role_key:'group_leader',role_name:'组长',level:2},my:{status:'rejected',level:2},
            children:[],week:'2026年第48周',week_archived:false};
  try{ WK.rows=[{category:'年度重点工作',board:'板块',item:'事项',progress:'进展',src_card:'',src_name:'',_grp:'m'}]; }catch(e){}
  try{ WK.editStatus='rejected'; WK.editTitle='第48周（打回）'; }catch(e){}
  host.innerHTML=wkFillHtml(info);
  try{ wkEditBadgeRefresh(); }catch(e){}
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
            + raw + patch + '<div id="shotHost" style="padding:16px"></div>'
            + '<script>' + scripts + '</script><script>' + SETUP + '</script></body></html>')
    tmp = os.path.join(OPS, '.shots', 'shot_i88.html')
    os.makedirs(os.path.join(OPS, '.shots'), exist_ok=True)
    open(tmp, 'w', encoding='utf-8').write(page)

    profile = os.path.join(os.environ.get('TEMP', '.'), 'cdp_i88_%d' % PORT)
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
        await send('Emulation.setDeviceMetricsOverride', {'width': 1200, 'height': 420, 'deviceScaleFactor': 1, 'mobile': False})
        await send('Page.navigate', {'url': 'file:///' + os.path.abspath(tmp).replace('\\', '/')})
        await asyncio.sleep(2.5)
        await send('Runtime.evaluate', {'expression': SETUP, 'returnByValue': True})
        await asyncio.sleep(0.8)
        # 移除可能的后端提示浮层
        await send('Runtime.evaluate', {
            'expression': "(function(){var n=0;document.querySelectorAll('div').forEach(function(d){"
                          "var t=(d.textContent||'');"
                          "if(t.indexOf('这个页面需要后端服务才能打开')>=0 && d.children.length<6){d.remove();n++;}"
                          "});return n})()", 'returnByValue': True})
        await asyncio.sleep(0.4)
        # 量测：编辑提示行各元素位置与末尾竖杠
        r = await send('Runtime.evaluate', {
            'expression': "(function(){var sec=document.getElementById('wkFillSec');"
                          "if(!sec)return JSON.stringify({err:'no sec'});"
                          "var h4=sec.querySelector('h4');"
                          "var badge=sec.querySelector('.wk-edit-badge');"
                          "var btn=sec.querySelector('.wx-ghost');"
                          "var seps=sec.querySelectorAll('.wk-bar-sep');"
                          "function rc(e){if(!e)return null;var b=e.getBoundingClientRect();"
                          "return {l:Math.round(b.left),r:Math.round(b.right),w:Math.round(b.width)};}"
                          "return JSON.stringify({h4:rc(h4),badge:rc(badge),btn:rc(btn),"
                          "sepCount:seps.length, gapH4Badge:badge?Math.round(badge.getBoundingClientRect().left-h4.getBoundingClientRect().right):null,"
                          "gapBadgeBtn:btn?Math.round(btn.getBoundingClientRect().left-badge.getBoundingClientRect().right):null});})()",
            'returnByValue': True})
        print('量测:', r.get('result', {}).get('value'))
        # 整页截图后按编辑卡位置裁剪（页面坐标，避免滚动/裁剪坐标系不一致）
        sh = await send('Page.captureScreenshot', {'format': 'png', 'captureBeyondViewport': True})
        import base64 as _b64
        raw_png = _b64.b64decode(sh['data'])
        open(os.path.join(OPS, '.shots', 'i88_full.png'), 'wb').write(raw_png)
        # 用 PIL 裁剪编辑卡区域
        try:
            from PIL import Image
            im = Image.open(os.path.join(OPS, '.shots', 'i88_full.png'))
            box = await send('Runtime.evaluate', {
                'expression': "(function(){var s=document.getElementById('wkFillSec');if(!s)return null;"
                              "var b=s.getBoundingClientRect();"
                              "return JSON.stringify({x:0,y:b.top+window.scrollY-8,w:Math.min(1200,b.width),h:70});})()",
                'returnByValue': True})
            clip = json.loads(box.get('result', {}).get('value') or '{}')
            if clip:
                # 用系统 Python（D:/py/python.exe 带 PIL）裁剪——venv 无 PIL
                crop_py = os.path.join(OPS, '.shots', '_crop_i88.py')
                crop_code = chr(10).join([
                    'from PIL import Image',
                    'im = Image.open(%r)' % os.path.join(OPS, '.shots', 'i88_full.png'),
                    'im.crop((%d, %d, %d, %d)).save(%r)' % (
                        int(clip['x']), int(clip['y']),
                        int(clip['x'] + clip['w']), int(clip['y'] + clip['h']),
                        os.path.join(OPS, '.shots', 'i88_badge.png')),
                    '',
                ])
                open(crop_py, 'w', encoding='utf-8').write(crop_code)
                r = subprocess.run(['D:/py/python.exe', crop_py], capture_output=True, text=True)
                print('cropped:', clip, r.stderr.strip()[:200])
        except Exception as e:
            print('crop skip:', e)
        sh = {'data': _b64.b64encode(raw_png).decode()}
        import base64
        p = os.path.join(OPS, '.shots', 'i88_badge.png')
        open(p, 'wb').write(base64.b64decode(sh['data']))
        print('shot:', p)


import base64
asyncio.run(main())
