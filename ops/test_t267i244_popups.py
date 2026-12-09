"""T-267i244 通知弹窗（协同邀请审批 / 邀请结果 / 上级@）端到端测试

用户 2026-12-09：
  ② 跨组协同邀请通过后要有通知提示，登录即弹窗同步；
  ③ 需要用户选择是否同意的通知，不能只出现在通知里，登录即弹窗；
  ④ 来自「总经理 / 中心负责人」的 @ 信息，也要同步弹窗。

覆盖：
  ① 待我审批的邀请 → 被邀请人 / 组长各有一条 invite 弹窗；无关人没有
  ② 单方同意后仍待另一方；双方同意 → 邀请人收到 invite_result 弹窗（ok=True），且只弹一次（ack 后消失）
  ③ 上级（gm=yh）@ → need_popup=1 → mention 弹窗；ack 后不再出现
  ④ 普通成员（kpl）@ → need_popup=0（不弹窗）
测试数据全部带前缀并在 finally 清理。
"""
import asyncio
import os
import sys

sys.path.insert(0, 'src')
os.environ.setdefault('APP_SECRET', 'local-dev-secret-not-for-production')
import app.app as A  # noqa: E402

BID = '__t267i244_b'
fails = 0
total = 0


def ok(cond, label, extra=None):
    global fails, total
    total += 1
    print(('PASS ' if cond else 'FAIL ') + label
          + ((' | ' + repr(extra)) if extra is not None else ''))
    if not cond:
        fails += 1


def popups(who):
    return A.message_popups(username=who).get('popups') or []


