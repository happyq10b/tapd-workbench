"""T-267i205 板块「周数」支持手填（默认自动回填）

用户反馈（2026-12-07）：「所有的周数只是默认自动回填，同时也要支持手填啊」
截图 = 板块弹窗的「周数（自动回填）」，原为 readonly。

断言：
  ① 字段可编辑（readOnly=false）、标签为「周数」
  ② 打开编辑弹窗：回显已存周数（不被“自动回填”按残留截止日期覆盖）
  ③ 归一：2026-41 → 2026年第41周
  ④ 归一：多值「2026年第42周、2026-41」→ 升序去重 → 2026年第41周、2026年第42周
  ⑤ 归一：非法项 → ok=false 且列出非法值
  ⑥ 保存载荷：手填值归一后随 week_no 提交（api 打桩，不落库）
  ⑦ 非法值保存：被前端拦截（不发起请求 + toast 提示）
"""
import asyncio
import json
import os
import subprocess
import sys
import time
import urllib.request

PORT = 10187
BASE = 'http://127.0.0.1:8100'
BOARD = '1162069797001000239'          # 资产工作事项（仅用于表单归属，保存被拦截不落库）
CHROME = r"C:\Program Files\Google\Chrome\Application\chrome.exe"
sys.path.insert(0, 'src')
os.environ.setdefault('APP_SECRET', 'local-dev-secret-not-for-production')
from app.app import make_token  # noqa: E402

PROFILE = os.path.join(os.environ.get('TEMP', '.'), 'cdp_i205_%d' % PORT)

JS = r"""
(async () => {
  var sleep=function(ms){return new Promise(function(r){setTimeout(r,ms);});};
  await sleep(1500);
  if(typeof switchPage==='function')switchPage('workbench');
  await sleep(600);
  var d={colkey:'__probe_i205__', bid:'__BID__', cname:'__probe_col', year:'2026',
    created:'2026-01-05', begin_date:'2026-01-05', due:'2026-12-20',
    week_no:'2026年第1周;2026年第42周', nature:'日常', category:'年度重点工作',
    completion:'progressing', desc:'', owner:'', parts:''};
  var opened=await openColumnEdit(d,false);
  await sleep(900);
  var inp=document.getElementById('c_week');
  if(!inp)return JSON.stringify({err:'#c_week 不存在'});
  var label=inp.closest('.form-group')?inp.closest('.form-group').querySelector('label'):null;
  var out={opened:!!opened, readOnly:inp.readOnly, label:label?label.textContent.trim():null,
    value:inp.value};
  function norm(v){inp.value=v;return colWeekNormalize();}
  out.n1=norm('2026-41');
  out.n2=norm('2026年第42周、2026-41');
  out.n3=norm('2026年第41周;2026-41');
  out.n4=norm('abc、2026-41');
  out.n5=norm('');
  // ⑥ 保存载荷（打桩 api：拿到 PUT body 后中止，不落库）
  var cap=null, calls=0, realApi=window.api;
  window.api=function(path,opts){
    calls++;
    if(path==='/api/columns'&&opts&&opts.method==='PUT'){
      try{cap=JSON.parse(opts.body||'{}');}catch(e){}
    }
    return Promise.reject(new Error('__PROBE_STOP__'));
  };
  inp.value='2026-41、2026年第42周';
  try{ await saveColumn(); }catch(e){}
  window.api=realApi;
  out.save={calls:calls, payload:cap, inputAfter:inp.value};
  // ⑦ 非法值拦截
  var calls2=0;
  window.api=function(){calls2++;return Promise.reject(new Error('__PROBE_STOP__'));};
  inp.value='2026-99';
  var t=document.getElementById('toast');
  try{ await saveColumn(); }catch(e){}
  window.api=realApi;
  out.invalid={calls:calls2, toast:t?t.textContent:'', input:inp.value};
  closeModal('columnModal');
  await sleep(400);
  // ⑧ 新建板块：开始时间/周数复位、周数仍可手填
  openColumnModal();
  await sleep(600);
  out.create={week:(document.getElementById('c_week')||{}).value,
    begin:(document.getElementById('c_begin')||{}).value,
    readOnly:(document.getElementById('c_week')||{}).readOnly};
  closeModal('columnModal');
  await sleep(300);
  return JSON.stringify(out);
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
            r = await send('Runtime.evaluate',
                           {'expression': JS.replace('__BID__', BOARD),
                            'returnByValue': True, 'awaitPromise': True})
            raw = r.get('result', {}).get('value')
            d = json.loads(raw) if raw else {}
            if d.get('err'):
                ok(False, '探针执行失败: ' + d['err']); return 1

            ok(d.get('opened') is True, '① 编辑弹窗打开', d.get('opened'))
            ok(d.get('readOnly') is False, '①b 周数可编辑（readOnly=false）', d.get('readOnly'))
            ok(d.get('label') == '周数', '①c 标签为「周数」', d.get('label'))
            ok(d.get('value') == '2026年第1周、2026年第42周',
               '② 编辑态回显已存周数（不被自动回填覆盖）', d.get('value'))
            ok((d.get('n1') or {}).get('val') == '2026年第41周', '③ 2026-41 归一',
               d.get('n1'))
            ok((d.get('n2') or {}).get('val') == '2026年第41周、2026年第42周',
               '④ 多值升序去重', d.get('n2'))
            ok((d.get('n3') or {}).get('val') == '2026年第41周', '④b 重复项去重', d.get('n3'))
            ok((d.get('n4') or {}).get('ok') is False and 'abc' in ((d.get('n4') or {}).get('bad') or []),
               '⑤ 非法项被识别', d.get('n4'))
            ok((d.get('n5') or {}).get('ok') is True and (d.get('n5') or {}).get('val') == '',
               '⑤b 空值放行（由后端按日期回填）', d.get('n5'))

            sv = d.get('save') or {}
            ok((sv.get('payload') or {}).get('week_no') == '2026年第41周、2026年第42周',
               '⑥ 保存载荷 week_no = 手填归一值', sv.get('payload'))
            ok(sv.get('inputAfter') == '2026年第41周、2026年第42周',
               '⑥b 保存前输入框回显标准格式', sv.get('inputAfter'))

            inv = d.get('invalid') or {}
            ok(inv.get('calls') == 0, '⑦ 非法值不发起保存请求', {'calls': inv.get('calls')})
            ok('周数格式不正确' in (inv.get('toast') or ''), '⑦b 非法值给出提示',
               inv.get('toast'))

            cr = d.get('create') or {}
            ok(cr.get('week') == '' and cr.get('begin') == '',
               '⑧ 新建板块：开始时间/周数已复位', cr)
            ok(cr.get('readOnly') is False, '⑧b 新建时周数同样可手填', cr.get('readOnly'))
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
