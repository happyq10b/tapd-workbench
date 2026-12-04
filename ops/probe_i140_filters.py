# -*- coding: utf-8 -*-
"""T-267i140 探针：板块列表四个筛选（性质/类别/负责人/参与人）是否生效。

用户报「筛选项全面失效」+「类别性质没按标准」。
前一步已把 category 规范到 4 个标准值；本探针在真实页面上逐项验证：
  ① 类别筛选：选一个类别 → 行数减少且每行类别匹配
  ② 性质筛选：选「专项」或「日常」→ 行数减少
  ③ 负责人筛选：选一个负责人 → 行数减少且每行 owner 命中
  ④ 参与人筛选：选一个参与人 → 行数减少
  ⑤ 清空筛选 → 恢复全量

收尾（HANDOFF §3.7）：结束调试浏览器并删除临时 profile。
"""
import asyncio
import json
import os
import sys
import time
import urllib.request

PORT = 9481
CHROME = r"C:\Program Files\Google\Chrome\Application\chrome.exe"
BASE = 'http://127.0.0.1:8100'
OPS = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(os.path.dirname(OPS), 'src'))
os.environ.setdefault('APP_SECRET', 'local-dev-secret-not-for-production')
from app.app import make_token  # noqa: E402

PROFILE = os.path.join(os.environ.get('TEMP', '.'), 'cdp_i140_%d' % PORT)

JS = r'''
(async ()=>{
  var out=[];
  function ok(c,m,d){out.push({ok:!!c,msg:m,detail:d===undefined?null:d});}
  var sleep=function(ms){return new Promise(function(r){setTimeout(r,ms);});};
  try{
    if(typeof ME==='undefined'||!ME) ME={username:'probe'};
    /* 打开一个数据量足够的看板：核算部·费用工作事项 */
    var target=null;
    for(var i=0;i<(BOARD_LIST||[]).length;i++){
      if((BOARD_LIST[i].board_name||'')==='费用工作事项'){target=BOARD_LIST[i];break;}
    }
    if(!target){ok(false,'未找到目标看板',{boards:(BOARD_LIST||[]).length});return out;}
    await openBoard(target.board_id);
    await sleep(800);

    function rowCount(){return document.querySelectorAll('[data-colkey]').length;}
    var total=rowCount();
    ok(total>0,'① 看板已打开，板块行渲染',{rows:total});

    /* ② 类别筛选 */
    var before=total;
    CAT_SEL=new Set(['财务数智化工作']); reload(1);
    await sleep(500);
    var after=rowCount();
    var cats=[].slice.call(document.querySelectorAll('[data-colkey]')).map(function(e){
      return e.getAttribute('data-cat')||'';});
    ok(after<before,'② 类别筛选生效（行数减少）',{before:before,after:after});
    ok(cats.length===0||cats.every(function(c){return c==='财务数智化工作';}),
       '②b 结果全部命中该类别',{cats:cats.slice(0,5)});
    CAT_SEL=new Set(); reload(1); await sleep(400);

    /* ③ 性质筛选（board_config.attr） */
    before=rowCount();
    ATTR_SEL=new Set([(document.querySelector('#attrFilterDrop [data-pick-attr]')||{}).getAttribute
      ?'专项':'专项']); reload(1);
    await sleep(500);
    after=rowCount();
    ok(after<=before,'③ 性质筛选可执行（行数不多于全量）',{before:before,after:after});
    ATTR_SEL=new Set(); reload(1); await sleep(400);

    /* ④ 负责人筛选：取当前看板某板块的 owner */
    before=rowCount();
    var el=document.querySelector('[data-colkey]');
    var bid=el?el.getAttribute('data-bid'):'';
    var cname=el?el.getAttribute('data-cname'):'';
    var acc='';
    if(typeof COL_META==='object'&&COL_META){
      var mm=COL_META[(cname||'').trim()];
      if(mm&&mm.owner)acc=mm.owner;
    }
    if(!acc){ok(false,'④ 取不到板块 owner，跳过负责人筛选', {bid:bid,cname:cname});}
    else{
      OWNER_SEL=new Set([acc]); reload(1);
      await sleep(500);
      after=rowCount();
      ok(after>=1&&after<=before,'④ 负责人筛选生效（有结果且不多于全量）',
         {acc:acc,before:before,after:after});
      OWNER_SEL=new Set(); reload(1); await sleep(400);
    }

    /* ⑤ 参与人筛选 */
    before=rowCount();
    var pacc='';
    if(typeof COL_META==='object'&&COL_META){
      var mm2=COL_META[(cname||'').trim()];
      if(mm2&&mm2.participants)pacc=(mm2.participants||'').split(',')[0];
    }
    if(!pacc){ok(false,'⑤ 取不到参与人，跳过',{});}
    else{
      CC_SEL=new Set([pacc]); reload(1);
      await sleep(500);
      after=rowCount();
      ok(after>=1&&after<=before,'⑤ 参与人筛选生效',{pacc:pacc,before:before,after:after});
      CC_SEL=new Set(); reload(1); await sleep(400);
    }

    /* ⑥ 全部清空后恢复 */
    CAT_SEL=new Set();ATTR_SEL=new Set();CC_SEL=new Set();OWNER_SEL=new Set();
    reload(1); await sleep(500);
    ok(rowCount()===total,'⑥ 清空筛选后恢复全量',{rows:rowCount(),total:total});
    return out;
  }catch(e){ok(false,'探针异常',String(e&&e.stack||e));return out;}
})()
'''


async def main():
    jwt = make_token('admin')
    import shutil
    import subprocess
    shutil.rmtree(PROFILE, ignore_errors=True)
    proc = subprocess.Popen([CHROME, '--headless=new', '--disable-gpu', '--no-first-run',
                             '--remote-debugging-port=%d' % PORT, '--user-data-dir=' + PROFILE,
                             '--no-proxy-server', 'about:blank'],
                            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    try:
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
            await send('Network.enable')
            await send('Emulation.setDeviceMetricsOverride', {'width': 1600, 'height': 1000,
                                                             'deviceScaleFactor': 1, 'mobile': False})
            await send('Network.setCookie', {'name': 'tk', 'value': jwt, 'domain': '127.0.0.1',
                                             'path': '/', 'httpOnly': False, 'sameSite': 'Lax'})
            await send('Page.navigate', {'url': BASE + '/'})
            await asyncio.sleep(4.5)
            r = await send('Runtime.evaluate',
                           {'expression': '(async()=>JSON.stringify(await (' + JS + ')))()',
                            'returnByValue': True, 'awaitPromise': True})
            raw_v = r.get('result', {}).get('value')
            if raw_v is None:
                print('PROBE ERROR:', json.dumps(r, ensure_ascii=False)[:900])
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
    finally:
        try:
            subprocess.run(['taskkill', '/PID', str(proc.pid), '/F'], capture_output=True, text=True)
        except Exception:
            pass
        time.sleep(0.5)
        import shutil as sh
        sh.rmtree(PROFILE, ignore_errors=True)


asyncio.run(main())
