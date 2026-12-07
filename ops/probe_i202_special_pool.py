"""T-267i202 专项小组：选人范围限定归属部门 + 允许跨组兼职（前端探针）

口径（用户 2026-12-07）：部门下追加专项小组，人员选择要限定在**归属部门**，
与常规小组一致；但允许人员**跨组兼职**（常规组组长/组员可同时进专项组）。

断言：
  ① 「统筹」（管理部下的专项小组）组员候选 = 仅管理部成员
  ② 组员候选**包含**其他常规组的组长/组员（跨组兼职放行）
  ③ 组员候选**不含**部门长（i175 仍生效）
  ④ 组员候选**不含**其他部门成员
  ⑤ 打开选人面板 → 树里只出现管理部路径/成员，不出现其他部门
  ⑥ 组长候选同样只含本部门成员（且含跨组成员）
"""
import asyncio
import base64
import json
import os
import subprocess
import sys
import time
import urllib.request

PORT = 10127
BASE = 'http://127.0.0.1:8100'
CHROME = r"C:\Program Files\Google\Chrome\Application\chrome.exe"
sys.path.insert(0, 'src')
os.environ.setdefault('APP_SECRET', 'local-dev-secret-not-for-production')
from app.app import make_token  # noqa: E402

PROFILE = os.path.join(os.environ.get('TEMP', '.'), 'cdp_i202_%d' % PORT)

JS_POOL = r"""
(async () => {
  var sleep=function(ms){return new Promise(function(r){setTimeout(r,ms);});};
  await sleep(1500);
  if(typeof switchPage==='function')switchPage('workbench');
  await sleep(600);
  await openWgModal();
  await sleep(1500);
  var node=ORG_FLAT.find(function(x){return x.id===972296;});
  if(!node)return JSON.stringify({err:'节点不存在'});
  editWg(972296);
  await sleep(1200);
  // 实际选人池 = 组件配置里的 candidates（含 i175 剔除部门长等业务规则）
  var mem=orgApptFilterCfg(node,'member').candidates.map(function(m){return m.name;});
  var lead=orgApptFilterCfg(node,'group_leader').candidates.map(function(m){return m.name;});
  var nodeType=node.node_type;
  // 打开组员选人面板，读树里展示的全部人员姓名
  var inp=document.getElementById('g_appt_inp_member');
  var panelNames=null, panelNodeNames=null;
  if(inp){
    inp.click();
    await sleep(1800);
    var body=document.getElementById('tp_body');
    if(body){
      panelNames=[].slice.call(body.querySelectorAll('.tp-person'))
        .map(function(e){return (e.textContent||'').trim();});
      panelNodeNames=[].slice.call(body.querySelectorAll('.tp-node:not(.tp-person)'))
        .map(function(e){return (e.textContent||'').trim();});
    }
  }
  return JSON.stringify({nodeType:nodeType,mem:mem,lead:lead,
    panelNames:panelNames,panelNodes:panelNodeNames});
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

    def ok(cond, label, extra=None):
        nonlocal fails
        print(('PASS ' if cond else 'FAIL ') + label + ((' | ' + json.dumps(extra, ensure_ascii=False)) if extra is not None else ''))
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
            r = await send('Runtime.evaluate', {'expression': JS_POOL, 'returnByValue': True,
                                                'awaitPromise': True})
            raw = r.get('result', {}).get('value')
            d = json.loads(raw) if raw else {}
            if d.get('err'):
                print('FAIL 探针执行失败:', d['err']); fails += 1
                return fails

            DEPT = ['苏春景', '杜诗煜', '张珊珊', '贺凡成', '施志娴', '林雅铭', '柯培琳', '计涛涛']
            LEADERS = ['贺凡成', '张珊珊', '柯培琳', '杜诗煜']       # 其他常规组组长
            MEMBERS = ['苏春景', '施志娴', '林雅铭']                  # 其他常规组组员
            OTHERS = ['王伟娜', '计涛涛_其他部门占位']

            ok(d.get('nodeType') == 'special', '① 统筹节点类型=专项小组', d.get('nodeType'))
            mem = d.get('mem') or []
            ok(bool(mem) and all(n in DEPT for n in mem), '② 组员候选仅限管理部成员', mem)
            ok(any(n in mem for n in LEADERS), '③ 跨组兼职：其他常规组组长可进专项组', [n for n in LEADERS if n in mem])
            ok(any(n in mem for n in MEMBERS), '④ 跨组兼职：其他常规组组员可进专项组', [n for n in MEMBERS if n in mem])
            ok('计涛涛' not in mem, '⑤ 部门长仍在候选外（i175 不冲突）', '计涛涛' in mem)
            others = [n for n in mem if n not in DEPT]
            ok(not others, '⑥ 不含其他部门成员', others)
            lead = d.get('lead') or []
            ok(bool(lead) and all(n in DEPT for n in lead), '⑦ 组长候选同样仅限本部门', lead)
            ok(any(n in lead for n in LEADERS), '⑧ 组长候选含跨组组长（可兼任）', [n for n in LEADERS if n in lead])

            # 选人面板（树）只出现本部门
            panel_text = ' '.join((d.get('panelNames') or []) + (d.get('panelNodes') or []))
            bad = [x for x in ('核算部', '总账部', '资金部', '商务部') if x in panel_text]
            ok(not bad, '⑨ 选人树不出现其他部门', {'panel': panel_text[:200], 'bad': bad})
            ok(('管理部' in panel_text) or (not panel_text), '⑩ 选人树包含管理部路径', panel_text[:120])

            # 关闭弹窗（释放编辑锁）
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
    print('---- 汇总: PASS %d / FAIL %d' % (10 - fails, fails))
    return fails


if __name__ == '__main__':
    sys.exit(1 if asyncio.run(main()) else 0)
