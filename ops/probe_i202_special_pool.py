"""T-267i202 专项小组：选人范围限定归属部门 + 允许跨组兼职（前端探针）

口径（用户 2026-12-07）：部门下追加专项小组，人员选择要限定在**归属部门**，
与常规小组一致；但允许人员**跨组兼职**（常规组组长/组员可同时进专项组）。

夹具：临时在「管理部」下建一个专项小组（无任何任命）→ 避免真实节点的人员变动影响断言；
测后硬删除（零残留）。

断言：
  ① 夹具节点类型 = 专项小组
  ② 组员候选仅限管理部成员
  ③ 组员候选**包含**其他常规组的组长（跨组兼职放行）
  ④ 组员候选**包含**其他常规组的组员（跨组兼职放行）
  ⑤ 组员候选**不含**部门长（i175 仍生效）
  ⑥ 组员候选**不含**其他部门成员
  ⑦ 组长候选同样仅限本部门
  ⑧ 组长候选含跨组组长（可兼任）
  ⑨ 选人树不出现其他部门
  ⑩ 选人树包含管理部路径
"""
import asyncio
import json
import os
import sqlite3
import subprocess
import sys
import time
import urllib.error
import urllib.request

PORT = 10127
BASE = 'http://127.0.0.1:8100'
CHROME = r"C:\Program Files\Google\Chrome\Application\chrome.exe"
sys.path.insert(0, 'src')
os.environ.setdefault('APP_SECRET', 'local-dev-secret-not-for-production')
from app.app import make_token  # noqa: E402

DB = os.path.abspath(os.path.join(os.path.dirname(__file__), '..', 'src', 'app.db'))
PROFILE = os.path.join(os.environ.get('TEMP', '.'), 'cdp_i202_%d' % PORT)
TOKEN = make_token('admin')

