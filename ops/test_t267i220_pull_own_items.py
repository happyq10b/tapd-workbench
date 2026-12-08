"""T-267i220 组员拉取并入「本人负责的事项」（跨板块/跨看板）

用户反馈（2026-12-08）：「hfc 的 44 周周报组员拉取，没拉到工作事项2 相关进展」。
根因：拉取只按**板块负责人**取数 —— 统筹事项/案例 的板块负责人是苏春景，
事项「工作事项2」负责人是贺凡成（44/45 周）→ 贺凡成组员拉取完全看不到它。

本测试用临时事项夹具（`__t220_` 前缀，测后硬删 + 零残留）验证：
  ① 他人板块下、本人负责的事项 → 组员拉取能拉到
  ② 同板块下、他人负责的事项 → 不进入本人拉取（只看自己负责的）
  ③ 本人板块下的事项 → 仍按板块口径拉到，且与①并集后不重复
  ④ 组长阶段不并入（避免与组员阶段重复拉取）
  ⑤ _wk_pull_state 与拉取同口径（有可拉事项 → pullable=True）
"""
import os
import sqlite3
import sys

sys.path.insert(0, 'src')
os.environ.setdefault('APP_SECRET', 'local-dev-secret-not-for-production')
import app.app as A  # noqa: E402

WEEK = '2024年第13周'
OTHER_COL = ('B1796694404820', 'COL1796694469077', '统筹事项', '案例')   # 板块负责人=苏春景（非 hfc）
OWN_COL = ('B1796351884618', 'COL1796351884718', '经营分析工作', '月度经营分析')  # 板块负责人=hfc

_WTT_NAME = A._wk_member_name('wtt')      # 无负责板块、但有本人事项的组员样本
CARDS = [
    ('__t220_own_item', '贺凡成', OTHER_COL),      # 他人板块 + 本人负责 → 应拉到
    ('__t220_other_item', '李梦子', OTHER_COL),    # 他人板块 + 他人负责 → 不应拉到
    ('__t220_col_item', '贺凡成', OWN_COL),        # 本人板块 + 本人负责 → 拉到且不重复
    ('__t220_wtt_item', _WTT_NAME, OTHER_COL),     # 无负责板块者的事项 → 仍可拉取
    ('__t220_multi_item', '李梦子;贺凡成', OTHER_COL),  # 多人负责（; 分隔）→ 应拉到
]

fails = 0
total = 0


def ok(cond, label, extra=None):
    global fails, total
    total += 1
    print(('PASS ' if cond else 'FAIL ') + label
          + ((' | ' + repr(extra)) if extra is not None else ''))
    if not cond:
        fails += 1


def db(sql, args=()):
    c = sqlite3.connect('src/app.db', timeout=20)
    c.row_factory = sqlite3.Row
    try:
        return [dict(r) for r in c.execute(sql, args)]
    finally:
        c.close()


def db_exec(sql, args=()):
    c = sqlite3.connect('src/app.db', timeout=20)
    try:
        c.execute(sql, args)
        c.commit()
    finally:
        c.close()


def setup():
    cleanup()
    for cid, owner, (bid, colid, bname, cname) in CARDS:
        db_exec("""INSERT INTO cards (card_id, board_id, board_name, column_id, column_name,
                                      card_name, owner, week_no, status, creator, created, modified,
                                      deleted, parent_id)
                   VALUES (?,?,?,?,?,?,?,?,?,?,?,?,0,'')""",
                (cid, bid, bname, colid, cname, cid, owner, WEEK, 'progressing',
                 'admin', '2024-03-25 10:00:00', '2024-03-25 10:00:00'))


def cleanup():
    ids = [c[0] for c in CARDS]
    q = ','.join('?' * len(ids))
    db_exec('DELETE FROM card_week_progress WHERE card_id IN (%s)' % q, tuple(ids))
    db_exec('DELETE FROM cards WHERE card_id IN (%s)' % q, tuple(ids))


def names(rows):
    return [r['item'] for r in rows]


def main():
    setup()
    try:
        # ① 组员：他人板块 + 本人负责
        cols, rows = A._wk_pull_card_rows('hfc', WEEK, 'member')
        ok('__t220_own_item' in names(rows),
           '① 他人板块下本人负责的事项 → 组员可拉取', names(rows))
        # ② 他人负责的事项不混入
        ok('__t220_other_item' not in names(rows),
           '② 同板块他人负责的事项 → 不进本人拉取', names(rows))
        # ③ 本人板块事项 + 并集去重
        ok('__t220_col_item' in names(rows), '③ 本人板块下的事项仍可拉取', names(rows))
        cids = [r['card_id'] for r in rows]
        ok(len(cids) == len(set(cids)), '③b 并集后无重复事项', cids)
        ok('__t220_multi_item' in names(rows), '③c 多人负责的事项（; 分隔）也能拉到', names(rows))
        # ④ 组长阶段不并入
        _, rows_l = A._wk_pull_card_rows('hfc', WEEK, 'group_leader')
        ok('__t220_own_item' not in names(rows_l), '④ 组长阶段不并入（避免两阶段重复）',
           names(rows_l))
        # ⑤ 可用性判定同口径
        ok(A._wk_pull_state('hfc', WEEK, 'member') == (True, ''),
           '⑤ _wk_pull_state 与拉取同口径',
           A._wk_pull_state('hfc', WEEK, 'member'))
        # ⑥ 本人不是任何板块负责人时，仅凭本人事项也可拉取
        ok(A._wk_pull_state('wtt', WEEK, 'member') == (True, ''),
           '⑥ 无负责板块但有本人事项 → 可拉取',
           A._wk_pull_state('wtt', WEEK, 'member'))
        _, rows_w = A._wk_pull_card_rows('wtt', WEEK, 'member')
        ok('__t220_wtt_item' in names(rows_w), '⑥b 该事项确实在拉取结果里', names(rows_w))
        # ⑦ 组员隔离只针对「兼有组长岗位」的看板负责人（否则永久漏拉）
        kpl_owned = A._wk_owned_board_ids('kpl')
        ok(bool(kpl_owned) and A._wk_member_excluded_boards('kpl') == kpl_owned,
           '⑦ 兼组长的看板负责人 → 组员阶段隔离自己看板', sorted(kpl_owned))
        ok(A._wk_owned_board_ids('scj') and A._wk_member_excluded_boards('scj') == set(),
           '⑦b 无组长岗位的看板负责人 → 组员阶段不隔离',
           {'owned': sorted(A._wk_owned_board_ids('scj')),
            'excl': sorted(A._wk_member_excluded_boards('scj'))})
    finally:
        cleanup()

    left = db("SELECT COUNT(*) AS n FROM cards WHERE card_id LIKE '__t220_%'")[0]['n']
    ok(left == 0, '零残留自查', left)
    print('---- 汇总: PASS %d / FAIL %d' % (total - fails, fails))
    return fails


if __name__ == '__main__':
    sys.exit(1 if main() else 0)
