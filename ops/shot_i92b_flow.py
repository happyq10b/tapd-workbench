# -*- coding: utf-8 -*-
"""T-267i92b：拍下重新设计后的周报流程条（真实渲染）。"""
import asyncio, base64, json, os, re, shutil, subprocess, time, urllib.request

BASE = 'http://127.0.0.1:8100'
OPS = os.path.dirname(os.path.abspath(__file__))
CHROME = r"C:\Program Files\Google\Chrome\Application\chrome.exe"
PORT = 9431

# 模拟三种状态：待办（普通成员）/ 可操作（中心文书）/ 已完成
SETUP = r'''
(function(){
  var mk=function(statuses,canEdit){
    var reg=window.TEXT_FIELDS||[];
    var steps=[
      {step:'publish',name:'发布',order:1,status:statuses[0],done_by:statuses[0]==='done'?'kpl':'',done_at:statuses[0]==='done'?'2026-12-03 15:04':'',remark:''},
      {step:'integrate',name:'整合',order:2,status:statuses[1],done_by:'',done_at:'',remark:''},
      {step:'archive',name:'归档',order:3,status:statuses[2],done_by:'',done_at:'',remark:''}
    ];
    return {week:'2026年第48周',steps:steps,can_edit:canEdit,archived:false};
  };
  var info={ctx:{role_key:'group_leader',level:2,role_name:'组长',my_roles:[
      {role_key:'group_leader',level:2},{role_key:'dept_clerk',level:3}],
      reviewer:{account:'cc',name:'庄文婷',role_key:'center_clerk'}},my:{status:'draft'}};
  var host=document.getElementById('wkTopFlow');
  if(host){
    host.style.display='flex';
    // 原型页中 wkTopFlow 处于隐藏父级 → 渲染到一个自建可见容器里测量
    var box=document.createElement('div');
    box.id='flowProbeBox';
    box.style.cssText='position:fixed;left:24px;top:40px;z-index:99999;background:#fff;'
      +'border:1px solid var(--border);border-radius:8px;padding:14px 18px;display:block;';
    document.body.appendChild(box);
    host.style.display='flex';
    host.style.cssText='display:flex;align-items:center;';
    box.appendChild(host);
    // 真实时序模拟：①流程条先渲染（WK.flow 为空 → 三环节缺失）
    window.WK={flow:{steps:[],can_edit:false}};
    window.WK.info=info;
    host.innerHTML=window.wkFlowBar(info);
    window.__before=host.querySelectorAll('.wkfstep').length;
    // ②flow 异步到位 → 触发重绘（wkLoadFlow 的行为）
    window.WK={flow:mk(['pending','pending','pending'],false)};
    window.WK.info=info;
    window.wkRefreshFlowBar();
    window.__after=host.querySelectorAll('.wkfstep').length;
    // 状态B：中心文书视角（发布已完成、其余待办且可点）
    window.__mB=null;
    var flowB=mk(['done','pending','pending'],true);
    flowB.steps[0].done_by='kpl'; flowB.steps[0].done_at='2026-12-03 15:04';
    window.WK={flow:flowB};
    host.innerHTML=window.wkFlowBar(info);
    window.__mB={can:host.querySelectorAll('.wkfstep.can').length,
                 done:host.querySelectorAll('.wkfstep.done').length};
    var box=host.getBoundingClientRect();
    var lab=host.querySelector('.wkfgroup-lab');
    var st1=host.querySelectorAll('.wkfstep');
    window.__m={
      h:Math.round(box.height),
      groupLab:lab?lab.textContent:null,
      steps:st1.length,
      stepCls:st1.length?st1[0].className:null,
      sepCount:host.querySelectorAll('.wx-step-sep').length,
      arrowCount:host.querySelectorAll('.wkfarrow').length,
      beforeRedraw:window.__before, afterRedraw:window.__after
    };
  }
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
            + raw + patch + '<script>' + scripts + '</script></body></html>')
    tmp = os.path.join(OPS, '.shots', 'shot_i92b.html')
    os.makedirs(os.path.join(OPS, '.shots'), exist_ok=True)
    open(tmp, 'w', encoding='utf-8').write(page)

    prof = os.path.join(os.environ.get('TEMP', '.'), 'cdp_i92b%d' % PORT)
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
                   {'width': 1500, 'height': 420, 'deviceScaleFactor': 2, 'mobile': False})
        await send('Page.navigate', {'url': 'file:///' + os.path.abspath(tmp).replace('\\', '/')})
        await asyncio.sleep(2.5)
        await send('Runtime.evaluate', {'expression': SETUP, 'returnByValue': True})
        await asyncio.sleep(0.6)
        # 移除 file:// 浮层
        await send('Runtime.evaluate', {
            'expression': "(function(){var g=document.getElementById('fileGuard');if(g)g.remove();return 1;})()",
            'returnByValue': True})
        await asyncio.sleep(0.4)
        m = await send('Runtime.evaluate', {'expression': 'JSON.stringify(window.__m)', 'returnByValue': True})
        print('量测:', m.get('result', {}).get('value'))
        # 裁剪流程条区域
        box = await send('Runtime.evaluate', {
            'expression': "(function(){var h=document.getElementById('flowProbeBox');if(!h)return null;"
                          "var b=h.getBoundingClientRect();"
                          "return JSON.stringify({x:Math.max(0,b.left-12),y:Math.max(0,b.top-12),"
                          "w:Math.min(1440,b.width+24),h:b.height+24});})()", 'returnByValue': True})
        clip = json.loads(box.get('result', {}).get('value') or '{}')
        if clip:
            for name, js_ in (('i92b_flow', None), ('i92b_flow_b', 'B')):
                if js_:
                    await send('Runtime.evaluate', {
                        'expression': "(function(){var mk=function(st){return {steps:st,can_edit:true};};"
                                      "window.WK={flow:mk(["
                                      "{step:'publish',name:'发布',order:1,status:'done',done_by:'kpl',done_at:'2026-12-03 15:04',remark:''},"
                                      "{step:'integrate',name:'整合',order:2,status:'pending',done_by:'',done_at:'',remark:''},"
                                      "{step:'archive',name:'归档',order:3,status:'pending',done_by:'',done_at:'',remark:''}"
                                      "])};"
                                      "var h=document.getElementById('wkTopFlow');h.innerHTML=window.wkFlowBar("
                                      "{ctx:{role_key:'center_clerk',level:5,role_name:'中心文书',my_roles:[{role_key:'center_clerk',level:5}],"
                                      "reviewer:null},my:{status:'draft'}});return 1;})()",
                        'returnByValue': True})
                    await asyncio.sleep(0.4)
                sh = await send('Page.captureScreenshot', {'format': 'png', 'captureBeyondViewport': True,
                                                           'clip': {'x': clip['x'], 'y': clip['y'],
                                                                    'width': clip['w'], 'height': clip['h'],
                                                                    'scale': 1}})
                out = os.path.join(OPS, '.shots', name + '.png')
                open(out, 'wb').write(base64.b64decode(sh['data']))
                print('shot:', out)
        mb = await send('Runtime.evaluate', {'expression': 'JSON.stringify(window.__mB)', 'returnByValue': True})
        print('可操作态量测:', mb.get('result', {}).get('value'))

asyncio.run(main())
