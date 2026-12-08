"""T-267i234 组长节点资格（名下有看板）——后端语义测试（只读）

用户口径（2026-12-08）：「hfc 虽然是组长，但他名下没有任何负责的看板，
这种情况下不应该有组长的节点」。

规则：组长节点 = 拉取/集成自己负责的看板（T-267i213）；名下无看板 → 该岗位
不进 my_roles（不能切空视角）、不作为组员的审核人（沿链上溯到文书）。

断言：
  ① hfc 名下无看板 → _wk_leader_node_valid=False；_wk_valid_leader_on(预算组)=None
  ② hfc 的 my_roles 不含 group_leader；默认视角=组员
  ③ 预算组组员的审核边=部门文书（跳过无看板组长）
  ④ 有效组长不受影响：费用组 zwt 仍是组长节点、组员审核边仍是组长
  ⑤ 统筹组（kpl 有看板）组员的审核边仍是组长
  ⑥ 部门文书视角能看到预算组组员（审核边已改指文书）
"""
import os
import sys

sys.path.insert(0, 'src')
os.environ.setdefault('APP_SECRET', 'local-dev-secret-not-for-production')
import app.app as A  # noqa: E402

NODE_YUSUAN = 971790      # 预算组（hfc 组长，无看板）
NODE_FEIYONG = 9          # 费用组（zwt 组长，有看板）
NODE_TONGCHOU = 972296    # 统筹（kpl 组长，有看板）

fails = 0
total = 0


def ok(cond, label, extra=None):
    global fails, total
    total += 1
    print(('PASS ' if cond else 'FAIL ') + label
          + ((' | ' + repr(extra)) if extra is not None else ''))
    if not cond:
        fails += 1


ok(A._wk_owned_board_ids('hfc') == set(), '① hfc 名下无看板', A._wk_owned_board_ids('hfc'))
ok(not A._wk_leader_node_valid('hfc'), '①b hfc 组长节点无效')
ok(A._wk_valid_leader_on(NODE_YUSUAN) is None, '①c 预算组无有效组长')

ctx = A._weekly_context('hfc', '')
roles = [r['role_key'] for r in (ctx or {}).get('my_roles', [])]
ok(ctx and ctx['role_key'] == 'member', '② hfc 默认视角=组员', ctx and ctx['role_key'])
ok('group_leader' not in roles, '②b hfc my_roles 不含组长', roles)

e = A._wk_reviewer_edge('member', NODE_YUSUAN)
ok(e and e['role_key'] == 'dept_clerk', '③ 预算组组员审核边=部门文书', e)

ok(A._wk_leader_node_valid('zwt'), '④ 费用组组长（有看板）仍有效')
e2 = A._wk_reviewer_edge('member', NODE_FEIYONG)
ok(e2 and e2['role_key'] == 'group_leader' and e2['account'] == 'zwt',
   '④b 费用组组员审核边仍是组长', e2)
c2 = A._weekly_context('zwt', 'group_leader')
ok(c2 and 'group_leader' in [r['role_key'] for r in c2['my_roles']],
   '④c 有效组长的 my_roles 保留组长', c2 and [r['role_key'] for r in c2['my_roles']])

e3 = A._wk_reviewer_edge('member', NODE_TONGCHOU)
ok(e3 and e3['role_key'] == 'group_leader', '⑤ 统筹组组员审核边仍是组长', e3)
ch = A._weekly_context('hfc', 'member')
ok(ch and ch['reviewer'] and ch['reviewer']['role_key'] == 'group_leader',
   '⑤b hfc 统筹分片审核人仍是组长（kpl）', ch and ch['reviewer'])

kctx = A._weekly_context('kpl', 'dept_clerk@2')
if kctx and kctx['role_key'] == 'dept_clerk':
    kids = [c['account'] for c in A._wk_children('kpl', kctx, '2026年第48周') if c['is_chain']]
    ok('scj' in kids, '⑥ 部门文书视角可见预算组组员 scj', kids)
else:
    ok(False, '⑥ 无法取得 kpl 部门文书上下文', kctx)

print('---- 汇总: PASS %d / FAIL %d' % (total - fails, fails))
sys.exit(1 if fails else 0)
