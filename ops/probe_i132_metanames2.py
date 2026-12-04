# -*- coding: utf-8 -*-
"""T-267i132 探针：人员名单收展与看板列统一（「…」展开 → 「收起」）。

用户要求（2026-12-04）：和看板收展一样，点击「…」展开，展开后有「收起」。

断言：
  ① 20 人 / 窄容器 → 截断并出现可点的「…」（.m1l-more，橙色加粗）
  ② 点「…」→ 展开全部 20 人，more 变为「收起」
  ③ 点「收起」→ 回到折叠（又有「…」）
  ④ 放得下（2 人）→ 完全无 more、无省略
  ⑤ 展开态 .m1l 允许换行（overflow 可见）
"""
import asyncio, json, os, re, shutil, subprocess, time, urllib.request

PORT = 9473
CHROME = r"C:\Program Files\Google\Chrome\Application\chrome.exe"
BASE = 'http://127.0.0.1:8100'
OPS = os.path.dirname(os.path.abspath(__file__))

JS = r'''
(async ()=>{
  var out=[];
  function ok(c,m,d){out.push({ok:!!c,msg:m,detail:d===undefined?null:d});}
  var sleep=function(ms){return new Promise(function(r){setTimeout(r,ms);});};
  try{
    var SEP=String.fromCharCode(1);
    var people=['苏春景','施志娴','吴春梅','张珊珊','庄文婷','徐丽华','柳丽琴','周菁菁','张贝贝','计涛涛',
                '王小明','李大力','赵小云','钱多多','孙小美','周小刚','吴小丽','郑小军','冯小燕','陈小虎'];
    var host=document.createElement('div');
    host.style.cssText='width:520px;padding:10px;border:1px solid #ddd';
    document.body.appendChild(host);
    host.innerHTML='<div class="detail-meta" id="dmA">参与人：<span class="m1l" data-mnames="'
      +people.join(SEP)+'" onclick="toggleMetaNames(this)">'+people.join('、')+'</span></div>';
    metaClampTitles('dmA');
    await sleep(80);

    var el=document.getElementById('dmA').querySelector('.m1l');
    var more=el.querySelector('.m1l-more');
    ok(!!more&&more.textContent==='…','① 放不下 → 出现「…」',{more:more?more.textContent:null});
    var shown=(el.textContent||'').replace('…','').split('、').filter(Boolean).length;
    ok(shown<people.length,'①b 默认只显示部分（'+shown+'/'+people.length+'）',{shown:shown});
    var csM=more?getComputedStyle(more):null;
    ok(csM&&csM.color==='rgb(212, 107, 8)','①c 「…」为橙色（#d46b08）',{color:csM?csM.color:null});
    ok(csM&&+csM.fontWeight>=600,'①d 「…」加粗',{weight:csM?csM.fontWeight:null});

    /* ② 点「…」展开 */
    more.click();
    await sleep(120);
    var txt2=el.textContent||'';
    var cnt2=txt2.replace('收起','').split('、').filter(Boolean).length;
    ok(el.classList.contains('open')&&cnt2===people.length,'② 点「…」→ 展开显示全部 20 人',
       {shown:cnt2,cls:el.className});
    var more2=el.querySelector('.m1l-more');
    ok(more2&&more2.textContent==='收起','②b 展开后出现「收起」',{more:more2?more2.textContent:null});
    var csOpen=getComputedStyle(el);
    ok(csOpen.whiteSpace==='normal','②c 展开态允许换行（white-space:normal）',{ws:csOpen.whiteSpace});

    /* ③ 点「收起」 */
    more2.click();
    await sleep(120);
    var more3=el.querySelector('.m1l-more');
    var cnt3=(el.textContent||'').replace('…','').split('、').filter(Boolean).length;
    ok(more3&&more3.textContent==='…'&&cnt3<people.length,'③ 点「收起」→ 回到折叠态',
       {more:more3?more3.textContent:null,shown:cnt3});

    /* ④ 放得下 → 无 more */
    host.innerHTML='<div class="detail-meta" id="dmB">参与人：<span class="m1l" data-mnames="'
      +['苏春景','施志娴'].join(SEP)+'" onclick="toggleMetaNames(this)">苏春景、施志娴</span></div>';
    metaClampTitles('dmB');
    await sleep(80);
    var el2=document.getElementById('dmB').querySelector('.m1l');
    ok(!el2.querySelector('.m1l-more'),'④ 2 人放得下 → 无「…」、不截断',
       {text:el2.textContent});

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
    tmp = os.path.join(OPS, '.shots', 'probe_i132.html')
    os.makedirs(os.path.join(OPS, '.shots'), exist_ok=True)
    open(tmp, 'w', encoding='utf-8').write(page)

    profile = os.path.join(os.environ.get('TEMP', '.'), 'cdp_i132_%d' % PORT)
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
