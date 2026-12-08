"""T-267i227 组员周报拆分流转 + 打回后仅本片可编辑（UI）

前置（本脚本自建）：hfc 在测试周提交 2 行（统筹/统筹2 各一行），
kpl 审通过统筹分片、scj 打回统筹2分片。

断言：
  ① 历史页该周出现 2 条（两个分片：已审核 / 打回）
  ② 点打回分片的「编辑」→ 表格合并展示两片
  ③ 已审核分片的行带 .wk-row-locked、无 textarea（只读）
  ④ 打回分片的行可编辑（有 textarea）
"""
import asyncio
import json
import os
import sqlite3
import subprocess
import sys
import time
import urllib.request

PORT = 10697
BASE = 'http://127.0.0.1:8100'
CHROME = r"C:\Program Files\Google\Chrome\Application\chrome.exe"
WEEK = '2024年第17周'
sys.path.insert(0, 'src')
os.environ.setdefault('APP_SECRET', 'local-dev-secret-not-for-production')
from app.app import make_token  # noqa: E402
import app.app as A  # noqa: E402

PROFILE = os.path.join(os.environ.get('TEMP', '.'), 'cdp_i227_%d' % PORT)

ROW_SY = {'category': '年度重点工作', 'board': '月度经营分析',
          'item': '月度经营分析报告（管理层版）', 'progress': '1. 月度经营分析报告（管理层版）。进展甲',
          'src_card': '1162069799000068969', 'src_name': '贺凡成', '_grp': 'p1'}
ROW_TJ = {'category': '年度重点工作', 'board': '案例',
          'item': '工作事项2', 'progress': '1. 工作事项2。进展乙',
          'src_card': 'NC1796697129751', 'src_name': '贺凡成', '_grp': 'p1'}
NODE_TJ, NODE_TJ2 = 972296, 972421

JS = r"""
(async () => {
  var sleep=function(ms){return new Promise(function(r){setTimeout(r,ms);});};
  await sleep(1500); switchPage('weekly'); await sleep(2600);
  document.getElementById('wktHis').click(); await sleep(3000);
  // 切到测试周（2024年第17周）：年份/周数筛选
  WK_H.yearSel={'2024':true};
  Object.keys(WK_H.sel||{}).forEach(function(k){delete WK_H.sel[k];});
  WK_H.sel['2024年第17周']=true;
  wkHistRender(); await sleep(1000);
  var out={};
  // 找到测试周下的「打回」行
  var rows=[].slice.call(document.querySelectorAll('#histBody .wk-hrow'));
  out.rowTexts=rows.map(function(e){return (e.textContent||'').replace(/\s+/g,' ').trim().slice(0,80);});
  var target=rows.filter(function(e){return (e.textContent||'').indexOf('打回')>=0;})[0];
  if(!target)return JSON.stringify(out);
  var btn=[].slice.call(target.querySelectorAll('button')).filter(function(b){return b.textContent.trim()==='编辑';})[0];
  out.hasEditBtn=!!btn;
  if(btn)btn.click();
  await sleep(3200);
  out.view=WK_VIEW;
  out.rows=(WK.rows||[]).map(function(r){return {board:r.board,item:r.item,locked:!!r._locked,status:r._part_status};});
  out.lockedDom=document.querySelectorAll('#wkRows tr.wk-row-locked').length;
  out.lockedTa=document.querySelectorAll('#wkRows tr.wk-row-locked textarea').length;
  out.editTa=document.querySelectorAll('#wkRows tr:not(.wk-row-locked) textarea').length;
  return JSON.stringify(out);
})()
"""


def db(sql, args=()):
    c = sqlite3.connect('src/app.db', timeout=20)
    c.row_factory = sqlite3.Row
    try:
        return [dict(r) for r in c.execute(sql, args)]
    finally:
        c.close()


def db_exec(sql, args=()):
    c = sqlite3.connect('src/app.db', timeout=20)
    try:
        c.execute(sql, args)
        c.commit()
    finally:
        c.close()


def cleanup():
    db_exec("DELETE FROM weekly_report_items WHERE report_id IN (SELECT id FROM weekly_reports WHERE week=?)", (WEEK,))
    db_exec("DELETE FROM weekly_report_flows WHERE report_id IN (SELECT id FROM weekly_reports WHERE week=?)", (WEEK,))
    db_exec("DELETE FROM weekly_reports WHERE week=?", (WEEK,))
    db_exec("DELETE FROM messages WHERE card_id=? AND kind LIKE 'weekly_%'", (WEEK,))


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

    cleanup()
    try:
        ctx = A._weekly_context('hfc', 'member')
        A._wk_submit_member_split(WEEK, 'hfc', ctx,
                                  A.WeeklySaveReq(week=WEEK, content=[ROW_SY, ROW_TJ], extras=''), None)
        A.weekly_review(A.WeeklyReviewReq(week=WEEK, target='hfc', action='approve', comment='',
                                          level=1, node=NODE_TJ), 'kpl', None)
        A.weekly_review(A.WeeklyReviewReq(week=WEEK, target='hfc', action='reject', comment='请补充',
                                          level=1, node=NODE_TJ2), 'scj', None)
    except Exception as e:
        ok(False, '前置数据构造失败', str(e))
        cleanup()
        return 1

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
            await send('Network.setCookie', {'name': 'tk', 'value': make_token('hfc'),
                                             'domain': '127.0.0.1', 'path': '/',
                                             'httpOnly': False, 'sameSite': 'Lax'})
            await send('Page.navigate', {'url': BASE + '/?v=%d' % int(time.time())})
            await asyncio.sleep(6)
            r = await send('Runtime.evaluate', {'expression': JS, 'returnByValue': True,
                                                'awaitPromise': True})
            d = json.loads(r.get('result', {}).get('value') or '{}')
            if not d:
                ok(False, 'UI 探针无返回', r.get('exceptionDetails'))
            else:
                rows = d.get('rows') or []
                ok(len(rows) == 2, '② 编辑器合并展示两片', rows)
                locked = [x for x in rows if x.get('locked')]
                edit = [x for x in rows if not x.get('locked')]
                ok(len(locked) == 1 and locked[0].get('status') == 'reviewed',
                   '③ 已审核分片标记为锁定', locked)
                ok(len(edit) == 1 and edit[0].get('status') == 'rejected',
                   '④ 打回分片可编辑', edit)
                ok(d.get('lockedDom') == 1 and d.get('lockedTa') == 0,
                   '③b 锁定行无输入框', {'dom': d.get('lockedDom'), 'ta': d.get('lockedTa')})
                ok((d.get('editTa') or 0) >= 2, '④b 打回行有输入框', d.get('editTa'))
                ok(bool(d.get('hasEditBtn')), '① 历史页有打回行且可编辑', d.get('rowTexts'))
    finally:
        try:
            subprocess.run(['taskkill', '/PID', str(proc.pid), '/F'],
                           stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        except Exception:
            pass
        time.sleep(0.4)
        shutil.rmtree(PROFILE, ignore_errors=True)
        cleanup()
    print('---- 汇总: PASS %d / FAIL %d' % (total[0] - fails, fails))
    return fails


if __name__ == '__main__':
    sys.exit(1 if asyncio.run(main()) else 0)
