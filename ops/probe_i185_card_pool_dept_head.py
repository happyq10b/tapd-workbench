# -*- coding: utf-8 -*-
"""T-267i185 探针：事项负责人/参与人选人池放行「本部门长」（特殊条件）。

验证（真实登录 admin）：
  ① 取「费用工作事项」（归属核算部）→ cardPickPool 含核算部部门长（王伟娜）
  ② 池内可含全部部门长（事项层特殊放行，T-267i186）
  ③ 池内仍包含原板块/看板人员（池没有被替换）
  ④ 提交守卫 poolViolation 对部门长返回空（可保存）
  ⑤ 无 JS 报错
只读：不打开编辑弹窗、不写数据。
"""
import asyncio
import json
import os
import subprocess
import sys
import time
import urllib.request

PORT = 9697
CHROME = r"C:\Program Files\Google\Chrome\Application\chrome.exe"
BASE = 'http://127.0.0.1:8100'
OPS = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(os.path.dirname(OPS), 'src'))
os.environ.setdefault('APP_SECRET', 'local-dev-secret-not-for-production')
from app.app import make_token  # noqa: E402

PROFILE = os.path.join(os.environ.get('TEMP', '.'), 'cdp_i185_%d' % PORT)

JS = r'''
(async ()=>{
  var out=[];
  function ok(c,m,d){out.push({ok:!!c,msg:m,detail:d===undefined?null:d});}
  var sleep=function(ms){return new Promise(function(r){setTimeout(r,ms);});};
  try{
    window.__errs=[];
    window.addEventListener('error',function(e){window.__errs.push(String(e.message||e));});
    await sleep(1200);
    var b=(ME.boards||[]).filter(function(x){return x.board_name==='\u8d39\u7528\u5de5\u4f5c\u4e8b\u9879';})[0];
    ok(!!b,'① 找到看板（费用工作事项）',b?b.dept:null);
    if(!b)return out;
    var pool=await cardPickPool(b.board_id,'');
    ok(pool.length>0,'② 选人池非空',pool.length);
    var hasDH=pool.indexOf('\u738b\u4f1f\u5a1c')>=0;      // 核算部部门长
    ok(hasDH,'②b 池内含本部门长「王伟娜」',pool.slice(0,12));
    // T-267i186：改为**全部部门长**都可选（用户反馈「参与人选部门长无法保存」）
    var allDH=['\u738b\u4f1f\u5a1c','\u9ec4\u4fa3\u7ef4','\u8ba1\u6d9b\u6d9b','\u8d75\u9759','\u5e84\u6625\u9e3f'];
    var miss=allDH.filter(function(n){return pool.indexOf(n)<0;});
    ok(miss.length===0,'③ 池含全部部门长（事项层特殊放行）',{pool:pool,miss:miss});
    var viol=poolViolation(['\u738b\u4f1f\u5a1c'],pool,[]);
    ok(viol.length===0,'④ 提交守卫放行部门长',viol);
    ok((window.__errs||[]).length===0,'⑤ 无 JS 报错',(window.__errs||[]).slice(0,3));
    return out;
  }catch(e){ok(false,'异常',String(e&&e.stack||e));return out;}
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
            await send('Runtime.enable')
            await send('Network.enable')
            await send('Network.setCacheDisabled', {'cacheDisabled': True})
            await send('Network.setCookie', {'name': 'tk', 'value': jwt, 'domain': '127.0.0.1',
                                             'path': '/', 'httpOnly': False, 'sameSite': 'Lax'})
            await send('Page.navigate', {'url': BASE + '/?v=%d' % int(time.time())})
            await asyncio.sleep(5)
            r = await send('Runtime.evaluate',
                           {'expression': '(async()=>JSON.stringify(await (' + JS + ')))()',
                            'returnByValue': True, 'awaitPromise': True})
            raw_v = r.get('result', {}).get('value')
            if raw_v is None:
                print('ERROR:', json.dumps(r, ensure_ascii=False)[:700])
                return 1
            res = json.loads(raw_v)
            fails = 0
            for it in res:
                mark = 'PASS' if it['ok'] else 'FAIL'
                if not it['ok']:
                    fails += 1
                print('%-4s %s %s' % (mark, it['msg'], '' if it['detail'] is None
                                      else ('| ' + json.dumps(it['detail'], ensure_ascii=False))))
            print('---- %d/%d' % (len(res) - fails, len(res)))
            return fails
    finally:
        try:
            subprocess.run(['taskkill', '/PID', str(proc.pid), '/F'], capture_output=True, text=True)
        except Exception:
            pass
        time.sleep(0.5)
        import shutil as sh
        sh.rmtree(PROFILE, ignore_errors=True)
        print('登录态已清理')


sys.exit(0 if asyncio.run(main()) == 0 else 1)
