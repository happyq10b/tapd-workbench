# -*- coding: utf-8 -*-
"""T-242 验证（CDP）：综合看板弹窗「按架构选方案」+ 不再要求先选架构。

① 未选任何架构（ARCH_SEL 空）也能打开方案弹窗（旧逻辑会 toast 拦下）
② 弹窗按架构分组展示（两个架构 → 两个组标题）
③ 同一架构内单选：勾 A2 → A1 自动取消
④ 不同架构可共存：勾 A2 后，另一架构的 B1 仍保持勾选
⑤ 确定 → 每个架构各 POST 一次、进入的 nodeIds = 有选中的架构（[4,5]）
⑥ 一个都不选 → 不进入综合模式、弹窗留在原地
⑦ POST 体每架构只有一个 scheme id（后端单选的兜底口径）

全部在页面内 stub `api`，不写库、不起夹具。
"""
import asyncio, json, os, shutil, subprocess, sys, time, urllib.request

sys.path.insert(0, r'E:/WB缓存/2026-10-26-15-55-08/src')
sys.path.insert(0, r'E:/WB缓存/2026-10-26-15-55-08/ops')
os.environ.setdefault('APP_SECRET', 'local-dev-secret-not-for-production')
from app.app import make_token

TOK = make_token('admin')
BASE = 'http://127.0.0.1:8100'
OK = []


def ok(cond, label):
    OK.append(bool(cond))
    print(('PASS ' if cond else 'FAIL ') + label)


STUB_ITEMS = [
    {'dept_node_id': 4, 'dept_name': '核算部', 'can_edit': True, 'schemes': [
        {'id': 901, 'name': '核算默认', 'owner': 'admin', 'owner_name': '管理员',
         'self': True, 'cols_count': 9, 'status': 'active'},
        {'id': 902, 'name': '核算方案2', 'owner': 'lsy', 'owner_name': '林姝言',
         'self': False, 'cols_count': 3, 'status': 'exited'}]},
    {'dept_node_id': 5, 'dept_name': '总账部', 'can_edit': True, 'schemes': [
        {'id': 903, 'name': '总账方案A', 'owner': 'hly', 'owner_name': '黄丽云',
         'self': False, 'cols_count': 6, 'status': 'exited'}]},
]


