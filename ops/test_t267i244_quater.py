"""T-267i244-quater 看板保存「失效」（编辑锁接管）+ 邀请文案精简 测试

用户 2026-12-09：
  ① 保存看板按钮失效、无法保存参与人 —— 根因是他人/僵尸编辑锁把保存 409 掉；
  ② 邀请通知文案去掉「（你的组长也需同意）」「（本人也需同意）」。

断言：
  ① 管理员持锁 → 组长调用接管接口成功，持有者变为组长
  ② 接管后组长保存参与人不再 409（能保存）
  ③ 邀请通知正文 = 「X 邀请你参与看板「B」的跨组协同，需你同意」/「…需你同意」（无括号补充）
  ④ 弹窗接口文案同口径
测试数据带前缀，finally 清理。
"""
import json
import os
import sqlite3
import sys
import urllib.error
import urllib.request

sys.path.insert(0, 'src')
os.environ.setdefault('APP_SECRET', 'local-dev-secret-not-for-production')
import app.app as A  # noqa: E402
from app.app import make_token  # noqa: E402

BASE = 'http://127.0.0.1:8100'
BID = '__t267i244q_b'
fails = 0
total = 0


def ok(cond, label, extra=None):
    global fails, total
    total += 1
    print(('PASS ' if cond else 'FAIL ') + label
          + ((' | ' + json.dumps(extra, ensure_ascii=False)) if extra is not None else ''))
    if not cond:
        fails += 1


def call(method, path, who, body=None):
    req = urllib.request.Request(
        BASE + path, method=method,
        data=(json.dumps(body).encode() if body is not None else None),
        headers={'Content-Type': 'application/json', 'Authorization': 'Bearer ' + make_token(who)})
    try:
        with urllib.request.urlopen(req, timeout=15) as r:
            return r.status, json.loads(r.read().decode() or '{}')
    except urllib.error.HTTPError as e:
        try:
            return e.code, json.loads(e.read().decode() or '{}')
        except Exception:
            return e.code, {}


def db(sql, args=()):
    c = sqlite3.connect('src/app.db')
    c.row_factory = sqlite3.Row
    try:
        return [dict(r) for r in c.execute(sql, args)]
    finally:
        c.close()


def main():
    orig = A.dbq('SELECT boards FROM workgroups WHERE id=9')[0]['boards']
    inv_ids = []
    try:
        A.dbe("""INSERT INTO boards (board_id,board_name,owner,participants,archived,creator)
                 VALUES (?,?,?,?,0,'__test')""", (BID, '__t267i244q 测试看板', 'zwt', ''))
        A.dbe('UPDATE workgroups SET boards=? WHERE id=9', (orig + ',' + BID,))

        # ③ 邀请通知文案
        st, r = call('POST', '/api/boards/%s/collab/invite' % BID, 'admin', {'accounts': 'scj'})
        ok(st == 200 and r.get('created') == ['scj'], '③ 邀请已发出', (st, r))
        inv = db('SELECT id FROM board_collab_invites WHERE board_id=? ORDER BY id DESC', (BID,))
        if inv:
            iid = inv[0]['id']
            inv_ids.append(iid)
            m_invitee = db("SELECT content FROM messages WHERE receiver='scj' AND card_id=? AND kind='board_collab_invite'", (str(iid),))
            m_leader = db("SELECT content FROM messages WHERE receiver='hfc' AND card_id=? AND kind='board_collab_invite'", (str(iid),))
            c1 = (m_invitee[0]['content'] if m_invitee else '')
            c2 = (m_leader[0]['content'] if m_leader else '')
            ok(c1.endswith('，需你同意') and '（' not in c1, '③b 被邀请人文案已精简', c1)
            ok(c2.endswith('，需你同意') and '（' not in c2, '③c 组长文案已精简', c2)

            # ④ 弹窗接口同口径
            st, pop = call('GET', '/api/messages/popups', 'scj')
            texts = [p.get('text', '') for p in (pop.get('popups') or []) if p.get('type') == 'invite']
            ok(st == 200 and any('需你同意' in t and '（' not in t for t in texts),
               '④ 弹窗文案已精简', texts)

        # ①② 编辑锁接管
        st, r = call('POST', '/api/locks/acquire', 'admin', {'key': 'board:' + BID})
        ok(st == 200, '① 管理员先持锁', (st, r))
        st, r = call('POST', '/api/locks/takeover', 'zwt', {'key': 'board:' + BID})
        ok(st == 200 and r.get('prev') == 'admin', '①b 组长接管成功（记录原持有者）', (st, r))
        st, h = call('GET', '/api/locks/holder?key=' + urllib.parse.quote('board:' + BID), 'zwt')
        ok(st == 200 and h.get('locked_by') == 'zwt', '①c 锁持有者已变为组长', h)
        st, r = call('PUT', '/api/boards/%s/participants' % BID, 'zwt', {'participants': ''})
        ok(st == 200, '② 接管后保存参与人不再 409', (st, r))
        # 无权限者不能接管
        st, r = call('POST', '/api/locks/takeover', 'llq', {'key': 'board:' + BID})
        ok(st == 403, '②b 无看板权限者接管被拒', (st, r))
    finally:
        A.dbe('UPDATE workgroups SET boards=? WHERE id=9', (orig,))
        for i in inv_ids:
            A.dbe('DELETE FROM messages WHERE card_id=?', (str(i),))
            A.dbe('DELETE FROM board_collab_invites WHERE id=?', (i,))
        A.dbe('DELETE FROM boards WHERE board_id=?', (BID,))
        left = A.dbq('SELECT COUNT(*) AS n FROM boards WHERE board_id=?', (BID,))[0]['n']
        print('清理后残留：board=%d' % left)
    print('---- 汇总: PASS %d / FAIL %d' % (total - fails, fails))
    return fails


if __name__ == '__main__':
    import urllib.parse  # noqa: F401  (供上面的 quote 使用)
    sys.exit(1 if main() else 0)
