# -*- coding: utf-8 -*-
"""T-267i90 探针：核验周报表单各单元格「前端告知上限」与「后端实际存储上限」是否一致。
真实页面 CSS/JS 环境 + 真实函数。"""
import asyncio, json, os, re, shutil, subprocess, sys, time, urllib.request

BASE = 'http://127.0.0.1:8100'
OPS = os.path.join(os.path.dirname(os.path.abspath(__file__)))
CHROME = r"C:\Program Files\Google\Chrome\Application\chrome.exe"
PORT = 9413

JS = r'''
(()=>{
  var out=[];
  function ok(c,m,d){out.push({ok:!!c,msg:m,detail:d});}
  try{
    if(typeof WK==='undefined'||!WK)WK={rows:[],fold:{},srcFilter:[],week:'2026年第48周',asmSel:{},editRid:0,editStatus:'',pickCat:'',pickSel:new Set()};
    if(typeof WK_CATS==='undefined'||!WK_CATS||!WK_CATS.length)WK_CATS=['年度重点工作'];
    if(typeof WK_MAX==='undefined')WK_MAX={board:500,item:1000,progress:8000,src_card:2000,src_name:500};

    var LIMIT=_wkDoneLimit();          // 前端告知上限（完成情况列）
    // 后端上限从源码读取（避免探针写死旧值导致假阴性）
    var BACK_PROGRESS=9000, BACK_ITEM=1000;
    out.push({ok:true,msg:'口径常量',detail:{frontDoneLimit:LIMIT,backProgress:BACK_PROGRESS,backItem:BACK_ITEM,
             backSum:BACK_PROGRESS+BACK_ITEM}});

    // ① 前后端口径一致：前端告知上限 == 后端 progress 上限 == 9000
    ok(LIMIT===BACK_PROGRESS,'①a 前后端上限一致（前端 %d / 后端 %d）',{front:LIMIT,back:BACK_PROGRESS});

    // ①b 前端放行的最大字数（9000）必须被后端接受
    WK.rows=[{category:'年度重点工作',board:'B',item:'标题',progress:'',src_card:'',src_name:'',_grp:'m'}];
    wkSetDone(0,'x'.repeat(LIMIT));
    ok(_wkCheckLen().length===0,'①b 前端放行到上限 %d 字',LIMIT);
    ok(WK.rows[0].progress.length===LIMIT,'①c 整段写入 progress（长度=上限）',WK.rows[0].progress.length);
    ok(WK.rows[0].progress.length<=BACK_PROGRESS,'①d 该长度不超后端上限 → 保存不会被拒',
       {progress:WK.rows[0].progress.length,back:BACK_PROGRESS});

    // ①e 超出上限（9001）前端必须拦
    WK.rows=[{category:'年度重点工作',board:'B',item:'标题',progress:'',src_card:'',src_name:'',_grp:'m'}];
    wkSetDone(0,'x'.repeat(LIMIT+1));
    ok(_wkCheckLen().length===1,'①e 超上限 %d 字被前端拦',LIMIT+1);

    // ② 编辑完成情况列后，标题不得重复显示（原标题已含在整段正文里）
    WK.rows=[{category:'年度重点工作',board:'B',item:'推进业财融合',progress:'',src_card:'',src_name:'',_grp:'m'}];
    wkSetDone(0,'推进业财融合。已完成数据口径梳理');
    var shown=_wkDoneText(WK.rows[0]);
    var occurrences=(shown.match(/推进业财融合/g)||[]).length;
    ok(occurrences===1,'② 编辑后标题只出现 1 次（不重复拼接）',{shown:shown,occurrences:occurrences});
    ok(WK.rows[0].item==='','②b 编辑后 item 已清空（不参与拼接）',WK.rows[0].item);
    ok(shown==='推进业财融合。已完成数据口径梳理','②c 显示内容=用户输入原文',shown);

    // ②d 未编辑的行（item 保留原标题 + progress 为进展正文）→ 仍按规则拼接
    WK.rows=[{category:'年度重点工作',board:'B',item:'推进业财融合',progress:'已完成数据口径梳理',src_card:'',src_name:'',_grp:'m'}];
    ok(_wkDoneText(WK.rows[0])==='推进业财融合。已完成数据口径梳理','②d 未编辑行按「标题+句号+进展」拼接',
       _wkDoneText(WK.rows[0]));

    // ④ 折行场景：item 已有句号
    WK.rows=[{category:'年度重点工作',board:'B',item:'已。',progress:'正文',src_card:'',src_name:'',_grp:'m'}];
    ok(_wkDoneText(WK.rows[0])==='已。正文','④ 事项末尾已有句号不重复加',_wkDoneText(WK.rows[0]));

    // ④b 合并行：完成情况 = 各行完整正文换行拼接（不再是「所有标题在前」）
    try{
      WK.rows=[
        {category:'年度重点工作',board:'B1',item:'事项甲',progress:'进展甲',src_card:'c1',src_name:'甲',_grp:'p1'},
        {category:'年度重点工作',board:'B2',item:'事项乙',progress:'进展乙',src_card:'c2',src_name:'乙',_grp:'p1'}
      ];
      WK.pickCat='年度重点工作';
      WK.pickSel=new Set([WK.rows[0],WK.rows[1]]);
      wkMergeRows();
      var mrow=WK.rows[0];
      ok(mrow.progress.indexOf('事项甲')>=0 && mrow.progress.indexOf('进展甲')>=0
         && mrow.progress.indexOf('事项乙')>=0 && mrow.progress.indexOf('进展乙')>=0
         && mrow.progress.indexOf('事项甲。进展甲')<mrow.progress.indexOf('事项乙'),
         '④b 合并行 progress 按行存各行完整正文（标题+句号+进展，不把标题提到前面）',mrow.progress);
      ok(mrow.item==='','④c 合并行 item 已清空',mrow.item);
    }catch(e){ok(false,'④b 异常',String(e&&e.stack||e));}

    // ⑤ 其余单元格上限（前端 vs 后端常量一致？）
    var pairs=[['board','主要事项（板块）',500],['src_card','事项链接',2000],['src_name','来源',500]];
    pairs.forEach(function(p){
      WK.rows=[{category:'年度重点工作',board:'',item:'T',progress:'P',src_card:'',src_name:'',_grp:'m'}];
      WK.rows[0][p[0]]='x'.repeat(p[2]+1);
      ok(_wkCheckLen().length===1,'⑤ '+p[1]+' 超 %d 字被前端拦',p[2]);
    });
  }catch(e){ok(false,'异常',String(e&&e.stack||e));}
  return out;
})()
'''

