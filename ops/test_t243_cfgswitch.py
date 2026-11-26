# -*- coding: utf-8 -*-
"""T-243 验证（CDP）：综合看板配置弹窗的**架构切换联动**。

背景：普通模式（#129d 后配置按钮常驻，SYN_MODE=null）下，旧 `synCfgSwitchTo`
第一行就读 `SYN_MODE.nodeIds` → TypeError，切换整个失效（选了没反应）。

① 普通模式下切换架构：SYN_CFG.dept_node_id / 标题架构名同步
② 方案列表换成新架构的方案（chips 名称与 API 一致）
③ 方案编辑器索引复位、勾选集合按新架构方案重新装载（无旧架构残留）
④ 切回原架构：方案与勾选回到原样
⑤ 有未保存修改时切换 → confirm 拦截；取消则下拉回退、架构不变
⑥ 同意后确实切换
⑦ 保存时提交的是**新架构**（PUT 路径 /dept_node_id、方案属于新架构）
⑧ 保存成功后弹窗**保持打开**（T-244）
⑨ 保存后当前配置状态保留（方案条/勾选/索引不变）
⑩ 保存后装载快照刷新（不再被判为未保存修改）

只 stub PUT（不写库）；其余真实接口。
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


def api_get(path):
    req = urllib.request.Request(BASE + path)
    req.add_header('Authorization', 'Bearer ' + TOK)
    with urllib.request.urlopen(req, timeout=15) as r:
        return json.loads(r.read().decode())


async def main():
    # 参考数据：两个架构各自的方案名
    cfg4 = api_get('/api/syn-config?dept_node_id=4')
    cfg1 = api_get('/api/syn-config?dept_node_id=1')
    names4 = [s['name'] for s in cfg4.get('schemes', [])]
    names1 = [s['name'] for s in cfg1.get('schemes', [])]
    if not names4 or not names1:
        raise SystemExit('前置数据不足：#4 方案=%s #1 方案=%s' % (names4, names1))

    profile = os.path.join(os.environ.get('TEMP', '.'), 'cdp_t243')
    shutil.rmtree(profile, ignore_errors=True)
    proc = subprocess.Popen([r'C:\Program Files\Google\Chrome\Application\chrome.exe', '--headless=new',
                             '--disable-gpu', '--no-first-run', '--window-size=1440,900',
                             '--remote-debugging-port=9718', '--user-data-dir=' + profile, 'about:blank'],
                            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    w = None
    try:
        for _ in range(60):
            try:
                urllib.request.urlopen('http://127.0.0.1:9718/json/version', timeout=2)
                break
            except Exception:
                time.sleep(0.5)
        import websockets
        targets = json.loads(urllib.request.urlopen('http://127.0.0.1:9718/json', timeout=5).read())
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
                return {'__error__': r['exceptionDetails'].get('text')}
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

        probe = ("(function(){var sel=document.getElementById('syn_cfg_dept_sel');"
                 "return {dept:SYN_CFG?SYN_CFG.dept_node_id:null,"
                 " name:SYN_CFG?SYN_CFG.dept_name:null,"
                 " chips:[].slice.call(document.querySelectorAll('#syn_scheme_chips .syn-scheme-chip b')).map(function(x){return x.textContent}),"
                 " names:(SYN_SCHEMES||[]).map(function(s){return s.name}),idx:SYN_SCHEME_IDX,"
                 " checked:SYN_CHECKED.size, selVal:sel?sel.value:null,"
                 " modal:getComputedStyle(document.getElementById('synConfigModal')).display};})()")

        # ① 普通模式打开（SYN_MODE=null）
        r0 = await ev("(async function(){SYN_MODE=null;await openSynConfigModal(4);"
                      "await new Promise(function(r){setTimeout(r,300);});return " + probe + ";})()", aw=True)
        ok(isinstance(r0, dict) and r0.get('dept') == 4 and r0.get('modal') == 'flex',
           '⓪ 普通模式（SYN_MODE=null）能打开配置弹窗（%s）' % {k: (r0 or {}).get(k) for k in ('dept', 'modal')})
        ok(r0.get('chips') == names4, '⓪-#4 方案列表 = 核算部方案（%s vs %s）' % (r0.get('chips'), names4))

        # ② 切换到 #1（财务中心）
        r1 = await ev("(async function(){await synCfgSwitchTo(1);"
                      "await new Promise(function(r){setTimeout(r,600);});return " + probe + ";})()", aw=True)
        ok(isinstance(r1, dict) and r1.get('dept') == 1 and r1.get('name') == '财务中心',
           '① 切到 #1：配置对象与标题同步（dept=%s name=%s）' % ((r1 or {}).get('dept'), (r1 or {}).get('name')))
        ok(r1.get('chips') == names1, '② 方案列表换成财务中心的方案（%s vs %s）' % (r1.get('chips'), names1))
        ok(r1.get('selVal') == '1' and r1.get('idx') == 0,
           '② 下拉值=1、方案索引复位（selVal=%s idx=%s）' % ((r1 or {}).get('selVal'), (r1 or {}).get('idx')))

        # ③ 勾选集合按新架构方案装载（等于该方案 columns 数；空白名单=全板块）
        #    T-244 起装载先按**作用域**裁剪（中心级不含部门节点）→ 期望 = 交集，
        #    交集为空时回落「全部板块」（= 作用域内全部板块）。
        sch1 = cfg1['schemes'][0]
        cols1 = sch1.get('columns') or []
        if isinstance(cols1, str):
            cols1 = [x for x in cols1.split(',') if x]
        scope1 = {c['col_key'] for b in (cfg1.get('all_boards') or [])
                  for c in (b.get('columns') or [])}
        kept1 = [k for k in cols1 if k in scope1]
        expect_checked = len(kept1) or len(scope1)
        ok(r1.get('checked') == expect_checked,
           '③ 勾选集合按新架构方案重载（checked=%s 期望=%s）' % ((r1 or {}).get('checked'), expect_checked))

        # ④ 切回 #4
        r2 = await ev("(async function(){await synCfgSwitchTo(4);"
                      "await new Promise(function(r){setTimeout(r,600);});return " + probe + ";})()", aw=True)
        ok(isinstance(r2, dict) and r2.get('dept') == 4 and r2.get('chips') == names4,
           '④ 切回 #4：方案与勾选回原架构（dept=%s chips=%s）' % ((r2 or {}).get('dept'), (r2 or {}).get('chips')))

        # ⑤ 有未保存修改 → confirm 拦截
        r3 = await ev("""(async function(){
          var bak=window.confirm; var asked=0;
          SYN_SCHEMES[0].name=SYN_SCHEMES[0].name+'改';
          window.confirm=function(msg){asked++;return false;};
          await synCfgSwitchTo(1);
          await new Promise(function(r){setTimeout(r,500);});
          var out={dept:SYN_CFG.dept_node_id,selVal:(document.getElementById('syn_cfg_dept_sel')||{}).value,
                   asked:asked};
          window.confirm=bak;
          return out;
        })()""", aw=True)
        ok(isinstance(r3, dict) and r3.get('asked') == 1 and r3.get('dept') == 4 and r3.get('selVal') == '4',
           '⑤ 未保存修改 + 取消 → 不切换、下拉回退（%s）' % r3)

        # ⑥ 同意切换
        r4 = await ev("""(async function(){
          var bak=window.confirm; window.confirm=function(){return true;};
          await synCfgSwitchTo(1);
          await new Promise(function(r){setTimeout(r,600);});
          var out={dept:SYN_CFG.dept_node_id, selVal:(document.getElementById('syn_cfg_dept_sel')||{}).value,
                   chips:[].slice.call(document.querySelectorAll('#syn_scheme_chips .syn-scheme-chip b')).map(function(x){return x.textContent})};
          window.confirm=bak;
          return out;
        })()""", aw=True)
        ok(isinstance(r4, dict) and r4.get('dept') == 1 and r4.get('selVal') == '1' and r4.get('chips') == names1,
           '⑥ 同意后切换生效（%s）' % r4)

        # ⑦ 保存提交的是新架构；保存成功后弹窗**保持打开**且状态保留（T-244）
        r5 = await ev("""(async function(){
          window.__put=null;
          var bak=window.api;
          var before={chips:[].slice.call(document.querySelectorAll('#syn_scheme_chips .syn-scheme-chip b')).map(function(x){return x.textContent}),
                      checked:SYN_CHECKED.size, idx:SYN_SCHEME_IDX};
          window.api=async function(path,opt){
            if(path.indexOf('/api/syn-config/')===0&&opt&&opt.method==='PUT'){
              window.__put={path:path, body:JSON.parse(opt.body)}; return {display:'x'};
            }
            return bak(path,opt);
          };
          await saveSynConfig();
          await new Promise(function(r){setTimeout(r,300);});
          window.api=bak;
          return {put:window.__put, before:before,
                  modal:getComputedStyle(document.getElementById('synConfigModal')).display,
                  after:{chips:[].slice.call(document.querySelectorAll('#syn_scheme_chips .syn-scheme-chip b')).map(function(x){return x.textContent}),
                         checked:SYN_CHECKED.size, idx:SYN_SCHEME_IDX},
                  dirty:synCfgSnapshot()!==SYN_CFG_SNAP};
        })()""", aw=True)
        ok(isinstance(r5, dict) and isinstance(r5.get('put'), dict)
           and r5['put']['path'] == '/api/syn-config/1'
           and [s['name'] for s in r5['put']['body']['schemes']] == names1,
           '⑦ 保存打到新架构 /api/syn-config/1 且方案属于新架构（%s）' % (r5 or {}).get('put'))
        ok(isinstance(r5, dict) and r5.get('modal') == 'flex',
           '⑧ 保存成功后弹窗保持打开（display=%s）' % (r5 or {}).get('modal'))
        ok(isinstance(r5, dict) and r5.get('after') == r5.get('before'),
           '⑨ 保存后配置状态保留（前 %s / 后 %s）' % ((r5 or {}).get('before'), (r5 or {}).get('after')))
        ok(isinstance(r5, dict) and r5.get('dirty') is False,
           '⑩ 保存后装载快照刷新为已保存态（dirty=%s）' % (r5 or {}).get('dirty'))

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
