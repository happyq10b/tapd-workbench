"""T-267i217 看板不再有「属性（日常/专项）」—— 属性只在板块层

用户口径（2026-12-08）：看板不分专项与日常，该属性仅在板块中存在；剔除干净
（含编辑区下方无逻辑的年份提示词），并清理数据库脏数据。

断言：
  ① 看板管理筛选栏不再有「属性」下拉（bcf_attr 不存在）
  ② 编辑区不再渲染属性胶囊 / 「属性」标签 / 归属年份提示
  ③ 复制看板弹窗不再有属性字段（状态保留）
  ④ 板块层「专项/日常」性质筛选仍在（ATTR_OPTS / ATTR_SEL 不受影响）
  ⑤ /api/board-config 与 /api/boards 载荷不再含 attr
  ⑥ DB：board_config.attr 已无 CHECK 约束、历史值全部清空、行数守恒
"""
import asyncio
import json
import os
import sqlite3
import subprocess
import sys
import time
import urllib.request

PORT = 10437
BASE = 'http://127.0.0.1:8100'
CHROME = r"C:\Program Files\Google\Chrome\Application\chrome.exe"
sys.path.insert(0, 'src')
os.environ.setdefault('APP_SECRET', 'local-dev-secret-not-for-production')
from app.app import make_token  # noqa: E402

PROFILE = os.path.join(os.environ.get('TEMP', '.'), 'cdp_i217_%d' % PORT)
BID = 'B1796367023091'          # 管理部下的已配置看板（只读查看，不改数据）

JS = r"""
(async () => {
  var sleep=function(ms){return new Promise(function(r){setTimeout(r,ms);});};
  await sleep(1500); switchPage('workbench'); await sleep(600);
  var out={};
  // ④ 板块层「专项/日常」性质筛选仍按板块自身 nature 生效（真实看板：费用工作事项 14 专项 / 29 日常）
  if(!curBoards.has('1162069797001000245')) pickBoard('1162069797001000245');
  await sleep(1200);
  out.rowsAll=document.querySelectorAll('[data-colkey]').length;
  ATTR_SEL=new Set(['专项']); reload(1); await sleep(600);
  var _rows=[].slice.call(document.querySelectorAll('[data-colkey]'));
  out.rowsSpecial=_rows.length;
  out.allSpecial=_rows.length>0 && _rows.every(function(e){return e.getAttribute('data-nature')==='专项';});
  ATTR_SEL=new Set(); reload(1); await sleep(500);
  out.rowsBack=document.querySelectorAll('[data-colkey]').length;
  await openBoardConfigModalFor('__BID__');
  await sleep(1400);
  out.hasBcfAttr=!!document.getElementById('bcf_attr');
  out.filterLabels=[].slice.call(document.querySelectorAll('#bcFilter .lab')).map(function(e){return (e.textContent||'').trim();});
  var area=document.getElementById('bcEditArea');
  out.pillCount=document.querySelectorAll('#bcEditArea .bc-pill, #bcEditArea .bc-pills').length;
  var txt=area?area.textContent:'';
  out.hasAttrText=txt.indexOf('属性')>=0;
  out.hasYearHint=txt.indexOf('归属年份在【板块】层单独配置')>=0;
  out.attrOpts=(typeof ATTR_OPTS!=='undefined')?ATTR_OPTS.length:-1;
  out.hasAttrSel=(typeof ATTR_SEL!=='undefined');
  // 复制看板弹窗
  openCopyModal('board', {board_id:'__BID__', board_name:'示例', dept:'管理部', dept_node_id:2, status:'启用', can_edit:true});
  await sleep(900);
  out.cpAttr=!!document.getElementById('cp_attr');
  out.cpStatus=!!document.getElementById('cp_status');
  out.cpCfgShown=document.getElementById('cp_board_cfg').style.display;
  closeModal('copyModal'); await sleep(200);
  closeModal('boardConfigModal');
  return JSON.stringify(out);
})()
"""


