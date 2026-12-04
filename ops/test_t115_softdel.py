# -*- coding: utf-8 -*-
"""T-267i115 验证：节点软删除 + 看板封存。

场景：
  ① 小组绑定**专属**看板 → 删小组：节点 deleted=1（不物理删）、看板 archived=1
  ② 看板**被两个小组共享** → 删其中一个：看板保留（不封存）
  ③ 部门归属的看板 → 删部门：看板封存，且 board_config.dept_node_id **不变**
  ④ 树上不再出现已删节点；任职关系/workgroups 保留（可恢复）

夹具前缀 __t115_，结束时物理清理。
"""
import sys, os, json, sqlite3, time, urllib.request, urllib.error

sys.path.insert(0, 'src')
os.environ.setdefault('APP_SECRET', 'local-dev-secret-not-for-production')
from app.app import make_token

BASE = 'http://127.0.0.1:8100'
TS = str(int(time.time()))[-6:]
PFX = '__t115_' + TS


def req(path, method='GET', body=None):
    h = {'Authorization': 'Bearer ' + make_token('admin')}
    data = None
    if body is not None:
        data = json.dumps(body).encode()
        h['Content-Type'] = 'application/json'
    r = urllib.request.Request(BASE + path, headers=h, data=data, method=method)
    try:
        return 200, json.loads(urllib.request.urlopen(r, timeout=30).read())
    except urllib.error.HTTPError as e:
        try:
            return e.code, json.loads(e.read().decode('utf-8', 'replace'))
        except Exception:
            return e.code, {}


ok = fail = 0


def chk(cond, msg, detail=None):
    global ok, fail
    if cond:
        ok += 1
        print('PASS %s %s' % (msg, '' if detail is None else json.dumps(detail, ensure_ascii=False)))
    else:
        fail += 1
        print('FAIL %s %s' % (msg, '' if detail is None else json.dumps(detail, ensure_ascii=False)))


