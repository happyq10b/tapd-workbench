# -*- coding: utf-8 -*-
"""T-265 探针（一次性验收）：
① 撰写页筛选栏：年份单选存在、周数文案、周选项短格式「第49周」、_wkYearWeeks('2025') 可用
② 历史页筛选栏：周数 label、年份按钮存在、周数下拉短格式、角色下拉已删、组头/行标题短格式
③ 状态徽标 draft=未提交（WK_ST + 历史草稿行）
④ 待办板块不存在（wkTodoSec）
⑤ 必填校验：行 progress 清空保存 → 提示必填；清空行集保存 → 提示至少一行
夹具：zwt 真实草稿 75 只读回填；保存校验失败不落库。
"""
import asyncio, json, os, shutil, subprocess, sys, time, urllib.request

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), '..', 'src')))
os.environ.setdefault('APP_SECRET', 'local-dev-secret-not-for-production')
from app.app import make_token  # noqa: E402

CHROME = r"C:\Program Files\Google\Chrome\Application\chrome.exe"
PORT = 9366
BASE = 'http://127.0.0.1:8100'
TK = make_token('zwt')
PASSED = []


def ok(c, m, d=''):
    PASSED.append(bool(c))
    print(('PASS ' if c else 'FAIL ') + m + ((' | ' + str(d)[:200]) if d else ''), flush=True)


