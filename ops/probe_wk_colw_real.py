# -*- coding: utf-8 -*-
"""T-267i86 真实页复现：在真实应用页（含真实 CSS/JS + 真实 localStorage 列宽记忆）复现勾选态溢出
用真实账号 token 登录，把 token 注入 localStorage 后打开真实页面，测量表格宽度。
"""
import asyncio, json, os, re, shutil, subprocess, sys, time, urllib.request

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'src'))
os.environ.setdefault('APP_SECRET', 'local-dev-secret-not-for-production')
from app.app import make_token   # noqa: E402

PORT = 9423
CHROME = r"C:\Program Files\Google\Chrome\Application\chrome.exe"
BASE = 'http://127.0.0.1:8100'
OPS = os.path.dirname(os.path.abspath(__file__))
ACCT = os.environ.get('WK_PROBE_ACCT', 'zwt')

PROBE = r'''
(()=>{
  var out=[];
  function ok(c,m,d){out.push({ok:!!c,msg:m,detail:d===undefined?null:d});}
  try{
    var host=document.getElementById('wkRows');
    if(!host){ok(false,'找不到 wkRows 容器（页面未进入周报撰写视图）');return out;}
    var rows=[
      {category:'年度重点工作',board:'业财融合组（第27周）',item:'推进业财融合数据治理与口径统一工作',progress:'已完成数据口径梳理，正在推进系统对接与历史数据补齐工作',src_card:'c1',src_name:'庄文婷',_grp:'p1'},
      {category:'年度重点工作',board:'数智化组（第28周）',item:'上线财务共享平台二期并完成全流程压测',progress:'需求评审通过，开发排期已确认',src_card:'c2',src_name:'吴春梅',_grp:'a1'}
    ];
    WK.rows=rows;WK.srcFilter=[];WK.fold={};WK.pickCat='';WK.pickSel=new Set();
    host.innerHTML=wkRowsHtml();
    wkApplyColW();

    function measure(tbl){
      var wrap=tbl.parentNode;                // .wk-sec
      var ths=[].slice.call(tbl.querySelectorAll('tr:first-child th'));
      var cols=[],sum=0;
      ths.forEach(function(th){
        var w=parseFloat(th.style.width)||0;
        sum+=w;
        cols.push({fld:th.getAttribute('data-fld')||'',cls:th.className||'',style:th.style.width||'',
                   offset:Math.round(th.getBoundingClientRect().width)});
      });
      var r=tbl.getBoundingClientRect();
      return {avail:Math.round(wrap.clientWidth),
              tblW:Math.round(r.width),
              scrollW:tbl.scrollWidth, clientW:tbl.clientWidth,
              overflow:Math.round(r.width-wrap.clientWidth),
              fixedSum:Math.round(sum), cols:cols};
    }
    var tbl=host.querySelector('table[data-wkcat]');

    // ① 记录当前真实全局列宽（用户历史拖拽记忆）
    var g=JSON.parse(localStorage.getItem('wkColWGlobal')||'{}');
    var mm=JSON.parse(localStorage.getItem('wkColWManual')||'{}');
    var m1=measure(tbl);
    ok(m1.overflow<=1, '① 当前态无溢出', {overflow:m1.overflow,avail:m1.avail,tblW:m1.tblW});
    out.push({ok:true,msg:'① 当前全局列宽记忆',detail:{global:g,manual:mm}});

    // ② 模拟"用户曾拖拽过列宽"：全局记忆撑大各列（真实场景：拖宽后总宽超容器）
    try{
      localStorage.setItem('wkColWGlobal', JSON.stringify({board:300,item:360,link:220,src:170,del:60}));
      localStorage.setItem('wkColWManual', JSON.stringify({board:1,item:1,link:1,src:1,del:1}));
    }catch(e){}
    WK.pickCat='';WK.pickSel=new Set();
    host.innerHTML=wkRowsHtml();
    tbl=host.querySelector('table[data-wkcat]');
    wkApplyColW();
    var m2=measure(tbl);
    out.push({ok:true,msg:'② 拖拽记忆下非勾选态',detail:m2});
    ok(m2.overflow<=1,'② 非勾选态仍不溢出',{overflow:m2.overflow});

    // ③ 勾选态：多一列 → 总宽超出（问题复现）
    WK.pickCat='年度重点工作';
    host.innerHTML=wkRowsHtml();
    tbl=host.querySelector('table[data-wkcat]');
    wkApplyColW();
    var m3=measure(tbl);
    out.push({ok:true,msg:'③ 拖拽记忆下勾选态',detail:m3});
    ok(m3.overflow<=1, '③ 勾选态不溢出（总宽=容器宽）', {overflow:m3.overflow,avail:m3.avail,tblW:m3.tblW});
    var prog=m3.cols.filter(function(c){return c.fld==='progress';})[0];
    ok(prog&&prog.offset>60,'③ 每周进展列仍有余量',prog);
    return out;
  }catch(e){ok(false,'探针异常',String(e&&e.stack||e));return out;}
})()
'''


async def main():
    profile = os.path.join(os.environ.get('TEMP', '.'), 'cdp_i86r_%d' % PORT)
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
    tok = make_token(ACCT)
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
        # 先访问站点建立同源，再注入 token 与探针
        await send('Page.navigate', {'url': BASE + '/'})
        await asyncio.sleep(1.5)
        inject = ("try{localStorage.setItem('token',%s);}catch(e){};"
                  "localStorage.setItem('wb_token',%s);" % (json.dumps(tok), json.dumps(tok)))
        await send('Runtime.evaluate', {'expression': inject})
        await send('Page.navigate', {'url': BASE + '/#weekly'})
        await asyncio.sleep(3.0)
        # 打开周报撰写视图（真实入口）
        await send('Runtime.evaluate', {
            'expression': "(function(){try{if(typeof switchPage==='function'){switchPage('weekly');return 'switchPage';}"
                          "if(typeof openWeekly==='function'){openWeekly();return 'openWeekly';}"
                          "return 'none';})()", 'returnByValue': True})
        await asyncio.sleep(3.0)
        r = await send('Runtime.evaluate', {'expression': 'JSON.stringify(' + PROBE + ')', 'returnByValue': True})
        raw_v = r.get('result', {}).get('value')
        if raw_v is None:
            print('PROBE ERROR:', json.dumps(r, ensure_ascii=False)[:500])
            # 截图看页面状态
            sh = await send('Page.captureScreenshot', {'format': 'png'})
            p = os.path.join(OPS, '.shots', 'i86_real.png')
            open(p, 'wb').write(base64.b64decode(sh['data']))
            print('shot:', p)
            return
        res = json.loads(raw_v)
        fails = 0
        for it in res:
            mark = 'PASS' if it['ok'] else 'FAIL'
            if not it['ok']:
                fails += 1
            print('%-4s %s %s' % (mark, it['msg'], '' if it['detail'] is None else ('| ' + json.dumps(it['detail'], ensure_ascii=False))))
        print('---- %d/%d 通过' % (len(res) - fails, len(res)))


import base64
asyncio.run(main())
