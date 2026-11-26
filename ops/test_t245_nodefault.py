# -*- coding: utf-8 -*-
"""T-245 验证（2026-11-26 用户需求）：**取消方案的默认设置**。

背景：进入综合看板已改为「方案选择弹窗」制（T-241/T-242）—— 适用方案由用户每次在
弹窗里勾选，配置侧再挂一个「外部显示方案（★ 默认方案）」已无意义。

① 配置弹窗不再有 ★/★ 默认设置（无 `synSchemeSetDisplay`、模型无 `disp`、无 `.disp` 样式）；
② 保存 payload 不再带 `display_index`，PUT 响应不再有 `display`；
③ GET /api/syn-config 的 `schemes[]` 不再下发 `is_display`；旧库里的历史标记被忽略
   （适用方案 = 第一份方案，按 id 序），保存后 `is_display` 统一写 0；
④ 方案选择弹窗：配置人自建方案**没有默认勾选**（status 全 exited），勾选后才 active；
   选择态优先于「第一份方案」回落。

夹具纪律 §3.3：前缀 __t245_ + try/finally 自清理 + 零残留自查。
运行约定：从项目根运行；服务须 8100 在线。
"""
import asyncio, json, os, shutil, sqlite3, subprocess, sys, time, urllib.error, urllib.request

sys.path.insert(0, r'E:/WB缓存/2026-10-26-15-55-08/src')
os.environ.setdefault('APP_SECRET', 'local-dev-secret-not-for-production')
from app.app import make_token

BASE = 'http://127.0.0.1:8100'
DB = r'E:/WB缓存/2026-10-26-15-55-08/src/app.db'
P = '__t245_'
RES = []


def ok(cond, name, dbg=None):
    RES.append(bool(cond))
    print(('PASS ' if cond else 'FAIL ') + name
          + (('  ← ' + json.dumps(dbg, ensure_ascii=False)[:240]) if (dbg is not None and not cond) else ''))


def req(tok, path, method='GET', body=None):
    r = urllib.request.Request(BASE + path, method=method,
                               data=json.dumps(body).encode() if body is not None else None,
                               headers={'Content-Type': 'application/json',
                                        'Authorization': 'Bearer ' + tok})
    try:
        return json.loads(urllib.request.urlopen(r, timeout=20).read() or '{}')
    except urllib.error.HTTPError as e:
        return {'__http__': e.code, 'detail': (e.read().decode() or '')[:240]}


# ---------------- 夹具 ----------------
_c = sqlite3.connect(DB, timeout=15)
_c.execute('PRAGMA busy_timeout=15000')
SYN_TABLES = ('syn_scheme', 'syn_scheme_member', 'syn_config_member',
              'syn_config_invite', 'syn_board_config')
FIX_IDS = []


def _clean_fixture():
    ids = [r[0] for r in _c.execute("SELECT id FROM org_nodes WHERE name LIKE ?", (P + '%',))] + FIX_IDS
    for nid in set(ids):
        for t in SYN_TABLES:
            _c.execute('DELETE FROM %s WHERE dept_node_id=?' % t, (nid,))
    _c.execute("DELETE FROM board_columns WHERE board_id LIKE ?", (P + '%',))
    _c.execute("DELETE FROM board_config WHERE board_id LIKE ?", (P + '%',))
    _c.execute("DELETE FROM boards WHERE board_id LIKE ?", (P + '%',))
    _c.execute("DELETE FROM org_appointments WHERE node_id IN "
               "(SELECT id FROM org_nodes WHERE name LIKE ?)", (P + '%',))
    _c.execute("DELETE FROM users WHERE username LIKE ?", (P + '%',))
    _c.execute("DELETE FROM team_members WHERE account LIKE ?", (P + '%',))
    _c.execute("DELETE FROM org_nodes WHERE name LIKE ?", (P + '%',))


