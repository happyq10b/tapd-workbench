# -*- coding: utf-8 -*-
"""T-267i131 诊断：人员名单（.m1l）在**放不下**时的截断与展开是否正常。

用户口径（2026-12-04）：统一为「放不下才显示省略号」——放得下就全显示，
放不下才截断、且**点击要能展开**。本探针验证放大名单（20 人）下的真实行为。
"""
import asyncio, json, os, re, shutil, subprocess, time, urllib.request

PORT = 9471
CHROME = r"C:\Program Files\Google\Chrome\Application\chrome.exe"
BASE = 'http://127.0.0.1:8100'
OPS = os.path.dirname(os.path.abspath(__file__))

JS = r'''
(async ()=>{
  var out=[];
  function ok(c,m,d){out.push({ok:!!c,msg:m,detail:d===undefined?null:d});}
  var sleep=function(ms){return new Promise(function(r){setTimeout(r,ms);});};
  try{
    var host=document.createElement('div');
    host.style.cssText='width:520px;padding:10px;border:1px solid #ddd';
    document.body.appendChild(host);

    var people=['苏春景','施志娴','吴春梅','张珊珊','庄文婷','徐丽华','柳丽琴','周菁菁','张贝贝','计涛涛',
                '王小明','李大力','赵小云','钱多多','孙小美','周小刚','吴小丽','郑小军','冯小燕','陈小虎'];
    var longHtml='<div class="detail-meta" id="dmLong">看板：展示案例　负责人：<b>郑越芳</b>　参与人：'
      +'<span class="m1l" onclick="toggleMetaNames(this)"><b>'+people.join('、')+'</b></span><br>'
      +'创建人：admin</div>';
    host.innerHTML=longHtml;
    metaClampTitles('dmLong');

    var el=host.querySelector('.m1l');
    var cs=getComputedStyle(el);
    var clamped=el.scrollWidth>el.clientWidth+1;
    var h0=el.getBoundingClientRect().height;

    ok(clamped,'① 20 人时**放不下** → 文本被截断（scrollWidth>clientWidth）',
       {scrollW:el.scrollWidth,clientW:el.clientWidth,height:Math.round(h0)});
    ok(cs.textOverflow==='ellipsis'&&cs.whiteSpace==='nowrap','①b 截断为单行省略号',
       {textOverflow:cs.textOverflow,whiteSpace:cs.whiteSpace});
    ok(el.title==='点击展开全部','①c 截断时 title 提示「点击展开全部」',{title:el.title});

    /* 点击展开 */
    el.click();
    await sleep(120);
    var h1=el.getBoundingClientRect().height;
    var cs1=getComputedStyle(el);
    ok(el.classList.contains('open'),'② 点击后加上 .open',{cls:el.className});
    ok(h1>h0+2,'②b 展开后**变高**（多行显示全部）',{before:Math.round(h0),after:Math.round(h1)});
    ok(cs1.whiteSpace==='normal','②c 展开后 white-space:normal',{ws:cs1.whiteSpace});
    ok(el.scrollWidth<=el.clientWidth+1||cs1.overflow==='hidden',
       '②d 展开后不再被单行截断',{overflow:cs1.overflow,sw:el.scrollWidth,cw:el.clientWidth});

    /* 再点收起 */
    el.click();
    await sleep(120);
    var h2=el.getBoundingClientRect().height;
    ok(!el.classList.contains('open')&&Math.abs(h2-h0)<=2,'③ 再点一次 → 收起回到单行',
       {height:Math.round(h2),open:el.classList.contains('open')});

    /* ④ 放得下时不该有任何省略（用 2 个人） */
    host.innerHTML='<div class="detail-meta" id="dmShort">参与人：<span class="m1l" onclick="toggleMetaNames(this)"><b>苏春景、施志娴</b></span></div>';
    metaClampTitles('dmShort');
    var s2=host.querySelector('.m1l');
    ok(s2.scrollWidth<=s2.clientWidth+1,'④ 2 人时放得下 → 不截断（无省略号）',
       {scrollW:s2.scrollWidth,clientW:s2.clientWidth});
    ok(!s2.title,'④b 未截断时不给「点击展开」提示',{title:s2.title});

    host.remove();
    return out;
  }catch(e){ok(false,'探针异常',String(e&&e.stack||e));return out;}
})()
'''


async def main():
    html = urllib.request.urlopen(BASE + '/', timeout=15).read().decode('utf-8')
    styles = '\n'.join(re.findall(r'<style>([\s\S]*?)</style>', html))
    scripts = '\n'.join(re.findall(r'<script>([\s\S]*?)</script>', html))
    page = ('<!DOCTYPE html><html><head><meta charset="utf-8"><style>' + styles + '</style></head><body>'
            + '<script>' + scripts + '</script><script>' + JS + '</script></body></html>')
    tmp = os.path.join(OPS, '.shots', 'probe_i131.html')
    os.makedirs(os.path.join(OPS, '.shots'), exist_ok=True)
    open(tmp, 'w', encoding='utf-8').write(page)

    profile = os.path.join(os.environ.get('TEMP', '.'), 'cdp_i131_%d' % PORT)
    shutil.rmtree(profile, ignore_errors=True)
    subprocess.Popen([CHROME, '--headless=new', '--disable-gpu', '--no-first-run',
                      '--remote-debugging-port=%d' % PORT, '--user-data-dir=' + profile,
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
        await send('Emulation.setDeviceMetricsOverride', {'width': 1400, 'height': 900,
                                                          'deviceScaleFactor': 1, 'mobile': False})
        await send('Page.navigate', {'url': 'file:///' + os.path.abspath(tmp).replace('\\', '/')})
        await asyncio.sleep(2.5)
        r = await send('Runtime.evaluate', {'expression': '(async()=>JSON.stringify(await (' + JS + ')))()',
                                            'returnByValue': True, 'awaitPromise': True})
        raw_v = r.get('result', {}).get('value')
        if raw_v is None:
            print('PROBE ERROR:', json.dumps(r, ensure_ascii=False)[:700])
            return
        res = json.loads(raw_v)
        fails = 0
        for it in res:
            mark = 'PASS' if it['ok'] else 'FAIL'
            if not it['ok']:
                fails += 1
            print('%-4s %s %s' % (mark, it['msg'], '' if it['detail'] is None
                                  else ('| ' + json.dumps(it['detail'], ensure_ascii=False))))
        print('---- %d/%d 通过' % (len(res) - fails, len(res)))
        if fails:
            raise SystemExit(1)


asyncio.run(main())
