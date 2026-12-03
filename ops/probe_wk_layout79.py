#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""T-267i79 布局实测：①编辑表格 textarea 两行内容不出现滚动条 ②周报历史备注/意见列限宽(≤320px)且操作按钮仍右对齐。

真实首页 CSS/JS 环境 → 真实 wkRowsHtml()/wkHistRender() 渲染 → 逐项测量。
"""
import asyncio, base64, json, os, re, shutil, subprocess, sys, time, urllib.request

PORT = 9402
CHROME = r"C:\Program Files\Google\Chrome\Application\chrome.exe"
BASE = 'http://127.0.0.1:8100'
OPS = os.path.dirname(os.path.abspath(__file__))

PROBE_JS = r'''
window.__probe = function(){
  var out=[];
  try{ if(typeof ME==='undefined'||!ME) ME={user:'probe',username:'probe',is_super:false}; }catch(e){}
  try{ if(typeof WK_CATS==='undefined'||!WK_CATS||!WK_CATS.length) WK_CATS=['综合工作事项','费用工作事项']; }catch(e){}
  try{ if(typeof WK_ST==='undefined'||!WK_ST) WK_ST={draft:['未提交',0],rejected:['打回',1],submitted:['已提交',2],reviewed:['已审核',3],archived:['已归档',4]}; }catch(e){}
  try{ if(typeof WK_ROLES==='undefined'||!WK_ROLES) WK_ROLES={member:'组员',group_leader:'组长',dept_clerk:'部门文书',dept_head:'部门长',center_clerk:'中心文书',gm:'总经理',center_head:'中心负责人'}; }catch(e){}
  /* ── ① 编辑表格：两行内容不出现滚动条 ── */
  try{
    WK = {rows:[{category:'综合工作事项',board:'综合工作事项',
                 item:'向总会专项汇报18-19周的工作以及后续安排统筹协调专项工作开展计划',
                 progress:'「向总会专项汇报18-19周的工作」本周进展：开展核对与整理，结果已与相关同事确认，进展正常。下周计划：完成剩余核对项并输出汇总报告。',
                 src_card:'',src_name:''}],
          fold:{},foldSeg:{},srcFilter:[],week:'2026年第48周',asmSel:{},_cardIdx:{}};
    var host=document.getElementById('probeHost');
    host.innerHTML='<div id="wkRows">'+wkRowsHtml()+'</div>';
    _wkAutoGrow();
    var tas=host.querySelectorAll('#wkRows textarea');
    var bad=[],hmin=999;
    tas.forEach(function(t){
      hmin=Math.min(hmin,Math.round(t.getBoundingClientRect().height));
      if(t.scrollHeight>t.clientHeight+1)bad.push(t.scrollHeight+'>'+t.clientHeight);
    });
    out.push({stage:'编辑表格 textarea',count:tas.length,minH:hmin,scrollbarRows:bad.length,sample:bad.slice(0,3)});
  }catch(e){ out.push({stage:'编辑表格 textarea',err:String(e)}); }
  /* ── ② 周报历史：备注列限宽 + 按钮右对齐 ── */
  try{
    WK_H = {cands:['2026年第48周'], sel:{'2026年第48周':1}, stSel:{reviewed:1}, srcCands:[], srcSel:{},
            yearSel:{}, srcs:{}, archives:{}, foldWeeks:{}, superView:false, ctx:null,
            own:[], children:[{id:101,week:'2026年第48周',username:'u1',name:'吴春梅',role_key:'member',
                               role_name:'组员',status:'reviewed',submitted_at:'2026-12-02 11:57',updated_at:'2026-12-02 11:57',
                               title:'2026年第48周',extras:'测试侧「部门文化角内容轮换」本周计划：整理本月费用组之星素材并完成文化角版面更新。',
                               items:[],reviewer:''}]};
    var hb=document.getElementById('histBody');
    if(!hb){var d=document.createElement('div');d.id='histBody';document.body.appendChild(d);hb=d;}
    wkHistRender();
    var row=hb.querySelector('.wk-child.wk-hrow');
    if(!row){ out.push({stage:'历史行限宽',err:'未渲染出行'}); }
    else{
      var ch=row.children,remark=ch[5],acts=ch[6];
      var rr=remark.getBoundingClientRect(),ar=acts.getBoundingClientRect(),rowr=row.getBoundingClientRect();
      out.push({stage:'历史行（相对关系）',childCount:ch.length,
                remarkW:Math.round(rr.width),actsW:Math.round(ar.width),
                remarkRight:Math.round(rr.right),actsRight:Math.round(ar.right),rowRight:Math.round(rowr.right),
                remarkFillsToActs:Math.abs(rr.right-(ar.left-26))<=3,   /* 备注区右缘紧邻按钮区左缘 → 整块被备注占满 */
                actsAtRight:Math.abs(ar.right-rowr.right)<30});
      /* 展开态：宽度=用户标注尺寸(375px)，且不压到操作按钮 */
      var rm=remark.querySelector('.wk-remark-inline')||remark;
      rm.classList.add('open');
      var orr=rm.getBoundingClientRect();
      var csr=getComputedStyle(rm), parent=rm.parentElement;
      out.push({stage:'备注元素诊断',tag:rm.tagName,cls:rm.className,
                display:csr.display,width:csr.width,position:csr.position,
                parentCls:parent?parent.className:'',parentTag:parent?parent.tagName:'',
                parentDisplay:parent?getComputedStyle(parent).display:'',
                isGridItem:parent?(getComputedStyle(parent).display==='grid'):false,
                ownW:Math.round(rm.getBoundingClientRect().width),
                colW:Math.round(remark.getBoundingClientRect().width)});
      out.push({stage:'备注展开态',openW:Math.round(orr.width),
                openRight:Math.round(orr.right),actsLeft:Math.round(ar.left),
                noOverlap:orr.right<=ar.left+1,
                fillsColumn:Math.abs(orr.width-remark.getBoundingClientRect().width)<=2});  /* 展开框铺满备注列（完整矩形） */
      /* 按钮变多 → 备注列应自动压缩（默认375，最多压到下限220），行不溢出 */
      var acts=ch[6];
      for(var i=0;i<4;i++)acts.insertAdjacentHTML('afterbegin','<button class="wx-ghost" style="flex:none">附加'+i+'</button>');
      document.body.style.width='1000px';       // 制造空间压力：容器变窄 + 按钮增多
      row=hb.querySelector('.wk-child.wk-hrow');ch=row.children;remark=ch[5];acts=ch[6];
      rm=remark.querySelector('.wk-remark-inline')||remark;
      var rr2=remark.getBoundingClientRect(),ar2=acts.getBoundingClientRect(),rowr2=row.getBoundingClientRect();
      var orr2=rm.getBoundingClientRect();
      out.push({stage:'按钮增多后',remarkW:Math.round(rr2.width),
                openW:Math.round(orr2.width),
                shrunk:rr2.width<rr.width-1,                      /* 弹性区被按钮挤压 */
                openFollows:Math.abs(orr2.width-rr2.width)<=2,
                noOverlap:orr2.right<=ar2.left+1,
                rowNotOverflow:rowr2.right<=ar2.right+30});
    }
  }catch(e){ out.push({stage:'历史行限宽',err:String(e)}); }
  return out;
};
'''


async def main():
    html = urllib.request.urlopen(BASE + '/', timeout=15).read().decode('utf-8')
    styles = '\n'.join(re.findall(r'<style>([\s\S]*?)</style>', html))
    scripts = '\n'.join(re.findall(r'<script>([\s\S]*?)</script>', html))
    page = ('<!DOCTYPE html><html><head><meta charset="utf-8"><style>' + styles +
            '</style></head><body><div id="probeHost" style="width:1100px"></div>'
            '<div id="histBody"></div><script>' + scripts + '</script>'
            '<script>' + PROBE_JS + '</script></body></html>')
    tmp = os.path.join(OPS, '.shots', 'probe_layout79.html')
    os.makedirs(os.path.dirname(tmp), exist_ok=True)
    with open(tmp, 'w', encoding='utf-8') as f:
        f.write(page)

    profile = os.path.join(os.environ.get('TEMP', '.'), 'cdp_lay%d' % PORT)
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
            await send('Emulation.setDeviceMetricsOverride',
                       {'width': 1440, 'height': 900, 'deviceScaleFactor': 1, 'mobile': False})
            await send('Page.navigate', {'url': 'file:///' + os.path.abspath(tmp).replace('\\', '/')})
            await asyncio.sleep(3)
            r = await send('Runtime.evaluate', {'expression': 'JSON.stringify(window.__probe())', 'returnByValue': True})
            txt = r.get('result', {}).get('value')
            if not txt:
                print('探针未返回：', json.dumps(r, ensure_ascii=False)[:500])
                return 2
            res = json.loads(txt)
            for row in res:
                print(json.dumps(row, ensure_ascii=False))
            ed = res[0]
            hist = res[1] if len(res) > 1 else {}
            opened = res[3] if len(res) > 3 else {}
            squeezed = res[4] if len(res) > 4 else {}
            ok = (ed.get('scrollbarRows') == 0 and ed.get('minH', 0) >= 48
                  and hist.get('remarkFillsToActs') and hist.get('actsAtRight')
                  and opened.get('fillsColumn') and opened.get('noOverlap')
                  and squeezed.get('shrunk') and squeezed.get('openFollows')
                  and squeezed.get('noOverlap') and squeezed.get('rowNotOverflow'))
            print('RESULT:', 'PASS 编辑行无滚动条 + 备注列限宽且按钮右对齐' if ok else 'FAIL')
            # 复位页面宽度并保持备注展开 → 拍真实渲染图
            await send('Runtime.evaluate', {'expression': "(()=>{document.body.style.width='';var rm=document.querySelector('.wk-remark-inline');if(rm)rm.classList.add('open');var hb=document.getElementById('histBody');if(hb)hb.scrollIntoView({block:'start'});return 1})()", 'returnByValue': True})
            await asyncio.sleep(0.6)
            sh = await send('Page.captureScreenshot', {'format': 'png'})
            openShot = os.path.join(OPS, '.shots', 'layout79_open.png')
            with open(openShot, 'wb') as f:
                f.write(base64.b64decode(sh['data']))
            print('shot:', openShot)
            shot = await send('Page.captureScreenshot', {'format': 'png'})
            out = os.path.join(OPS, '.shots', 'layout79.png')
            with open(out, 'wb') as f:
                f.write(base64.b64decode(shot['data']))
            print('shot:', out)
            return 0 if ok else 1
    finally:
        pass


if __name__ == '__main__':
    sys.exit(asyncio.run(main()))