_clean_fixture()
U = P + 'u'
_c.execute("INSERT INTO users(username,password_hash,role,active_seq) VALUES(?,'x','editor',1)", (U,))
_c.execute("INSERT INTO team_members(name,account,created_at,status) "
           "VALUES(?,?,datetime('now'),'active')", (U, U))
_mid = _c.execute("SELECT id FROM team_members WHERE account=?", (U,)).fetchone()[0]
_cn = _c.execute("INSERT INTO org_nodes(name,node_type,parent_id,sort) VALUES(?,'center',0,994)",
                 (P + 'C',)).lastrowid
_dn = _c.execute("INSERT INTO org_nodes(name,node_type,parent_id,sort) VALUES(?,'dept',?,995)",
                 (P + 'D', _cn)).lastrowid
FIX_IDS.extend([_cn, _dn])
_c.execute("INSERT INTO org_appointments(node_id,member_id,role_key,is_primary,created_at) "
           "VALUES(?,?, 'center_head',1,datetime('now'))", (_cn, _mid))
BID = P + 'B'
_c.execute("INSERT INTO boards(board_id,board_name,owner,participants,creator,archived,created_at,sort) "
           "VALUES(?, '', '', '', 'admin', 0, datetime('now'), 0)", (BID,))
_c.execute("INSERT INTO board_config(board_id,dept,dept_node_id,attr,status) "
           "VALUES(?, '测试部门', ?, '日常', '启用')", (BID, _dn))
COLS = []
for i in (1, 2):
    ck = '%s::c%d' % (BID, i)
    COLS.append(ck)
    _c.execute("INSERT INTO board_columns(col_key,column_id,board_id,column_name,created_at,"
               "creator,nature,category,year,completion) "
               "VALUES(?,?,?,?,?,?, '日常','年度重点工作','2026','open')",
               (ck, 'COL_' + ck, BID, '板块%d' % i, '2026-01-01', 'admin'))
# 两份方案：甲=col1、乙=col2；历史数据里给「乙」打上 is_display=1（模拟旧默认设置）
_c.execute("INSERT INTO syn_scheme(dept_node_id,owner,name,columns,extra_members,is_display,updated_at) "
           "VALUES(?,?,?,?, '', 0, datetime('now'))", (_dn, U, '甲', COLS[0]))
_c.execute("INSERT INTO syn_scheme(dept_node_id,owner,name,columns,extra_members,is_display,updated_at) "
           "VALUES(?,?,?,?, '', 1, datetime('now'))", (_dn, U, '乙', COLS[1]))
_c.commit()
# 方案 id 在 PUT 后重排（整体替换）→ 选择时用 PUT 后 GET 回读的 id
TK = make_token(U)


