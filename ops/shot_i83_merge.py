# -*- coding: utf-8 -*-
"""T-267i84 视觉验证：真实页面环境下渲染「勾选态」与「合并后」并截图"""
import asyncio, json, os, re, shutil, subprocess, time, urllib.request

PORT = 9415
CHROME = r"C:\Program Files\Google\Chrome\Application\chrome.exe"
BASE = 'http://127.0.0.1:8100'
OPS = os.path.dirname(os.path.abspath(__file__))

SETUP = r'''
(()=>{
  try{
    if(typeof WK_CATS==='undefined'||!WK_CATS||!WK_CATS.length) WK_CATS=['年度重点工作'];
    if(typeof WK_ROLES==='undefined'||!WK_ROLES) WK_ROLES={member:'组员',group_leader:'组长'};
    if(typeof WK_ST==='undefined'||!WK_ST) WK_ST={draft:['未提交',0],rejected:['打回',1],submitted:['已提交',2],reviewed:['已审核',3],archived:['已归档',4]};
  }catch(e){}
  var host=document.getElementById('shotHost');
  function mk(rows,pickCat){
    WK.rows=rows;WK.srcFilter=[];WK.fold={};WK.pickCat=pickCat||'';WK.pickSel=new Set();
    host.innerHTML=wkRowsHtml();
  }
  var rows=[
    {category:'年度重点工作',board:'2026年第18-19周（4.27-5.8）',item:'向余总专题汇报18-19周的工作',progress:'本周围绕「向余总专题汇报18-19周的工作」开展核对与整理，结果已与相关同事确认，进入正常。',src_card:'c1',src_name:'庄文婷',_grp:'p1'},
    {category:'年度重点工作',board:'hym测试·数智化',item:'测试',progress:'测试测试测试测试测试测试',src_card:'c2',src_name:'吴春梅',_grp:'a1'},
    {category:'年度重点工作',board:'文化及团队建设',item:'组织季度团队建设活动',progress:'活动方案已定，待落实场地与时间',src_card:'',src_name:'',_grp:'m'},
    {category:'年度重点工作',board:'',item:'',progress:'',src_card:'',src_name:'',_grp:'m'}
  ];
  window.__mk=mk;
  // ① 勾选态
  mk(rows,'年度重点工作');
  return 'ok';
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
            + raw + '<div id="shotHost" style="padding:16px"></div>' + patch +
            '<script>' + scripts + '</script><script>' + SETUP + '</script></body></html>')
    tmp = os.path.join(OPS, '.shots', 'shot_i83.html')
    os.makedirs(os.path.join(OPS, '.shots'), exist_ok=True)
    open(tmp, 'w', encoding='utf-8').write(page)

    profile = os.path.join(os.environ.get('TEMP', '.'), 'cdp_shot_%d' % PORT)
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
        await send('Emulation.setDeviceMetricsOverride', {'width': 1400, 'height': 760, 'deviceScaleFactor': 1, 'mobile': False})
        await send('Page.navigate', {'url': 'file:///' + os.path.abspath(tmp).replace('\\', '/')})
        await asyncio.sleep(2.5)
        await send('Runtime.evaluate', {'expression': SETUP, 'returnByValue': True})
        # 模拟用户拖拽过的宽列记忆 + 固定容器宽（复现溢出场景）
        await send('Runtime.evaluate', {
            'expression': "(function(){try{localStorage.setItem('wkColWGlobal',JSON.stringify({board:300,done:340,link:240,src:180,del:120}));"
                          "localStorage.setItem('wkColWManual',JSON.stringify({board:1,done:1,link:1,src:1,del:1}));}catch(e){}"
                          "var h=document.getElementById('shotHost');if(h){h.style.width='1000px';h.style.display='block';}"
                          "var c=h;while(c&&c!==document.body){c.style.display='';c=c.parentElement;}"
                          "return 1})()", 'returnByValue': True})
        await send('Runtime.evaluate', {'expression': SETUP, 'returnByValue': True})
        await asyncio.sleep(0.8)
        # 移除「后端未启动」浮层（首页在 file:// 下会弹此提示，遮挡视觉验证）
        await send('Runtime.evaluate', {
            'expression': "(function(){var n=0;document.querySelectorAll('div').forEach(function(d){"
                          "var t=(d.textContent||'');"
                          "if(t.indexOf('这个页面需要后端服务才能打开')>=0 && d.children.length<6){d.remove();n++;}"
                          "});return n})()", 'returnByValue': True})
        await asyncio.sleep(0.4)
        sh = await send('Page.captureScreenshot', {'format': 'png'})
        p1 = os.path.join(OPS, '.shots', 'i83_pick.png')
        open(p1, 'wb').write(base64.b64decode(sh['data']))
        print('shot1:', p1)

        # ② 合并后（勾选前两行）
        await send('Runtime.evaluate', {
            'expression': "(function(){WK.pickSel=new Set([WK.rows[0],WK.rows[1]]);wkMergeRows();"
                          "document.getElementById('shotHost').innerHTML=wkRowsHtml();return 1})()",
            'returnByValue': True})
        await asyncio.sleep(0.6)
        sh = await send('Page.captureScreenshot', {'format': 'png'})
        p2 = os.path.join(OPS, '.shots', 'i83_merged.png')
        open(p2, 'wb').write(base64.b64decode(sh['data']))
        print('shot2:', p2)


import base64
asyncio.run(main())
