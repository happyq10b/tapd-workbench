# -*- coding: utf-8 -*-
"""T-267i96 真实页面视觉验证：勾选徽标 + 合并按钮样式。

走真实服务端页面 + 真实 cookie 鉴权，注入多行数据后：
  ① 勾选若干行 → 截图（看勾选序号徽标）
  ② 进入勾选态 → 截图（看类别标题的【合并】按钮，与编辑头【勾选】样式一致）
"""
import asyncio, base64, json, os, shutil, subprocess, sys, time, urllib.request

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'src'))
os.environ.setdefault('APP_SECRET', 'local-dev-secret-not-for-production')
from app.app import make_token   # noqa: E402

BASE = 'http://127.0.0.1:8100'
OPS = os.path.dirname(os.path.abspath(__file__))
CHROME = r"C:\Program Files\Google\Chrome\Application\chrome.exe"
PORT = 9451

import sqlite3
DB = os.path.join(os.path.dirname(OPS), 'src', 'app.db')
c = sqlite3.connect(DB)
row = c.execute("""SELECT m.account FROM org_appointments a JOIN team_members m ON m.id=a.member_id
                    WHERE a.role_key='center_clerk' LIMIT 1""").fetchone()
c.close()
ACC = row[0] if row else 'admin'
TOK = make_token(ACC)
print('用账号：%s' % ACC)

SETUP = r"""
(function(){
  var rows=[
    {category:'年度重点工作',board:'2026年第18-19周（4.27-5.8）',item:'向余总专题汇报18-19周的工作',
     progress:'本周围绕核对与整理，结果已与相关同事确认，进入正常推进阶段。',src_card:'c1',src_name:'庄文婷',_grp:'m'},
    {category:'年度重点工作',board:'短板块',item:'短事项',progress:'短进展。',src_card:'c2',src_name:'吴春梅',_grp:'m'},
    {category:'业财融合工作',board:'业财融合组',item:'销售费用投入产出跟踪',
     progress:'销售费用投入产出跟踪。本周细化口径后对账 11 月数据，输出归集对比表。',src_card:'c3',src_name:'柳丽琴',_grp:'m'}
  ];
  WK.rows=rows;WK.fold={};WK.pickAll=1;WK.pickCat='';WK.pickSel=[];
  var el=document.getElementById('wkRows');
  el.innerHTML=wkRowsHtml();wkApplyColW();
  /* 勾选前两行（按顺序）→ 看序号徽标 */
  wkPickToggle(0,true);
  wkPickToggle(1,true);
  wkPickToggle(2,true);
  el.innerHTML=wkRowsHtml();wkApplyColW();
  return 1;
})()
"""

STYLE_CHECK = r"""
(function(){
  var tb=document.querySelector('#wkRows table[data-wkcat]');
  var mergeBtn=document.querySelector('#wkRows .wk-catbtns .wk-btn');
  var pickBtn=document.getElementById('wkPickBar');
  var pickBtnEl=pickBtn?pickBtn.querySelector('.wk-btn'):null;
  var nos=[];
  [].slice.call(document.querySelectorAll('#wkRows .wk-pick-no')).forEach(function(x){nos.push(x.textContent.trim());});
  var cs=mergeBtn?getComputedStyle(mergeBtn):null;
  var cp=pickBtnEl?getComputedStyle(pickBtnEl):null;
  return JSON.stringify({
    mergeBtnText:mergeBtn?mergeBtn.textContent.trim():null,
    mergeBtnClass:mergeBtn?mergeBtn.className:null,
    pickBtnText:pickBtnEl?pickBtnEl.textContent.trim():null,
    pickBtnClass:pickBtnEl?pickBtnEl.className:null,
    sameSize:cs&&cp?(cs.fontSize===cp.fontSize&&cs.padding===cp.padding):null,
    mergeFS:cs?cs.fontSize:null, pickFS:cp?cp.fontSize:null,
    mergeBg:cs?cs.backgroundColor:null, pickBg:cp?cp.backgroundColor:null,
    mergeBorder:cs?cs.borderColor:null, pickBorder:cp?cp.borderColor:null,
    badges:nos,
    mergeBtnCount:document.querySelectorAll('#wkRows .wk-catbtns .wk-btn').length
  });
})()
"""


