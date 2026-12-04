# -*- coding: utf-8 -*-
"""T-267i117 探针：架构树行分列对齐（量右边界）。

用户要求（2026-12-04）：除架构名称外，其余列都要对齐，原则上右对齐。

做法：用页面真实 CSS 渲染 3 行结构一致、但**内容长度/按钮数量不同**的行，
量各列的 getBoundingClientRect().right —— 同类列的右边界必须一致（±1px）：
  ① 负责人列  ② 人数列  ③ 看板列  ④ 操作列
场景差异：人数 1/2/7 人、看板文本长短不同、操作列有无「删除」按钮。
"""
import asyncio, json, os, re, shutil, subprocess, time, urllib.request

PORT = 9455
CHROME = r"C:\Program Files\Google\Chrome\Application\chrome.exe"
BASE = 'http://127.0.0.1:8100'
OPS = os.path.dirname(os.path.abspath(__file__))

JS = r'''
(()=>{
  var out=[];
  function ok(c,m,d){out.push({ok:!!c,msg:m,detail:d===undefined?null:d});}
  try{
    var host=document.createElement('div');
    host.id='alignProbe';
    host.style.cssText='width:1000px;padding:0;margin:0';
    document.body.appendChild(host);

    /* 与真实模板同结构：名称 / 类型徽标 / 负责人 / 人数 / 看板 / 操作 */
    function row(o){
      var ops='<button class="icon-btn">↑</button><button class="icon-btn">↓</button>'
        +'<button class="icon-btn">+ 子节点</button>'
        +(o.del?'<button class="icon-btn delete">删除</button>':'');
      return '<div class="org-node-row">'
        +'<button class="icon-btn" style="padding:0;width:20px;height:20px;flex-shrink:0">▼</button>'
        +'<span class="orgc-title" style="padding-left:'+(o.dep*20)+'px"><span class="orgc-name">'+o.name+'</span>'
        +'<span class="orgc-type" style="border:1px solid var(--border);color:var(--text2)">'+o.type+'</span></span>'
        +'<span class="orgc-leader">'+(o.leader||'<span style="color:var(--text3)">未任命</span>')+'</span>'
        +'<span class="orgc-cnt">'+o.cnt+' 人</span>'
        +'<span class="org-brd">'+o.brd+'</span>'
        +'<span class="orgc-ops">'+ops+'</span>'
        +'</div>';
    }
    host.innerHTML=[
      row({name:'财务中心',type:'中心',leader:'艾晓锋',cnt:'4',brd:'🔒 全部看板（中心）',del:false,dep:0}),
      row({name:'核算部T260owner校验测试',type:'部门',leader:'王伟娜',cnt:'2',brd:'看板：资产工作事项、成本工作事项…',del:true,dep:1}),
      row({name:'费用组',type:'常规小组',leader:'',cnt:'7',brd:'未绑定看板',del:true,dep:2})
    ].join('');

    var rows=[].slice.call(host.querySelectorAll('.org-node-row'));
    ok(rows.length===3,'夹具渲染 3 行',{n:rows.length});

    function rights(sel){
      return rows.map(function(r){
        var el=r.querySelector(sel);
        return el?Math.round(el.getBoundingClientRect().right):null;
      });
    }
    function same(arr){return arr.every(function(v){return v!==null && Math.abs(v-arr[0])<=1;});}

    out.push({ok:true,msg:'诊断：行宽与列宽',detail:{
      hostW:host.offsetWidth,
      rowW:rows.map(function(r){return r.offsetWidth;}),
      brdW:rows.map(function(r){var e=r.querySelector('.org-brd');return e?e.offsetWidth:null;}),
      opsW:rows.map(function(r){var e=r.querySelector('.orgc-ops');return e?e.offsetWidth:null;}),
      cs:getComputedStyle(rows[0]).display
    }});
    var rl=rights('.orgc-leader'), rc=rights('.orgc-cnt'), rb=rights('.org-brd'), ro=rights('.orgc-ops');
    ok(same(rl),'① 负责人列右边界一致（含「未任命」行）',rl);
    ok(same(rc),'② 人数列右边界一致（1/2/4 人混排）',rc);
    ok(same(rb),'③ 看板列右边界一致（长短文本混排）',rb);
    ok(same(ro),'④ 操作列右边界一致（有无「删除」按钮）',ro);

    /* 列之间也不能重叠（右边界递增） */
    ok(rl[0]<rc[0] && rc[0]<rb[0] && rb[0]<=ro[0],'⑤ 各列顺序与不重叠',
       {leader:rl[0],cnt:rc[0],brd:rb[0],ops:ro[0]});

    host.remove();
    return out;
  }catch(e){ok(false,'探针异常',String(e&&e.stack||e));return out;}
})()
'''


async def main():
    html = urllib.request.urlopen(BASE + '/', timeout=15).read().decode('utf-8')
    styles = '\n'.join(re.findall(r'<style>([\s\S]*?)</style>', html))
    scripts = '\n'.join(re.findall(r'<script>([\s\S]*?)</script>', html))
    page = ('<!DOCTYPE html><html><head><meta charset="utf-8"><style>' + styles + '</style></head><body>'
            + '<script>' + scripts + '</script><script>' + JS + '</script></body></html>')
    tmp = os.path.join(OPS, '.shots', 'probe_i117.html')
    os.makedirs(os.path.join(OPS, '.shots'), exist_ok=True)
    open(tmp, 'w', encoding='utf-8').write(page)

    profile = os.path.join(os.environ.get('TEMP', '.'), 'cdp_i117_%d' % PORT)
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
        await send('Emulation.setDeviceMetricsOverride', {'width': 1440, 'height': 900,
                                                          'deviceScaleFactor': 1, 'mobile': False})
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
            print('%-4s %s %s' % (mark, it['msg'], '' if it['detail'] is None
                                  else ('| ' + json.dumps(it['detail'], ensure_ascii=False))))
        print('---- %d/%d 通过' % (len(res) - fails, len(res)))
        if fails:
            raise SystemExit(1)


asyncio.run(main())
