# -*- coding: utf-8 -*-
"""T-267i93：拍下合并序号 + 来源列竖排留白 的真实渲染。"""
import asyncio, base64, json, os, re, shutil, subprocess, sys, time, urllib.request

BASE = 'http://127.0.0.1:8100'
OPS = os.path.dirname(os.path.abspath(__file__))
CHROME = r"C:\Program Files\Google\Chrome\Application\chrome.exe"
PORT = 9453

SETUP = r'''
(function(){
  var mk=function(board,item,progress,src){
    return {category:'年度重点工作',board:board,item:item,progress:progress,
            src_card:'',src_name:src||'',_grp:'m'};
  };
  if(typeof WK==='undefined'||!WK)WK={rows:[],fold:{},srcFilter:[],week:'2026年第48周',asmSel:{},editRid:0,editStatus:'',pickCat:'',pickSel:[]};
  if(typeof WK_CATS==='undefined'||!WK_CATS||!WK_CATS.length)WK_CATS=['年度重点工作'];
  WK.rows=[mk('业财融合组（第27周）','推进业财融合','已完成数据口径梳理，正在推进系统对接','柳丽琴'),
           mk('数智化组（第28周）','上线财务共享平台二期','需求评审通过，开发排期已确认','吴春梅'),
           mk('资产组（第29周）','资产盘点专项','已完成盘点，差异待确认','柳丽琴;吴春梅')];
  // 勾选顺序：先第3行再第1行 → 合并后 C 在前
  WK.pickCat='年度重点工作';WK.pickSel=[];
  wkPickToggle(2,true);wkPickToggle(0,true);
  wkMergeRows();
  var host=document.getElementById('wkRows');
  host.id='wkRows';
  host.innerHTML=wkRowsHtml();
  var box=document.createElement('div');
  box.id='probeBox';
  box.style.cssText='position:fixed;left:20px;top:30px;z-index:99999;background:#fff;'
    +'border:1px solid var(--border);border-radius:8px;padding:12px;width:1180px;';
  document.body.appendChild(box);
  box.appendChild(host);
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
            + raw + patch + '<div id="wkRows"></div><script>' + scripts + '</script></body></html>')
    tmp = os.path.join(OPS, '.shots', 'shot_i93.html')
    os.makedirs(os.path.join(OPS, '.shots'), exist_ok=True)
    open(tmp, 'w', encoding='utf-8').write(page)

    prof = os.path.join(os.environ.get('TEMP', '.'), 'cdp_i93s%d' % PORT)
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
                   {'width': 1280, 'height': 700, 'deviceScaleFactor': 2, 'mobile': False})
        await send('Page.navigate', {'url': 'file:///' + os.path.abspath(tmp).replace('\\', '/')})
        await asyncio.sleep(2.5)
        await send('Runtime.evaluate', {'expression': SETUP, 'returnByValue': True})
        await asyncio.sleep(0.8)
        await send('Runtime.evaluate', {
            'expression': "(function(){var g=document.getElementById('fileGuard');if(g)g.remove();return 1;})()",
            'returnByValue': True})
        await asyncio.sleep(0.4)
        m = await send('Runtime.evaluate', {
            'expression': """(function(){
              var host=document.getElementById('wkRows');
              var rows=host.querySelectorAll('tr');
              var last=rows[rows.length-1];
              var srcs=last?last.querySelectorAll('.wk-badge'):[];
              var gap=null;
              if(srcs.length>=2){
                var r1=srcs[0].getBoundingClientRect(),r2=srcs[1].getBoundingClientRect();
                gap=Math.round(r2.top-r1.bottom);
              }
              var ta=host.querySelector('textarea');
              return JSON.stringify({
                rowCount:rows.length-1,
                srcBadges:srcs.length, srcGap:gap,
                doneValue:ta?ta.value:null
              });})()""", 'returnByValue': True})
        print('量测:', m.get('result', {}).get('value'))
        box = await send('Runtime.evaluate', {
            'expression': "(function(){var h=document.getElementById('probeBox');if(!h)return null;"
                          "var b=h.getBoundingClientRect();"
                          "return JSON.stringify({x:Math.max(0,b.left-8),y:Math.max(0,b.top-8),"
                          "w:Math.min(1260,b.width+16),h:b.height+16});})()", 'returnByValue': True})
        clip = json.loads(box.get('result', {}).get('value') or '{}')
        if clip:
            sh = await send('Page.captureScreenshot', {'format': 'png', 'captureBeyondViewport': True,
                                                       'clip': {'x': clip['x'], 'y': clip['y'],
                                                                'width': clip['w'], 'height': clip['h'],
                                                                'scale': 1}})
            out = os.path.join(OPS, '.shots', 'i93_merge.png')
            open(out, 'wb').write(base64.b64decode(sh['data']))
            print('shot:', out)


asyncio.run(main())