async def main():
    profile = os.path.join(os.environ.get('TEMP', '.'), 'cdp_t242')
    shutil.rmtree(profile, ignore_errors=True)
    proc = subprocess.Popen([r'C:\Program Files\Google\Chrome\Application\chrome.exe', '--headless=new',
                             '--disable-gpu', '--no-first-run', '--window-size=1440,900',
                             '--remote-debugging-port=9714', '--user-data-dir=' + profile, 'about:blank'],
                            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    w = None
    try:
        for _ in range(60):
            try:
                urllib.request.urlopen('http://127.0.0.1:9714/json/version', timeout=2)
                break
            except Exception:
                time.sleep(0.5)
        import websockets
        targets = json.loads(urllib.request.urlopen('http://127.0.0.1:9714/json', timeout=5).read())
        ws = [t['webSocketDebuggerUrl'] for t in targets if t.get('type') == 'page'][0]
        w = await websockets.connect(ws, max_size=50 * 1024 * 1024)
        pending, seq = {}, [0]

        async def reader():
            try:
                while True:
                    m = json.loads(await w.recv())
                    if m.get('id') is not None and m['id'] in pending:
                        f = pending.pop(m['id'])
                        if f and not f.done():
                            f.set_result(m)
            except Exception:
                pass

        async def send(mm, p=None):
            seq[0] += 1
            f = asyncio.get_event_loop().create_future()
            pending[seq[0]] = f
            await w.send(json.dumps({'id': seq[0], 'method': mm, 'params': p or {}}))
            return (await asyncio.wait_for(f, timeout=30)).get('result', {})

        async def ev(e, aw=False):
            r = await send('Runtime.evaluate', {'expression': e, 'returnByValue': True, 'awaitPromise': aw})
            if r.get('exceptionDetails'):
                return {'__error__': json.dumps(r['exceptionDetails'].get('exception', {}), ensure_ascii=False)[:300]}
            return r.get('result', {}).get('value')

        asyncio.get_event_loop().create_task(reader())
        await send('Page.enable')
        await send('Runtime.enable')
        await send('Page.navigate', {'url': BASE + '/'})
        await asyncio.sleep(1)
        await ev("document.cookie=%s;location.href='/'" % json.dumps('tk=%s; path=/; Max-Age=86400' % TOK))
        for _ in range(90):
            await asyncio.sleep(0.5)
            if await ev("typeof ME!=='undefined'&&!!ME") is True:
                break
        await asyncio.sleep(2)

        setup = ("(async function(){"
                 "window.__posts=[];"
                 "window.__bakApi=window.api;"
                 "window.api=async function(path,opt){"
                 "  if(path==='/api/syn-my-schemes') return {items:" + json.dumps(STUB_ITEMS, ensure_ascii=False) + "};"
                 "  if(path.indexOf('/api/syn-my-schemes/')===0){window.__posts.push([path,(opt&&opt.body)||'']);return {ok:true};}"
                 "  if(path.indexOf('/api/syn-boards')===0){return {boards:[{board_id:'__T242_B1'}],col_whitelist:[],free_boards:[]};}"
                 "  return window.__bakApi(path,opt);"
                 "};"
                 "SYN_MODE=null;"
                 "if(window.ARCH_SEL)ARCH_SEL.clear();"
                 "await toggleSynMode();"
                 "await new Promise(function(r){setTimeout(r,200);});"
                 "var heads=[].slice.call(document.querySelectorAll('#synMyList div')).map(function(x){return x.textContent.trim();});"
                 "return {open:getComputedStyle(document.getElementById('synMyModal')).display!=='none',"
                 " items:(SYN_MY&&SYN_MY.items)?SYN_MY.items.length:0,heads:heads};"
                 "})()")
        r1 = await ev(setup, aw=True)
        ok(isinstance(r1, dict) and r1.get('open') is True and r1.get('items') == 2,
           '① 未选架构也能打开弹窗（ARCH_SEL 空 → open=%s items=%s）' % ((r1 or {}).get('open'), (r1 or {}).get('items')))
        heads = [h for h in (r1 or {}).get('heads', []) if h]
        ok('核算部' in heads and '总账部' in heads,
           '② 按架构分组展示（组标题：%s）' % heads)

        r2 = await ev("""(function(){
          synMyToggle(903,true);           // 总账部 B1
          synMyToggle(902,true);           // 核算部 A2 → A1 应被取消
          var p=SYN_MY.pick;
          return {a1:!!p[901], a2:!!p[902], b1:!!p[903]};
        })()""")
        ok(isinstance(r2, dict) and r2.get('a1') is False and r2.get('a2') is True,
           '③ 同架构内单选互斥（勾 A2 → A1 取消：%s）' % r2)
        ok(isinstance(r2, dict) and r2.get('b1') is True,
           '④ 不同架构共存（A2 勾选后 B1 仍勾：%s）' % r2)

        r3 = await ev("""(async function(){
          await synMyApply();
          await new Promise(function(r){setTimeout(r,300);});
          return {posts:window.__posts.map(function(x){return [x[0],JSON.parse(x[1]||'{}').scheme_ids];}),
                  syn:SYN_MODE?SYN_MODE.nodeIds:null};
        })()""", aw=True)
        posts = (r3 or {}).get('posts') or []
        ok(isinstance(r3, dict) and len(posts) == 2,
           '⑤ 确定后每个架构各 POST 一次（%s）' % posts)
        ok(all(len(p[1]) == 1 for p in posts) if posts else False,
           '⑦ 每次 POST 只带 1 个方案 id（单选的落库兜底：%s）' % posts)
        ok(r3.get('syn') == [4, 5],
           '⑤ 进入的架构 = 有选中的两个（nodeIds=%s）' % ((r3 or {}).get('syn'),))

        r4 = await ev("""(async function(){
          exitSynMode();
          await new Promise(function(r){setTimeout(r,200);});
          await toggleSynMode();            // 重开弹窗（正常模式下）
          await new Promise(function(r){setTimeout(r,200);});
          synMyToggle(901,false); synMyToggle(902,false); synMyToggle(903,false);
          await synMyApply();
          await new Promise(function(r){setTimeout(r,200);});
          var out={syn:!!SYN_MODE, modal:document.getElementById('synMyModal').style.display};
          window.api=window.__bakApi;
          closeModal('synMyModal'); SYN_MY=null;
          return out;
        })()""", aw=True)
        ok(isinstance(r4, dict) and r4.get('syn') is False and r4.get('modal') == 'none',
           '⑥ 全部不选 + 确定 → 不开综合视图、弹窗关闭（= 普通看板：%s）' % r4)

        # ⑥-b 综合模式中全部不选 → 等于点【普通看板】退出
        r4b = await ev("""(async function(){
          window.__bakApi2=window.api;
          window.api=async function(path,opt){
            if(path==='/api/syn-my-schemes')return {items:%s};
            if(path.indexOf('/api/syn-my-schemes/')===0)return {ok:true};
            return window.__bakApi2(path,opt);
          };
          SYN_MODE={name:'核算部',names:['核算部'],nodeIds:[4]};
          applySynBtn();
          try{ await synPickAndEnter(); }catch(e){ window.__e=(e&&e.message)||String(e); }
          await new Promise(function(r){setTimeout(r,200);});
          synMyToggle(901,false); synMyToggle(902,false);
          var before=document.getElementById('synMyModal').style.display;
          await synMyApply();
          await new Promise(function(r){setTimeout(r,250);});
          var out={before:before, syn:!!SYN_MODE, modal:document.getElementById('synMyModal').style.display,
                   on:document.getElementById('bandSynBtn').classList.contains('on'),
                   myN:(SYN_MY&&SYN_MY.items)?SYN_MY.items.length:-1, err:window.__e||null};
          window.api=window.__bakApi2; closeModal('synMyModal'); SYN_MY=null;
          return out;
        })()""" % json.dumps(STUB_ITEMS, ensure_ascii=False), aw=True)
        ok(isinstance(r4b, dict) and r4b.get('before') == 'flex' and r4b.get('syn') is False
           and r4b.get('modal') == 'none' and r4b.get('on') is False,
           '⑥-b 综合模式中全部不选 + 确定 → 退出综合模式（%s）' % r4b)

    finally:
        try:
            if w:
                await w.close()
        except Exception:
            pass
        proc.terminate()
        try:
            proc.wait(timeout=10)
        except Exception:
            proc.kill()


if __name__ == '__main__':
    asyncio.run(main())
    print('结果: %d PASS / %d FAIL' % (sum(1 for x in OK if x), sum(1 for x in OK if not x)))
    sys.exit(0 if all(OK) else 1)
