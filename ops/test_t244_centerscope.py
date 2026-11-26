# -*- coding: utf-8 -*-
"""T-244 验证（2026-11-26 用户需求）：

① 综合看板配置里选「财务中心」= 只取**除部门节点外**的组织架构范围，
   不再等于选中整个中心（中心下级部门的看板由各部门自己配置）；
② 保存配置成功后**不自动关闭弹窗**：保持打开、保留当前配置状态，用户手动关闭。

口径（四处必须一致，否则弹窗可选项/保存校验/实际聚合会打架）：
  · GET  /api/syn-config  → all_boards（弹窗可勾选清单）
  · PUT  /api/syn-config  → 白名单越界校验
  · GET  /api/syn-boards  → 实际聚合看板（含 free_boards）
  · 前端装载              → 历史方案里超出范围的 col_key 剔除（回落全部板块）

夹具纪律 §3.3：前缀 __t244_ + try/finally 自清理 + 零残留自查。
运行约定：从项目根运行；服务须 8100 在线。
"""
import asyncio, json, os, shutil, sqlite3, subprocess, sys, time, urllib.error, urllib.request

sys.path.insert(0, r'E:/WB缓存/2026-10-26-15-55-08/src')
os.environ.setdefault('APP_SECRET', 'local-dev-secret-not-for-production')
from app.app import make_token

BASE = 'http://127.0.0.1:8100'
DB = r'E:/WB缓存/2026-10-26-15-55-08/src/app.db'
P = '__t244_'
RES = []
TOK = make_token('admin')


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
CLEAN_SQL = [
    "DELETE FROM board_columns WHERE board_id LIKE ?",
    "DELETE FROM board_config WHERE board_id LIKE ?",
    "DELETE FROM boards WHERE board_id LIKE ?",
    "DELETE FROM org_appointments WHERE node_id IN (SELECT id FROM org_nodes WHERE name LIKE ?)",
    "DELETE FROM users WHERE username LIKE ?",
    "DELETE FROM team_members WHERE account LIKE ?",
]


def _clean_fixture():
    """按前缀清夹具（syn_* 先按节点 id 清，再删节点）。"""
    ids = [r[0] for r in _c.execute("SELECT id FROM org_nodes WHERE name LIKE ?", (P + '%',))]
    for nid in ids:
        for t in SYN_TABLES:
            _c.execute('DELETE FROM %s WHERE dept_node_id=?' % t, (nid,))
    for q in CLEAN_SQL:
        _c.execute(q, (P + '%',) * q.count('?'))
    _c.execute("DELETE FROM org_nodes WHERE name LIKE ?", (P + '%',))


_clean_fixture()
for u in (P + 'ch', P + 'dh'):
    _c.execute("INSERT INTO users(username,password_hash,role,active_seq) VALUES(?,'x','editor',1)", (u,))
    _c.execute("INSERT INTO team_members(name,account,created_at,status) "
               "VALUES(?,?,datetime('now'),'active')", (u, u))
_mid = {P + a: _c.execute("SELECT id FROM team_members WHERE account=?", (P + a,)).fetchone()[0]
        for a in ('ch', 'dh')}
# 架构：中心 C → 部门 D → 小组 G；中心下还有专项组 S（非部门 → 属于中心作用域）
_cn = _c.execute("INSERT INTO org_nodes(name,node_type,parent_id,sort) VALUES(?,'center',0,995)",
                 (P + 'C',)).lastrowid
_dn = _c.execute("INSERT INTO org_nodes(name,node_type,parent_id,sort) VALUES(?,'dept',?,996)",
                 (P + 'D', _cn)).lastrowid
_gn = _c.execute("INSERT INTO org_nodes(name,node_type,parent_id,sort) VALUES(?,'group',?,997)",
                 (P + 'G', _dn)).lastrowid
_sn = _c.execute("INSERT INTO org_nodes(name,node_type,parent_id,sort) VALUES(?,'special',?,998)",
                 (P + 'S', _cn)).lastrowid
for nid, mid, rk in [(_cn, _mid[P + 'ch'], 'center_head'), (_dn, _mid[P + 'dh'], 'dept_head'),
                     (_sn, _mid[P + 'ch'], 'member')]:
    _c.execute("INSERT INTO org_appointments(node_id,member_id,role_key,is_primary,created_at) "
               "VALUES(?,?,?,1,datetime('now'))", (nid, mid, rk))