async def main():
    html = urllib.request.urlopen(BASE + '/', timeout=20).read().decode('utf-8')
    prof = os.path.join(os.environ.get('TEMP', '.'), 'cdp_i96_%d' % PORT)
    shutil.rmtree(prof, ignore_errors=True)
    subprocess.Popen([CHROME, '--headless=new', '--disable-gpu', '--no-first-run',
                      '--remote-debugging-port=%d' % PORT, '--user-data-dir=' + prof,
                      '--no-proxy-server', 'about:blank'],
                     stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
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
        await send('Emulation.setDeviceMetricsOverride', {'width': 1600, 'height': 1000,
                                                          'deviceScaleFactor': 1, 'mobile': False})
        await send('Network.setCookie', {'name': 'tk', 'value': TOK, 'domain': '127.0.0.1', 'path': '/'})
        await send('Page.navigate', {'url': BASE + '/'})
        await asyncio.sleep(5.0)
        await send('Runtime.evaluate', {'expression':
            "(function(){if(typeof switchPage==='function'){switchPage('weekly');return 'switched';}"
            "var b=[].slice.call(document.querySelectorAll('button,a')).find(function(x){return /周报/.test(x.textContent);});"
            "if(b){b.click();return 'clicked';}return 'none';})()", 'returnByValue': True})
        await asyncio.sleep(5.0)
        r = await send('Runtime.evaluate', {'expression': SETUP, 'returnByValue': True})
        print('注入数据:', r.get('result', {}).get('value'), (r.get('exceptionDetails') or {}).get('text', ''))
        if r.get('exceptionDetails'):
            print('  异常详情:', json.dumps(r['exceptionDetails'], ensure_ascii=False)[:600])
        await asyncio.sleep(0.8)
        dg = await send('Runtime.evaluate', {'expression':
            "JSON.stringify({wkRows:!!document.getElementById('wkRows'),"
            "wkPickBar:!!document.getElementById('wkPickBar'),"
            "tables:document.querySelectorAll('#wkRows table[data-wkcat]').length,"
            "pageVis:(function(){var p=document.getElementById('pageWeekly');return p?getComputedStyle(p).display:'none'})(),"
            "wkSecHtml:(document.getElementById('pageWeekly')||{}).innerHTML?((document.getElementById('pageWeekly').innerHTML||'').length):0,"
            "hint:(document.querySelector('#pageWeekly .wk-hint')||{}).textContent})",
            'returnByValue': True})
        print('页面状态:', dg.get('result', {}).get('value'))

        sc = await send('Runtime.evaluate', {'expression': STYLE_CHECK, 'returnByValue': True})
        print('\n=== 样式与徽标量测 ===')
        print(sc.get('result', {}).get('value'))

        # 截图：表格区（勾选徽标 + 合并按钮）
        clip = await send('Runtime.evaluate', {
            'expression': "(function(){var e=document.getElementById('wkRows');if(!e)return null;"
                          "var b=e.getBoundingClientRect();"
                          "return JSON.stringify({x:Math.max(0,b.left-10),y:Math.max(0,b.top-10),"
                          "w:Math.min(1580,b.width+20),h:Math.min(900,b.height+20)});})()",
            'returnByValue': True})
        cc = json.loads(clip.get('result', {}).get('value') or '{}')
        if cc.get('h', 0) > 10:
            sh = await send('Page.captureScreenshot', {'format': 'png', 'captureBeyondViewport': True,
                                                        'clip': {'x': cc['x'], 'y': cc['y'],
                                                                 'width': cc['w'], 'height': cc['h'],
                                                                 'scale': 1}})
            out = os.path.join(OPS, '.shots', 'i96_pick.png')
            open(out, 'wb').write(base64.b64decode(sh['data']))
            print('shot:', out)

        # 截图：编辑头（【勾选】/【取消】【删除】按钮区）+ 第一个类别标题（【合并】按钮）
        clip2 = await send('Runtime.evaluate', {
            'expression': "(function(){var a=document.getElementById('wkPickBar');"
                          "var c=document.querySelector('#wkRows .wk-cat');"
                          "if(!a||!c)return null;"
                          "var ra=a.getBoundingClientRect(),rc=c.getBoundingClientRect();"
                          "var x=Math.min(ra.left,rc.left);"
                          "var y=Math.min(ra.top,rc.top)-12;"
                          "var r2=Math.max(ra.right,rc.right);"
                          "var b2=Math.max(ra.bottom,rc.bottom);"
                          "return JSON.stringify({x:Math.max(0,x-16),y:Math.max(0,y),"
                          "w:Math.min(1580,r2-x+32),h:b2-y+24});})()",
            'returnByValue': True})
        cc2 = json.loads(clip2.get('result', {}).get('value') or '{}')
        if cc2.get('h', 0) > 10:
            sh2 = await send('Page.captureScreenshot', {'format': 'png', 'captureBeyondViewport': True,
                                                         'clip': {'x': cc2['x'], 'y': cc2['y'],
                                                                  'width': cc2['w'], 'height': cc2['h'],
                                                                  'scale': 1}})
            out2 = os.path.join(OPS, '.shots', 'i96_btns.png')
            open(out2, 'wb').write(base64.b64decode(sh2['data']))
            print('shot2:', out2)
        await send('Browser.close')


asyncio.run(main())
