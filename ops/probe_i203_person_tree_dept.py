"""T-267i203 架构管理选人树：按「归属部门」挂载 + 每人只出现一次

用户反馈（2026-12-07）：「kpl 为什么挂在财务中心下面？」——
她的部门是管理部，但因兼任中心文书/内控组组长，原实现按任职节点挂载，
在财务中心出现 1 次、管理部出现 2 次（同一个人 3 条）。

断言：
  ① 统筹（专项小组）组员池：每个候选只出现 1 次，且全部挂在「管理部」下
  ② kpl 在全员树里只出现 1 次，路径 = 财务中心 / 管理部（不是财务中心直属）
  ③ 余河（部门=财务中心）仍挂在财务中心下（中心人员不丢）
  ④ 计涛涛（部门=财务中心,管理部）落在管理部（优先部门节点）
  ⑤ 赵静（部门=财务中心,资金部）落在资金部
  ⑥ 全员树里不存在同一个人出现两次的情况
"""
import asyncio
import json
import os
import subprocess
import sys
import time
import urllib.request

PORT = 10147
BASE = 'http://127.0.0.1:8100'
CHROME = r"C:\Program Files\Google\Chrome\Application\chrome.exe"
sys.path.insert(0, 'src')
os.environ.setdefault('APP_SECRET', 'local-dev-secret-not-for-production')
from app.app import make_token  # noqa: E402

PROFILE = os.path.join(os.environ.get('TEMP', '.'), 'cdp_i203_%d' % PORT)

JS = r"""
(async () => {
  var sleep=function(ms){return new Promise(function(r){setTimeout(r,ms);});};
  await sleep(1500);
  if(typeof switchPage==='function')switchPage('workbench');
  await sleep(600);
  await openWgModal();
  await sleep(1500);
  var node=ORG_FLAT.find(function(x){return x.id===972296;});
  if(!node)return JSON.stringify({err:'节点不存在'});
  // ① 专项小组「组员」候选池的树
  var cfg=orgApptFilterCfg(node,'member');
  var names=cfg.candidates.map(function(m){return m.name;});
  var tree=orgPersonPickTree(names,'组员');
  function collect(ns,path,out){
    (ns||[]).forEach(function(n){
      var p=path.concat([n.name]);
      (n.members||[]).forEach(function(m){(out[m.name]=out[m.name]||[]).push(p);});
      collect(n.children||[],p,out);
    });
    return out;
  }
  var spMap=collect(tree,[],{});
  // ② 全员树（中心骨干口径 = 不限部门）
  var allNames=(ORG_MEMBERS||[]).filter(function(m){return m.status!=='departed';}).map(function(m){return m.name;});
  var allTree=orgPersonPickTree(allNames,'中心骨干');
  var allMap=collect(allTree,[],{});
  // DOM 复核：打开组员面板，数同名人员行（排除搜索框等）
  editWg(972296);
  await sleep(1200);
  var inp=document.getElementById('g_appt_inp_member');
  if(inp){inp.click();await sleep(1600);}
  var dom={};
  var body=document.getElementById('tp_body');
  if(body){
    [].slice.call(body.querySelectorAll('.tp-box[data-pbox]')).forEach(function(e){
      var nm=e.getAttribute('data-pbox')||'';
      if(nm)dom[nm]=(dom[nm]||0)+1;
    });
  }
  return JSON.stringify({spMap:spMap,allMap:allMap,dom:dom,
    domTotal:body?body.querySelectorAll('.tp-person').length:0,
    domNames:body?[].slice.call(body.querySelectorAll('.tp-person')).map(function(e){return (e.textContent||'').trim();}):[]});
})()
"""