def main():
    inv_id = None
    msg_ids = []
    try:
        # ── 造临时看板 + 待审批邀请（decide 会校验看板存在）──
        A.dbe("""INSERT INTO boards (board_id, board_name, owner, participants, archived, creator)
                 VALUES (?,?,?,?,0,'__test')""", (BID, '__t267i244 测试看板', 'kpl', ''))
        A.dbe("""INSERT INTO board_collab_invites (board_id, invitee, leader, inviter,
                  status_invitee, status_leader, created_at, updated_at)
                 VALUES (?,?,?,?, 'pending','pending',?,?)""",
              (BID, 'llq', 'zwt', 'kpl', A._wk_now(), A._wk_now()))
        inv_id = A.dbq('SELECT MAX(id) AS id FROM board_collab_invites')[0]['id']

        # ① 被邀请人 / 组长各有一条；无关人没有
        p_llq = [x for x in popups('llq') if x['type'] == 'invite' and x['invite_id'] == inv_id]
        p_zwt = [x for x in popups('zwt') if x['type'] == 'invite' and x['invite_id'] == inv_id]
        p_kpl = [x for x in popups('kpl') if x['type'] == 'invite' and x['invite_id'] == inv_id]
        ok(len(p_llq) == 1 and p_llq[0]['side'] == 'invitee', '① 被邀请人收到审批弹窗', p_llq)
        ok(len(p_zwt) == 1 and p_zwt[0]['side'] == 'leader', '①b 组长收到审批弹窗', p_zwt)
        ok(not p_kpl, '①c 无关人不弹', p_kpl)
        ok('邀请你参与' in (p_llq[0]['text'] if p_llq else ''), '①d 文案含看板与邀请人',
           p_llq[0]['text'] if p_llq else '')

        # ② 单方同意 → 仍待另一方
        asyncio.run(A.board_collab_decide(BID, A.CollabDecideReq(invite_id=inv_id, action='approve'), username='llq'))
        ok(not [x for x in popups('llq') if x['type'] == 'invite' and x['invite_id'] == inv_id],
           '② 被邀请人同意后不再弹（自己这侧已处理）')
        ok([x for x in popups('zwt') if x['type'] == 'invite' and x['invite_id'] == inv_id],
           '②b 组长仍待审批')

        # 双方同意 → 邀请人收到结果弹窗
        asyncio.run(A.board_collab_decide(BID, A.CollabDecideReq(invite_id=inv_id, action='approve'), username='zwt'))
        res = [x for x in popups('kpl') if x['type'] == 'invite_result']
        ok(len(res) == 1 and res[0]['ok'] is True and '已双方同意' in res[0]['text'],
           '②c 邀请人收到「已加入协同」弹窗', res)
        if res:
            A.message_popup_ack(res[0]['message_id'], username='kpl')
            ok(not [x for x in popups('kpl') if x['type'] == 'invite_result'],
               '②d 弹过一次后不再弹（ack 生效）')

        # ②e 另一方（被邀请人）也收到「已生效」结果弹窗
        res2 = [x for x in popups('llq') if x['type'] == 'invite_result' and '已双方同意' in x['text']]
        ok(len(res2) == 1, '②e 被邀请人也收到生效结果弹窗', res2)
        for x in res2:
            A.message_popup_ack(x['message_id'], username='llq')

        # ③ 上级 @ → 弹窗；④ 普通成员 @ → 不弹
        A.dbe("""INSERT INTO messages (receiver, sender, card_id, kind, content, need_popup)
                 VALUES (?,?,?,?,?,1)""", ('llq', 'yh', '', 'mention', 'T-267i244 测试：总经理提及了你'))
        mid = A.dbq('SELECT MAX(id) AS id FROM messages')[0]['id']
        msg_ids.append(mid)
        men = [x for x in popups('llq') if x['type'] == 'mention' and x['message_id'] == mid]
        ok(len(men) == 1 and men[0]['sender_name'] == '余河', '③ 总经理@ → 弹窗（含发送人）', men)
        A.message_popup_ack(mid, username='llq')
        ok(not [x for x in popups('llq') if x['type'] == 'mention' and x['message_id'] == mid],
           '③b 弹过一次后不再弹')

        ok(A._is_senior_sender('yh') and A._is_senior_sender('axf'), '④ 总经理/中心负责人判定')
        ok(not A._is_senior_sender('kpl') and not A._is_senior_sender('llq'), '④b 普通成员判定为否')

        # 真实评论路径：普通成员评论 @ 人 → need_popup=0
        A.dbe("""INSERT INTO messages (receiver, sender, card_id, kind, content, need_popup)
                 VALUES (?,?,?,?,?,0)""", ('llq', 'kpl', '', 'mention', 'T-267i244 测试：普通成员提及'))
        mid2 = A.dbq('SELECT MAX(id) AS id FROM messages')[0]['id']
        msg_ids.append(mid2)
        ok(not [x for x in popups('llq') if x['type'] == 'mention' and x['message_id'] == mid2],
           '④c 普通成员@不弹窗')
    finally:
        if inv_id:
            A.dbe('DELETE FROM board_collab_invites WHERE id=?', (inv_id,))
        A.dbe('DELETE FROM boards WHERE board_id=?', (BID,))
        for mid in msg_ids:
            A.dbe('DELETE FROM messages WHERE id=?', (mid,))
        A.dbe("DELETE FROM messages WHERE receiver='kpl' AND kind='board_collab_invite' AND card_id=?",
              (str(inv_id or ''),))
        A.dbe("DELETE FROM messages WHERE receiver IN ('llq','zwt') AND kind='board_collab_invite' AND card_id=?",
              (str(inv_id or ''),))
        left = A.dbq('SELECT COUNT(*) AS n FROM board_collab_invites WHERE board_id=?', (BID,))[0]['n']
        leftm = A.dbq("SELECT COUNT(*) AS n FROM messages WHERE content LIKE '%T-267i244 测试%'")[0]['n']
        print('清理后残留：invites=%d messages=%d' % (left, leftm))
    print('---- 汇总: PASS %d / FAIL %d' % (total - fails, fails))
    return fails


if __name__ == '__main__':
    sys.exit(1 if main() else 0)