async def main():
    profile = os.path.join(os.environ.get('TEMP', '.'), 'cdp_profile_d%d' % PORT)
    shutil.rmtree(profile, ignore_errors=True)
    subprocess.Popen([CHROME, '--headless=new', '--disable-gpu', '--no-first-run',
                      '--remote-debugging-port=%d' % PORT, '--user-data-dir=' + profile, 'about:blank'],
                     stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    for _ in range(60):
        try:
            urllib.request.urlopen('http://127.0.0.1:%d/json/version' % PORT, timeout=2)
            break
        except Exception:
            time.sleep(0.5)
    import websockets
    targets = json.loads(urllib.request.urlopen('http://127.0.0.1:%d/json' % PORT, timeout=5).read())
    ws_url = [t['webSocketDebuggerUrl'] for t in targets if t.get('type') == 'page'][0]
    try:
        async with websockets.connect(ws_url, max_size=30 * 1024 * 1024) as ws:
            i = 0

            async def send(m, p=None):
                nonlocal i
                i += 1; mid = i
                await ws.send(json.dumps({'id': mid, 'method': m, 'params': p or {}}))
                miss = 0
                while True:
                    try:
                        msg = json.loads(await asyncio.wait_for(ws.recv(), timeout=15))
                    except asyncio.TimeoutError:
                        miss += 1
                        if miss >= 3:
                            raise RuntimeError('CDP no response')
                        continue
                    if msg.get('id') == mid:
                        return msg.get('result', {})

            async def ev(e):
                r = await send('Runtime.evaluate', {'expression': e, 'returnByValue': True})
                if r.get('exceptionDetails'):
                    return {'__error__': json.dumps(r['exceptionDetails'].get('exception', {}), ensure_ascii=False)[:200]}
                return r.get('result', {}).get('value')

            await send('Page.enable'); await send('Runtime.enable')
            await send('Page.navigate', {'url': BASE + '/'})
            await asyncio.sleep(1)
            await ev("document.cookie=%s;location.href='/';" % json.dumps('tk=%s; path=/; Max-Age=86400' % TK))
            for _ in range(60):
                await asyncio.sleep(0.5)
                if await ev("typeof api==='function'&&typeof ME!=='undefined'&&!!ME"):
                    break
            await asyncio.sleep(1.5)
            await ev("window.__errs=[];window.addEventListener('error',function(e){window.__errs.push(String(e.message))})")
            await ev("window.confirm=function(){return true}")
            await ev("switchPage('weekly')")
            for _ in range(30):
                await asyncio.sleep(0.5)
                if await ev("!!document.getElementById('wkWeekBar')"):
                    break
            await asyncio.sleep(1)

            # ① 撰写页筛选栏
            r1 = await ev("""(function(){
              var bar=document.getElementById('wkWeekBar').textContent;
              var ys=document.getElementById('wkYearSel');
              var wkopts=[].slice.call(document.getElementById('wkWeek').options).map(function(o){return o.textContent;});
              return {label:bar.indexOf('周数筛选')<0&&bar.indexOf('年份')>=0&&bar.indexOf('周数')>=0,
                      year:!!ys, yopts:ys?[].slice.call(ys.options).map(function(o){return o.value;}):[],
                      wopts:wkopts, cur:document.getElementById('wkWeek').value};
            })()""")
            ok(r1.get('label'), '① 撰写页：年份控件存在、无「周数筛选」旧文案', {'bar': r1.get('label'), 'yopts': r1.get('yopts')})
            ok(all(str(w).startswith('第') for w in r1.get('wopts', [])), '① 周选项短格式（第N周）', r1.get('wopts'))
            r1b = await ev("_wkYearWeeks('2025')")
            ok(isinstance(r1b, list) and len(r1b) == 6 and all('2025' in x for x in r1b), '① 过去年周表可用', r1b)

            # ② 历史页筛选栏
            await ev("WK.role='group_leader'")
            await ev("wkShow('his')")
            for _ in range(30):
                await asyncio.sleep(0.5)
                if await ev("!!document.getElementById('hkYearBtn')"):
                    break
            await asyncio.sleep(1)
            r2 = await ev("""(function(){
              var lb=document.querySelector('#wkHisBody .wk-top b');
              return {label:!!lb&&lb.textContent==='周数',
                      yearBtn:!!document.getElementById('hkYearBtn'), role:!!document.getElementById('hkRoleSel'),
                      wkopts:[].slice.call(document.querySelectorAll('#hkDDPanel label span')).map(function(x){return x.textContent;}).slice(0,3),
                      grp:document.getElementById('histBody').textContent.indexOf('第48周')>=0&&document.getElementById('histBody').textContent.indexOf('2026年第')<0,
                      uns:document.getElementById('histBody').textContent.indexOf('未提交')>=0};
            })()""")
            ok(r2.get('label') and r2.get('yearBtn') and not r2.get('role'), '② 历史页：周数文案+年份控件+角色下拉已删', r2)
            ok(all(str(w).startswith('第') for w in r2.get('wkopts', [])), '② 周数下拉短格式', r2.get('wkopts'))
            ok(r2.get('grp'), '② 组头/行标题短周格式', r2.get('grp'))
            ok(r2.get('uns'), '② 草稿态显示=未提交', r2.get('uns'))

            # ③ WK_ST + 待办删除
            r3 = await ev("(function(){return {st:WK_ST.draft[0], todo:!document.getElementById('wkTodoSec')}})()")
            ok(r3.get('st') == '⬜ 未提交' and r3.get('todo'), '③ draft 显示未提交 + 待办板块已删', r3)

            # ⑤ 必填校验（回填草稿后触发）
            await ev("wkEditDraft(75)")
            for _ in range(20):
                await asyncio.sleep(0.5)
                if await ev("WK_VIEW==='int'&&WK.editRid===75"):
                    break
            await asyncio.sleep(0.8)
            await ev("WK.rows[0].progress='';wkSave()")
            await asyncio.sleep(0.6)
            t1 = await ev("document.getElementById('toast').textContent")
            ok(isinstance(t1, str) and '必填' in t1, '⑤ 部分空行保存被拦截（必填提示）', t1)
            await ev("WK.rows=[];wkSave()")
            await asyncio.sleep(0.6)
            t2 = await ev("document.getElementById('toast').textContent")
            ok(isinstance(t2, str) and '至少填写一行' in t2, '⑤ 空内容保存被拦截', t2)
            await ev("wkEditDraft(75)")   # 恢复回填态（不保存）
            await asyncio.sleep(1)

            errs = await ev('window.__errs')
            ok(not errs, '⑥ 无 JS 报错', errs)
            print('结果: PASS=%d/%d' % (sum(PASSED), len(PASSED)))
    finally:
        out = subprocess.run(['wmic', 'process', 'where', "name='chrome.exe'", 'get', 'ProcessId,CommandLine',
                              '/FORMAT:CSV'], capture_output=True, text=True).stdout
        for line in out.splitlines():
            if 'cdp_profile_d%d' % PORT in line:
                pid = line.strip().split(',')[-1].strip()
                if pid.isdigit():
                    subprocess.run(['taskkill', '/PID', pid, '/F'], capture_output=True)


if __name__ == '__main__':
    asyncio.run(main())
