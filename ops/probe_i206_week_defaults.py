"""T-267i206 周数默认状态（用户 2026-12-07 二次确认）

1) 事项：新建/编辑**默认勾选「自动回填周数」**
   · 编辑时：已存周数 == 按开始～截止算出的结果（= 当初自动回填）→ 勾选并锁定输入；
     不一致（历史上手调过）→ 保持不勾选，避免打开/保存冲掉手调值。
2) 板块：「锁死自动回填」—— 撤销手填，恢复只读，始终按开始～截止计算。

断言：
  ① 板块周数只读、标签「周数（自动回填）」
  ② 板块编辑：周数 = 按开始～截止计算值（不被存量/残留覆盖）
  ③ 板块保存载荷 week_no = 计算值（api 打桩，不落库）
  ④ 板块新建：周数只读且为空
  ⑤ 事项编辑（周数与日期一致）：默认勾选自动回填 + 输入锁定 + 显示区间
  ⑥ 事项编辑（周数与日期不一致）：不勾选 + 可手选 + 显示存量
  ⑦ 新建事项：默认勾选自动回填 + 输入锁定 + 不回显
  ⑧ 新建子事项：默认勾选自动回填
"""
import asyncio
import json
import os
import subprocess
import sys
import time
import urllib.request

PORT = 10207
BASE = 'http://127.0.0.1:8100'
BOARD = '1162069797001000239'
CARD_SAME = '1162069799000068971'      # 2026-09-01~09-10 → 第36/37周（一致）
CHROME = r"C:\Program Files\Google\Chrome\Application\chrome.exe"
sys.path.insert(0, 'src')
os.environ.setdefault('APP_SECRET', 'local-dev-secret-not-for-production')
from app.app import make_token  # noqa: E402

PROFILE = os.path.join(os.environ.get('TEMP', '.'), 'cdp_i206_%d' % PORT)