async def main():
    # ── A. 后端：无默认设置 ──
    c1 = req(TK, '/api/syn-config?dept_node_id=%d' % _dn)
    scs1 = c1.get('schemes') or []
    ok(len(scs1) == 2 and all('is_display' not in s for s in scs1),
       'A1 GET 方案清单不再下发 is_display（%s）' % [list(s.keys()) for s in scs1][:1])
    ok(c1.get('columns') == [COLS[0]],
       'A2 旧 is_display=1（乙）被忽略 → 适用方案 = 第一份「甲」（%s）' % c1.get('columns'))

    r = req(TK, '/api/syn-config/%d' % _dn, 'PUT', {'schemes': [
        {'name': '甲', 'columns': COLS[0], 'extra_members': ''},
        {'name': '乙', 'columns': COLS[1], 'extra_members': ''},
    ], 'display_index': 1})
    ok(r.get('ok') is True and 'display' not in r,
       'A3 PUT 传 display_index=1 → 成功且响应无 display（%s）' % r)
    c2 = req(TK, '/api/syn-config?dept_node_id=%d' % _dn)
    ok(c2.get('columns') == [COLS[0]] and all('is_display' not in s for s in (c2.get('schemes') or [])),
       'A4 display_index 被忽略：适用恒为第一份「甲」（%s）' % c2.get('columns'))
    dbes = [r[0] for r in _c.execute('SELECT is_display FROM syn_scheme WHERE dept_node_id=? AND owner=?',
                                     (_dn, U))]
    ok(set(dbes) == {0}, 'A5 落库 is_display 统一写 0（%s）' % dbes)

    my1 = req(TK, '/api/syn-my-schemes?dept_node_id=%d' % _dn)
    st1 = {s['name']: s['status'] for s in (my1.get('schemes') or [])}
    ok(st1 == {'甲': 'exited', '乙': 'exited'},
       'A6 方案选择弹窗：自建方案无默认勾选（status=%s）' % st1)

    _id_yi = {s['name']: s['id'] for s in (c2.get('schemes') or [])}['乙']
    req(TK, '/api/syn-my-schemes/%d' % _dn, 'POST', {'scheme_ids': [_id_yi]})
    c3 = req(TK, '/api/syn-config?dept_node_id=%d' % _dn)
    my2 = req(TK, '/api/syn-my-schemes?dept_node_id=%d' % _dn)
    st2 = {s['name']: s['status'] for s in (my2.get('schemes') or [])}
    ok(c3.get('columns') == [COLS[1]] and st2 == {'甲': 'exited', '乙': 'active'},
       'A7 勾选「乙」后适用 = 乙白名单（选择态优先：%s / %s）' % (c3.get('columns'), st2))

    req(TK, '/api/syn-my-schemes/%d' % _dn, 'POST', {'scheme_ids': []})
    c4 = req(TK, '/api/syn-config?dept_node_id=%d' % _dn)
    ok(c4.get('columns') == [],
       'A8 全部退出 → 适用配置为空（T-237 语义：不再回落默认方案，%s）' % c4.get('columns'))

    # ── B. 前端：★ 设置已移除 + 保存不带 display_index + 弹窗仍保持打开 ──
    profile = os.path.join(os.environ.get('TEMP', '.'), 'cdp_t245')
    shutil.rmtree(profile, ignore_errors=True)
    proc = subprocess.Popen([r'C:\Program Files\Google\Chrome\Application\chrome.exe', '--headless=new',
                             '--disable-gpu', '--no-first-run', '--window-size=1440,900',
                             '--remote-debugging-port=9720', '--user-data-dir=' + profile, 'about:blank'],
                            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    w = None
    try:
        for _ in range(60):
            try:
                urllib.request.urlopen('http://127.0.0.1:9720/json/version', timeout=2)
                break
            except Exception:
                time.sleep(0.5)
        import websockets
        targets = json.loads(urllib.request.urlopen('http://127.0.0.1:9720/json', timeout=5).read())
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
        await ev("document.cookie=%s;location.href='/'" % json.dumps('tk=%s; path=/; Max-Age=86400' % TK))
        for _ in range(90):
            await asyncio.sleep(0.5)
            if await ev("typeof ME!=='undefined'&&!!ME") is True:
                break
        await asyncio.sleep(2)

        b1 = await ev("(async function(){SYN_MODE=null;await openSynConfigModal(%d);"
                      "await new Promise(function(r){setTimeout(r,400);});"
                      "var chips=[].slice.call(document.querySelectorAll('#syn_scheme_chips .syn-scheme-chip'));"
                      "var hint=document.querySelector('#syn_scheme_bar > span:last-child')||{};"
                      "return {fn:typeof synSchemeSetDisplay,"
                      " texts:chips.map(function(x){return x.textContent.trim();}),"
                      " dispProps:(SYN_SCHEMES||[]).filter(function(s){return 'disp' in s;}).length,"
                      " dispChip:document.querySelectorAll('#syn_scheme_chips .syn-scheme-chip.disp').length,"
                      " star:chips.some(function(x){return /[★☆]/.test(x.textContent);}),"
                      " hint:(hint.textContent||'')};})()" % _dn, aw=True)
        ok(isinstance(b1, dict) and b1.get('fn') == 'undefined',
           'B1 `synSchemeSetDisplay` 已删除（typeof=%s）' % (b1 or {}).get('fn'))
        ok(isinstance(b1, dict) and b1.get('dispProps') == 0 and b1.get('dispChip') == 0
           and b1.get('star') is False,
           'B2 方案模型无 disp、chip 无 ★/☆ 与 .disp 样式（%s）' % (b1 or {}))
        ok(isinstance(b1, dict) and '方案弹窗里选择适用方案' in (b1.get('hint') or ''),
           'B3 方案条提示文案改为「进入综合看板时在方案弹窗里选择适用方案」（%s）' % (b1 or {}).get('hint'))

        b2 = await ev("""(async function(){
          window.__put=null;
          var bak=window.api;
          window.api=async function(path,opt){
            if(path.indexOf('/api/syn-config/')===0&&opt&&opt.method==='PUT'){
              window.__put={path:path, body:JSON.parse(opt.body)}; return {ok:true};
            }
            return bak(path,opt);
          };
          await saveSynConfig();
          await new Promise(function(r){setTimeout(r,400);});
          window.api=bak;
          return {put:window.__put,
                  modal:getComputedStyle(document.getElementById('synConfigModal')).display,
                  names:(SYN_SCHEMES||[]).map(function(s){return s.name;})};
        })()""", aw=True)
        ok(isinstance(b2, dict) and isinstance(b2.get('put'), dict)
           and 'display_index' not in b2['put']['body'],
           'B4 保存 payload 不再带 display_index（%s）' % ((b2 or {}).get('put') or {}).get('body'))
        ok(isinstance(b2, dict) and b2.get('modal') == 'flex',
           'B5 保存后弹窗仍保持打开（T-244 回归：%s）' % (b2 or {}).get('modal'))

        b3 = await ev("""(async function(){
          closeModal('synConfigModal');
          SYN_MODE=null;
          await synPickAndEnter();
          await new Promise(function(r){setTimeout(r,400);});
          var box=document.getElementById('synMyList');
          var rows=[].slice.call(box.querySelectorAll('.syn-my-row'));
          var cbs=rows.map(function(l){return l.querySelector('input[type=checkbox]');});
          return {rows:rows.length,
                  checked:cbs.filter(function(c){return c&&c.checked;}).length,
                  badge:rows.some(function(l){return l.textContent.indexOf('适用中')>=0;}),
                  modal:getComputedStyle(document.getElementById('synMyModal')).display};
        })()""", aw=True)
        ok(isinstance(b3, dict) and b3.get('modal') == 'flex',
           'B6 方案选择弹窗可打开（%s）' % (b3 or {}).get('modal'))
        ok(isinstance(b3, dict) and b3.get('checked') == 0 and b3.get('badge') is False,
           'B7 弹窗默认**一个都不勾**、无「适用中」（checked=%s badge=%s）'
           % ((b3 or {}).get('checked'), (b3 or {}).get('badge')))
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
    try:
        asyncio.run(main())
    finally:
        try:
            _clean_fixture()
            _c.commit()
            left = 0
            left += _c.execute("SELECT COUNT(*) FROM org_nodes WHERE name LIKE ?", (P + '%',)).fetchone()[0]
            left += _c.execute("SELECT COUNT(*) FROM boards WHERE board_id LIKE ?", (P + '%',)).fetchone()[0]
            left += _c.execute("SELECT COUNT(*) FROM users WHERE username LIKE ?", (P + '%',)).fetchone()[0]
            left += _c.execute("SELECT COUNT(*) FROM team_members WHERE account LIKE ?", (P + '%',)).fetchone()[0]
            for t in SYN_TABLES:
                left += sum(_c.execute('SELECT COUNT(*) FROM %s WHERE dept_node_id=?' % t,
                                       (i,)).fetchone()[0] for i in set(FIX_IDS))
            ok(left == 0, '零残留自查（剩余 %d）' % left)
        finally:
            _c.close()
    print('结果: %d PASS / %d FAIL' % (sum(1 for x in RES if x), sum(1 for x in RES if not x)))
    sys.exit(0 if all(RES) else 1)
