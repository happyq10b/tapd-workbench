#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""T-267i77 组件级实测：WkTable（零溢出 + 可拖拽列宽）。

从服务端取真实首页（/，含全部 CSS+JS）抽出 <style>/<script> 组装离线复现页，
页内用**真实组件** WkTable（经真实 _hkItemsTable 渲染）测量：
  ①表格恒等于面板宽（不溢出、无横向滚动条）②长文本格内换行完整可见
  ③拖拽把手存在且可拖（相邻列联动、总和恒100%）④拖完仍零溢出
"""
import asyncio, base64, json, os, re, shutil, subprocess, sys, time, urllib.request

PORT = 9399
CHROME = r"C:\Program Files\Google\Chrome\Application\chrome.exe"
BASE = 'http://127.0.0.1:8100'
OPS = os.path.dirname(os.path.abspath(__file__))

PROBE_JS = r'''
window.__probe = function(){
  try{localStorage.clear();}catch(e){}
  try{ if(typeof ME==='undefined'||!ME) ME={user:'probe',username:'probe',is_super:false}; }catch(e){}
  try{ WK = WK || {}; WK._cardIdx = WK._cardIdx || {}; if(!WK.cat)WK.cat='probe'; }catch(e){}
  var out=[];
  var items=[
    {category:'综合工作事项',board:'综合工作事项',item:'向总会专项汇报18-19周的工作以及后续安排统筹协调专项工作开展计划',
     progress:'「向总会专项汇报18-19周的工作」本周进展：开展核对与整理，结果已与相关同事确认，进展正常。下周计划：完成剩余核对项并输出汇总报告，同步与业务部门确认口径与时间安排，确保按期交付，风险可控，无需额外协调资源。',
     src_card:'CARD-NOT-EXIST-1',src_name:'庄文婷'},
    {category:'费用工作事项',board:'费用工作事项',item:'2027年度费用预算编制启动与模板下发',
     progress:'「2027年度费用预算编制启动」本周计划：下发预算编制模板与填报口径，明确各部门提交时限，完成历史数据口径校准。',
     src_card:'CARD-NOT-EXIST-2',src_name:'黄玉梅;柳琴琴'}
  ];
  function measure(host,tbl,tag){
    var pr=host.getBoundingClientRect(),tr=tbl.getBoundingClientRect();
    var over=0,clip=[];
    host.querySelectorAll('td,th').forEach(function(c){
      var r=c.getBoundingClientRect();
      var o=Math.round(r.right-(pr.right-12));
      if(o>over)over=o;
      if(r.left<pr.left-1)clip.push(c.textContent.slice(0,6)+'@left');
      if(c.scrollHeight>c.clientHeight+2&&getComputedStyle(c).overflow!=='visible')clip.push(c.textContent.slice(0,6)+'@clip');
    });
    host.querySelectorAll('.wk-chip .wk-lname').forEach(function(s){
      if(s.getBoundingClientRect().right>pr.right-13)clip.push('chip:'+s.textContent.slice(0,8));
    });
    return {stage:tag,tableW:Math.round(tr.width),panelInnerW:Math.round(pr.width-24),
            noHScroll:host.scrollWidth<=host.clientWidth+1,
            tableFits:tr.width<=pr.width-24+1,worstOver:over,clipped:clip,
            fullVisible:over<=0&&clip.length===0};
  }
  var host=document.getElementById('probeHost');
  host.innerHTML='<div class="wk-view" id="pv">'+_hkItemsTable(items,{},[])+'</div>';
  var pv=document.getElementById('pv'),tbl=pv.querySelector('table');
  out.push({stage:'前置检查',hasComponent:(typeof WkTable==='object'),
            isWkt:/wkt-tbl/.test(tbl.className),noDataFld:!pv.querySelector('th[data-fld]'),
            key:tbl.getAttribute('data-wkt-key')});
  out.push(measure(pv,tbl,'组件渲染：零溢出零滚动完整展示'));
  var ths=[].slice.call(tbl.querySelectorAll('tr:first-child th'));
  var before=ths.map(function(t){return t.style.width;});
  var h=tbl.querySelector('tr:first-child th .col-rs');
  if(h){
    h.dispatchEvent(new MouseEvent('mousedown',{bubbles:true,clientX:300,clientY:10}));
    document.dispatchEvent(new MouseEvent('mousemove',{bubbles:true,clientX:360,clientY:10}));
    document.dispatchEvent(new MouseEvent('mouseup',{bubbles:true,clientX:360,clientY:10}));
  }
  var after=ths.map(function(t){return t.style.width;});
  var sum=after.reduce(function(s,w){return s+(parseFloat(w)||0);},0);
  out.push({stage:'拖拽校验',handles:tbl.querySelectorAll('.col-rs').length,
            before:before.join(','),after:after.join(','),
            pctSum:Math.round(sum*100)/100,dragged:before[0]!==after[0]});
  out.push(measure(pv,tbl,'拖拽后：仍零溢出零滚动'));
  // 组件独立可用性：与周报无关的裸组件调用
  var host2=document.getElementById('probeHost2');
  host2.innerHTML='<div class="wk-view">'+WkTable.html({key:'probe-standalone',
      cols:[{label:'甲',w:30},{label:'乙',w:70,render:function(r){return r.b;}}],
      rows:[{a:1,b:'任意内容'},{a:2,b:'第二行'}],emptyText:'空'})+'</div>';
  var pv2=host2.querySelector('.wk-view'),tbl2=pv2.querySelector('table');
  out.push(measure(pv2,tbl2,'组件独立调用：零溢出'));
  out.push({stage:'组件独立调用',hasKey:!!tbl2.getAttribute('data-wkt-key'),cols:tbl2.querySelectorAll('tr:first-child th').length});
  return out;
};
'''


async def main():
    html = urllib.request.urlopen(BASE + '/', timeout=15).read().decode('utf-8')
    styles = '\n'.join(re.findall(r'<style>([\s\S]*?)</style>', html))
    scripts = '\n'.join(re.findall(r'<script>([\s\S]*?)</script>', html))
    page = ('<!DOCTYPE html><html><head><meta charset="utf-8"><style>' + styles +
            '</style></head><body><div id="probeHost" style="width:1000px;padding:0 24px"></div><div id="probeHost2" style="width:700px;padding:0 24px"></div>'
            '<script>' + scripts + '</script>'
            '<script>' + PROBE_JS + '</script></body></html>')
    tmp = os.path.join(OPS, '.shots', 'probe_page.html')
    os.makedirs(os.path.dirname(tmp), exist_ok=True)
    with open(tmp, 'w', encoding='utf-8') as f:
        f.write(page)
    print('复现页已生成（CSS %d / JS %d）' % (len(styles), len(scripts)))

    profile = os.path.join(os.environ.get('TEMP', '.'), 'cdp_comp%d' % PORT)
    shutil.rmtree(profile, ignore_errors=True)
    subprocess.Popen([CHROME, '--headless=new', '--disable-gpu', '--no-first-run',
                      '--remote-debugging-port=%d' % PORT, '--user-data-dir=' + profile,
                      '--no-proxy-server', 'about:blank'],
                     stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    for _ in range(60):
        try:
            urllib.request.urlopen('http://127.0.0.1:%d/json/version' % PORT, timeout=2); break
        except Exception:
            time.sleep(0.5)
    import websockets
    targets = json.loads(urllib.request.urlopen('http://127.0.0.1:%d/json' % PORT, timeout=5).read())
    ws = [t['webSocketDebuggerUrl'] for t in targets if t.get('type') == 'page'][0]
    try:
        async with websockets.connect(ws, max_size=60 * 1024 * 1024) as w:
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
            await send('Emulation.setDeviceMetricsOverride',
                       {'width': 1440, 'height': 900, 'deviceScaleFactor': 1, 'mobile': False})
            await send('Page.navigate', {'url': 'file:///' + tmp.replace('\\', '/')})
            await asyncio.sleep(3)
            r = await send('Runtime.evaluate', {'expression': 'JSON.stringify(window.__probe())', 'returnByValue': True})
            txt = r.get('result', {}).get('value')
            if not txt:
                print('探针未返回：', json.dumps(r, ensure_ascii=False)[:600])
                return 2
            res = json.loads(txt)
            for row in res:
                print(json.dumps(row, ensure_ascii=False))
            pre, m1, drag, m2, m3, m4 = res[0], res[1], res[2], res[3], res[4], res[5]
            ok = (pre.get('hasComponent') and pre.get('isWkt') and pre.get('noDataFld')
                  and m1.get('noHScroll') and m1.get('tableFits') and m1.get('fullVisible')
                  and drag.get('handles', 0) >= 1 and drag.get('dragged')
                  and abs(drag.get('pctSum', 0) - 100) < 0.5
                  and m2.get('noHScroll') and m2.get('tableFits') and m2.get('fullVisible')
                  and m3.get('noHScroll') and m3.get('tableFits') and m3.get('fullVisible')
                  and m4.get('hasKey') and m4.get('cols')==2)
            print('RESULT:', 'PASS 组件零溢出+可拖拽列宽（拖后仍不溢出）' if ok else 'FAIL')
            shot = await send('Page.captureScreenshot', {'format': 'png'})
            out = os.path.join(OPS, '.shots', 'wktable_component.png')
            with open(out, 'wb') as f:
                f.write(base64.b64decode(shot['data']))
            print('shot:', out)
            return 0 if ok else 1
    finally:
        pass


if __name__ == '__main__':
    sys.exit(asyncio.run(main()))
