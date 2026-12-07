# -*- coding: utf-8 -*-
"""T-267i189 事项「每周进展」催更接口测试。

覆盖（真实数据，测后清理通知与节流记录）：
  ① 板块负责人（chf）催当周 → 200，sent=[hly]
  ② 立刻再催 → skipped「半小时内已催过」（半小时一次）
  ③ 非板块负责人（zqq）→ 403
  ④ 管理员催 → 200（管理员特权；此时仍在节流窗口内 → skipped）
  ⑤ 非本事项周数（2026年第1周）→ 400
运行：项目根。
"""
import json
import os
import sqlite3
import sys
import urllib.error
import urllib.request
from datetime import date

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), '..', 'src')))
os.environ.setdefault('APP_SECRET', 'local-dev-secret-not-for-production')
from app.app import make_token  # noqa: E402

BASE = 'http://127.0.0.1:8100'
DB = os.path.abspath(os.path.join(os.path.dirname(__file__), '..', 'src', 'app.db'))
CID = '1162069797001013445'   # 海速6、海速7轮处置损益测算（负责人 何兰英，板块 owner chf）

PASS = FAIL = 0


def ok(cond, label, detail=None):
    global PASS, FAIL
    print(('  PASS ' if cond else '  FAIL ') + label + ('' if cond else ('  ← ' + str(detail)[:240])))
    if cond:
        PASS += 1
    else:
        FAIL += 1


def req(tok, path, method='GET', body=None):
    r = urllib.request.Request(BASE + path, method=method,
                               headers={'Authorization': 'Bearer ' + tok, 'Content-Type': 'application/json'},
                               data=json.dumps(body).encode() if body is not None else None)
    try:
        resp = urllib.request.urlopen(r, timeout=20)
        return resp.status, json.loads(resp.read() or b'{}')
    except urllib.error.HTTPError as e:
        try:
            return e.code, json.loads(e.read().decode())
        except Exception:
            return e.code, {}


def cleanup():
    c = sqlite3.connect(DB, timeout=20)
    c.execute("DELETE FROM card_week_reminds WHERE card_id=?", (CID,))
    c.execute("DELETE FROM messages WHERE kind='card_week_remind' AND card_id=?", (CID,))
    c.commit()
    c.close()


def main():
    cleanup()
    y, w = date.today().isocalendar()[:2]
    cur = '%d年第%d周' % (y, w)
    # 前置：确认事项与负责人
    c = sqlite3.connect(DB, timeout=20)
    c.row_factory = sqlite3.Row
    row = c.execute('SELECT card_id, card_name, owner, week_no FROM cards WHERE card_id=?', (CID,)).fetchone()
    if not row:
        print('  FAIL 夹具事项不存在'); return
    print('  事项：%s（负责人 %s，周数含 %s）' % (row['card_name'], row['owner'], cur))
    c.close()

    def remind(acc, week):
        return req(make_token(acc), '/api/cards/%s/week_remind' % CID, 'POST', {'week': week})

    st, b = remind('chf', cur)
    ok(st == 200 and 'hly' in (b.get('sent') or []), '① 板块负责人催当周 → 200 且发给负责人 hly', b)
    st, b = remind('chf', cur)
    ok(st == 200 and (b.get('skipped') or [{}])[0].get('reason') == '半小时内已催过',
       '② 立刻再催 → 半小时内已催过', b)
    st, b = remind('zqq', cur)
    ok(st == 403, '③ 非板块负责人 → 403', b)
    st, b = remind('admin', cur)
    ok(st == 200, '④ 管理员可催（节流窗口内 → skipped）', b)
    st, b = remind('chf', '%d年第1周' % y)
    ok(st == 400, '⑤ 非本事项周数 → 400', b)

    print('\n汇总：PASS %d / FAIL %d' % (PASS, FAIL))


if __name__ == '__main__':
    try:
        main()
    finally:
        cleanup()
        c = sqlite3.connect(DB, timeout=20)
        left = c.execute("SELECT COUNT(*) FROM card_week_reminds WHERE card_id=?", (CID,)).fetchone()[0]
        left += c.execute("SELECT COUNT(*) FROM messages WHERE kind='card_week_remind' AND card_id=?", (CID,)).fetchone()[0]
        c.close()
        print('零残留自查: %s（%d 条）' % ('PASS' if left == 0 else 'FAIL', left))
    sys.exit(0 if FAIL == 0 else 1)
