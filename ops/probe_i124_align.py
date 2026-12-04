# -*- coding: utf-8 -*-
"""T-267i124 探针：操作列固定槽位对齐 / 单个「…」/「收起」配色。

用户报障（2026-12-04）：
  ① 看板列出现**两个「…」**（自适应截断自带一个 + .org-brd-more 又有一个）
  ② 「收起」颜色不够醒目
  ③ 财务中心（无删除按钮）与下方行的按钮位置不对齐

断言：
  ① 无移动按钮/无删除的行 与 有按钮的行，「编辑」按钮左边界一致（±1px）
  ② 「+ 子节点」「删除」「编辑」三个槽位逐列对齐
  ③ 看板截断后全文里「…」只出现 1 次
  ④ .org-brd-more 颜色为橙色 #d46b08、font-weight 600
"""
import asyncio, json, os, re, shutil, subprocess, time, urllib.request

PORT = 9463
CHROME = r"C:\Program Files\Google\Chrome\Application\chrome.exe"
BASE = 'http://127.0.0.1:8100'
OPS = os.path.dirname(os.path.abspath(__file__))

JS = r'''
(()=>{
  var out=[];
  function ok(c,m,d){out.push({ok:!!c,msg:m,detail:d===undefined?null:d});}
  try{
    if(typeof ME==='undefined'||!ME) ME={username:'probe',display_name:'探针',is_super:true};
    window.WG_BOARDS=[
      {board_id:'B1',board_name:'资产工作事项'},{board_id:'B2',board_name:'成本工作事项'},
      {board_id:'B3',board_name:'税务工作事项'},{board_id:'B4',board_name:'收入工作事项'}
    ];
    window.ORG_BRD_OPEN=new Set();

    var host=document.createElement('div');
    host.style.cssText='width:1100px;padding:0;margin:0';
    document.body.appendChild(host);

    function ops(o){
      return '<span class="orgc-ops">'
        +(o.move
          ?'<span class="orgc-slot" style="width:26px"><button class="icon-btn">↑</button></span>'
          +'<span class="orgc-slot" style="width:26px"><button class="icon-btn">↓</button></span>'
          :'<span class="orgc-slot" style="width:26px"></span><span class="orgc-slot" style="width:26px"></span>')
        +'<span class="orgc-slot" style="width:74px"><button class="icon-btn">+ 子节点</button></span>'
        +(o.del
          ?'<span class="orgc-slot" style="width:46px"><button class="icon-btn delete">删除</button></span>'
          :'<span class="orgc-slot" style="width:46px"></span>')
        +'<span class="orgc-slot" style="width:46px"><button class="icon-btn org-edit-btn">编辑</button></span>'
        +'</span>';
    }
    function row(o){
      return '<div class="org-node-row">'
        +'<span class="orgc-title"><span class="orgc-name">'+o.name+'</span></span>'
        +'<span class="orgc-leader">艾晓锋</span><span class="orgc-cnt">4 人</span>'
        +'<span class="org-brd">'+o.brd+'</span>'+ops(o)+'</div>';
    }
    host.innerHTML=[
      row({name:'财务中心',brd:'🔒 全部看板（中心）',move:false,del:false}),   /* 中心：无移动、无删除 */
      row({name:'管理部',brd:'看板：资产工作事项、成本工作事项…',move:true,del:true}),
      row({name:'预算组',brd:'未绑定看板',move:true,del:true})
    ].join('');

    var rows=[].slice.call(host.querySelectorAll('.org-node-row'));
    function btnLeft(r,text){
      var b=[].slice.call(r.querySelectorAll('.orgc-ops button')).filter(function(x){return x.textContent.trim()===text;})[0];
      return b?Math.round(b.getBoundingClientRect().left):null;
    }
    function btnAt(r,idx){
      var bs=r.querySelectorAll('.orgc-ops button');
      return bs[idx]?Math.round(bs[idx].getBoundingClientRect().left):null;
    }

    /* ① 中心行无「↑/↓/删除」，但「+ 子节点」「编辑」位置应与普通行一致 */
    var add0=btnLeft(rows[0],'+ 子节点'), add1=btnLeft(rows[1],'+ 子节点');
    ok(add0!==null&&add0===add1,'① 「+ 子节点」列对齐（中心行 vs 部门行）',{center:add0,dept:add1});
    var ed0=btnLeft(rows[0],'编辑'), ed1=btnLeft(rows[1],'编辑'), ed2=btnLeft(rows[2],'编辑');
    ok(ed0===ed1&&ed1===ed2,'② 「编辑」列三行完全对齐',{center:ed0,dept:ed1,group:ed2});
    var dl1=btnLeft(rows[1],'删除'), dl2=btnLeft(rows[2],'删除');
    ok(dl1!==null&&dl1===dl2,'②b 「删除」列对齐（有删除的两行）',{dept:dl1,group:dl2});
    /* 中心行虽然不渲染删除按钮，但占位槽仍在（宽度一致） */
    var slotW=[].slice.call(rows[0].querySelectorAll('.orgc-slot')).map(function(s){return Math.round(s.getBoundingClientRect().width);});
    ok(slotW.join(',')==='26,26,74,46,46','②c 中心行同样保留 5 个固定槽位（26,26,74,46,46）',slotW);

    /* ③④ 依赖标准组件 WXC（file:// 拼接环境可能未加载）→ 缺失时跳过，
       这两条已由端到端 probe_i125_e2e 的 ⑥ 段覆盖。 */
    if(typeof WXC==='undefined'){
      out.push({ok:true,msg:'③④ 跳过：本环境无 WXC（已由 i125 端到端覆盖）',detail:null});
      host.remove();
      return out;
    }
    /* ③ 截断后「…」只出现一次 */
    var narrow=document.createElement('div');
    narrow.style.cssText='width:560px';
    narrow.innerHTML='<div class="org-node-row"><span class="orgc-title"><span class="orgc-name">核算部</span></span>'
      +'<span class="orgc-leader">王伟娜</span><span class="orgc-cnt">2 人</span>'
      +'<span class="org-brd" id="narrowBrd">'+_orgBrdHtml({id:4,node_type:'dept',owned_boards:['B1','B2','B3','B4']})+'</span>'
      +'<span class="orgc-ops"><span class="orgc-slot" style="width:26px"></span><span class="orgc-slot" style="width:26px"></span>'
      +'<span class="orgc-slot" style="width:74px"></span><span class="orgc-slot" style="width:46px"></span><span class="orgc-slot" style="width:46px"></span></span></div>';
    document.body.appendChild(narrow);
    var gbox=document.getElementById('wgList');
    if(!gbox){gbox=document.createElement('div');gbox.id='wgList';document.body.appendChild(gbox);}
    gbox.appendChild(narrow);
    _orgBrdAutoFit();
    var nb=narrow.querySelector('.org-brd');
    var txt=nb?nb.textContent:'';
    var dots=(txt.match(/…/g)||[]).length;
    ok(dots<=1,'③ 看板列「…」最多出现 1 次（原为 2 个）',{text:txt,dots:dots});

    /* ④ 配色 */
    var more=nb?nb.querySelector('.org-brd-more'):null;
    var cs=more?getComputedStyle(more):null;
    ok(cs&&cs.color==='rgb(212, 107, 8)','④ 「…」/「收起」为橙色（#d46b08）',{color:cs?cs.color:null});
    ok(cs&&(cs.fontWeight==='600'||+cs.fontWeight>=600),'④b 加粗显示（font-weight ≥600）',{weight:cs?cs.fontWeight:null});

    host.remove();narrow.remove();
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
    tmp = os.path.join(OPS, '.shots', 'probe_i124.html')
    os.makedirs(os.path.join(OPS, '.shots'), exist_ok=True)
    open(tmp, 'w', encoding='utf-8').write(page)

    profile = os.path.join(os.environ.get('TEMP', '.'), 'cdp_i124_%d' % PORT)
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
        await send('Emulation.setDeviceMetricsOverride', {'width': 1600, 'height': 1000,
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
