"""T-267i209 个人界面：保存资料 / 修改密码 两个按钮合一

用户口径（2026-12-07）：个人界面两个按钮合一。

断言：
  ① 弹窗底部只有一个主按钮，文案「保存」
  ② 未填密码 → 只提交资料（1 次 POST /api/profile，无改密请求）
  ③ 填了密码但缺原密码 → 前端拦截（0 次请求 + 提示「请输入原密码」）
  ④ 填了密码且完整 → 先存资料、再改密（2 次请求，顺序正确）
     改密接口打桩拒绝（避免真的改管理员密码/退出登录）
"""
import asyncio
import json
import os
import subprocess
import sys
import time
import urllib.request

PORT = 10287
BASE = 'http://127.0.0.1:8100'
CHROME = r"C:\Program Files\Google\Chrome\Application\chrome.exe"
sys.path.insert(0, 'src')
os.environ.setdefault('APP_SECRET', 'local-dev-secret-not-for-production')
from app.app import make_token  # noqa: E402

PROFILE = os.path.join(os.environ.get('TEMP', '.'), 'cdp_i209_%d' % PORT)

JS = r"""
(async () => {
  var sleep=function(ms){return new Promise(function(r){setTimeout(r,ms);});};
  await sleep(1500);
  if(typeof switchPage==='function')switchPage('workbench');
  await sleep(500);
  openProfileModal();
  await sleep(900);
  var foot=document.querySelector('#profileModal .modal-footer');
  var btns=[].slice.call(foot.querySelectorAll('button')).map(function(b){return b.textContent.trim();});
  var primaries=[].slice.call(foot.querySelectorAll('button.btn-primary')).map(function(b){return b.textContent.trim();});
  var out={buttons:btns, primaries:primaries};
  var realApi=window.api;
  var calls=[];
  function stub(resolvePwd){
    window.api=function(path,opts){
      calls.push(path);
      if(path==='/api/profile/password')return resolvePwd?Promise.resolve({}):Promise.reject(new Error('__STOP_PWD__'));
      return Promise.resolve({});
    };
  }
  // ② 只存资料
  calls=[];stub(false);
  document.getElementById('profileStatus').value='__probe_i209__';
  await saveProfileAll();
  window.api=realApi;
  out.plain={calls:calls.slice()};
  // ③ 密码填一半
  calls=[];stub(false);
  document.getElementById('profileOldPwd').value='';
  document.getElementById('profileNewPwd').value='abcdef';
  document.getElementById('profileNewPwd2').value='abcdef';
  var st=document.getElementById('toast');
  await saveProfileAll();
  window.api=realApi;
  out.partial={calls:calls.slice(), toast:st?st.textContent:''};
  // ④ 完整改密（失败桩）
  calls=[];stub(false);
  document.getElementById('profileOldPwd').value='oldpass';
  document.getElementById('profileNewPwd').value='abcdef';
  document.getElementById('profileNewPwd2').value='abcdef';
  await saveProfileAll();
  window.api=realApi;
  out.full={calls:calls.slice()};
  closeModal('profileModal');
  await sleep(300);
  return JSON.stringify(out);
})()
"""


async def main():
    import shutil
    import websockets

    jwt = make_token('admin')
    shutil.rmtree(PROFILE, ignore_errors=True)
    proc = subprocess.Popen(
        [CHROME, '--headless=new', '--disable-gpu', '--no-first-run',
         '--remote-debugging-port=%d' % PORT, '--user-data-dir=' + PROFILE,
         '--no-proxy-server', '--window-size=1440,980', 'about:blank'],
        stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    fails = 0
    total = [0]

    def ok(cond, label, extra=None):
        nonlocal fails
        total[0] += 1
        print(('PASS ' if cond else 'FAIL ') + label
              + ((' | ' + json.dumps(extra, ensure_ascii=False)) if extra is not None else ''))
        if not cond:
            fails += 1

    try:
        for _ in range(60):
            try:
                urllib.request.urlopen('http://127.0.0.1:%d/json/version' % PORT, timeout=2)
                break
            except Exception:
                time.sleep(0.5)
        targets = json.loads(urllib.request.urlopen('http://127.0.0.1:%d/json' % PORT, timeout=5).read())
        ws_url = [x['webSocketDebuggerUrl'] for x in targets if x.get('type') == 'page'][0]
        async with websockets.connect(ws_url, max_size=40 * 1024 * 1024) as ws:
            seq = 0

            async def send(method, params=None):
                nonlocal seq
                seq += 1
                await ws.send(json.dumps({'id': seq, 'method': method, 'params': params or {}}))
                while True:
                    msg = json.loads(await ws.recv())
                    if msg.get('id') == seq:
                        return msg.get('result', {})

            await send('Page.enable'); await send('Runtime.enable'); await send('Network.enable')
            await send('Emulation.setDeviceMetricsOverride',
                       {'width': 1440, 'height': 980, 'deviceScaleFactor': 1, 'mobile': False})
            await send('Network.setCacheDisabled', {'cacheDisabled': True})
            await send('Network.setCookie', {'name': 'tk', 'value': jwt, 'domain': '127.0.0.1',
                                             'path': '/', 'httpOnly': False, 'sameSite': 'Lax'})
            await send('Page.navigate', {'url': BASE + '/?v=%d' % int(time.time())})
            await asyncio.sleep(6)
            r = await send('Runtime.evaluate',
                           {'expression': JS, 'returnByValue': True, 'awaitPromise': True})
            raw = r.get('result', {}).get('value')
            d = json.loads(raw) if raw else {}
            if not d:
                ok(False, '探针无返回'); return 1

            ok(d.get('primaries') == ['保存'], '① 底部只有一个主按钮「保存」',
               {'buttons': d.get('buttons'), 'primaries': d.get('primaries')})
            ok((d.get('plain') or {}).get('calls') == ['/api/profile'],
               '② 未填密码 → 只提交资料', (d.get('plain') or {}).get('calls'))
            pa = d.get('partial') or {}
            ok(pa.get('calls') == [], '③ 密码填一半 → 不发请求', pa.get('calls'))
            ok('请输入原密码' in (pa.get('toast') or ''), '③b 提示补全原密码', pa.get('toast'))
            ok((d.get('full') or {}).get('calls') == ['/api/profile', '/api/profile/password'],
               '④ 完整密码 → 先存资料再改密', (d.get('full') or {}).get('calls'))
    finally:
        try:
            subprocess.run(['taskkill', '/PID', str(proc.pid), '/F'],
                           stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        except Exception:
            pass
        time.sleep(0.4)
        import shutil as sh
        sh.rmtree(PROFILE, ignore_errors=True)
    print('---- 汇总: PASS %d / FAIL %d' % (total[0] - fails, fails))
    return fails


if __name__ == '__main__':
    sys.exit(1 if asyncio.run(main()) else 0)