async def main():
    import shutil
    import websockets

    jwt = make_token('admin')
    shutil.rmtree(PROFILE, ignore_errors=True)
    proc = subprocess.Popen(
        [CHROME, '--headless=new', '--disable-gpu', '--no-first-run',
         '--remote-debugging-port=%d' % PORT, '--user-data-dir=' + PROFILE,
         '--no-proxy-server', '--window-size=1440,980', 'about:blank'],
        stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    fails = 0
    total = [0]

    def ok(cond, label, extra=None):
        nonlocal fails
        total[0] += 1
        print(('PASS ' if cond else 'FAIL ') + label
              + ((' | ' + json.dumps(extra, ensure_ascii=False)) if extra is not None else ''))
        if not cond:
            fails += 1

    try:
        for _ in range(60):
            try:
                urllib.request.urlopen('http://127.0.0.1:%d/json/version' % PORT, timeout=2)
                break
            except Exception:
                time.sleep(0.5)
        targets = json.loads(urllib.request.urlopen('http://127.0.0.1:%d/json' % PORT, timeout=5).read())
        ws_url = [x['webSocketDebuggerUrl'] for x in targets if x.get('type') == 'page'][0]
        async with websockets.connect(ws_url, max_size=40 * 1024 * 1024) as ws:
            seq = 0

            async def send(method, params=None):
                nonlocal seq
                seq += 1
                await ws.send(json.dumps({'id': seq, 'method': method, 'params': params or {}}))
                while True:
                    msg = json.loads(await ws.recv())
                    if msg.get('id') == seq:
                        return msg.get('result', {})

            await send('Page.enable'); await send('Runtime.enable'); await send('Network.enable')
            await send('Emulation.setDeviceMetricsOverride',
                       {'width': 1440, 'height': 980, 'deviceScaleFactor': 1, 'mobile': False})
            await send('Network.setCacheDisabled', {'cacheDisabled': True})
            await send('Network.setCookie', {'name': 'tk', 'value': jwt, 'domain': '127.0.0.1',
                                             'path': '/', 'httpOnly': False, 'sameSite': 'Lax'})
            await send('Page.navigate', {'url': BASE + '/?v=%d' % int(time.time())})
            await asyncio.sleep(6)
            r = await send('Runtime.evaluate', {'expression': JS, 'returnByValue': True,
                                                'awaitPromise': True})
            raw = r.get('result', {}).get('value')
            d = json.loads(raw) if raw else {}
            if d.get('err'):
                print('FAIL 探针执行失败:', d['err']); fails += 1
                return fails

            sp = d.get('spMap') or {}
            allm = d.get('allMap') or {}
            dom = d.get('dom') or {}

            # ① 专项组池：每人一次、均在管理部
            dup_sp = {k: v for k, v in sp.items() if len(v) > 1}
            outside = {k: v for k, v in sp.items() if not all(p[-1] == '管理部' for p in v)}
            ok(bool(sp) and not dup_sp, '① 专项组候选无重复', dup_sp)
            ok(not outside, '①b 专项组候选全部挂在管理部下', outside)

            # ② kpl 只在管理部、且仅一次
            kp = allm.get('柯培琳') or []
            ok(len(kp) == 1, '② kpl 在全员树只出现 1 次', kp)
            ok(bool(kp) and kp[0][-1] == '管理部', '②b kpl 挂在管理部（不再挂财务中心）', kp)

            # ③ 中心人员仍保留
            yh = allm.get('余河') or []
            ok(len(yh) == 1 and yh[0][-1] == '财务中心', '③ 余河（部门=财务中心）挂在财务中心', yh)

            # ④/⑤ 多部门时优先部门节点
            jtt = allm.get('计涛涛') or []
            ok(len(jtt) == 1 and jtt[0][-1] == '管理部', '④ 计涛涛落在管理部（优先部门）', jtt)
            zj = allm.get('赵静') or []
            ok(len(zj) == 1 and zj[0][-1] == '资金部', '⑤ 赵静落在资金部（优先部门）', zj)

            # ⑥ 全员树无重复
            dup_all = {k: len(v) for k, v in allm.items() if len(v) > 1}
            ok(not dup_all, '⑥ 全员树无同人多次出现', dup_all)

            # DOM 复核（专项组面板）
            dup_dom = {k: v for k, v in dom.items() if v > 1}
            ok(not dup_dom, '⑦ 面板 DOM 无同名重复行', dup_dom)
            ok(dom.get('柯培琳') == 1, '⑦b 面板里 kpl 只有一行', {'kpl': dom.get('柯培琳')})
            await send('Runtime.evaluate', {'expression': "closeModal('wgModal')"})
            await asyncio.sleep(0.4)
    finally:
        try:
            subprocess.run(['taskkill', '/PID', str(proc.pid), '/F'],
                           stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        except Exception:
            pass
        time.sleep(0.4)
        import shutil as sh
        sh.rmtree(PROFILE, ignore_errors=True)
    print('---- 汇总: PASS %d / FAIL %d' % (total[0] - fails, fails))
    return fails


if __name__ == '__main__':
    sys.exit(1 if asyncio.run(main()) else 0)
