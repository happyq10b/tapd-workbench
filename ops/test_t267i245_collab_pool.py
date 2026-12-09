"""T-267i245 协同人可担任板块/事项负责人与参与人（端到端，真实行快照→还原）

用户 2026-12-09：「板块、事项的负责人与参与人允许选到协同人」。

背景：看板「跨组协同人员」原只在看板层生效；板块负责人被「须与看板负责人同组」拦截，
      事项池只取板块/看板 owner+participants，协同人进不去。

断言：
  ① /api/me 下发 boards[].collab_accounts（前端选人池数据源）
  ② 协同人（lym，非本组）可设为**板块负责人**（不再被同组校验 400）
  ③ 协同人可设为**板块参与人**（不被池剔除）
  ④ 协同人可设为**事项负责人**（姓名口径，不被池剔除）
  ⑤ 协同人可设为**事项参与人**
测试对真实行做快照，finally 精确还原。
"""
import json
import os
import sqlite3
import sys
import urllib.error
import urllib.parse
import urllib.request

sys.path.insert(0, 'src')
os.environ.setdefault('APP_SECRET', 'local-dev-secret-not-for-production')
from app.app import make_token  # noqa: E402

BASE = 'http://127.0.0.1:8100'
BID = 'B1796351884618'
COL = 'B1796351884618::预算编制与跟踪'
CARD = '1162069799000068968'
COLLAB = 'lym'
COLLAB_NAME = '林雅铭'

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
    c = sqlite3.connect('src/app.db', timeout=15)
    c.row_factory = sqlite3.Row
    try:
        return [dict(r) for r in c.execute(sql, args)]
    finally:
        c.close()


def main():
    snap_col = db('SELECT owner, participants FROM board_columns WHERE col_key=?', (COL,))[0]
    snap_card = db('SELECT owner, cc FROM cards WHERE card_id=?', (CARD,))[0]
    try:
        # ① /api/me 下发协同人员账号
        st, me = call('GET', '/api/me', 'admin')
        b = next((x for x in (me.get('boards') or []) if x['board_id'] == BID), None)
        ok(st == 200 and b is not None and COLLAB in (b.get('collab_accounts') or '').split(','),
           '① /api/me 下发 collab_accounts', (b or {}).get('collab_accounts'))

        # ② 板块负责人 = 协同人（原先被「须同组」拦 400）
        st, r = call('PUT', '/api/columns/%s/acl' % urllib.parse.quote(COL, safe=''), 'admin', {'owner': COLLAB})
        row = db('SELECT owner FROM board_columns WHERE col_key=?', (COL,))[0]
        ok(st == 200 and row['owner'] == COLLAB and not (r.get('removed') or []),
           '② 协同人可担任板块负责人', (st, r, row))

        # ③ 板块参与人 = 协同人（先把负责人还原成本组组长，避免「负责人自动从参与人除名」干扰）
        call('PUT', '/api/columns/%s/acl' % urllib.parse.quote(COL, safe=''), 'admin',
             {'owner': snap_col['owner']})
        st, r = call('PUT', '/api/columns/%s/participants' % urllib.parse.quote(COL, safe=''), 'admin', {'participants': COLLAB})
        row = db('SELECT participants FROM board_columns WHERE col_key=?', (COL,))[0]
        ok(st == 200 and COLLAB in (row['participants'] or '').split(','),
           '③ 协同人可担任板块参与人', (st, r, row))

        # ④ 事项负责人 = 协同人（姓名口径）
        st, r = call('PUT', '/api/cards/%s' % CARD, 'admin',
                     {'fields': {'owner': COLLAB_NAME, 'version': 0}})
        row = db('SELECT owner FROM cards WHERE card_id=?', (CARD,))[0]
        ok(st == 200 and COLLAB_NAME in (row['owner'] or ''),
           '④ 协同人可担任事项负责人', (st, r, row))

        # ⑤ 事项参与人 = 协同人（先把负责人还原，避免「负责人与参与人互斥」干扰）
        call('PUT', '/api/cards/%s' % CARD, 'admin',
             {'fields': {'owner': snap_card['owner'] or '贺凡成', 'version': 0}})
        st, r = call('PUT', '/api/cards/%s' % CARD, 'admin',
                     {'fields': {'cc': COLLAB_NAME, 'version': 0}})
        row = db('SELECT cc FROM cards WHERE card_id=?', (CARD,))[0]
        ok(st == 200 and COLLAB_NAME in (row['cc'] or ''),
           '⑤ 协同人可担任事项参与人', (st, r, row))
    finally:
        c = sqlite3.connect('src/app.db', timeout=15)
        c.execute('UPDATE board_columns SET owner=?, participants=? WHERE col_key=?',
                  (snap_col['owner'], snap_col['participants'], COL))
        c.execute('UPDATE cards SET owner=?, cc=? WHERE card_id=?',
                  (snap_card['owner'], snap_card['cc'], CARD))
        c.commit()
        c.close()
        col = db('SELECT owner, participants FROM board_columns WHERE col_key=?', (COL,))[0]
        card = db('SELECT owner, cc FROM cards WHERE card_id=?', (CARD,))[0]
        print('还原后：板块=%s 事项=%s' % (col, card))
    print('---- 汇总: PASS %d / FAIL %d' % (total - fails, fails))
    return fails


if __name__ == '__main__':
    sys.exit(1 if main() else 0)