async def main():
    import shutil
    import websockets

    fails = 0
    total = [0]

    def ok(cond, label, extra=None):
        nonlocal fails
        total[0] += 1
        print(('PASS ' if cond else 'FAIL ') + label
              + ((' | ' + json.dumps(extra, ensure_ascii=False)) if extra is not None else ''))
        if not cond:
            fails += 1

    # ⑤ 接口载荷
    def get(path):
        r = urllib.request.Request(BASE + path,
                                   headers={'Authorization': 'Bearer ' + make_token('admin')})
        return json.loads(urllib.request.urlopen(r, timeout=20).read())

    try:
        cfg = get('/api/board-config').get('items') or []
        brd = get('/api/boards').get('boards') or []
        ok(bool(cfg) and all('attr' not in x for x in cfg),
           '⑤ /api/board-config 不再含 attr', {'n': len(cfg)})
        ok(bool(brd) and all('attr' not in x for x in brd),
           '⑤b /api/boards 不再含 attr', {'n': len(brd)})
    except Exception as e:
        ok(False, '⑤ 接口检查异常', str(e))

    # ⑥ DB 结构与数据
    try:
        c = sqlite3.connect('src/app.db')
        ddl = (c.execute("SELECT sql FROM sqlite_master WHERE type='table' AND name='board_config'")
               .fetchone() or [''])[0]
        rows = c.execute("SELECT COUNT(*) FROM board_config").fetchone()[0]
        dirty = c.execute("SELECT COUNT(*) FROM board_config WHERE IFNULL(attr,'')<>''").fetchone()[0]
        c.close()
        ok('CHECK (attr IN' not in ddl, '⑥ 表结构已去掉 attr 的 CHECK 约束')
        ok(rows == 25, '⑥b 配置行数守恒', rows)
        ok(dirty == 0, '⑥c 历史属性值已清空（脏数据）', dirty)
    except Exception as e:
        ok(False, '⑥ DB 检查异常', str(e))

    # ①~④ DOM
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
            await send('Network.setCookie', {'name': 'tk', 'value': make_token('admin'),
                                             'domain': '127.0.0.1', 'path': '/',
                                             'httpOnly': False, 'sameSite': 'Lax'})
            await send('Page.navigate', {'url': BASE + '/?v=%d' % int(time.time())})
            await asyncio.sleep(6)
            r = await send('Runtime.evaluate',
                           {'expression': JS.replace('__BID__', BID),
                            'returnByValue': True, 'awaitPromise': True})
            d = json.loads(r.get('result', {}).get('value') or '{}')
            if not d:
                ok(False, 'DOM 探针无返回', r.get('exceptionDetails'))
            else:
                ok(d.get('hasBcfAttr') is False, '① 筛选栏无「属性」下拉', d.get('filterLabels'))
                ok(d.get('pillCount') == 0, '② 编辑区无属性胶囊', d.get('pillCount'))
                ok(d.get('hasAttrText') is False, '②b 编辑区无「属性」字样')
                ok(d.get('hasYearHint') is False, '②c 已剔除归属年份提示词')
                ok(d.get('cpAttr') is False, '③ 复制弹窗无属性字段')
                ok(d.get('cpStatus') is True, '③b 复制弹窗状态字段保留')
                ok(d.get('attrOpts') == 2 and d.get('hasAttrSel') is True,
                   '④ 板块层性质筛选仍在（专项/日常）',
                   {'opts': d.get('attrOpts'), 'sel': d.get('hasAttrSel')})
                ok((d.get('rowsSpecial') or 0) > 0
                   and (d.get('rowsSpecial') or 0) < (d.get('rowsAll') or 0)
                   and d.get('allSpecial') is True,
                   '④b 选「专项」只显示 nature=专项 的板块',
                   {'all': d.get('rowsAll'), 'special': d.get('rowsSpecial'),
                    'back': d.get('rowsBack')})
                ok(d.get('rowsBack') == d.get('rowsAll'), '④c 清空性质筛选恢复全量',
                   {'all': d.get('rowsAll'), 'back': d.get('rowsBack')})
    finally:
        try:
            subprocess.run(['taskkill', '/PID', str(proc.pid), '/F'],
                           stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        except Exception:
            pass
        time.sleep(0.4)
        shutil.rmtree(PROFILE, ignore_errors=True)
    print('---- 汇总: PASS %d / FAIL %d' % (total[0] - fails, fails))
    return fails


if __name__ == '__main__':
    sys.exit(1 if asyncio.run(main()) else 0)
