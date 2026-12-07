# -*- coding: utf-8 -*-
"""T-267i179 探针：周报提交后进入「已提交（待审核）」只读态（不再显示「（新）」）。

不写库：只在页面上模拟「已提交」状态并触发重绘，验证 UI 表现。

验证（真实登录 hym）：
  ① _wkEditName 状态后缀：submitted→（待审核）、reviewed→（已审核）、archived→（已归档）、无 title→（新）
  ② wkReadOnly：submitted/reviewed/archived=true；draft/rejected/空=false
  ③ 模拟已提交 + 有行 → 重绘后编辑标识显示「待审核」，不再出现「（新）」
  ④ 编辑区 #wkRows 带只读 class（wk-ro），且「保存/提交」按钮不渲染
  ⑤ 无 JS 报错
收尾：还原状态并重载；关闭浏览器 + 删除临时 profile；token 仅内存不落盘。
"""
import asyncio
import json
import os
import subprocess
import sys
import time
import urllib.request

PORT = 9617
CHROME = r"C:\Program Files\Google\Chrome\Application\chrome.exe"
BASE = 'http://127.0.0.1:8100'
OPS = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(os.path.dirname(OPS), 'src'))
os.environ.setdefault('APP_SECRET', 'local-dev-secret-not-for-production')
from app.app import make_token  # noqa: E402

PROFILE = os.path.join(os.environ.get('TEMP', '.'), 'cdp_i179_%d' % PORT)

JS = r'''
(async ()=>{
  var out=[];
  function ok(c,m,d){out.push({ok:!!c,msg:m,detail:d===undefined?null:d});}
  var sleep=function(ms){return new Promise(function(r){setTimeout(r,ms);});};
  try{
    window.__errs=[];
    window.addEventListener('error',function(e){window.__errs.push(String(e.message||e));});
    await openWeekly();
    await sleep(3500);

    // ① 名称后缀
    var n1=_wkEditName({week:'2026年第48周',title:'',status:'submitted'});
    var n2=_wkEditName({week:'2026年第48周',title:'',status:'reviewed'});
    var n3=_wkEditName({week:'2026年第48周',title:'',status:'archived'});
    var n4=_wkEditName({week:'2026年第48周',title:'',status:''});
    ok(n1.indexOf('\u5f85\u5ba1\u6838')>=0,'① submitted → 待审核',n1);
    ok(n2.indexOf('\u5df2\u5ba1\u6838')>=0,'①b reviewed → 已审核',n2);
    ok(n3.indexOf('\u5df2\u5f52\u6863')>=0,'①c archived → 已归档',n3);
    ok(n4.indexOf('\uff08\u65b0\uff09')>=0,'①d 无状态且无 title → （新）',n4);

    // ② 只读判定
    var ro=function(st){var old=WK.editStatus;WK.editStatus=st;var r=wkReadOnly();WK.editStatus=old;return r;};
    ok(ro('submitted')&&ro('reviewed')&&ro('archived'),'② 已提交/已审核/已归档 → 只读',true);
    ok(!ro('draft')&&!ro('rejected')&&!ro(''),'②b 草稿/打回/空 → 可编辑',true);

    // ③ 模拟已提交并重绘
    WK.editStatus='submitted';
    WK.editRid=999999;
    WK.editTitle='2026年第48周';
    if(!WK.rows||!WK.rows.length){
      WK.rows=[{category:'年度重点工作',board:'测试板块',done:'测试内容',src_card:'',src_name:''}];
    }
    await wkLoadPage();
    await sleep(2500);
    var badge=document.getElementById('wkEditBadgeSlot');
    var bt=badge?(badge.textContent||''):'';
    ok(bt.indexOf('\u5f85\u5ba1\u6838')>=0,'③ 编辑标识显示「待审核」',bt);
    ok(bt.indexOf('\uff08\u65b0\uff09')<0,'③b 不再出现「（新）」',bt);

    // ④ 只读 class + 无保存/提交按钮
    var rowsBox=document.getElementById('wkRows');
    ok(!!rowsBox&&rowsBox.className.indexOf('wk-ro')>=0,'④ 编辑区带只读 class',
       rowsBox?rowsBox.className:null);
    var btnTxt=[];
    document.querySelectorAll('#wkFillSec .wk-btn').forEach(function(b){btnTxt.push((b.textContent||'').trim());});
    ok(btnTxt.indexOf('\u4fdd\u5b58')<0&&btnTxt.indexOf('\u63d0\u4ea4')<0,
       '④b 不显示「保存/提交」按钮',btnTxt);

    // 还原
    WK.editStatus='';WK.editRid=0;WK.editTitle='';
    await wkLoadPage();
    await sleep(1200);
    ok((window.__errs||[]).length===0,'⑤ 无 JS 报错',(window.__errs||[]).slice(0,3));
    return out;
  }catch(e){ok(false,'异常',String(e&&e.stack||e));return out;}
})()
'''


