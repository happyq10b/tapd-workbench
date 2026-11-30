# -*- coding: utf-8 -*-
"""T-265k 探针：板块/事项 textarea 换行 + 编辑保存链路 + 列宽测量兼容。夹具 __t265k_。"""
import asyncio, json, os, shutil, sqlite3, subprocess, sys, time, urllib.request, urllib.error

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), '..', 'src')))
os.environ.setdefault('APP_SECRET', 'local-dev-secret-not-for-production')
from app.app import make_token  # noqa: E402

CHROME = r"C:\Program Files\Google\Chrome\Application\chrome.exe"
PORT = 9378
BASE = 'http://127.0.0.1:8100'
DB = os.path.abspath(os.path.join(os.path.dirname(__file__), '..', 'src', 'app.db'))
P = '__t265k_'
PASSED = []


def ok(c, m, d=''):
    PASSED.append(bool(c))
    print(('PASS ' if c else 'FAIL ') + m + ((' | ' + str(d)[:200]) if d else ''), flush=True)


def cleanup():
    c = sqlite3.connect(DB, timeout=15)
    c.execute('PRAGMA busy_timeout=15000')
    for q, a in [("DELETE FROM weekly_report_items WHERE report_id IN (SELECT id FROM weekly_reports WHERE username LIKE ? ESCAPE '~')", (P + '%',)),
                 ("DELETE FROM weekly_report_flows WHERE report_id IN (SELECT id FROM weekly_reports WHERE username LIKE ? ESCAPE '~')", (P + '%',)),
                 ("DELETE FROM weekly_reports WHERE username LIKE ? ESCAPE '~'", (P + '%',)),
                 ("DELETE FROM messages WHERE receiver LIKE ? ESCAPE '~'", (P + '%',)),
                 ("DELETE FROM audit_logs WHERE detail LIKE ? ESCAPE '~'", ('%' + P + '%',)),
                 ("DELETE FROM org_appointments WHERE node_id IN (SELECT id FROM org_nodes WHERE name LIKE ? ESCAPE '~')", (P + '%',)),
                 ("DELETE FROM org_appointments WHERE member_id IN (SELECT id FROM team_members WHERE name LIKE ? ESCAPE '~')", (P + '%',)),
                 ("DELETE FROM org_nodes WHERE name LIKE ? ESCAPE '~'", (P + '%',)),
                 ("DELETE FROM team_members WHERE name LIKE ? ESCAPE '~'", (P + '%',)),
                 ("DELETE FROM users WHERE username LIKE ? ESCAPE '~'", (P + '%',))]:
        try:
            c.execute(q, a)
        except Exception:
            pass
    c.commit()
    c.close()


def setup():
    cleanup()
    c = sqlite3.connect(DB, timeout=15)
    c.execute('PRAGMA busy_timeout=15000')
    c.execute("INSERT INTO users(username,password_hash,role,active_seq) VALUES(?,'x','editor',1)", (P + 'm1',))
    c.execute("INSERT INTO team_members(name,account,created_at,status) VALUES(?,?,datetime('now'),'active')", (P + 'm1', P + 'm1'))
    mid = c.execute('SELECT id FROM team_members WHERE name=?', (P + 'm1',)).fetchone()[0]
    g = c.execute("INSERT INTO org_nodes(name,node_type,parent_id,sort) VALUES(?,'group',0,983)", (P + 'G',)).lastrowid
    c.execute("INSERT INTO org_appointments(node_id,member_id,role_key,is_primary,created_at) VALUES(?,?,?,1,datetime('now'))", (g, mid, 'member'))
    c.commit()
    c.close()
    print('夹具就绪', flush=True)
    return make_token(P + 'm1')