JS = r"""
(async () => {
  var sleep=function(ms){return new Promise(function(r){setTimeout(r,ms);});};
  await sleep(1500);
  if(typeof switchPage==='function')switchPage('workbench');
  await sleep(600);
  await openWgModal();
  await sleep(1500);
  var node=ORG_FLAT.find(function(x){return x.id===__FIX_NID__;});
  if(!node)return JSON.stringify({err:'夹具节点不存在'});
  editWg(__FIX_NID__);
  await sleep(1200);
  // 实际选人池 = 组件配置里的 candidates（含 i175 剔除部门长等业务规则）
  var mem=orgApptFilterCfg(node,'member').candidates.map(function(m){return m.name;});
  var lead=orgApptFilterCfg(node,'group_leader').candidates.map(function(m){return m.name;});
  var nodeType=node.node_type;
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


def api(path, method='GET', body=None):
    r = urllib.request.Request(
        BASE + path, method=method,
        headers={'Authorization': 'Bearer ' + TOKEN, 'Content-Type': 'application/json'},
        data=json.dumps(body).encode() if body is not None else None)
    try:
        resp = urllib.request.urlopen(r, timeout=20)
        return resp.status, json.loads(resp.read() or b'{}')
    except urllib.error.HTTPError as e:
        try:
            return e.code, json.loads(e.read().decode())
        except Exception:
            return e.code, {}


def main():
    name = '__probe_i202_ui_%d' % int(time.time())
    st, b = api('/api/org/nodes', 'POST',
                {'name': name, 'node_type': 'special', 'parent_id': 2, 'function': ''})
    nid = b.get('id')
    print('夹具节点:', name, '→', st, nid)
    if not nid:
        print('FAIL 夹具创建失败:', b)
        return 1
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
        fails += asyncio.run(_browser(nid, ok))
    finally:
        st, b = api('/api/org/nodes/%d' % nid, 'DELETE')
        print('夹具删除(API):', st)
        try:
            c = sqlite3.connect(DB, timeout=20)
            c.execute('PRAGMA busy_timeout=20000')
            c.execute('DELETE FROM org_appointments WHERE node_id=?', (nid,))
            wg = c.execute('SELECT wg_id FROM org_nodes WHERE id=?', (nid,)).fetchone()
            c.execute('DELETE FROM org_nodes WHERE id=?', (nid,))
            if wg and wg[0]:
                c.execute('DELETE FROM workgroups WHERE id=?', (wg[0],))
            c.commit()
            left = c.execute("SELECT COUNT(*) FROM org_nodes WHERE name=?", (name,)).fetchone()[0]
            c.close()
            print('零残留:', 'PASS' if left == 0 else 'FAIL', '(%d)' % left)
        except Exception as e:
            print('硬删除失败（软删已执行）:', e)
    print('---- 汇总: PASS %d / FAIL %d' % (total[0] - fails, fails))
    return fails


async def _browser(nid, ok):
    import shutil
    import websockets

    fails = 0
    shutil.rmtree(PROFILE, ignore_errors=True)
    proc = subprocess.Popen(
        [CHROME, '--headless=new', '--disable-gpu', '--no-first-run',
         '--remote-debugging-port=%d' % PORT, '--user-data-dir=' + PROFILE,
         '--no-proxy-server', '--window-size=1440,980', 'about:blank'],
        stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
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
            await send('Network.setCookie', {'name': 'tk', 'value': TOKEN, 'domain': '127.0.0.1',
                                             'path': '/', 'httpOnly': False, 'sameSite': 'Lax'})
            await send('Page.navigate', {'url': BASE + '/?v=%d' % int(time.time())})
            await asyncio.sleep(6)
            r = await send('Runtime.evaluate',
                           {'expression': JS.replace('__FIX_NID__', str(nid)),
                            'returnByValue': True, 'awaitPromise': True})
            raw = r.get('result', {}).get('value')
            d = json.loads(raw) if raw else {}
            if d.get('err'):
                ok(False, '探针执行失败: ' + d['err']); return 1

            DEPT = ['苏春景', '杜诗煜', '张珊珊', '贺凡成', '施志娴', '林雅铭', '柯培琳', '计涛涛']
            LEADERS = ['贺凡成', '张珊珊', '柯培琳', '杜诗煜']       # 其他常规组组长
            MEMBERS = ['苏春景', '施志娴', '林雅铭']                  # 其他常规组组员

            ok(d.get('nodeType') == 'special', '① 夹具节点类型=专项小组', d.get('nodeType'))
            mem = d.get('mem') or []
            ok(bool(mem) and all(n in DEPT for n in mem), '② 组员候选仅限管理部成员', mem)
            ok(any(n in mem for n in LEADERS), '③ 跨组兼职：其他常规组组长可进专项组',
               [n for n in LEADERS if n in mem])
            ok(any(n in mem for n in MEMBERS), '④ 跨组兼职：其他常规组组员可进专项组',
               [n for n in MEMBERS if n in mem])
            ok('计涛涛' not in mem, '⑤ 部门长仍在候选外（i175 不冲突）', '计涛涛' in mem)
            ok(not [n for n in mem if n not in DEPT], '⑥ 不含其他部门成员',
               [n for n in mem if n not in DEPT])
            lead = d.get('lead') or []
            ok(bool(lead) and all(n in DEPT for n in lead), '⑦ 组长候选同样仅限本部门', lead)
            ok(any(n in lead for n in LEADERS), '⑧ 组长候选含跨组组长（可兼任）',
               [n for n in LEADERS if n in lead])

            panel_text = ' '.join((d.get('panelNames') or []) + (d.get('panelNodes') or []))
            bad = [x for x in ('核算部', '总账部', '资金部', '商务部') if x in panel_text]
            ok(not bad, '⑨ 选人树不出现其他部门', {'panel': panel_text[:160], 'bad': bad})
            ok('管理部' in panel_text, '⑩ 选人树包含管理部路径', panel_text[:100])

            await send('Runtime.evaluate', {'expression': "closeModal('wgModal')"})
            await asyncio.sleep(0.4)
    finally:
        try:
            subprocess.run(['taskkill', '/PID', str(proc.pid), '/F'],
                           stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        except Exception:
            pass
        time.sleep(0.4)
        shutil.rmtree(PROFILE, ignore_errors=True)
    return fails


if __name__ == '__main__':
    sys.exit(1 if main() else 0)
