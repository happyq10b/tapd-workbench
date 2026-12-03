# -*- coding: utf-8 -*-
"""T-267i95：周报编辑表格「跨表列对齐」量测。

问题：同一页面有多个类别表（年度重点工作 / 业财融合工作 / 财务数智化工作…），
     同一字段（主要事项 / 完成情况 / 事项链接 / 来源 / 删除）各表的列宽/列边界不一致，
     视觉上表格之间对不齐。

本探针走**真实服务端页面 + 真实 cookie 鉴权 + 真实 API**，
量测每个类别表的各列 left/width，判定是否对齐。

输出：ops/.shots/i95_colalign.json + 截图
"""
import asyncio, base64, json, os, shutil, subprocess, sys, time, urllib.request

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'src'))
os.environ.setdefault('APP_SECRET', 'local-dev-secret-not-for-production')
from app.app import make_token   # noqa: E402

BASE = 'http://127.0.0.1:8100'
OPS = os.path.dirname(os.path.abspath(__file__))
CHROME = r"C:\Program Files\Google\Chrome\Application\chrome.exe"
PORT = 9441

import sqlite3
DB = os.path.join(os.path.dirname(OPS), 'src', 'app.db')
c = sqlite3.connect(DB)
row = c.execute("""SELECT m.account FROM org_appointments a JOIN team_members m ON m.id=a.member_id
                    WHERE a.role_key='center_clerk' LIMIT 1""").fetchone()
c.close()
ACC = row[0] if row else 'admin'
TOK = make_token(ACC)
COOKIE = 'tk=' + TOK
print('用账号：%s' % ACC)

MEASURE = r"""
(function(){
  var out=[];
  [].slice.call(document.querySelectorAll('#wkRows table[data-wkcat]')).forEach(function(t){
    var cat=t.getAttribute('data-wkcat');
    var tb=t.getBoundingClientRect();
    var cols=[];
    [].slice.call(t.querySelectorAll('tr:first-child th')).forEach(function(th){
      var b=th.getBoundingClientRect();
      cols.push({fld:th.getAttribute('data-fld')||'', left:Math.round(b.left), width:Math.round(b.width),
                 styleW:th.style.width||''});
    });
    out.push({cat:cat, tableLeft:Math.round(tb.left), tableWidth:Math.round(tb.width), cols:cols});
  });
  return JSON.stringify(out);
})()
"""


