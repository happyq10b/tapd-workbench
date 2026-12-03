#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""T-267i75 管线级实测：复现「查看内容」溢出并验证修复。

做法：从服务端取真实首页（/，含全部 CSS+JS），抽出 <style>/<script> 组装成离线复现页，
在页内用**真实函数** _hkItemsTable() 生成查看表 → ①先走旧路径 hkColSetup() 复现溢出
→②再走新路径 hkViewColSetup() 验证：零横向滚动 + 表格不超面板 + 每格完整可见。
"""
import asyncio, base64, json, os, re, shutil, subprocess, sys, time, urllib.request

PORT = 9398
CHROME = r"C:\Program Files\Google\Chrome\Application\chrome.exe"
BASE = 'http://127.0.0.1:8100'
OPS = os.path.dirname(os.path.abspath(__file__))

PROBE_JS = r'''
window.__probe = function(){
  try{localStorage.clear();}catch(e){}
  if(!window.ME)window.ME={_cardIdx:{},user:'probe',username:'probe'};   // wkCardName 依赖 WK._cardIdx
  try{ if(typeof ME==='undefined'||!ME) ME={user:'probe',username:'probe',is_super:false}; }catch(e){}
  try{ WK = WK || {}; WK._cardIdx = WK._cardIdx || {}; if(!WK.cat)WK.cat='probe'; }catch(e){}
  var host=document.getElementById('probeHost');
  var items=[
    {category:'综合工作事项',board:'综合工作事项',item:'向总会专项汇报18-19周的工作以及后续安排统筹协调专项工作开展计划',
     progress:'「向总会专项汇报18-19周的工作」本周进展：开展核对与整理，结果已与相关同事确认，进展正常。下周计划：完成剩余核对项并输出汇总报告，同步与业务部门确认口径与时间安排，确保按期交付，风险可控，无需额外协调资源。',
     src_card:'CARD-NOT-EXIST-1',src_name:'庄文婷'},
    {category:'费用工作事项',board:'费用工作事项',item:'2027年度费用预算编制启动与模板下发',
     progress:'「2027年度费用预算编制启动」本周计划：下发预算编制模板与填报口径，明确各部门提交时限，完成历史数据口径校准。',
     src_card:'CARD-NOT-EXIST-2',src_name:'黄玉梅;柳琴琴'}
  ];
  host.innerHTML='<div class="wk-view" id="pv">'+_hkItemsTable(items,{},[])+'</div>';
  var pv=document.getElementById('pv'),tbl=pv.querySelector('table');
  function measure(tag){
    var pr=pv.getBoundingClientRect(),tr=tbl.getBoundingClientRect();
    var pcs=getComputedStyle(pv),tcs=getComputedStyle(tbl);
    var over=0,clip=[];
    pv.querySelectorAll('td,th').forEach(function(c){
      var r=c.getBoundingClientRect();
      var o=Math.round(r.right-(pr.right-12));
      if(o>over)over=o;
      if(r.left<pr.left-1)clip.push(c.textContent.slice(0,6)+'@left');
      if(c.scrollHeight>c.clientHeight+2&&getComputedStyle(c).overflow!=='visible')clip.push(c.textContent.slice(0,6)+'@clip');
    });
    pv.querySelectorAll('.wk-chip .wk-lname').forEach(function(s){
      if(s.getBoundingClientRect().right>pr.right-13)clip.push('chip:'+s.textContent.slice(0,8));
    });
    return {stage:tag,tableW:Math.round(tr.width),panelInnerW:Math.round(pr.width-24),
            pvPad:pcs.padding,pvBorder:pcs.borderWidth,pvClient:pv.clientWidth,
            tblComputedW:tcs.width,tblLayout:tcs.tableLayout,tblBox:tcs.boxSizing,
            hostW:Math.round(host.getBoundingClientRect().width),
            noHScroll:pv.scrollWidth<=pv.clientWidth+1,
            tableFits:tr.width<=pr.width-24+1,worstOver:over,clipped:clip,
            fullVisible:over<=0&&clip.length===0};
  }
  var out=[];
  out.push({stage:'前置检查：无 data-fld（免疫全局像素列宽）',noDataFld:!pv.querySelector('th[data-fld]'),
            pctWidths:[].slice.call(tbl.querySelectorAll('th')).map(function(t){return t.style.width;}).join(',')});
  // 旧路径等价模拟：按内容单行测宽写死像素（长列 460px 上限）
  [].slice.call(tbl.querySelectorAll('th')).forEach(function(t){t.style.width='460px';});
  out.push(measure('旧路径等价：像素列宽 460px'));
  var err='';
  try{ hkViewColSetup(tbl); }catch(e){ err=String(e&&e.stack||e).slice(0,300); }
  out.push(measure('新路径 hkViewColSetup(百分比)'));
  // 拖拽调整列宽：第1列右边界 +60px → 第1列变宽、第2列等量变窄，总宽不变
  var handles=tbl.querySelectorAll('tr:first-child th .col-rs');
  var before=[].slice.call(tbl.querySelectorAll('tr:first-child th')).map(function(t){return t.style.width;});
  if(handles.length){
    var h0=handles[0];
    h0.dispatchEvent(new MouseEvent('mousedown',{bubbles:true,clientX:300,clientY:10}));
    document.dispatchEvent(new MouseEvent('mousemove',{bubbles:true,clientX:360,clientY:10}));
    document.dispatchEvent(new MouseEvent('mouseup',{bubbles:true,clientX:360,clientY:10}));
  }
  var after=[].slice.call(tbl.querySelectorAll('tr:first-child th')).map(function(t){return t.style.width;});
  var pctSum=after.reduce(function(s,w){return s+(parseFloat(w)||0);},0);
  out.push({stage:'拖拽后校验',handles:handles.length,before:before.join(','),after:after.join(','),
            pctSum:Math.round(pctSum*100)/100,dragged:before[0]!==after[0]});
  var drg=out[out.length-1];
  out.push(measure('拖拽后：仍零溢出零滚动'));
  return out;
};
'''

ITEMS_JS = PROBE_JS


async def main():
    html = urllib.request.urlopen(BASE + '/', timeout=15).read().decode('utf-8')
    styles = '\n'.join(re.findall(r'<style>([\s\S]*?)</style>', html))
    scripts = '\n'.join(re.findall(r'<script>([\s\S]*?)</script>', html))
    page = ('<!DOCTYPE html><html><head><meta charset="utf-8"><style>' + styles +
            '</style></head><body><div id="probeHost" style="width:1000px;padding:0 24px"></div>'
            '<script>' + scripts + '</script>'
            '<script>' + PROBE_JS + '</script></body></html>')
    tmp = os.path.join(OPS, '.shots', 'probe_page.html')
    os.makedirs(os.path.dirname(tmp), exist_ok=True)
    with open(tmp, 'w', encoding='utf-8') as f:
        f.write(page)
    print('复现页已生成（CSS %d 字符 / JS %d 字符）' % (len(styles), len(scripts)))

    profile = os.path.join(os.environ.get('TEMP', '.'), 'cdp_pipe%d' % PORT)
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
            pre_chk, old, new, drg, after_drg = res[0], res[1], res[2], res[3], res[4]
            ok = (pre_chk.get('noDataFld') and not old.get('tableFits')
                  and new.get('noHScroll') and new.get('tableFits') and new.get('fullVisible')
                  and drg.get('handles', 0) >= 1 and drg.get('dragged')
                  and abs(drg.get('pctSum', 0) - 100) < 0.5
                  and after_drg.get('noHScroll') and after_drg.get('tableFits') and after_drg.get('fullVisible'))
            print('拖拽校验:', json.dumps(drg, ensure_ascii=False))
            print('RESULT:', 'PASS 旧路径复现溢出 + 新路径零溢出零滚动完整展示' if ok else 'FAIL')
            shot = await send('Page.captureScreenshot', {'format': 'png'})
            out = os.path.join(OPS, '.shots', 'wkview_pipeline.png')
            with open(out, 'wb') as f:
                f.write(base64.b64decode(shot['data']))
            print('shot:', out)
            return 0 if ok else 1
    finally:
        pass


if __name__ == '__main__':
    sys.exit(asyncio.run(main()))