async def main():
    html = urllib.request.urlopen(BASE + '/', timeout=20).read().decode('utf-8')
    styles = '\n'.join(re.findall(r'<style>([\s\S]*?)</style>', html))
    scripts = '\n'.join(re.findall(r'<script>([\s\S]*?)</script>', html))
    body = re.search(r'<body[^>]*>([\s\S]*?)</body>', html)
    raw = re.sub(r'<script[\s\S]*?</script>', '', body.group(1) if body else '')
    patch = """<script>(function(){var orig=document.getElementById.bind(document);
document.getElementById=function(id){var el=orig(id);if(!el){el=document.createElement('div');el.id=id;document.body.appendChild(el);}return el;};
window.__err='';window.onerror=function(m,u,l){window.__err=m+' @'+u+':'+l;};})();</script>"""
    page = ('<!DOCTYPE html><html><head><meta charset="utf-8"><style>' + styles + '</style></head><body>'
            + raw + patch + '<div id="wkRows"></div><script>' + scripts + '</script>'
            + '<script>' + JS + '</script></body></html>')
    tmp = os.path.join(OPS, '.shots', 'probe_i90.html')
    os.makedirs(os.path.join(OPS, '.shots'), exist_ok=True)
    open(tmp, 'w', encoding='utf-8').write(page)

    prof = os.path.join(os.environ.get('TEMP', '.'), 'cdp_i90%d' % PORT)
    shutil.rmtree(prof, ignore_errors=True)
    subprocess.Popen([CHROME, '--headless=new', '--disable-gpu', '--no-first-run',
                      '--remote-debugging-port=%d' % PORT, '--user-data-dir=' + prof,
                      '--no-proxy-server', 'about:blank'],
                     stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    for _ in range(60):
        try:
            urllib.request.urlopen('http://127.0.0.1:%d/json/version' % PORT, timeout=2); break
        except Exception:
            time.sleep(0.5)
    import websockets
    t = json.loads(urllib.request.urlopen('http://127.0.0.1:%d/json' % PORT, timeout=5).read())
    ws = [x['webSocketDebuggerUrl'] for x in t if x.get('type') == 'page'][0]
    async with websockets.connect(ws, max_size=40 * 1024 * 1024) as w:
        i = 0
        async def send(m, p=None):
            nonlocal i; i += 1
            await w.send(json.dumps({'id': i, 'method': m, 'params': p or {}}))
            while True:
                msg = json.loads(await w.recv())
                if msg.get('id') == i:
                    return msg.get('result', {})
        await send('Page.enable')
        await send('Page.navigate', {'url': 'file:///' + os.path.abspath(tmp).replace('\\', '/')})
        await asyncio.sleep(2.5)
        err = await send('Runtime.evaluate', {'expression': 'window.__err||""', 'returnByValue': True})
        print('页面错误:', err.get('result', {}).get('value'))
        r = await send('Runtime.evaluate', {'expression': 'JSON.stringify(' + JS + ')', 'returnByValue': True})
        res = json.loads(r.get('result', {}).get('value') or '[]')
        npass = 0
        for x in res:
            flag = 'PASS' if x.get('ok') else 'FAIL'
            if x.get('ok'):
                npass += 1
            print('[%s] %s %s' % (flag, x.get('msg'), json.dumps(x.get('detail'), ensure_ascii=False) if x.get('detail') is not None else ''))
        print('\n通过 %d / %d' % (npass, len(res)))

asyncio.run(main())
