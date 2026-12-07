# -*- coding: utf-8 -*-
"""T-267i191 板块参与人可见性（修正版）。

校验对象：llq（无架构任命、非看板负责人；既是若干板块负责人，也是 39 个板块的参与人）。
  ① 选一个「llq 只是参与人、不是负责人」的板块 → 其下全部顶层事项对 llq 可见
  ② 反例：抽一条 llq 无任何身份的事项（非参与板块 / 非其负责板块 / 非看板负责人 / 非事项负责人或参与人）
     → 对其不可见（无过度放行）
运行：项目根。
"""
import json
import os
import sqlite3
import sys
import urllib.request

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), '..', 'src')))
os.environ.setdefault('APP_SECRET', 'local-dev-secret-not-for-production')
from app.app import make_token  # noqa: E402

BASE = 'http://127.0.0.1:8100'
DB = os.path.abspath(os.path.join(os.path.dirname(__file__), '..', 'src', 'app.db'))
ACC = 'llq'

PASS = FAIL = 0


def ok(cond, label, detail=None):
    global PASS, FAIL
    print(('  PASS ' if cond else '  FAIL ') + label + ('' if cond else ('  ← ' + str(detail)[:300])))
    if cond:
        PASS += 1
    else:
        FAIL += 1


def main():
    c = sqlite3.connect(DB, timeout=20)
    c.row_factory = sqlite3.Row
    nm = c.execute('SELECT name FROM team_members WHERE account=?', (ACC,)).fetchone()
    me = {ACC} | ({nm['name']} if nm and nm['name'] else set())
    hit = lambda s: bool({x.strip() for x in (s or '').replace(',', ';').split(';') if x.strip()} & me)

    cols = [dict(r) for r in c.execute(
        'SELECT board_id, column_id, column_name, owner, participants FROM board_columns')]
    part = [r for r in cols if hit(r['participants'])]
    part_only = [r for r in part if not hit(r['owner'])]      # 只是参与人、不是负责人
    print('  %s：参与板块 %d 个（其中纯参与 %d 个）' % (ACC, len(part), len(part_only)))
    ok(len(part_only) > 0, '① 存在「纯参与」板块样本', len(part_only))

    sealed = {(r['board_id'] + '::' + r['column_name'])
              for r in c.execute('SELECT board_id, column_name FROM board_columns WHERE IFNULL(sealed,0)=1')}

    req = urllib.request.Request(BASE + '/api/cards?size=2000',
                                 headers={'Authorization': 'Bearer ' + make_token(ACC)})
    d = json.loads(urllib.request.urlopen(req, timeout=40).read())
    got = {x['card_id'] for x in d.get('cards') or []}
    print('  接口返回可见事项：%d 条' % len(got))

    checked = 0
    for col in part_only:
        if col['board_id'] + '::' + col['column_name'] in sealed:
            continue
        rows = [dict(r) for r in c.execute(
            "SELECT card_id, owner, cc FROM cards WHERE deleted=0 AND IFNULL(parent_id,'')=''"
            " AND board_id=? AND (column_id=? OR column_name=?)",
            (col['board_id'], col['column_id'] or '', col['column_name']))]
        others = [r for r in rows if not hit(r['owner']) and not hit(r['cc'])]
        if not others:
            continue
        miss = [r['card_id'] for r in others if r['card_id'] not in got]
        ok(not miss, '① 「%s」下他人负责的 %d 条事项均可见' % (col['column_name'], len(others)), miss[:6])
        checked += 1
        if checked >= 3:
            break

    # ② 反例：llq 无任何身份的事项
    part_ids = {(r['board_id'], r['column_id'] or '') for r in part}
    part_names = {(r['board_id'], r['column_name']) for r in part}
    own_cols = {(r['board_id'], r['column_id'] or '') for r in cols if hit(r['owner'])}
    own_names = {(r['board_id'], r['column_name']) for r in cols if hit(r['owner'])}
    cand = None
    for r in c.execute("SELECT card_id, card_name, board_id, column_id, column_name, owner, cc FROM cards"
                       " WHERE deleted=0 AND IFNULL(parent_id,'')=''"):
        if (r['board_id'], r['column_id'] or '') in part_ids or (r['board_id'], r['column_name'] or '') in part_names:
            continue
        if (r['board_id'], r['column_id'] or '') in own_cols or (r['board_id'], r['column_name'] or '') in own_names:
            continue
        if hit(r['owner']) or hit(r['cc']):
            continue
        b = c.execute('SELECT owner FROM boards WHERE board_id=?', (r['board_id'],)).fetchone()
        if b and hit(b['owner']):
            continue
        cand = dict(r)
        break
    ok(bool(cand), '② 找到「无任何身份」的反例事项', cand and cand['card_name'])
    if cand:
        ok(cand['card_id'] not in got, '② 反例事项对其不可见（无过度放行）', cand['card_name'])

    c.close()
    print('\n汇总：PASS %d / FAIL %d' % (PASS, FAIL))


if __name__ == '__main__':
    main()
    sys.exit(0 if FAIL == 0 else 1)
