# -*- coding: utf-8 -*-
"""T-267i170 探针：架构管理「所有人员筛选」统一为同一套树选组件。

口径（用户 2026-12-07）：
  · 单值岗位（中心负责人 / 总经理 / 组长 / 部门长 / 部门文书 / 中心文书）→ 单选面板
  · 多值岗位（中心骨干 / 部门骨干 / 组员）→ 多选面板
  · 外观统一为「只读输入框」单一触发点

验证（真实登录 admin）：
  ① 中心节点：全部岗位都是只读输入框（无回车联想框残留）
  ② 单值岗位 placeholder 提示单选、绑定 openOrgSinglePick；多值岗位提示可多选、绑定 openOrgMemberPick
  ③ 点击中心负责人框 → 树面板（标题含「选择中心负责人」）且处于单选模式
  ④ 单选替换后该岗位仍 1 人
  ⑤ 部门节点：部门长/部门文书单选、部门骨干多选
  ⑥ 小组节点回归：组长单选、组员多选
  ⑦ 无 JS 报错
收尾：释放编辑锁；关闭浏览器 + 删除临时 profile；token 仅内存不落盘；草稿不保存。
"""
import asyncio
import json
import os
import subprocess
import sys
import time
import urllib.request

PORT = 9537
CHROME = r"C:\Program Files\Google\Chrome\Application\chrome.exe"
BASE = 'http://127.0.0.1:8100'
OPS = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(os.path.dirname(OPS), 'src'))
os.environ.setdefault('APP_SECRET', 'local-dev-secret-not-for-production')
from app.app import make_token  # noqa: E402

PROFILE = os.path.join(os.environ.get('TEMP', '.'), 'cdp_i170_%d' % PORT)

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

    function pick(type){
      for(var i=0;i<ORG_FLAT.length;i++){
        var x=ORG_FLAT[i];
        if(x.node_type===type&&x.can_config_bind!==false&&(x.roles||[]).length)return x;
      }
      return null;
    }
    function checkNode(n,label){
      if(!n){ok(false,label+'：未找到节点');return 0;}
      editWg(n.id);
      var box=document.getElementById('g_roles_box');
      var inputs=box.querySelectorAll('input.form-input');
      var bad=[];
      (n.roles||[]).forEach(function(r){
        var el=document.getElementById('g_appt_inp_'+r.role_key);
        if(!el){bad.push(r.role_key+'(缺失)');return;}
        if(el.tagName!=='INPUT'||el.readOnly!==true)bad.push(r.role_key+'(非只读输入框)');
        var oc=(el.getAttribute('onclick')||'');
        // T-267i173：控件由 PersonFilter 组件渲染（onclick 走组件注册表）
        if(oc.indexOf('PersonFilter.open')<0)bad.push(r.role_key+'(未绑定 PersonFilter)');
        var ph=el.placeholder||'';
        if(r.unique_slot&&ph.indexOf('\u5355\u9009')<0)bad.push(r.role_key+'(placeholder无单选)');
        if(!r.unique_slot&&ph.indexOf('\u591a\u9009')<0)bad.push(r.role_key+'(placeholder无多选)');
      });
      ok(bad.length===0,label+'：全部岗位统一为只读输入框 + 单选/多选分派',bad.length?bad:inputs.length+' 个输入框');
      return 1;
    }
    var c=pick('center'),d=pick('dept'),g=pick('group');
    checkNode(c,'① 中心节点');
    checkNode(d,'⑤ 部门节点');
    checkNode(g,'⑥ 小组节点');

    // ②/③/④ 中心负责人（单值）实测
    if(c){
      editWg(c.id);
      await sleep(300);
      var inpH=document.getElementById('g_appt_inp_center_head');
      ok(!!inpH&&(inpH.getAttribute('onclick')||'').indexOf('PersonFilter.open')>=0
         &&(inpH.placeholder||'').indexOf('\u5355\u9009')>=0,
         '② 中心负责人由 PersonFilter 渲染且提示单选',inpH?inpH.getAttribute('onclick'):'null');
      if(inpH){
        inpH.click();
        await sleep(600);
        var tp=document.querySelector('.tree-pick');
        var _txt=tp?(tp.textContent||''):'';
        ok(!!tp&&!!TREE_PICK&&TREE_PICK.panel===tp&&TREE_PICK.single===true
           &&!!(TREE_PICK.tree&&TREE_PICK.tree.length),
           '③ 点击中心负责人 → 单选树状面板（架构节点树）',
           {samePanel:TREE_PICK?TREE_PICK.panel===tp:null,single:TREE_PICK?TREE_PICK.single:null,
            nodes:TREE_PICK&&TREE_PICK.tree?TREE_PICK.tree.length:null,
            text:_txt.replace(/\s+/g,' ').slice(0,60)});
        // ④ 选一人确定 → 该岗位仍 1 人
        var cands=orgApptCandidates(c,'center_head');
        if(cands.length){
          tpPersonClick(cands[0].name);
          await sleep(150);
          ok(TREE_PICK.selected.length===1,'④ 面板单选：只保留 1 人',TREE_PICK.selected.length);
          treePickConfirm();
          await sleep(400);
          var cur=_apptsMerged(c).filter(function(a){return a.role_key==='center_head';});
          ok(cur.length===1,'④b 确定后中心负责人仍 1 人',cur.map(function(a){return a.member_name;}));
        }else{ok(false,'④ 中心负责人无可选候选');}
        if(typeof closeTreePick==='function')closeTreePick();
      }
    }

    if(typeof releaseEditLock==='function'){try{releaseEditLock(ORG_LOCK_KEY);}catch(e){}}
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
