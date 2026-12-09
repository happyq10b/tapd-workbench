"""T-267i238 看板绑定小组唯一性 / 负责人派生 / 参与人池 / 跨组协同邀请（端到端，临时看板，测后清理）

用户口径（2026-12-08）：
  · 每个看板只能绑定一个小组；负责人=绑定小组组长（自动）；参与人只能从本组组员选；
  · 跨组协同人员：邀请 → 被邀请人 + 其组长**都同意**后生效（效果同参与人）；
  · 解绑 → 清空负责人/参与人/跨组协同（日志与历史事项人员不动）。

断言：
  ① 绑定后负责人自动=组长（hfc）；候选组员=预算组组员（scj）
  ② 参与人写入越界人员（llq）被剔除，仅保留组员 scj
  ③ 同一看板再绑到另一个小组 → 409（唯一绑定）
  ④ 邀请 llq → 被邀请人/组长各收到通知；仅一方同意不生效，双方同意后进入协同名单且获得看板可见性
  ⑤ 解绑 → 负责人/参与人/协同清空，未决邀请取消
"""
import json
import os
import sqlite3
import sys
import time
import urllib.request

BASE = 'http://127.0.0.1:8100'
sys.path.insert(0, 'src')
os.environ.setdefault('APP_SECRET', 'local-dev-secret-not-for-production')
from app.app import make_token  # noqa: E402

BID = '__t267i238_b'
NODE_YUSUAN = 971790   # 预算组（组长 hfc；组员 scj；已绑 B1796351884618）
NODE_TONGCHOU = 972296  # 统筹（组长 kpl）
BOARD_YS = 'B1796351884618'
fails = 0
total = 0


def ok(cond, label, extra=None):
    global fails, total
    total += 1
    print(('PASS ' if cond else 'FAIL ') + label
          + ((' | ' + json.dumps(extra, ensure_ascii=False)) if extra is not None else ''))
    if not cond:
        fails += 1


def db(sql, args=()):
    c = sqlite3.connect('src/app.db', timeout=20)
    c.row_factory = sqlite3.Row
    try:
        return [dict(r) for r in c.execute(sql, args)]
    finally:
        c.close()


def dbe(sql, args=()):
    c = sqlite3.connect('src/app.db', timeout=20)
    try:
        c.execute(sql, args)
        c.commit()
    finally:
        c.close()


def call(method, path, token, body=None):
    req = urllib.request.Request(BASE + path, method=method,
                                 data=json.dumps(body).encode() if body is not None else None,
                                 headers={'Content-Type': 'application/json', 'Authorization': 'Bearer ' + token})
    try:
        with urllib.request.urlopen(req, timeout=20) as r:
            return r.status, json.loads(r.read().decode() or '{}')
    except urllib.error.HTTPError as e:
        try:
            return e.code, json.loads(e.read().decode() or '{}')
        except Exception:
            return e.code, {}


# ⚠️ T-267i244-quater 事故复盘：本测试原先把预算组的 boards 直接写成临时看板、结束时写空，
#   把**真实绑定**（经营分析工作）一起抹掉了 —— 每跑一次回归就解绑一次。现改为「读原值 → 追加 → 恢复原值」。
_ORIG_BOARDS = ''


def _read_orig():
    row = db('SELECT boards FROM workgroups WHERE id=970227')
    return ((row[0]['boards'] if row else '') or '').strip()


def bind_node(boards):
    """把预算组的绑定设为 boards（调用方负责传完整列表）。"""
    return call('PUT', '/api/org/nodes/%d/boards' % NODE_YUSUAN, make_token('admin'),
                {'boards': boards})


