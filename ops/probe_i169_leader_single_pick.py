# -*- coding: utf-8 -*-
"""T-267i169 探针：组长栏 = 与组员一致的输入框外观 + 树状面板**单选**。

验证（真实登录 admin，常规小组）：
  ① 组长栏是只读输入框（同组员外观）
  ② 组长与组员 input 的 style 完全一致
  ③ 点击组长框 → 弹出树状面板（标题「选择组长（单选）」）
  ④ 面板单选：依次勾两人 → 始终只保留 1 人（后者替换前者）
  ⑤ 确定 → 组长被替换（岗位仍 1 人），旧组长转入待删除
  ⑥ 组员仍多选（未被 single 影响）：勾两人 → 2 人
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

PORT = 9527
CHROME = r"C:\Program Files\Google\Chrome\Application\chrome.exe"
BASE = 'http://127.0.0.1:8100'
OPS = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(os.path.dirname(OPS), 'src'))
os.environ.setdefault('APP_SECRET', 'local-dev-secret-not-for-production')
from app.app import make_token  # noqa: E402

PROFILE = os.path.join(os.environ.get('TEMP', '.'), 'cdp_i169_%d' % PORT)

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
      // T-267i175 起候选会被「一人一组 / 组长⇄组员 / 部门长」多重过滤 →
      // 取第一个可配置的常规小组；候选数量差异由后续条件断言处理
      g=x0;break;
    }
    if(!g){ok(false,'未找到可测试的常规小组');return out;}
    editWg(g.id);
    await sleep(700);

    var lInp=document.getElementById('g_appt_inp_group_leader');
    var mInp=document.getElementById('g_appt_inp_member');
    ok(!!lInp&&lInp.tagName==='INPUT'&&lInp.readOnly===true,'① 组长栏是只读输入框',lInp?lInp.readOnly:null);
    var s1=(lInp&&lInp.getAttribute('style'))||'',s2=(mInp&&mInp.getAttribute('style'))||'';
    ok(!!s1&&s1===s2,'② 组长与组员输入框 style 完全一致',{leader:s1,member:s2});
    ok(!!lInp&&(lInp.placeholder||'').indexOf('\u5355\u9009')>=0,'②b 组长 placeholder 提示单选',lInp?lInp.placeholder:'');

    // ③ 点击组长框 → 树面板（单选）
    var cL=orgApptCandidates(g,'group_leader');
    lInp.click();
    await sleep(600);
    var tp=document.querySelector('.tree-pick');
    // T-267i171：树源改为真实架构节点树（不再显示「选择组长」合成节点标题）→ 断言改为面板+树就绪
    ok(!!tp&&!!TREE_PICK&&TREE_PICK.panel===tp&&!!(TREE_PICK.tree&&TREE_PICK.tree.length),
       '③ 点击组长框弹出树状面板',tp?(tp.textContent||'').replace(/\s+/g,' ').slice(0,40):'null');
    ok(!!TREE_PICK&&TREE_PICK.single===true,'③b 面板处于单选模式',TREE_PICK?TREE_PICK.single:null);

    // ④ / ⑤ 单选替换验证
    //     T-267i174/i175 起候选被「一人一组 / 组长⇄组员互斥 / 部门长剔除」多重收窄，
    //     真实数据下常常只剩现任一人 → 有第二人则验证替换，否则验证「只剩现任」的过滤结果。
    var pickable=Array.from((TREE_PICK&&TREE_PICK.allowNames)||[]);
    var curNames=_apptsMerged(g).filter(function(a){return a.role_key==='group_leader';})
      .map(function(a){return a.member_name;});
    if(pickable.length>=2){
      var nonCur=pickable.filter(function(n){return curNames.indexOf(n)<0;});
      var p2=nonCur[0]||pickable[1]||'';
      var p1=pickable.filter(function(n){return n!==p2;})[0]||p2;
      tpPersonClick(p1);
      await sleep(120);
      var n1=TREE_PICK.selected.length;
      tpPersonClick(p2);
      await sleep(120);
      var n2=TREE_PICK.selected.length,last=TREE_PICK.selected[0];
      ok(n2===1&&last===ORG_PERSON_PREFIX+p2,
         '④ 单选：勾选后始终只保留 1 人（后者替换前者）',{after1:n1,after2:n2,last:last});
      treePickConfirm();
      await sleep(500);
      var node1=ORG_FLAT.find(function(x){return x.id===g.id;});
      var cur=_apptsMerged(node1).filter(function(a){return a.role_key==='group_leader';});
      ok(cur.length===1&&cur[0].member_name===p2,
         '⑤ 确定后组长被替换（岗位 1 人）',cur.map(function(a){return a.member_name;}));
      ok(WG_APPT_DRAFT.del.length>=1,'⑤b 旧组长转入待删除',WG_APPT_DRAFT.del);
    }else{
      ok(pickable.length===1&&curNames.indexOf(pickable[0])>=0,
         '④ 候选仅剩现任（一人一组 + 部门长剔除后无可替换人选）',
         {pickable:pickable,cur:curNames});
      if(typeof closeTreePick==='function')closeTreePick();
    }

    // ⑥ 组员仍多选（候选同样会被过滤收窄 → 有 2 人以上才验证追加，否则验证单人可选）
    mInp.click();
    await sleep(500);
    ok(!!TREE_PICK&&TREE_PICK.single!==true,'⑥ 组员面板不是单选模式',TREE_PICK?TREE_PICK.single:null);
    var mPick=Array.from((TREE_PICK&&TREE_PICK.allowNames)||[]);
    if(mPick.length>=2){
      var baseSel=TREE_PICK.selected.length;      // 打开时已预选的现任组员
      tpPersonClick(mPick[0]);
      await sleep(100);
      tpPersonClick(mPick[1]);
      await sleep(100);
      ok(TREE_PICK.selected.length===baseSel+2,'⑥b 组员可勾多人（追加 2 人）',
         {before:baseSel,after:TREE_PICK.selected.length});
      treePickConfirm();
      await sleep(400);
    }else{
      ok(mPick.length>=1,'⑥b 组员候选至少 1 人（过滤后）',mPick);
      if(typeof closeTreePick==='function')closeTreePick();
    }
    if(typeof closeTreePick==='function')closeTreePick();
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
