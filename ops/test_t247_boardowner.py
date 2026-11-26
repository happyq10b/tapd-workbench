# -*- coding: utf-8 -*-
"""T-247 回归：看板归属解析（dept_node_id 失效 → 按归属部门名回退）。

背景（用户 2026-11-26）：「展示案例」归属部门是**财务中心**，但 board_config.dept_node_id
残留了已删除节点的 id（970199）→ 之前按裸 id 归组，导致它
  ① 在【方案配置】的财务中心可勾选清单里看不到；
  ② 被误判成「未配置架构」（当公共看板）；
  ③ 架构树里中心节点的 owned_boards / arch_boards 不含它。
本测试用夹具复现这三条，并确认「真正未配置」的看板行为不变。
"""
import json, os, sqlite3, sys, urllib.error, urllib.request

sys.path.insert(0, r'E:/WB缓存/2026-10-26-15-55-08/src')
os.environ.setdefault('APP_SECRET', 'local-dev-secret-not-for-production')
from app.app import make_token

BASE = 'http://127.0.0.1:8100'
DB = r'E:/WB缓存/2026-10-26-15-55-08/src/app.db'
P = '__t247_'
RES = []


def ok(cond, name, dbg=None):
    RES.append(bool(cond))
    print(('PASS ' if cond else 'FAIL ') + name
          + (('  ← ' + json.dumps(dbg, ensure_ascii=False)[:260]) if (dbg is not None and not cond) else ''))


def req(tok, path, method='GET', body=None):
    r = urllib.request.Request(BASE + path, method=method,
                               data=json.dumps(body).encode() if body is not None else None,
                               headers={'Content-Type': 'application/json',
                                        'Authorization': 'Bearer ' + tok})
    try:
        return json.loads(urllib.request.urlopen(r, timeout=20).read() or '{}')
    except urllib.error.HTTPError as e:
        return {'__http__': e.code, 'detail': (e.read().decode() or '')[:200]}


c = sqlite3.connect(DB, timeout=15)
c.execute('PRAGMA busy_timeout=15000')
ACC_U = P + 'u'
CN = DN = 0
B_OK = B_BAD = B_FREE = ''
TKADM = make_token('admin')
TKU = ''      # 必须在插入 users 之后签发（seq 与 active_seq 绑定）


def clean():
    global CN, DN
    for bid in (B_OK, B_BAD, B_FREE):
        if bid:
            c.execute('DELETE FROM board_config WHERE board_id=?', (bid,))
            c.execute('DELETE FROM boards WHERE board_id=?', (bid,))
            c.execute('DELETE FROM board_columns WHERE board_id=?', (bid,))
    for nid in (DN, CN):
        if nid:
            c.execute('DELETE FROM syn_scheme WHERE dept_node_id=?', (nid,))
            c.execute('DELETE FROM syn_config_member WHERE dept_node_id=?', (nid,))
            c.execute('DELETE FROM board_config WHERE dept_node_id=?', (nid,))
    c.execute("DELETE FROM org_appointments WHERE node_id IN (SELECT id FROM org_nodes WHERE name LIKE ?)", (P + '%',))
    c.execute("DELETE FROM org_nodes WHERE name LIKE ?", (P + '%',))
    c.execute('DELETE FROM team_members WHERE account=?', (ACC_U,))
    c.execute('DELETE FROM users WHERE username=?', (ACC_U,))
    c.execute('DELETE FROM messages WHERE receiver IN (?,?) OR sender IN (?,?)', (ACC_U, P + '用户', ACC_U, P + '用户'))
    c.commit()


clean()
CN = c.execute("INSERT INTO org_nodes(name,node_type,parent_id,sort) VALUES(?,'center',0,800)",
               (P + 'C',)).lastrowid
DN = c.execute("INSERT INTO org_nodes(name,node_type,parent_id,sort) VALUES(?,'dept',?,800)",
               (P + 'D', CN)).lastrowid
c.execute("INSERT INTO users(username,password_hash,role,active_seq) VALUES(?,'x','editor',1)", (ACC_U,))
c.execute("INSERT INTO team_members(name,account,created_at,status) VALUES(?,?,datetime('now'),'active')",
          (P + '用户', ACC_U))
c.commit()
TKU = make_token(ACC_U)   # 用户已落库后再签：seq 取到 active_seq，否则 401

