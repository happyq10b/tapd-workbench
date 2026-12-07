# -*- coding: utf-8 -*-
"""T-267i171 探针：架构管理任命树 —— 按归属架构节点分组 + 姓名后带（账号）。

验证（真实登录 admin）：
  ① 打开岗位树面板 → 树按真实架构节点分组（不是单个扁平池节点）
  ② 顶层节点带子节点（中心 → 部门 → 组）
  ③ 人员行统一显示「姓名（账号）」
  ④ 仅列出本岗位候选（allowNames 限定；不多不少）
  ⑤ 树里出现真实节点名（中心/部门名），且不出现「__pool__」
  ⑥ 无 JS 报错
收尾：释放编辑锁；关闭浏览器 + 删除临时 profile；token 仅内存不落盘；不保存草稿。
"""
import asyncio
import json
import os
import subprocess
import sys
import time
import urllib.request

PORT = 9547
CHROME = r"C:\Program Files\Google\Chrome\Application\chrome.exe"
BASE = 'http://127.0.0.1:8100'
OPS = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(os.path.dirname(OPS), 'src'))
os.environ.setdefault('APP_SECRET', 'local-dev-secret-not-for-production')
from app.app import make_token  # noqa: E402

PROFILE = os.path.join(os.environ.get('TEMP', '.'), 'cdp_i171_%d' % PORT)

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
    var g=pick('group'), c=pick('center');
    var target=g||c;
    if(!target){ok(false,'未找到可测试节点');return out;}
    editWg(target.id);
    await sleep(500);
    var key=(target.roles||[]).filter(function(r){return r.role_key==='group_leader'||r.role_key==='center_head';})[0];
    if(!key){ok(false,'节点无组长/中心负责人岗位');return out;}
    var inp=document.getElementById('g_appt_inp_'+key.role_key);
    if(!inp){ok(false,'输入框缺失');return out;}
    inp.click();
    await sleep(700);
    var tp=document.querySelector('.tree-pick');
    var T=TREE_PICK;
    ok(!!tp&&!!T,'① 面板已打开',!!tp);

    var t0=T&&T.tree?T.tree[0]:null;
    ok(!!t0&&t0.name!=='__pool__','② 树按真实架构节点分组（不是扁平池）',t0?t0.name:null);
    var hasKids=!!(t0&&(t0.children||[]).length);
    ok(hasKids,'②b 顶层节点带子节点（中心→部门/组）',t0?(t0.children||[]).length:null);

    var persons=tp?tp.querySelectorAll('.tp-person'):[];
    var acctRe=/（[A-Za-z0-9_.@-]+）/;
    var withAcct=0;
    for(var i=0;i<persons.length;i++){ if(acctRe.test(persons[i].textContent||''))withAcct++; }
    ok(persons.length>0&&withAcct===persons.length,'③ 人员行均显示「姓名（账号）」',
       {rows:persons.length,withAcct:withAcct,
        sample:persons.length?(persons[0].textContent||'').replace(/\s+/g,' ').slice(0,40):null});

    var allow=T&&T.allowNames?T.allowNames.size:null;
    // 同名人员可能因多部门归属在多个节点各出现一次 → 按去重姓名比较
    var uniq={},un=0;
    for(var j=0;j<persons.length;j++){
      var mt=(persons[j].textContent||'').match(/👤\s*([^（\s]+)/);
      if(mt&&!uniq[mt[1]]){uniq[mt[1]]=1;un++;}
    }
    var extra=[]; if(T&&T.allowNames){Object.keys(uniq).forEach(function(n){if(!T.allowNames.has(n))extra.push(n);});}
    ok(allow!==null&&un===allow&&extra.length===0,'④ 仅列出本岗位候选（去重后与候选一致）',
       {rows:persons.length,unique:un,allow:allow,extra:extra});

    // ⑤ 树里出现真实节点名（非 __pool__ 文案）
    var nodeLabels=[];
    if(tp){tp.querySelectorAll('.tp-node .tp-label').forEach(function(el){
      var t=(el.textContent||'').replace(/\s+/g,' ').trim();
      if(t&&t.indexOf('\u9009\u62e9')<0)nodeLabels.push(t);
    });}
    ok(nodeLabels.length>0,'⑤ 面板显示真实架构节点名',nodeLabels.slice(0,6));

    // ⑥ T-267i172：树里不得出现小组 / 专项组节点（配置小组时不应再列小组）
    var badNodes=[];
    (function w(ns){(ns||[]).forEach(function(n){
      if(n.node_type==='group'||n.node_type==='special')badNodes.push(n.name);
      w(n.children||[]);
    });})(T&&T.tree?T.tree:[]);
    ok(badNodes.length===0,'⑥ 树里不出现小组 / 专项组节点',badNodes.slice(0,6));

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
