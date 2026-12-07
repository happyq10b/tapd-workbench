# -*- coding: utf-8 -*-
"""T-267i168 探针：架构管理统一「人员筛选框」组件（姓名 (账号) + 单选/多选）。

验证（真实登录 admin）：
  ① 每个岗位都渲染 .opf 筛选框（不再是散装输入框）
  ② 已选标签为「姓名 (账号)」格式
  ③ 单选岗位（组长 unique_slot）placeholder 提示单选
  ④ 输入触发下拉 → 候选项为「姓名 (账号)」
  ⑤ 单选岗位再选第二人 → 自动替换（岗位仍 1 人，且是新选的人）
  ⑥ 多选岗位（组员）连选两人 → 2 人
  ⑦ 组员筛选框内保留树选入口（🌳）
  ⑧ 全程无 JS 报错
收尾：释放编辑锁；关闭浏览器 + 删除临时 profile；token 仅内存不落盘；草稿不保存。
"""
import asyncio
import json
import os
import subprocess
import sys
import time
import urllib.request

PORT = 9517
CHROME = r"C:\Program Files\Google\Chrome\Application\chrome.exe"
BASE = 'http://127.0.0.1:8100'
OPS = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(os.path.dirname(OPS), 'src'))
os.environ.setdefault('APP_SECRET', 'local-dev-secret-not-for-production')
from app.app import make_token  # noqa: E402

