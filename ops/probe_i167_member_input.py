# -*- coding: utf-8 -*-
"""T-267i167 探针：架构管理「组员」改为与「组长」一致的输入框（回车加入 + 模糊联想）。

验证（真实登录 admin）：
  ① 编辑常规小组 → 组员栏是 input（不是「选择成员」按钮）
  ② placeholder 与组长一致（输入姓名后回车加入）
  ③ 组长栏 input 仍存在
  ④ 输入候选姓名回车 → 组员加入草稿（WG_APPT_DRAFT.add），并在岗位区显示姓名
收尾：释放编辑锁；关闭浏览器 + 删除临时 profile；token 仅内存不落盘。
"""
import asyncio
import json
import os
import subprocess
import sys
import time
import urllib.request

PORT = 9507
CHROME = r"C:\Program Files\Google\Chrome\Application\chrome.exe"
BASE = 'http://127.0.0.1:8100'
OPS = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(os.path.dirname(OPS), 'src'))
os.environ.setdefault('APP_SECRET', 'local-dev-secret-not-for-production')
from app.app import make_token  # noqa: E402

PROFILE = os.path.join(os.environ.get('TEMP', '.'), 'cdp_i167_%d' % PORT)

JS = r'''
(async ()=>{
  var out=[];
  function ok(c,m,d){out.push({ok:!!c,msg:m,detail:d===undefined?null:d});}
  var sleep=function(ms){return new Promise(function(r){setTimeout(r,ms);});};
  try{
    window.__errs=[];
    window.addEventListener('error',function(e){window.__errs.push(String(e.message||e));});
    await openWgModal();
    await sleep(900);
    var g=null;
    for(var i0=0;i0<ORG_FLAT.length;i0++){
      var x0=ORG_FLAT[i0];
      if(x0.node_type!=='group'||x0.can_config_bind===false)continue;
      if(orgApptCandidates(x0,'member').length){g=x0;break;}
    }
    if(!g){ok(false,'未找到有组员候选的常规小组');return out;}
    editWg(g.id);
    await sleep(600);
    var inp=document.getElementById('g_appt_inp_member');
    ok(!!inp&&inp.tagName==='INPUT','① 组员栏是输入框（非选择按钮）',inp?inp.tagName:'null');
    ok(!!inp&&(inp.placeholder||'').indexOf('\u8f93\u5165\u59d3\u540d\u540e\u56de\u8f66\u52a0\u5165')>=0,
       '② 组员 placeholder 与组长一致（回车加入）',inp?inp.placeholder:'');
    ok(!!document.getElementById('g_appt_inp_group_leader'),'③ 组长栏输入框仍在');
    var box=document.getElementById('g_roles_box');
    ok((box.textContent||'').indexOf('\u9009\u62e9\u6210\u5458')<0,'④ 不再出现「选择成员」按钮',
       (box.textContent||'').slice(0,80));
    var node=ORG_FLAT.find(function(x){return x.id===g.id;});
    var cands=orgApptCandidates(node,'member');
    if(cands.length&&inp){
      inp.value=cands[0].name;inp.dataset.mid='';
      orgApptKeydown({key:'Enter',preventDefault:function(){},stopPropagation:function(){}},
                     inp,g.id,'member');
      await sleep(400);
      ok(WG_APPT_DRAFT.add.length===1&&WG_APPT_DRAFT.add[0].role_key==='member',
         '⑤ 输入姓名回车 → 组员加入草稿',WG_APPT_DRAFT.add);
      ok((document.getElementById('g_roles_box').textContent||'').indexOf(cands[0].name)>=0,
         '⑥ 岗位区显示新增组员',cands[0].name);
    }else{
      ok(false,'⑤ 无可任命的组员候选',{cands:cands.length});
    }
    try{if(typeof releaseEditLock==='function')releaseEditLock(ORG_LOCK_KEY);}catch(e){}
    ok((window.__errs||[]).length===0,'⑦ 无 JS 报错',(window.__errs||[]).slice(0,3));
    return out;
  }catch(e){ok(false,'探针异常',String(e&&e.stack||e));return out;}
})()
'''


async def main():
    jwt = make_token('admin')
    import shutil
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
            await send('Network.setCacheDisabled', {'cacheDisabled': True})
            await send('Network.setCookie', {'name': 'tk', 'value': jwt, 'domain': '127.0.0.1',
                                             'path': '/', 'httpOnly': False, 'sameSite': 'Lax'})
            await send('Page.navigate', {'url': BASE + '/?v=%d' % int(time.time())})
            await asyncio.sleep(4.5)
            r = await send('Runtime.evaluate',
                           {'expression': '(async()=>JSON.stringify(await (' + JS + ')))()',
                            'returnByValue': True, 'awaitPromise': True})
            raw_v = r.get('result', {}).get('value')
            if raw_v is None:
                print('PROBE ERROR:', json.dumps(r, ensure_ascii=False)[:900])
                return 1
            res = json.loads(raw_v)
            fails = 0
            for it in res:
                mark = 'PASS' if it['ok'] else 'FAIL'
                if not it['ok']:
                    fails += 1
                print('%-4s %s %s' % (mark, it['msg'], '' if it['detail'] is None
                                      else ('| ' + json.dumps(it['detail'], ensure_ascii=False))))
            print('---- %d/%d 通过' % (len(res) - fails, len(res)))
            return fails
    finally:
        try:
            subprocess.run(['taskkill', '/PID', str(proc.pid), '/F'], capture_output=True, text=True)
        except Exception:
            pass
        time.sleep(0.5)
        import shutil as sh
        sh.rmtree(PROFILE, ignore_errors=True)
        print('登录态已清理（浏览器关闭 + profile 删除）')


sys.exit(0 if asyncio.run(main()) == 0 else 1)
