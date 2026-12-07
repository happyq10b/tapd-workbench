# -*- coding: utf-8 -*-
"""T-267i173 探针：人员筛选框组件 PersonFilter 的「可复用性」自测。

不依赖架构管理弹窗：在页面空白处挂两个独立控件（单选 / 多选），
验证组件对外 API（html / open / onConfirm）即可独立工作。

验证：
  ① PersonFilter.html 渲染出只读输入框（自定义 label/placeholder）
  ② 点击 → 打开树面板（假候选走扁平池兜底）
  ③ 单选：勾两人 → 面板仅 1 人；确定 → onConfirm 收到 1 个姓名
  ④ 多选：勾两人 → onConfirm 收到 2 个姓名
  ⑤ 未注册 uid 打开 → 提示且不抛异常
  ⑥ 无 JS 报错
收尾：移除测试 DOM；关闭浏览器 + 删除临时 profile；token 仅内存不落盘。
"""
import asyncio
import json
import os
import subprocess
import sys
import time
import urllib.request

PORT = 9557
CHROME = r"C:\Program Files\Google\Chrome\Application\chrome.exe"
BASE = 'http://127.0.0.1:8100'
OPS = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(os.path.dirname(OPS), 'src'))
os.environ.setdefault('APP_SECRET', 'local-dev-secret-not-for-production')
from app.app import make_token  # noqa: E402

PROFILE = os.path.join(os.environ.get('TEMP', '.'), 'cdp_i173_%d' % PORT)

JS = r'''
(async ()=>{
  var out=[];
  function ok(c,m,d){out.push({ok:!!c,msg:m,detail:d===undefined?null:d});}
  var sleep=function(ms){return new Promise(function(r){setTimeout(r,ms);});};
  try{
    window.__errs=[];
    window.addEventListener('error',function(e){window.__errs.push(String(e.message||e));});
    if(typeof PersonFilter!=='object'){ok(false,'PersonFilter 组件未加载');return out;}
    var CAND=[{id:1,name:'__甲测试',account:'jia01'},{id:2,name:'__乙测试',account:'yi02'}];
    window.__PF={single:null,multi:null};
    var host=document.createElement('div');
    host.id='pf_test_host';
    host.style.cssText='position:fixed;left:10px;top:10px;width:320px;z-index:9999;background:#fff;padding:8px';
    document.body.appendChild(host);
    host.innerHTML=PersonFilter.html({uid:'t_single',label:'测试单选',multiple:false,
        candidates:CAND,selected:[],onConfirm:function(n){window.__PF.single=n;}})
      +PersonFilter.html({uid:'t_multi',label:'测试多选',multiple:true,
        candidates:CAND,selected:[],onConfirm:function(n){window.__PF.multi=n;}});
    var inputs=host.querySelectorAll('input');
    ok(inputs.length===2&&inputs[0].readOnly===true&&inputs[1].readOnly===true,
       '① 组件渲染出只读输入框（两个实例）',inputs.length);
    ok((inputs[0].placeholder||'').indexOf('\u5355\u9009')>=0
       &&(inputs[1].placeholder||'').indexOf('\u591a\u9009')>=0,
       '①b 单选/多选 placeholder 正确',{single:inputs[0].placeholder,multi:inputs[1].placeholder});

    // ② 单选实例：点击 → 面板；勾两人 → 仅 1 人
    inputs[0].click();
    await sleep(500);
    ok(!!TREE_PICK&&TREE_PICK.single===true,'② 单选实例打开面板且 single=true',
       TREE_PICK?TREE_PICK.single:null);
    tpPersonClick(CAND[0].name);
    await sleep(80);
    tpPersonClick(CAND[1].name);
    await sleep(80);
    ok(TREE_PICK.selected.length===1,'③ 单选：勾两人后仅保留 1 人',TREE_PICK.selected.length);
    treePickConfirm();
    await sleep(300);
    ok(Array.isArray(window.__PF.single)&&window.__PF.single.length===1
       &&window.__PF.single[0]===CAND[1].name,
       '③b onConfirm 收到 1 个姓名（后者替换前者）',window.__PF.single);

    // ④ 多选实例：勾两人 → 回调 2 人
    inputs[1].click();
    await sleep(500);
    ok(!!TREE_PICK&&TREE_PICK.single!==true,'④ 多选实例面板 single=false',
       TREE_PICK?TREE_PICK.single:null);
    tpPersonClick(CAND[0].name);
    await sleep(80);
    tpPersonClick(CAND[1].name);
    await sleep(80);
    treePickConfirm();
    await sleep(300);
    ok(Array.isArray(window.__PF.multi)&&window.__PF.multi.length===2,
       '④b onConfirm 收到 2 个姓名',window.__PF.multi);

    // ⑤ 未注册 uid
    var before=(window.__errs||[]).length;
    PersonFilter.open('__not_exist__',inputs[0]);
    await sleep(150);
    ok((window.__errs||[]).length===before,'⑤ 未注册 uid 不抛异常（仅提示）',
       (window.__errs||[]).slice(0,2));

    host.remove();
    if(typeof closeTreePick==='function')closeTreePick();
    ok((window.__errs||[]).length===0,'⑥ 无 JS 报错',(window.__errs||[]).slice(0,3));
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