# 看板/板块：CnB 挂中心（3 板块）、SnB 挂中心下专项组（1）、DnB 挂部门（2）、GnB 挂部门下小组（1）
BOARDS = [(P + 'CnB', _cn, 3), (P + 'SnB', _sn, 1), (P + 'DnB', _dn, 2), (P + 'GnB', _gn, 1)]
for bid, dnid, ncol in BOARDS:
    _c.execute("INSERT INTO boards(board_id,board_name,owner,participants,creator,archived,created_at,sort) "
               "VALUES(?, '', '', '', 'admin', 0, datetime('now'), 0)", (bid,))
    _c.execute("INSERT INTO board_config(board_id,dept,dept_node_id,attr,status) "
               "VALUES(?, '测试部门', ?, '日常', '启用')", (bid, dnid))
    for i in range(1, ncol + 1):
        ck = '%s%s::%s%d' % (P, bid[len(P):], bid[len(P):], i)
        _c.execute("INSERT INTO board_columns(col_key,column_id,board_id,column_name,created_at,"
                   "creator,nature,category,year,completion) "
                   "VALUES(?,?,?,?,?,?, '日常','年度重点工作','2026','open')",
                   (ck, 'COL_' + ck, bid, '%s板块%d' % (bid[len(P):], i), '2026-01-01', 'admin'))
_c.commit()

CNB_COLS = [r[0] for r in _c.execute("SELECT col_key FROM board_columns WHERE board_id=? ORDER BY rowid",
                                     (P + 'CnB',))]
DNB_COLS = [r[0] for r in _c.execute("SELECT col_key FROM board_columns WHERE board_id=? ORDER BY rowid",
                                     (P + 'DnB',))]


def _boards_of(cfg):
    return [b['board_id'] for b in (cfg.get('all_boards') or [])]