async def main():
    html = urllib.request.urlopen(BASE + '/', timeout=20).read().decode('utf-8')
    tmp = os.path.join(OPS, '.shots', 'i95_real.html')
    open(tmp, 'w', encoding='utf-8').write(html)

    prof = os.path.join(os.environ.get('TEMP', '.'), 'cdp_i95_%d' % PORT)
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
        await send('Network.setCookie', {'name': 'tk', 'value': TOK, 'domain': '127.0.0.1', 'path': '/'})
        await send('Page.navigate', {'url': BASE + '/'})
        await asyncio.sleep(3.5)

        # 进入周报页
        await send('Runtime.evaluate', {'expression':
            "(function(){var b=[].slice.call(document.querySelectorAll('button'))"
            ".filter(function(e){return (e.textContent||'').trim().indexOf('周报')>=0;})[0];"
            "if(b){b.click();return 1}return 0})()", 'returnByValue': True})
        await asyncio.sleep(4.5)

        # 诊断：页面当前状态
        dg = await send('Runtime.evaluate', {'expression':
            "JSON.stringify({wkRows:!!document.getElementById('wkRows'),"
            "wkRowsHtml:(document.getElementById('wkRows')||{}).innerHTML?((document.getElementById('wkRows').innerHTML||'').length):0,"
            "tables:document.querySelectorAll('table[data-wkcat]').length,"
            "wkPage:!!document.getElementById('pageWeekly'),"
            "pageVisible:(function(){var p=document.getElementById('pageWeekly');return p?getComputedStyle(p).display:'none'})(),"
            "navBtns:[].slice.call(document.querySelectorAll('button')).map(function(x){return (x.textContent||'').trim()}).filter(Boolean).slice(0,20)})",
            'returnByValue': True})
        print('页面诊断:', dg.get('result', {}).get('value'))

        # 注入「各表内容长度差异大」的行（真实页面 + 真实 CSS/JS，复现用户截图形态）
        await send('Runtime.evaluate', {'expression':
            "(function(){try{"
            "var rows=["
            "{category:'年度重点工作',board:'2026年第18-19周（4.27-5.8）向余总专题汇报的工作',item:'向余总专题汇报18-19周的工作',progress:'本周围绕「向余总专题汇报18-19周的工作」开展核对与整理，结果已与相关同事确认，进入正常推进阶段。',src_card:'c1',src_name:'庄文婷'},"
            "{category:'年度重点工作',board:'短板块名',item:'短事项',progress:'短进展。',src_card:'c2',src_name:'吴春梅'},"
            "{category:'业财融合工作',board:'短',item:'短',progress:'短。',src_card:'c3',src_name:'柳丽琴'},"
            "{category:'财务数智化工作',board:'中等长度的板块名称示例',item:'中',progress:'中等长度的进展描述文字内容示例说明。',src_card:'c4',src_name:'明晓瑶'}"
            "];"
            "WK.rows=rows;WK.fold={};WK.pickAll=0;WK.pickSel=[];WK.pickCat='';"
            "var el=document.getElementById('wkRows');el.innerHTML=wkRowsHtml();wkApplyColW();"
            "return 1;}catch(e){return 'ERR:'+String(e&&e.stack||e);}})()",
            'returnByValue': True})
        await asyncio.sleep(0.6)

        m = await send('Runtime.evaluate', {'expression': MEASURE, 'returnByValue': True})
        raw = m.get('result', {}).get('value')
        if not raw:
            print('!! 没量到表格（周报页可能未渲染）')
            print('  页面状态:', (await send('Runtime.evaluate', {
                'expression': "JSON.stringify({wkRows:!!document.getElementById('wkRows'),"
                              "tabs:[].slice.call(document.querySelectorAll('.tab,.nav-item')).map(function(x){return x.textContent.trim()}).slice(0,12)})",
                'returnByValue': True})).get('result', {}).get('value'))
            return
        data = json.loads(raw)
        print('\n=== 各类别表列宽（左边界 / 宽度）===')
        for tb in data:
            print('  [%s] tableLeft=%s width=%s' % (tb['cat'], tb['tableLeft'], tb['tableWidth']))
            for col in tb['cols']:
                print('      %-6s left=%-6s w=%-5s style=%s' % (col['fld'], col['left'], col['width'], col['styleW']))

        # 判定：同一 fld 在各表的 left/width 是否一致
        print('\n=== 跨表列一致性判定 ===')
        byfld = {}
        for tb in data:
            for col in tb['cols']:
                byfld.setdefault(col['fld'], []).append((tb['cat'], col['left'], col['width']))
        bad = 0
        for fld, lst in byfld.items():
            if len(lst) < 2:
                continue
            lefts = set(x[1] for x in lst)
            widths = set(x[2] for x in lst)
            if len(lefts) == 1 and len(widths) == 1:
                print('  ✓ %-6s 各表一致  left=%s w=%s  (%d 表)' % (fld, lefts.pop(), widths.pop(), len(lst)))
            else:
                bad += 1
                print('  ✗ %-6s 不一致！' % fld)
                for cat, l, wd in lst:
                    print('        %-16s left=%-6s w=%s' % (cat, l, wd))
        print('\n不对齐字段数：%d' % bad)

        # 截图
        clip = await send('Runtime.evaluate', {
            'expression': "(function(){var e=document.getElementById('wkRows');if(!e)return null;"
                          "var b=e.getBoundingClientRect();"
                          "return JSON.stringify({x:Math.max(0,b.left-10),y:Math.max(0,b.top-10),"
                          "w:Math.min(1900,b.width+20),h:Math.min(1600,b.height+20)});})()",
            'returnByValue': True})
        cc = json.loads(clip.get('result', {}).get('value') or '{}')
        if cc.get('h', 0) > 10:
            sh = await send('Page.captureScreenshot', {'format': 'png', 'captureBeyondViewport': True,
                                                        'clip': {'x': cc['x'], 'y': cc['y'],
                                                                 'width': cc['w'], 'height': cc['h'],
                                                                 'scale': 1}})
            out = os.path.join(OPS, '.shots', 'i95_colalign.png')
            open(out, 'wb').write(base64.b64decode(sh['data']))
            print('shot:', out)

        json.dump({'tables': data, 'misaligned': bad}, open(
            os.path.join(OPS, '.shots', 'i95_colalign.json'), 'w', encoding='utf-8'),
            ensure_ascii=False, indent=1)


asyncio.run(main())