try:
    # 三块看板：正常归属 / 归属名有效但 id 失效 / 真·未配置 / 名称也失效
    r1 = req(TKADM, '/api/boards', 'POST', {'board_name': P + 'ok', 'dept': P + 'C'})
    B_OK = r1.get('board_id') or ''
    r2 = req(TKADM, '/api/boards', 'POST', {'board_name': P + 'bad', 'dept': P + 'C'})
    B_BAD = r2.get('board_id') or ''
    r3 = req(TKADM, '/api/boards', 'POST', {'board_name': P + 'free', 'dept': P + 'C'})
    B_FREE = r3.get('board_id') or ''
    ok(all((B_OK, B_BAD, B_FREE)), 'F1 建 3 块夹具看板（%s）' % [r1, r2, r3])

    # 制造脏数据：B_OK id 失效（名称仍指向 C）；B_BAD 名称也失效；B_FREE 删掉整行配置
    c.execute('UPDATE board_config SET dept_node_id=9999999 WHERE board_id=?', (B_OK,))
    c.execute("UPDATE board_config SET dept=?, dept_node_id=9999999 WHERE board_id=?", (P + '不存在', B_BAD))
    c.execute('DELETE FROM board_config WHERE board_id=?', (B_FREE,))
    c.commit()

    # ── A. 方案配置：失效 id 按名称回退 → 出现在中心可勾选清单 ──
    cfg = req(TKADM, '/api/syn-config?dept_node_id=%d' % CN)
    names = {b['board_id']: b['board_name'] for b in (cfg.get('all_boards') or [])}
    ok(B_OK in names and names[B_OK] == P + 'ok',
       'A1 中心候选含「名称可解析」的看板（%s）' % list(names.values()))
    ok(B_BAD not in names, 'A2 名称也解析不到的看板不进候选（%s）' % list(names.values()))
    ok(B_FREE not in names, 'A3 真·未配置的看板不进中心候选（%s）' % list(names.values()))

    # ── B. 架构树：不再误判成「未配置架构」，且中心节点 owned_boards 含它 ──
    tree = req(TKADM, '/api/org/tree')
    un = {x['board_id'] for x in (tree.get('unassigned_boards') or [])}
    ok(B_OK not in un, 'B1 归属名有效的看板不在「未配置架构」里（%s）' % sorted(un))
    ok(B_BAD in un and B_FREE in un, 'B2 真正解析不到的看板仍在「未配置架构」里（%s）' % sorted(un))
    node_c = [n for n in (tree.get('tree') or []) if n['id'] == CN]
    owned = set((node_c[0].get('owned_boards') if node_c else []) or [])
    ok(B_OK in owned, 'B3 中心节点 owned_boards 含该看板（%s）' % sorted(owned))
    ok(B_BAD not in owned, 'B4 解析失败的看板不进 owned_boards')

    # ── C. /api/me：下发的 dept_node_id 归一（不再吐失效 id）──
    me = req(TKADM, '/api/me')
    rows = {b['board_id']: b for b in (me.get('boards') or [])}
    got = (rows.get(B_OK) or {}).get('dept_node_id')
    ok(got == CN, 'C1 /api/me 的 dept_node_id 已归一为中心节点 %d（实际 %s）' % (CN, got))

    # ── D. 可见性：不再被当公共看板；真·未配置的仍然是公共看板 ──
    meu = req(TKU, '/api/me')
    vis = {b['board_id'] for b in (meu.get('boards') or [])}
    ok(B_OK not in vis, 'D1 普通用户看不到「中心归属但无 ACL」的看板（不再当公共）')
    ok(B_FREE in vis, 'D2 真·未配置的看板仍对全员可见（公共看板语义未变）',
       {'FREE': B_FREE, 'vis': sorted(vis), 'me_err': meu.get('__http__')})
finally:
    clean()
    left = 0
    left += c.execute("SELECT COUNT(*) FROM org_nodes WHERE name LIKE ?", (P + '%',)).fetchone()[0]
    left += c.execute("SELECT COUNT(*) FROM boards WHERE board_name LIKE ?", (P + '%',)).fetchone()[0]
    left += c.execute("SELECT COUNT(*) FROM users WHERE username=?", (ACC_U,)).fetchone()[0]
    left += c.execute("SELECT COUNT(*) FROM team_members WHERE account=?", (ACC_U,)).fetchone()[0]
    ok(left == 0, '零残留自查（剩余 %d）' % left)
    c.close()

print('结果: %d PASS / %d FAIL' % (sum(1 for x in RES if x), sum(1 for x in RES if not x)))
sys.exit(0 if all(RES) else 1)