async def main():
    # ── A. API：作用域 ──
    c1 = req(TOK, '/api/syn-config?dept_node_id=%d' % _cn)
    ok(c1.get('node_type') == 'center' and _boards_of(c1) == [P + 'CnB', P + 'SnB'],
       'A1 中心作用域 = 除部门外的架构（CnB + 专项组 SnB，不含 DnB/GnB）（%s）' % _boards_of(c1))
    c4 = req(TOK, '/api/syn-config?dept_node_id=%d' % _dn)
    ok(_boards_of(c4) == [P + 'DnB', P + 'GnB'],
       'A2 部门作用域不变（DnB + 下属小组 GnB）（%s）' % _boards_of(c4))

    sb1 = req(TOK, '/api/syn-boards?dept_node_ids=%d' % _cn)
    ok(sorted(b['board_id'] for b in (sb1.get('boards') or [])) == [P + 'CnB', P + 'SnB']
       and sorted(sb1.get('free_boards') or []) == [P + 'CnB', P + 'SnB'],
       'A3 综合看板（中心）= 中心本级看板，部门看板不进来（%s / free=%s）'
       % ([b['board_id'] for b in (sb1.get('boards') or [])], sb1.get('free_boards')))
    sb2 = req(TOK, '/api/syn-boards?dept_node_ids=%d,%d' % (_cn, _dn))
    ok(sorted(b['board_id'] for b in (sb2.get('boards') or []))
       == sorted([P + 'CnB', P + 'SnB', P + 'DnB', P + 'GnB']),
       'A4 多架构累加 = 中心本级 ∪ 部门子树（%s）' % [b['board_id'] for b in (sb2.get('boards') or [])])

    r = req(TOK, '/api/syn-config/%d' % _cn, 'PUT',
            {'schemes': [{'name': '越界', 'columns': DNB_COLS[0], 'extra_members': ''}], 'display_index': 0})
    ok(r.get('__http__') == 400, 'A5 PUT 中心配置塞部门板块 → 400（%s）' % r)

    r = req(TOK, '/api/syn-config/%d' % _cn, 'PUT',
            {'schemes': [{'name': '中心方案', 'columns': CNB_COLS[0], 'extra_members': ''}], 'display_index': 0})
    ok(r.get('ok') is True, 'A6a PUT 中心本级板块 → 200（%s）' % r)
    c1b = req(TOK, '/api/syn-config?dept_node_id=%d' % _cn)
    sc = (c1b.get('schemes') or [{}])[0]
    ok(sc.get('columns') == [CNB_COLS[0]], 'A6b 回读白名单 = 中心板块（%s）' % sc.get('columns'))
    sb3 = req(TOK, '/api/syn-boards?dept_node_ids=%d' % _cn)
    ok([b['board_id'] for b in (sb3.get('boards') or [])] == [P + 'CnB']
       and sb3.get('col_whitelist') == [CNB_COLS[0]],
       'A6c 综合看板按白名单收窄（%s / wl=%s）'
       % ([b['board_id'] for b in (sb3.get('boards') or [])], sb3.get('col_whitelist')))

    # A7 旧口径脏数据：历史方案里留着部门下的板块 → 服务端按作用域剔除（部分留在域内）
    _c.execute("DELETE FROM syn_scheme WHERE dept_node_id=? AND owner='admin'", (_cn,))
    _c.execute("INSERT INTO syn_scheme(dept_node_id,owner,name,columns,extra_members,is_display,updated_at) "
               "VALUES(?,?,?,?, '', 1, datetime('now'))",
               (_cn, 'admin', '旧口径方案', ','.join([CNB_COLS[0], CNB_COLS[1], DNB_COLS[0]])))
    _c.commit()
    sb4 = req(TOK, '/api/syn-boards?dept_node_ids=%d' % _cn)
    ok([b['board_id'] for b in (sb4.get('boards') or [])] == [P + 'CnB']
       and sorted(sb4.get('col_whitelist') or []) == sorted([CNB_COLS[0], CNB_COLS[1]])
       and not (sb4.get('free_boards') or []),
       'A7 旧白名单里的部门板块被剔除、域内板块保留（%s / wl=%s / free=%s）'
       % ([b['board_id'] for b in (sb4.get('boards') or [])], sb4.get('col_whitelist'),
          sb4.get('free_boards')))

    # A8 白名单**全部**落在域外 → 回落「本作用域全部看板」（不因旧配置把中心综合看板清空）
    _c.execute("UPDATE syn_scheme SET columns=? WHERE dept_node_id=? AND owner='admin'",
               (DNB_COLS[0], _cn))
    _c.commit()
    sb5 = req(TOK, '/api/syn-boards?dept_node_ids=%d' % _cn)
    ok(sorted(b['board_id'] for b in (sb5.get('boards') or [])) == [P + 'CnB', P + 'SnB']
       and not (sb5.get('col_whitelist') or [])
       and sorted(sb5.get('free_boards') or []) == [P + 'CnB', P + 'SnB'],
       'A8 白名单全在域外 → 按本作用域全部看板放开（%s / free=%s）'
       % ([b['board_id'] for b in (sb5.get('boards') or [])], sb5.get('free_boards')))
    _c.execute("UPDATE syn_scheme SET columns=? WHERE dept_node_id=? AND owner='admin'",
               (','.join([CNB_COLS[0], CNB_COLS[1], DNB_COLS[0]]), _cn))
    _c.commit()

    # ── B. 浏览器：弹窗可选项 / 说明 / 保存后保持打开 ──
    profile = os.path.join(os.environ.get('TEMP', '.'), 'cdp_t244')
    shutil.rmtree(profile, ignore_errors=True)
    proc = subprocess.Popen([r'C:\Program Files\Google\Chrome\Application\chrome.exe', '--headless=new',
                             '--disable-gpu', '--no-first-run', '--window-size=1440,900',
                             '--remote-debugging-port=9719', '--user-data-dir=' + profile, 'about:blank'],
                            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    w = None
    try:
        for _ in range(60):
            try:
                urllib.request.urlopen('http://127.0.0.1:9719/json/version', timeout=2)
                break
            except Exception:
                time.sleep(0.5)
        import websockets
        targets = json.loads(urllib.request.urlopen('http://127.0.0.1:9719/json', timeout=5).read())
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
                 "var rows=[].slice.call(document.querySelectorAll('#syn_cfg_boards input[data-syn-bid]'))"
                 ".map(function(x){return x.getAttribute('data-syn-bid')});"
                 "return {dept:SYN_CFG?SYN_CFG.dept_node_id:null,"
                 " typed:SYN_CFG?SYN_CFG.node_type:null,"
                 " rows:rows, checked:SYN_CHECKED.size,"
                 " note:(document.getElementById('syn_scope_note')||{}).textContent,"
                 " sel:(sel?[].slice.call(sel.options).filter(function(o){return o.selected}).map(function(o){return o.textContent}):[]),"
                 " opts:(sel?[].slice.call(sel.options).map(function(o){return o.textContent}):[]),"
                 " chips:[].slice.call(document.querySelectorAll('#syn_scheme_chips .syn-scheme-chip b')).map(function(x){return x.textContent}),"
                 " idx:SYN_SCHEME_IDX,"
                 " modal:getComputedStyle(document.getElementById('synConfigModal')).display};})()")

        # ① 打开中心配置：可选项只有中心本级看板 + 说明为「中心级」
        r0 = await ev("(async function(){SYN_MODE=null;await openSynConfigModal(%d);"
                      "await new Promise(function(r){setTimeout(r,400);});return %s;})()" % (_cn, probe), aw=True)
        ok(isinstance(r0, dict) and r0.get('rows') == [P + 'CnB', P + 'SnB'],
           'B1 中心配置只列中心本级看板（%s）' % (r0 or {}).get('rows'))
        ok(isinstance(r0, dict) and '中心级' in (r0.get('note') or ''),
           'B2 说明文案标明「中心级·不含部门」（%s）' % (r0 or {}).get('note'))
        ok(isinstance(r0, dict) and any('（中心级）' in t for t in (r0.get('opts') or [])),
           'B3 下拉里中心节点带「（中心级）」标注（%s）' % (r0 or {}).get('opts'))
        ok(isinstance(r0, dict) and r0.get('checked') == 2,
           'B4 旧口径方案装载时剔除部门板块（checked=%s 期望=2）' % (r0 or {}).get('checked'))

        # ② 切到部门：可选项 = 部门 + 下属小组；说明为「部门级」
        r1 = await ev("(async function(){await synCfgSwitchTo(%d);"
                      "await new Promise(function(r){setTimeout(r,500);});return %s;})()" % (_dn, probe), aw=True)
        ok(isinstance(r1, dict) and r1.get('dept') == _dn and r1.get('rows') == [P + 'DnB', P + 'GnB'],
           'B5 部门配置列部门子树看板（%s）' % (r1 or {}).get('rows'))
        ok(isinstance(r1, dict) and '部门级' in (r1.get('note') or ''),
           'B6 说明文案标明「部门级」（%s）' % (r1 or {}).get('note'))

        # ③ 切回中心：无未保存修改 → 不弹确认；保存后弹窗保持打开、状态保留
        r2 = await ev("""(async function(){
          var bak=window.confirm, asked=0;
          window.confirm=function(){asked++;return true;};
          await synCfgSwitchTo(%d);
          await new Promise(function(r){setTimeout(r,500);});
          var before={rows:%s, checked:SYN_CHECKED.size, idx:SYN_SCHEME_IDX,
                      chips:[].slice.call(document.querySelectorAll('#syn_scheme_chips .syn-scheme-chip b')).map(function(x){return x.textContent})};
          window.__put=null;
          var bak2=window.api;
          window.api=async function(path,opt){
            if(path.indexOf('/api/syn-config/')===0&&opt&&opt.method==='PUT'){
              window.__put={path:path, body:JSON.parse(opt.body)}; return {display:'旧口径方案'};
            }
            return bak2(path,opt);
          };
          await saveSynConfig();
          await new Promise(function(r){setTimeout(r,400);});
          window.api=bak2; window.confirm=bak;
          return {asked:asked, put:window.__put, before:before,
                  modal:getComputedStyle(document.getElementById('synConfigModal')).display,
                  after:{rows:%s, checked:SYN_CHECKED.size, idx:SYN_SCHEME_IDX,
                         chips:[].slice.call(document.querySelectorAll('#syn_scheme_chips .syn-scheme-chip b')).map(function(x){return x.textContent})},
                  dirty:synCfgSnapshot()!==SYN_CFG_SNAP};
        })()""" % (_cn, probe, probe), aw=True)
        ok(isinstance(r2, dict) and r2.get('asked') == 0,
           'B7 快照干净时切架构不弹「丢弃修改」确认（asked=%s）' % (r2 or {}).get('asked'))
        ok(isinstance(r2, dict) and (r2.get('put') or {}).get('path') == '/api/syn-config/%d' % _cn,
           'B8 保存提交到当前架构（%s）' % (r2 or {}).get('put'))
        ok(isinstance(r2, dict) and r2.get('modal') == 'flex',
           'B9 保存成功后弹窗保持打开（display=%s）' % (r2 or {}).get('modal'))
        ok(isinstance(r2, dict) and r2.get('after') == r2.get('before'),
           'B10 保存后配置状态保留（前 %s / 后 %s）' % ((r2 or {}).get('before'), (r2 or {}).get('after')))
        ok(isinstance(r2, dict) and r2.get('dirty') is False,
           'B11 保存后快照刷新为已保存态（dirty=%s）' % (r2 or {}).get('dirty'))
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
            FIX = (_cn, _dn, _gn, _sn)
            left = 0
            left += _c.execute("SELECT COUNT(*) FROM org_nodes WHERE name LIKE ?", (P + '%',)).fetchone()[0]
            left += _c.execute("SELECT COUNT(*) FROM boards WHERE board_id LIKE ?", (P + '%',)).fetchone()[0]
            left += _c.execute("SELECT COUNT(*) FROM users WHERE username LIKE ?", (P + '%',)).fetchone()[0]
            left += _c.execute("SELECT COUNT(*) FROM team_members WHERE account LIKE ?", (P + '%',)).fetchone()[0]
            for t in SYN_TABLES:
                left += sum(_c.execute('SELECT COUNT(*) FROM %s WHERE dept_node_id=?' % t,
                                       (i,)).fetchone()[0] for i in FIX)
            ok(left == 0, '零残留自查（剩余 %d）' % left)
        finally:
            _c.close()
    print('结果: %d PASS / %d FAIL' % (sum(1 for x in RES if x), sum(1 for x in RES if not x)))
    sys.exit(0 if all(RES) else 1)
