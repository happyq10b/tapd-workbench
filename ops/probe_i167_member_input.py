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
    ok(!!inp&&inp.readOnly===true,'② 组员输入框只读（仅作树选入口，供输入联想不使用）',inp?inp.readOnly:null);
    ok(!!inp&&(inp.placeholder||'').indexOf('\u70b9\u51fb\u9009\u62e9\u7ec4\u5458')>=0,
       '②b 组员 placeholder 说明点击选择（可多选）',inp?inp.placeholder:'');
    ok(!!document.getElementById('g_appt_inp_group_leader'),'③ 组长栏输入框仍在');
    var box=document.getElementById('g_roles_box');
    ok((box.textContent||'').indexOf('\u9009\u62e9\u6210\u5458')<0,
       '④ 无「选择成员」文字按钮',(box.textContent||'').slice(0,60));
    // ⑤ 点击组员输入框 → 弹出**原来的**树状多选面板（openOrgMemberPick → openTreePick）
    if(inp){
      inp.click();
      await sleep(600);
      var tp=document.querySelector('.tree-pick');
      // T-267i171：树源改为真实架构节点树（不再显示「选择组员」合成节点标题）→ 断言改为面板+树就绪
      ok(!!tp&&!!TREE_PICK&&TREE_PICK.panel===tp&&!!(TREE_PICK.tree&&TREE_PICK.tree.length)
         &&TREE_PICK.single!==true,
         '⑤ 点击组员输入框弹出树状多选面板',tp?(tp.textContent||'').replace(/\s+/g,' ').slice(0,50):'null');
      // ⑥ 面板内勾选一名候选 → 确认 → 组员进入草稿（与改造前一致，走原 addOrgApptMulti）
      if(tp){
        var cands0=orgApptCandidates(ORG_FLAT.find(function(x){return x.id===g.id;}),'member');
        if(cands0.length&&typeof tpPersonClick==='function'){
          tpPersonClick(cands0[0].name);
          await sleep(300);
          treePickConfirm();
          await sleep(500);
        }
      }
      ok(WG_APPT_DRAFT.add.length>=1&&WG_APPT_DRAFT.add[0].role_key==='member',
         '⑥ 树面板勾选 → 组员进入草稿（原组件逻辑）',WG_APPT_DRAFT.add);
      if(typeof closeTreePick==='function')closeTreePick();
    }else{ok(false,'⑤ 组员输入框缺失');}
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
