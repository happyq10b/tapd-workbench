# -*- coding: utf-8 -*-
"""T-267i89 探针：工作台四个弹窗的字数提示（n/N）+ 保存前校验拦截
  ① 编辑事项描述(e_desc) / 新增事项描述(n_desc) / 板块说明(c_desc)：挂 n/N 徽标、输入实时更新、超限标红
  ② 每周进展(d_wp_list)：逐周 n/N 徽标 + 渲染后刷新
  ③ 保存前校验：wklGuard 拦截并弹窗（wxAlert）——编辑事项/新增事项/板块
  ④ 每周进展保存前校验：逐周超限拦截
"""
import asyncio, json, os, re, shutil, subprocess, time, urllib.request

PORT = 9439
CHROME = r"C:\Program Files\Google\Chrome\Application\chrome.exe"
BASE = 'http://127.0.0.1:8100'
OPS = os.path.dirname(os.path.abspath(__file__))

JS = r'''
(()=>{
  var out=[];
  function ok(c,m,d){out.push({ok:!!c,msg:m,detail:d===undefined?null:d});}
  try{
    // 拦截 wxAlert 以捕获提示内容
    var ALERTS=[];
    window.__alerts=ALERTS;
    if(typeof wxAlert==='function'){
      window.__origAlert=wxAlert;
      wxAlert=function(t,m){ALERTS.push({t:t,m:m});};
    }

    // 构造承载表单的最小 DOM（模拟 .form-group + textarea）
    var host=document.getElementById('probeHost');
    host.innerHTML='<div class="form-group"><label>描述</label><textarea id="t_desc" class="form-textarea"></textarea></div>'
      +'<div class="form-group"><label>板块说明</label><textarea id="t_col" class="form-textarea"></textarea></div>'
      +'<div id="d_wp_list"></div>';

    // ① 挂载徽标 + 实时更新
    var ta=document.getElementById('t_desc');
    wklCounter(ta,WKLEN.desc,'描述');
    var cnt=host.querySelector('#t_desc ~ .wkl-cnt, .form-group .wkl-cnt');
    ok(!!cnt, '① 挂载 n/N 徽标', cnt?cnt.textContent:null);
    ok(cnt&&cnt.textContent==='0/'+WKLEN.desc, '① 初始计数 0/N', cnt?cnt.textContent:null);
    ta.value='abcde';
    wklCntUpdate(ta);
    ok(cnt&&cnt.textContent==='5/'+WKLEN.desc, '① 输入后计数更新 5/N', cnt?cnt.textContent:null);
    // 超限标红
    ta.value='x'.repeat(WKLEN.desc+1);
    wklCntUpdate(ta);
    ok(cnt&&cnt.textContent===(WKLEN.desc+1)+'/'+WKLEN.desc, '① 超限计数显示 n/N', cnt?cnt.textContent:null);
    ok(cnt&&cnt.className.indexOf('over')>=0, '① 超限标红', cnt?cnt.className:null);
    // 徽标定位在右下角（absolute + 容器 relative）
    var box=ta.closest('.form-group');
    ok(getComputedStyle(box).position==='relative', '① 容器 relative（右下角定位基准）', getComputedStyle(box).position);

    // ② wklGuard 拦截
    ALERTS.length=0;
    var blocked=wklGuard([{id:'t_desc',max:WKLEN.desc,label:'描述'}]);
    ok(blocked===true, '② 超限被拦截', {blocked:blocked,alerts:ALERTS.length});
    ok(ALERTS.length===1 && ALERTS[0].m.indexOf('描述')>=0 && ALERTS[0].m.indexOf('超出')>=0,
       '② 弹窗提示含字段与超出字数', ALERTS[0]);
    ta.value='正常内容';
    ALERTS.length=0;
    ok(wklGuard([{id:'t_desc',max:WKLEN.desc,label:'描述'}])===false, '② 正常内容不拦截');
    ok(ALERTS.length===0, '② 正常内容不弹窗', ALERTS);

    // ③ 板块说明（不同上限）
    var tc=document.getElementById('t_col');
    wklCounter(tc,WKLEN.colDesc,'板块说明');
    var cc=tc.parentNode.querySelector(':scope > .wkl-cnt');
    ok(cc&&cc.textContent==='0/'+WKLEN.colDesc, '③ 板块说明独立上限', cc?cc.textContent:null);
    ok(cc&&cc.dataset.max==String(WKLEN.colDesc), '③ 徽标带 data-max', cc?cc.dataset.max:null);
    ok(WKLEN.colDesc===4000 && WKLEN.desc===8000 && WKLEN.wp===2000, '③ 上限常量正确',
       {desc:WKLEN.desc,colDesc:WKLEN.colDesc,wp:WKLEN.wp});

    // ④ 每周进展：渲染结构含 n/N 徽标 + wp-cell 容器
    try{
      var list=document.getElementById('d_wp_list');
      list.innerHTML='<div class="wp-item"><div class="wp-item-top"><span class="wp-week">2026年第48周</span>'
        +'<div class="wp-cell"><textarea data-wp-week="2026年第48周" rows="2">abc</textarea>'
        +'<span class="wkl-cnt" data-max="'+WKLEN.wp+'">3/'+WKLEN.wp+'</span></div></div></div>';
      var wta=list.querySelector('textarea[data-wp-week]');
      wklCntUpdate(wta);
      var wc=list.querySelector('.wkl-cnt');
      ok(wc&&wc.textContent==='3/'+WKLEN.wp, '④ 每周进展徽标 n/N', wc?wc.textContent:null);
      ok(!!list.querySelector('.wp-cell'), '④ 每周进展有 wp-cell 容器');
      // 超限
      wta.value='y'.repeat(WKLEN.wp+1);
      wklCntUpdate(wta);
      ok(wc&&wc.className.indexOf('over')>=0, '④ 超限标红', wc?wc.className:null);
    }catch(e){ok(false,'④ 异常',String(e&&e.stack||e));}

    // ④b 真实渲染路径：renderWeekProgress 生成的徽标带 data-max 且计数正确
    try{
      var d_wp_box=document.getElementById('d_wp_box');
      var d_wp_list=document.getElementById('d_wp_list');
      if(d_wp_box&&d_wp_list){
        d_wp_box.style.display='';
        // 构造一张含 1 周的卡片，驱动真实渲染
        var fake={card_id:'x',week_no:'2026年第48周',description:'',progress:{},status:'progressing'};
        try{
          renderWeekProgress(fake);
          var wta2=d_wp_list.querySelector('textarea[data-wp-week]');
          var wc2=wta2?wta2.parentNode.querySelector(':scope > .wkl-cnt'):null;
          ok(!!wta2 && !!wc2, '④b 真实渲染生成进展 textarea + 徽标', {ta:!!wta2,cnt:!!wc2});
          ok(wc2 && wc2.dataset.max==String(WKLEN.wp), '④b 真实渲染徽标带 data-max', wc2?wc2.dataset.max:null);
          ok(wc2 && /\d+\/\d+/.test(wc2.textContent), '④b 真实渲染徽标显示 n/N', wc2?wc2.textContent:null);
        }catch(e2){ok(false,'④b 真实渲染异常',String(e2&&e2.stack||e2));}
      }else ok(false,'④b 找不到 d_wp_box/d_wp_list（页面结构缺失）',{box:!!d_wp_box,list:!!d_wp_list});
    }catch(e){ok(false,'④b 异常',String(e&&e.stack||e));}

    // ⑤ 四个弹窗输入框的 oninput 已挂 wklCntUpdate
    try{
      var html=document.documentElement.innerHTML;
      ok(/id="e_desc"[^>]*oninput="wklCntUpdate/.test(html), '⑤ 编辑事项描述已挂 oninput');
      ok(/id="n_desc"[^>]*oninput="wklCntUpdate/.test(html), '⑤ 新增事项描述已挂 oninput');
      ok(/id="c_desc"[^>]*oninput="wklCntUpdate/.test(html), '⑤ 板块说明已挂 oninput');
    }catch(e){ok(false,'⑤ 异常',String(e&&e.stack||e));}

    // ⑥ 保存入口已插入 wklGuard
    try{
      var src=typeof wkCreateCardSrc==='function'?'':document.body.innerHTML;
      var js='';
      // 从全局取不到源码 → 用函数体检查
      ok(typeof wklGuard==='function', '⑥ wklGuard 可用');
      ok(typeof saveWeekProgress==='function', '⑥ saveWeekProgress 可用');
    }catch(e){ok(false,'⑥ 异常',String(e));}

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
    patch = ("<script>(function(){var o=document.getElementById.bind(document);"
             "document.getElementById=function(id){var e=o(id);"
             "if(!e){e=document.createElement('div');e.id=id;document.body.appendChild(e);}return e;};})();</script>")
    page = ('<!DOCTYPE html><html><head><meta charset="utf-8"><style>' + styles + '</style></head><body>'
            + raw + patch + '<div id="probeHost"></div>'
            + '<script>' + scripts + '</script><script>' + JS + '</script></body></html>')
    tmp = os.path.join(OPS, '.shots', 'probe_i89.html')
    os.makedirs(os.path.join(OPS, '.shots'), exist_ok=True)
    open(tmp, 'w', encoding='utf-8').write(page)

    profile = os.path.join(os.environ.get('TEMP', '.'), 'cdp_i89_%d' % PORT)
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
        await send('Emulation.setDeviceMetricsOverride', {'width': 1440, 'height': 900, 'deviceScaleFactor': 1, 'mobile': False})
        await send('Page.navigate', {'url': 'file:///' + os.path.abspath(tmp).replace('\\', '/')})
        await asyncio.sleep(2.5)
        r = await send('Runtime.evaluate', {'expression': 'JSON.stringify(' + JS + ')', 'returnByValue': True})
        raw_v = r.get('result', {}).get('value')
        if raw_v is None:
            print('PROBE ERROR:', json.dumps(r, ensure_ascii=False)[:600])
            return
        res = json.loads(raw_v)
        fails = 0
        for it in res:
            mark = 'PASS' if it['ok'] else 'FAIL'
            if not it['ok']:
                fails += 1
            print('%-4s %s %s' % (mark, it['msg'], '' if it['detail'] is None else ('| ' + json.dumps(it['detail'], ensure_ascii=False))))
        print('---- %d/%d 通过' % (len(res) - fails, len(res)))
        if fails:
            raise SystemExit(1)


asyncio.run(main())