JS = r"""
(async () => {
  var sleep=function(ms){return new Promise(function(r){setTimeout(r,ms);});};
  await sleep(1500);
  if(typeof switchPage==='function')switchPage('workbench');
  await sleep(700);
  var out={};
  function G(id){return document.getElementById(id);}

  // ①~③ 板块编辑（只读 + 自动计算 + 保存载荷）
  var d={colkey:'__probe_i206__', bid:'__BID__', cname:'__probe_col', year:'2026',
    created:'2026-01-05', begin_date:'2026-09-01', due:'2026-09-10',
    week_no:'2026年第1周', nature:'日常', category:'年度重点工作', completion:'progressing',
    desc:'', owner:'', parts:''};
  out.colOpened=!!(await openColumnEdit(d,false));
  await sleep(800);
  out.col={readOnly:G('c_week').readOnly,
    label:(G('c_week').closest('.form-group').querySelector('label')||{}).textContent||'',
    value:G('c_week').value};
  var cap=null, realApi=window.api;
  window.api=function(path,opts){
    if(path==='/api/columns'&&opts&&opts.method==='PUT'){try{cap=JSON.parse(opts.body||'{}');}catch(e){}}
    return Promise.reject(new Error('__PROBE_STOP__'));
  };
  try{ await saveColumn(); }catch(e){}
  window.api=realApi;
  out.colSave=cap;
  closeModal('columnModal'); await sleep(300);

  // ④ 板块新建
  openColumnModal(); await sleep(600);
  out.colNew={readOnly:G('c_week').readOnly, value:G('c_week').value};
  closeModal('columnModal'); await sleep(300);

  // ⑤ 事项编辑（一致 → 默认勾选）
  window._editCard=null;
  await openEdit('__SAME__');
  await sleep(1200);
  out.same={checked:G('e_week_auto').checked, disabled:G('e_week').disabled,
    value:G('e_week').value};
  closeModal('editModal'); await sleep(300);

  // ⑥ 事项编辑（不一致 → 不勾选、可手选、显示存量）
  //    从当前可编辑列表里找一张「存量周数 ≠ 开始～截止计算值」的卡片（不依赖固定 ID）
  var lst=await api('/api/cards?size=2000');
  var pick=null;
  (lst.cards||[]).some(function(x){
    if(!x.begin||!x.due)return false;
    var w=weekRangeOf(x.begin,x.due)||[];
    var st=String(x.week_no||'').split(';').filter(Boolean).sort(weekSortAsc);
    if(w.length&&st.length&&st.join(';')!==w.join(';')){pick=x;return true;}
    return false;
  });
  if(pick){
    await openEdit(pick.card_id, pick);
    await sleep(1200);
    out.diff={checked:G('e_week_auto').checked, disabled:G('e_week').disabled,
      value:(G('e_week').value||'').slice(0,60), card:pick.card_name};
    closeModal('editModal'); await sleep(300);
  }else{
    out.diff={err:'当前列表找不到手调周数的卡片'};
  }

  // ⑦ 新建事项
  await openNewModal('__BID__', '');
  await sleep(900);
  out.newCard={checked:G('n_week_auto').checked, disabled:G('n_week').disabled,
    value:G('n_week').value};
  closeModal('newModal'); await sleep(300);

  // ⑧ 新建子事项
  await openNewSubModal('__SAME__');
  await sleep(1200);
  out.newSub={checked:G('n_week_auto').checked, disabled:G('n_week').disabled,
    value:G('n_week').value};
  closeModal('newModal'); await sleep(300);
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
            expr = JS.replace('__BID__', BOARD).replace('__SAME__', CARD_SAME)
            r = await send('Runtime.evaluate',
                           {'expression': expr, 'returnByValue': True, 'awaitPromise': True})
            raw = r.get('result', {}).get('value')
            d = json.loads(raw) if raw else {}
            if not d:
                ok(False, '探针无返回'); return 1

            col = d.get('col') or {}
            ok(col.get('readOnly') is True, '① 板块周数只读', col.get('readOnly'))
            ok('自动回填' in (col.get('label') or ''), '①b 标签含「自动回填」', col.get('label'))
            ok(col.get('value') == '2026年第36周、2026年第37周',
               '② 板块周数 = 按开始～截止计算值', col.get('value'))
            ok((d.get('colSave') or {}).get('week_no') == '2026年第36周、2026年第37周',
               '③ 保存载荷 week_no = 计算值', (d.get('colSave') or {}).get('week_no'))
            cn = d.get('colNew') or {}
            ok(cn.get('readOnly') is True and cn.get('value') == '',
               '④ 板块新建：只读且为空', cn)

            sm = d.get('same') or {}
            ok(sm.get('checked') is True, '⑤ 事项（周数与日期一致）默认勾选自动回填', sm)
            ok(sm.get('disabled') is True, '⑤b 勾选后周数输入锁定', sm.get('disabled'))
            ok(sm.get('value') == '2026年第36周、2026年第37周', '⑤c 显示自动回填区间', sm.get('value'))

            df = d.get('diff') or {}
            ok(not df.get('err'), '⑥ 找到手调周数的样本卡片', df.get('err'))
            ok(df.get('checked') is False, '⑥b 事项（周数被手调）不勾选', df.get('card'))
            ok(df.get('disabled') is False, '⑥c 手调项仍可手选', df.get('disabled'))
            ok(bool(df.get('value')), '⑥d 显示存量周数', (df.get('value') or '')[:40])

            nc = d.get('newCard') or {}
            ok(nc.get('checked') is True, '⑦ 新建事项默认勾选自动回填', nc)
            ok(nc.get('disabled') is True and nc.get('value') == '', '⑦b 新建不回显、输入锁定', nc)

            ns = d.get('newSub') or {}
            ok(ns.get('checked') is True, '⑧ 新建子事项默认勾选自动回填', ns)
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