PROFILE = os.path.join(os.environ.get('TEMP', '.'), 'cdp_i168_%d' % PORT)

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
      if(orgApptCandidates(x0,'member').length>=2){g=x0;break;}
    }
    if(!g){ok(false,'未找到可测试的常规小组');return out;}
    editWg(g.id);
    await sleep(700);
    var box=document.getElementById('g_roles_box');
    var opfs=box.querySelectorAll('.opf');
    ok(opfs.length>=2,'① 每个岗位都是 .opf 筛选框',opfs.length);

    // ② 已选标签「姓名 (账号)」
    var chips=box.querySelectorAll('.opf-chip');
    var chipOk=false,chipText='';
    for(var i1=0;i1<chips.length;i1++){
      var t=(chips[i1].textContent||'').trim();
      if(/\S+\s\(\w+\)/.test(t)){chipOk=true;chipText=t;break;}
      if(!chipText)chipText=t;
    }
    ok(chipOk,'② 已选标签为「姓名 (账号)」',chipText);

    // ③ 单选岗位（组长）placeholder 提示单选
    var lInp=document.getElementById('g_appt_inp_group_leader');
    var mInp=document.getElementById('g_appt_inp_member');
    var lph=(lInp&&lInp.placeholder)||'';
    ok(!!lInp&&(lph.indexOf('\u5355\u9009')>=0||lph.indexOf('\u66ff\u6362')>=0),
       '③ 组长（唯一岗位）提示单选/替换',lph);
    ok(!!mInp&&(mInp.placeholder||'').indexOf('\u591a\u9009')>=0,
       '③b 组员（可多人）提示多选',mInp?mInp.placeholder:'null');

    // ④ 输入触发下拉，候选项带 (账号)
    var panelText='';
    if(mInp){
      mInp.value='';
      orgPFInput(mInp,g.id,'member');
      await sleep(400);
      var cp=document.querySelector('.combo-panel');
      panelText=cp?(cp.textContent||''):'';
      ok(!!cp&&/\(\w+\)/.test(panelText),'④ 下拉候选为「姓名 (账号)」',panelText.slice(0,60));
      if(typeof comboClose==='function')comboClose();
    }else{ok(false,'④ 组员输入框缺失');}

    // ⑤ 单选替换：组长先选 A，再选 B → 仍 1 人且为 B
    var cL=orgApptCandidates(g,'group_leader');
    if(cL.length>=2&&lInp){
      orgPFPick(g.id,'group_leader',cL[0].id);
      await sleep(150);
      orgPFPick(g.id,'group_leader',cL[1].id);
      await sleep(150);
      var node1=ORG_FLAT.find(function(x){return x.id===g.id;});
      var cur=(typeof _apptsMerged==='function'?_apptsMerged(node1):node1.appointments)
        .filter(function(a){return a.role_key==='group_leader';});
      ok(cur.length===1&&String(cur[0].member_id)===String(cL[1].id),
         '⑤ 组长（单选）再选第二人 → 自动替换，仅剩 1 人',
         cur.map(function(a){return a.member_name;}));
    }else{ok(false,'⑤ 组长候选不足 2 人，无法验证替换',cL.length);}

    // ⑥ 多选追加：组员连选两人 → 2 人（候选里剔掉现任/草稿组长，组长不能兼组员属既有规则）
    var node2=ORG_FLAT.find(function(x){return x.id===g.id;});
    var leaderIds={};
    _apptsMerged(node2).forEach(function(a){if(a.role_key==='group_leader')leaderIds[String(a.member_id)]=1;});
    var cM=orgApptCandidates(node2,'member').filter(function(m){return !leaderIds[String(m.id)];});
    if(cM.length>=2){
      var base0=_apptsMerged(node2).filter(function(a){return a.role_key==='member';}).length;
      orgPFPick(g.id,'member',cM[0].id);
      await sleep(120);
      var node3=ORG_FLAT.find(function(x){return x.id===g.id;});
      _apptsMerged(node3).forEach(function(a){if(a.role_key==='group_leader')leaderIds[String(a.member_id)]=1;});
      var cM2=orgApptCandidates(node3,'member').filter(function(m){return !leaderIds[String(m.id)];});
      if(cM2.length){orgPFPick(g.id,'member',cM2[0].id);await sleep(120);}
      var node4=ORG_FLAT.find(function(x){return x.id===g.id;});
      var after=_apptsMerged(node4).filter(function(a){return a.role_key==='member';});
      ok(after.length>base0,'⑥ 组员（多选）连续点选 → 人数增加',{before:base0,after:after.length});
    }else{ok(false,'⑥ 组员候选不足');}

    // ⑦ 组员筛选框内树选入口
    ok(!!box.querySelector('.opf-tree'),'⑦ 组员筛选框内保留树选入口（🌳）');

    // ⑨ 中心 / 部门节点：同组件 + 唯一岗位单选（纯渲染函数校验，不切节点避免抢锁）
    var cNode=ORG_FLAT.filter(function(x){return x.node_type==='center'&&x.roles&&x.roles.length;})[0];
    if(cNode){
      var cRoles=cNode.roles,hc='',cnt=0;
      cRoles.forEach(function(r){
        var h=orgPFHtml(cNode,r,[],true);
        if(h.indexOf('class="opf')>=0)cnt++;
        if(r.role_key==='center_head')hc=h;
      });
      ok(cnt===cRoles.length&&cnt>=3,'⑨ 中心节点所有岗位同一筛选框组件',cnt+'/'+cRoles.length);
      ok(hc.indexOf('\u5355\u9009')>=0,'⑨b 中心负责人（唯一）提示单选',hc.slice(0,70));
    }else{ok(false,'⑨ 未找到中心节点');}
    var dNode=ORG_FLAT.filter(function(x){return x.node_type==='dept'&&x.roles&&x.roles.length;})[0];
    if(dNode){
      var dh='',dClerk='',dcnt=0;
      dNode.roles.forEach(function(r){
        var h=orgPFHtml(dNode,r,[],true);
        if(h.indexOf('class="opf')>=0)dcnt++;
        if(r.role_key==='dept_head')dh=h;
        if(r.role_key==='dept_clerk')dClerk=h;
      });
      ok(dcnt===dNode.roles.length&&dh.indexOf('\u5355\u9009')>=0&&dClerk.indexOf('\u5355\u9009')>=0,
         '⑨c 部门节点：全部同组件，部门长/部门文书单选',dcnt+'/'+dNode.roles.length);
    }else{ok(false,'⑨c 未找到部门节点');}

    // ⑩ 标签 ✕ 移除（静默、无确认框）
    var node5=ORG_FLAT.find(function(x){return x.id===g.id;});
    var before5=_apptsMerged(node5).filter(function(a){return a.role_key==='member';}).length;
    var x5=null;
    var mi=document.getElementById('g_appt_inp_member');
    if(mi&&mi.parentNode)x5=mi.parentNode.querySelector('.opf-x');
    if(x5&&before5>0){
      x5.click();
      await sleep(300);
      var node6=ORG_FLAT.find(function(x){return x.id===g.id;});
      var after5=_apptsMerged(node6).filter(function(a){return a.role_key==='member';}).length;
      ok(after5===before5-1,'⑩ 标签 ✕ 移除一条任职（静默）',{before:before5,after:after5});
    }else{ok(false,'⑩ 未找到可移除的标签',{hasX:!!x5,before:before5});}

    if(typeof releaseEditLock==='function'){try{releaseEditLock(ORG_LOCK_KEY);}catch(e){}}
    ok((window.__errs||[]).length===0,'⑧ 无 JS 报错',(window.__errs||[]).slice(0,3));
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