async def main():
    TK = setup()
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
                    return {'__error__': json.dumps(r['exceptionDetails'].get('exception', {}), ensure_ascii=False)[:300]}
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
                if await ev("!!document.getElementById('wkRows')"):
                    break
            await asyncio.sleep(1)

            # 塞入长文本行（板块/事项 长内容）→ 编辑页渲染
            longtxt = '核算板块二零二六年度预算与成本管控专项工作之超长名称换行验证用例补充内容继续加长确保触发换行行为再补充一段'
            await ev("WK.rows=[{category:'年度重点工作',board:'" + longtxt[:20] + "',item:'" + longtxt + "',progress:'P',src_card:'',src_name:''}];wkRefreshRows();")
            await asyncio.sleep(0.5)

            # T-267f 语义更新：自适应会先给长文本加宽列（单行放下=不增高，属正确表现）；
            # 行高增高路径 = 窄列（用户拖窄）+ 长文本 → 换行增高。此处先测自适应态，再模拟窄列态。
            r1 = await ev("""(function(){
              var ta=[].slice.call(document.querySelectorAll('#wkRows td textarea'));
              var kinds=ta.map(function(x){return x.tagName;});
              var itemTh=document.querySelector('#wkRows table th[data-fld="item"]');
              return {n:ta.length, kinds:kinds, itemW:Math.round(itemTh.getBoundingClientRect().width)};
            })()""")
            ok(r1.get('n') == 3 and (r1.get('kinds') or [])[0] == 'TEXTAREA', '① 板块/事项/每周进展均为 textarea（可换行）', r1)
            ok((r1.get('itemW') or 0) >= 200, '① 自适应加宽长文本列（无需换行折叠）', r1.get('itemW'))
            # 模拟用户拖窄事项列（手动标记+窄宽）→ 行高自动增高
            await ev("localStorage.setItem('wkColWManual',JSON.stringify({'item':true}));localStorage.setItem('wkColWGlobal',JSON.stringify(Object.assign(JSON.parse(localStorage.getItem('wkColWGlobal')||'{}'),{'item':80})));wkRefreshRows()")
            await asyncio.sleep(0.6)
            r1b = await ev("""(function(){
              var ta=[].slice.call(document.querySelectorAll('#wkRows td textarea'))[1];
              return {h:ta?ta.clientHeight:0, ok:ta?((ta.scrollHeight-ta.clientHeight)<=3):false};
            })()""")
            ok((r1b.get('h') or 0) >= 60 and r1b.get('ok'), '① 窄列长文本自动增高换行（clientHeight=%s，无截断）' % r1b.get('h'), r1b)

            # ② onchange 编辑保存链路：改 item → wkSetField → 保存 → DB 验证
            await ev("document.querySelectorAll('#wkRows td textarea')[1].value='改后事项名';")
            await ev("document.querySelectorAll('#wkRows td textarea')[1].dispatchEvent(new Event('change'));wkSave();")
            for _ in range(20):
                await asyncio.sleep(0.5)
                if await ev("document.getElementById('toast').textContent.indexOf('已保存')>=0"):
                    break
            await asyncio.sleep(1)
            db = sqlite3.connect(DB); db.row_factory = sqlite3.Row
            rows = [dict(r) for r in db.execute("SELECT id,status FROM weekly_reports WHERE username=?", (P + 'm1',))]
            it = None
            if rows:
                it = [dict(r) for r in db.execute("SELECT item FROM weekly_report_items WHERE report_id=? LIMIT 1", (rows[0]['id'],))]
            db.close()
            ok(rows and it and it[0]['item'] == '改后事项名', '② onchange 保存链路正常（item 更新入库）', it)

            # ③ 列宽测量兼容 textarea（拖拽板块列 → 全局映射生效）
            await ev("localStorage.removeItem('wkColWGlobal');")
            await ev("""(function(){
              var t=document.querySelector('#wkRows table');
              var th=t.querySelector('th[data-fld="board"]');
              var h=th.querySelector('.col-rs'), r=h.getBoundingClientRect();
              var x=r.right-2, y=r.top+r.height/2;
              function fire(el,type,px,py){el.dispatchEvent(new MouseEvent(type,{bubbles:true,cancelable:true,clientX:px,clientY:py}));}
              fire(h,'mousedown',x,y);
              document.dispatchEvent(new MouseEvent('mousemove',{bubbles:true,clientX:x+50,clientY:y}));
              document.dispatchEvent(new MouseEvent('mouseup',{bubbles:true,clientX:x+50,clientY:y}));
            })()""")
            await asyncio.sleep(0.3)
            g = await ev("(function(){var g=JSON.parse(localStorage.getItem('wkColWGlobal')||'{}');return g.board||0})()")
            ok(g >= 46, '③ 列宽测量兼容 textarea（拖拽持久化正常）', g)

            errs = await ev('window.__errs')
            ok(not errs, '④ 无 JS 报错', errs)
            print('结果: PASS=%d/%d' % (sum(PASSED), len(PASSED)))
    finally:
        cleanup()
        out = subprocess.run(['wmic', 'process', 'where', "name='chrome.exe'", 'get', 'ProcessId,CommandLine',
                              '/FORMAT:CSV'], capture_output=True, text=True).stdout
        for line in out.splitlines():
            if 'cdp_profile_d%d' % PORT in line:
                pid = line.strip().split(',')[-1].strip()
                if pid.isdigit():
                    subprocess.run(['taskkill', '/PID', pid, '/F'], capture_output=True)


if __name__ == '__main__':
    asyncio.run(main())