def cleanup():
    # 先按「本测试的邀请 id」删消息（结果通知正文不含看板前缀，只靠 LIKE 会漏 → 通知残留到真实用户）
    for row in db('SELECT id FROM board_collab_invites WHERE board_id=?', (BID,)):
        dbe('DELETE FROM messages WHERE card_id=?', (str(row['id']),))
    dbe('DELETE FROM board_collab_invites WHERE board_id=?', (BID,))
    dbe('DELETE FROM boards WHERE board_id=?', (BID,))
    dbe("DELETE FROM messages WHERE kind='board_collab_invite' AND content LIKE '%__t267i238%'")
    # 恢复预算组原有绑定（精确还原，绝不清空真实看板）
    if _ORIG_BOARDS:
        dbe('UPDATE workgroups SET boards=? WHERE id=970227', (_ORIG_BOARDS,))
    else:
        row = db('SELECT boards FROM workgroups WHERE id=970227')
        keep = [x for x in (row[0]['boards'] if row else '').split(',') if x and x != BID]
        dbe('UPDATE workgroups SET boards=? WHERE id=970227', (','.join(keep),))


_ORIG_BOARDS = _read_orig()
cleanup()
try:
    dbe("""INSERT INTO boards (board_id, board_name, owner, participants, collab_accounts, archived)
           VALUES (?,?, '', '', '', 0)""", (BID, '__t267i238 测试看板'))
    tok_admin = make_token('admin')
    tok_llq = make_token('llq')
    tok_zwt = make_token('zwt')

    # ① 绑定到预算组
    _bind_with = ((_ORIG_BOARDS + ',') if _ORIG_BOARDS else '') + BID
    st, r = bind_node(_bind_with)
    ok(st == 200, '① 绑定看板到预算组', (st, r))
    b = db('SELECT owner, participants, collab_accounts FROM boards WHERE board_id=?', (BID,))[0]
    ok(b['owner'] == 'hfc', '①b 负责人自动=预算组组长 hfc', b)
    st, gi = call('GET', '/api/boards/%s/group_info' % BID, tok_admin)
    ok(st == 200 and gi.get('bound_group', {}).get('node_id') == NODE_YUSUAN,
       '①c 绑定小组信息下发', gi.get('bound_group'))
    ok([m['account'] for m in (gi.get('members') or [])] == ['scj'],
       '①d 组员池=预算组组员', gi.get('members'))

    # ② 参与人池约束
    st, r = call('PUT', '/api/boards/%s/participants' % BID, tok_admin,
                 {'participants': 'scj,llq'})
    b = db('SELECT participants FROM boards WHERE board_id=?', (BID,))[0]
    ok(st == 200 and b['participants'] == 'scj', '② 越界参与人被剔除，仅留组员', (b, r))

    # ③ 唯一绑定
    st, r = call('PUT', '/api/org/nodes/%d/boards' % NODE_TONGCHOU, tok_admin,
                 {'boards': BID})
    ok(st == 409, '③ 同一看板再绑到其他小组 → 409', (st, r))

    # ④ 跨组协同邀请（llq 费用组组员，组长 zwt）
    st, r = call('POST', '/api/boards/%s/collab/invite' % BID, tok_admin, {'accounts': 'llq'})
    ok(st == 200 and r.get('created') == ['llq'], '④ 发起协同邀请', (st, r))
    inv = db("SELECT * FROM board_collab_invites WHERE board_id=? AND invitee='llq' ORDER BY id DESC", (BID,))
    iid = inv[0]['id'] if inv else 0
    ok(inv and inv[0]['leader'] == 'zwt', '④b 邀请记录带被邀请人组长', inv)
    st, msg = call('GET', '/api/messages', tok_llq)
    m1 = [m for m in (msg.get('messages') or []) if m.get('kind') == 'board_collab_invite'
          and m.get('invite', {}).get('id') == iid]
    ok(m1 and m1[0]['invite']['can_act'], '④c 被邀请人收到可审批通知', m1[:1])
    st, msg2 = call('GET', '/api/messages', tok_zwt)
    m2 = [m for m in (msg2.get('messages') or []) if m.get('kind') == 'board_collab_invite'
          and m.get('invite', {}).get('id') == iid]
    ok(m2 and m2[0]['invite']['can_act'], '④d 组长收到可审批通知', m2[:1])

    st, r = call('POST', '/api/boards/%s/collab/decide' % BID, tok_llq,
                 {'invite_id': iid, 'action': 'approve'})
    b = db('SELECT collab_accounts FROM boards WHERE board_id=?', (BID,))[0]
    ok(st == 200 and not r.get('added') and b['collab_accounts'] == '',
       '④e 仅被邀请人同意 → 尚未生效', (r, b))
    st, r = call('POST', '/api/boards/%s/collab/decide' % BID, tok_zwt,
                 {'invite_id': iid, 'action': 'approve'})
    b = db('SELECT collab_accounts FROM boards WHERE board_id=?', (BID,))[0]
    ok(st == 200 and r.get('added') and b['collab_accounts'] == 'llq',
       '④f 双方同意 → 加入协同名单', (r, b))

    sys.path.insert(0, 'src')
    import app.app as A
    ok(BID in A._owner_participant_boards('llq'), '④g 协同人员获得看板可见性（同参与人）')
    ok('llq' in (A._column_allowed_accounts(BID, 'llq') or set()), '④h 协同人员进入板块选人池',
       sorted(A._column_allowed_accounts(BID, 'llq') or set()))
    # 再发一条保持 pending 的邀请（用于解绑取消断言）
    st, r = call('POST', '/api/boards/%s/collab/invite' % BID, tok_admin, {'accounts': 'wcm'})
    inv2 = db("SELECT id FROM board_collab_invites WHERE board_id=? AND invitee='wcm'", (BID,))
    iid2 = inv2[0]['id'] if inv2 else 0
    ok(st == 200 and iid2, '④i 再发一条待审批邀请', (st, r))

    # ④j 任一方拒绝 → 邀请整体终止（不加入协同）
    st, r = call('POST', '/api/boards/%s/collab/invite' % BID, tok_admin, {'accounts': 'hym'})
    inv3 = db("SELECT id FROM board_collab_invites WHERE board_id=? AND invitee='hym'", (BID,))
    iid3 = inv3[0]['id'] if inv3 else 0
    tok_hym = make_token('hym')
    st, r = call('POST', '/api/boards/%s/collab/decide' % BID, tok_hym, {'invite_id': iid3, 'action': 'reject'})
    inv3s = db('SELECT status_invitee, status_leader FROM board_collab_invites WHERE id=?', (iid3,))
    ok(st == 200 and inv3s and inv3s[0]['status_invitee'] == 'rejected'
       and inv3s[0]['status_leader'] == 'rejected', '④j 一方拒绝 → 邀请整体终止', inv3s)

    # ⑤ 解绑清理
    st, r = bind_node(_ORIG_BOARDS)
    b = db('SELECT owner, participants, collab_accounts FROM boards WHERE board_id=?', (BID,))[0]
    ok(st == 200 and b == {'owner': '', 'participants': '', 'collab_accounts': ''},
       '⑤ 解绑 → 负责人/参与人/协同全部清空', b)
    inv2s = db('SELECT status_invitee, status_leader FROM board_collab_invites WHERE id=?', (iid2,))
    ok(inv2s and inv2s[0]['status_invitee'] == 'cancelled', '⑤b 未决邀请取消', inv2s)
    inv1s = db('SELECT status_invitee, status_leader FROM board_collab_invites WHERE id=?', (iid,))
    # T-267i244-ter（用户 2026-12-09）：解绑后已通过的协同也失效（行保留，可追溯），
    #   重新绑定后必须重新邀请；否则会被判「已加入协同」而邀请不进来
    ok(inv1s and inv1s[0]['status_invitee'] == 'revoked',
       '⑤c 历史已通过邀请标记失效（revoked，行保留）', inv1s)
    # 重新绑定后必须能重新邀请（不再被历史记录拦截）
    st, r = bind_node(_bind_with)
    st, r = call('POST', '/api/boards/%s/collab/invite' % BID, tok_admin, {'accounts': 'llq'})
    ok(st == 200 and 'llq' in (r.get('created') or []), '⑤d 重新绑定后可重新邀请', (st, r))
finally:
    cleanup()

print('---- 汇总: PASS %d / FAIL %d' % (total - fails, fails))
sys.exit(1 if fails else 0)