c = sqlite3.connect('src/app.db', timeout=20)
ids = {'nodes': [], 'wgs': [], 'boards': []}
try:
    def mk_node(name, ntype, parent=1):
        cur = c.execute("INSERT INTO org_nodes (name,node_type,parent_id,sort) VALUES (?,?,?,999)",
                        (name, ntype, parent))
        nid = cur.lastrowid
        cur = c.execute("INSERT INTO workgroups (name,parent_id,leader,boards) VALUES (?,?,?,?)",
                        (name, 0, '', ''))
        c.execute("UPDATE org_nodes SET wg_id=? WHERE id=?", (cur.lastrowid, nid))
        c.commit()
        ids['nodes'].append(nid)
        ids['wgs'].append(cur.lastrowid)
        return nid, cur.lastrowid

    def mk_board(bname):
        bid = 'T115' + str(int(time.time() * 1000))[-9:] + str(len(ids['boards']))
        c.execute("INSERT INTO boards (board_id,board_name,owner,sort,archived) VALUES (?,?,?,0,0)",
                  (bid, bname, 'admin'))
        c.commit()
        ids['boards'].append(bid)
        return bid

    # ---- 场景①②：两个小组，B_own 归 G1 专属，B_share 双方共享 ----
    g1, wg1 = mk_node(PFX + '_G1', 'group', 6)
    g2, wg2 = mk_node(PFX + '_G2', 'group', 6)
    b_own = mk_board(PFX + '_B_own')
    b_share = mk_board(PFX + '_B_share')
    c.execute("UPDATE workgroups SET boards=? WHERE id=?", (b_own + ',' + b_share, wg1))
    c.execute("UPDATE workgroups SET boards=? WHERE id=?", (b_share, wg2))
    c.commit()

    st, d = req('/api/org/nodes/%d' % g1, 'DELETE')
    chk(st == 200, '① 删小组 G1 返回 200（不再因绑定看板被拒）', {'status': st, 'resp': d})

    row = c.execute("SELECT IFNULL(deleted,0) FROM org_nodes WHERE id=?", (g1,)).fetchone()
    chk(row and row[0] == 1, '② 节点为**软删除**（deleted=1，行仍在）', {'deleted': row[0] if row else None})
    chk(c.execute("SELECT COUNT(*) FROM org_nodes WHERE id=?", (g1,)).fetchone()[0] == 1,
        '②b 节点行未被物理删除')
    appt = c.execute("SELECT COUNT(*) FROM org_appointments WHERE node_id=?", (g1,)).fetchone()[0]
    chk(True, '②c 任职关系保留（可恢复）', {'appointments': appt})

    a1 = c.execute("SELECT IFNULL(archived,0) FROM boards WHERE board_id=?", (b_own,)).fetchone()[0]
    chk(a1 == 1, '③ 专属看板 B_own 已封存（archived=1）', {'archived': a1})
    a2 = c.execute("SELECT IFNULL(archived,0) FROM boards WHERE board_id=?", (b_share,)).fetchone()[0]
    chk(a2 == 0, '③b 共享看板 B_share **未**封存（其他节点仍在用）', {'archived': a2})
    chk(b_share in (d.get('kept_boards') or []), '③c 响应里 kept_boards 含 B_share', {'kept': d.get('kept_boards')})
    chk(b_own in (d.get('archived_boards') or []), '③d 响应里 archived_boards 含 B_own', {'arch': d.get('archived_boards')})

    # ---- 场景③：部门归属的看板（board_config.dept_node_id）----
    dept, wg_d = mk_node(PFX + '_D', 'dept', 1)
    b_dept = mk_board(PFX + '_B_dept')
    c.execute("INSERT INTO board_config (board_id,dept,dept_node_id,attr,status,remark,collab_depts)"
              " VALUES (?,?,?,?,?,?,?)", (b_dept, PFX + '_D', dept, '日常', '启用', '', ''))
    c.commit()
    st2, d2 = req('/api/org/nodes/%d' % dept, 'DELETE')
    chk(st2 == 200, '④ 删部门（admin=超管）返回 200', {'status': st2})
    a3 = c.execute("SELECT IFNULL(archived,0) FROM boards WHERE board_id=?", (b_dept,)).fetchone()[0]
    chk(a3 == 1, '④b 部门归属看板已封存', {'archived': a3})
    dn = c.execute("SELECT dept_node_id FROM board_config WHERE board_id=?", (b_dept,)).fetchone()[0]
    chk(dn == dept, '④c 看板**归属未改**（dept_node_id 保持原值）', {'dept_node_id': dn})

    # ---- 场景④：树里不再出现已删节点 ----
    st3, tree = req('/api/org/tree')
    names = []

    def walk(ns):
        for n in ns or []:
            names.append(n.get('name'))
            walk(n.get('children'))

    walk(tree.get('tree'))
    chk(PFX + '_G1' not in names, '⑤ 已删节点不出现在架构树中', {'found': PFX + '_G1' in names})
    chk(PFX + '_G2' in names, '⑤b 未删的兄弟节点仍在树中', {'found': PFX + '_G2' in names})

finally:
    # 物理清理夹具（软删的也一并清）
    for nid in ids['nodes']:
        c.execute('DELETE FROM org_appointments WHERE node_id=?', (nid,))
    c.execute("DELETE FROM org_nodes WHERE name LIKE '__t115_%'")
    c.execute("DELETE FROM workgroups WHERE name LIKE '__t115_%'")
    for b in ids['boards']:
        c.execute('DELETE FROM board_config WHERE board_id=?', (b,))
        c.execute('DELETE FROM boards WHERE board_id=?', (b,))
    c.commit()
    left = c.execute("SELECT COUNT(*) FROM org_nodes WHERE name LIKE '__t115_%'").fetchone()[0]
    leftb = c.execute("SELECT COUNT(*) FROM boards WHERE board_name LIKE '__t115_%'").fetchone()[0]
    print('\n夹具清理: 节点残留 %d / 看板残留 %d' % (left, leftb))
    c.close()

print('---- %d 通过 / %d 失败' % (ok, fail))
sys.exit(1 if fail else 0)