async def main():
    jwt = make_token('hym')
    import shutil
    shutil.rmtree(PROFILE, ignore_errors=True)
    proc = subprocess.Popen([CHROME, '--headless=new', '--disable-gpu', '--no-first-run',
                             '--remote-debugging-port=%d' % PORT, '--user-data-dir=' + PROFILE,
                             '--no-proxy-server', 'about:blank'],
                            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    try:
        for _ in range(60):
            try:
                urllib.request.urlopen('http://127.0.0.1:%d/json/version' % PORT, timeout=2)
                break
            except Exception:
                time.sleep(0.5)
        import websockets
        t = json.loads(urllib.request.urlopen('http://127.0.0.1:%d/json' % PORT, timeout=5).read())
        ws = [x['webSocketDebuggerUrl'] for x in t if x.get('type') == 'page'][0]
        async with websockets.connect(ws, max_size=40 * 1024 * 1024) as w:
            i = 0

            async def send(m, p=None):
                nonlocal i
                i += 1
                await w.send(json.dumps({'id': i, 'method': m, 'params': p or {}}))
                while True:
                    msg = json.loads(await w.recv())
                    if msg.get('id') == i:
                        return msg.get('result', {})

            await send('Page.enable')
            await send('Runtime.enable')
            await send('Network.enable')
            await send('Network.setCacheDisabled', {'cacheDisabled': True})
            await send('Network.setCookie', {'name': 'tk', 'value': jwt, 'domain': '127.0.0.1',
                                             'path': '/', 'httpOnly': False, 'sameSite': 'Lax'})
            await send('Page.navigate', {'url': BASE + '/?v=%d' % int(time.time())})
            await asyncio.sleep(5)
            r = await send('Runtime.evaluate',
                           {'expression': '(async()=>JSON.stringify(await (' + JS + ')))()',
                            'returnByValue': True, 'awaitPromise': True})
            raw_v = r.get('result', {}).get('value')
            if raw_v is None:
                print('ERROR:', json.dumps(r, ensure_ascii=False)[:700])
                return 1
            res = json.loads(raw_v)
            fails = 0
            for it in res:
                mark = 'PASS' if it['ok'] else 'FAIL'
                if not it['ok']:
                    fails += 1
                print('%-4s %s %s' % (mark, it['msg'], '' if it['detail'] is None
                                      else ('| ' + json.dumps(it['detail'], ensure_ascii=False))))
            print('---- %d/%d' % (len(res) - fails, len(res)))
            return fails
    finally:
        try:
            subprocess.run(['taskkill', '/PID', str(proc.pid), '/F'], capture_output=True, text=True)
        except Exception:
            pass
        time.sleep(0.5)
        import shutil as sh
        sh.rmtree(PROFILE, ignore_errors=True)
        print('登录态已清理')


sys.exit(0 if asyncio.run(main()) == 0 else 1)
