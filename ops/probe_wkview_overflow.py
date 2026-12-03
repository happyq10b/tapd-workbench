#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""T-267i74 探针：查看内容面板 零滚动+零溢出+完整展示 实测。

无头 Chrome 打开真实首页（拿到真实 CSS）→ 注入极限长内容的 .wk-view 面板 →
测量：①面板无横向滚动(scrollWidth<=clientWidth) ②表格宽=面板内容宽 ③每个单元格右缘不越面板 ④无元素被裁切(可见完整)。
"""
import asyncio, json, os, shutil, subprocess, sys, time, urllib.request

PORT = 9396
CHROME = r"C:\Program Files\Google\Chrome\Application\chrome.exe"
BASE = 'http://127.0.0.1:8100'

MOCK = r'''
<div id="probeHost" style="width:1000px;padding:0 24px">
  <div class="wk-view" id="pv">
    <table class="wk-tbl"><tr>
      <th data-fld="cat" style="width:7%">类别</th><th data-fld="board" style="width:10%">板块</th>
      <th data-fld="item" style="width:14%">事项</th><th data-fld="progress">每周进展</th>
      <th data-fld="link" style="width:16%">事项链接</th><th data-fld="src" style="width:9%">来源</th></tr>
      <tr><td>综合工作事项</td><td>综合工作事项</td>
        <td>向总会专项汇报18-19周的工作以及后续安排统筹协调专项工作开展计划</td>
        <td>「向总会专项汇报18-19周的工作」本周进展：开展核对与整理，结果已与相关同事确认，进展正常。下周计划：完成剩余核对项并输出汇总报告，同步与业务部门确认口径与时间安排，确保按期交付，风险可控，无需额外协调资源。</td>
        <td><span class="wk-chip wk-linkchip"><span class="wk-lname" style="font-size:11px">向总会专项汇报18-19周的工作以及后续跟进安排事项名称特别长的情况也要完整收纳</span></span>
            <span class="wk-chip wk-linkchip"><span class="wk-lname" style="font-size:11px">第二个链接事项名称也很长测试换行收纳能力</span></span>
            <span class="wk-chip wk-linkchip"><span class="wk-lname" style="font-size:11px">ThirdVeryLongEnglishItemNameWithoutAnySpaceShouldAlsoBreak</span></span></td>
        <td><span class="wk-badge">庄文婷</span></td></tr>
      <tr><td>费用工作事项</td><td>费用工作事项</td><td>2027年度费用预算编制启动</td>
        <td>「2027年度费用预算编制启动」本周计划：下发预算编制模板与填报口径，明确各部门提交时限。</td>
        <td><span class="wk-chip wk-linkchip"><span class="wk-lname" style="font-size:11px">2027年度费用预算编制启动</span></span></td>
        <td><span class="wk-badge">黄玉梅</span><span class="wk-badge">柳琴琴</span></td></tr>
    </table>
    <div style="margin-top:8px"><b>审核留痕：</b><div class="wk-hint">2026-12-02 13:40 · 部门文书 · 审核通过（内容完整）</div></div>
  </div>
</div>
'''

JS = r'''
(() => {
  document.body.innerHTML = MOCK_HTML;
  const host = document.getElementById('probeHost');
  const pv = document.getElementById('pv');
  const tbl = pv.querySelector('table');
  const pr = pv.getBoundingClientRect();
  const res = {
    panelScroll: pv.scrollWidth + 'x' + pv.scrollWidth,
    noHScroll: pv.scrollWidth <= pv.clientWidth + 1,
    noVClipOK: true,
    tableW: Math.round(tbl.getBoundingClientRect().width),
    panelInnerW: Math.round(pr.width - 24),
    tableFits: tbl.getBoundingClientRect().width <= pr.width - 24 + 1,
    cells: []
  };
  let worst = 0, clipped = [];
  pv.querySelectorAll('td,th').forEach(c => {
    const r = c.getBoundingClientRect();
    const over = Math.round(r.right - (pr.right - 12));
    res.cells.push(c.textContent.slice(0, 6) + ':' + Math.round(r.width) + 'px,over=' + over);
    if (over > worst) worst = over;
    if (r.left < pr.left - 1) clipped.push(c.textContent.slice(0, 6) + '@left');
    // 完整展示：单元格内容高度必须被完整渲染（无 scrollHeight 超出 clientHeight 的裁切）
    if (c.scrollHeight > c.clientHeight + 2 && getComputedStyle(c).overflow !== 'visible') clipped.push(c.textContent.slice(0, 6) + '@clip');
  });
  pv.querySelectorAll('.wk-chip .wk-lname').forEach(s => {
    const r = s.getBoundingClientRect();
    if (r.right > pr.right - 13) clipped.push('chip:' + s.textContent.slice(0, 8));
  });
  res.worstRightOver = worst;
  res.clipped = clipped;
  res.fullVisible = worst <= 0 && clipped.length === 0;
  return res;
})()
'''


async def main():
    profile = os.path.join(os.environ.get('TEMP', '.'), 'cdp_pv%d' % PORT)
    shutil.rmtree(profile, ignore_errors=True)
    subprocess.Popen([CHROME, '--headless=new', '--disable-gpu', '--no-first-run',
                      '--remote-debugging-port=%d' % PORT, '--user-data-dir=' + profile,
                      '--no-proxy-server', 'about:blank'],
                     stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    for _ in range(60):
        try:
            with urllib.request.urlopen('http://127.0.0.1:%d/json/version' % PORT, timeout=2) as r:
                json.loads(r.read()); break
        except Exception:
            time.sleep(0.5)
    import websockets
    targets = json.loads(urllib.request.urlopen('http://127.0.0.1:%d/json' % PORT, timeout=5).read())
    ws = [t['webSocketDebuggerUrl'] for t in targets if t.get('type') == 'page'][0]
    try:
        async with websockets.connect(ws, max_size=30 * 1024 * 1024) as ws_:
            i = 0

            async def send(m, p=None):
                nonlocal i
                i += 1
                await ws_.send(json.dumps({'id': i, 'method': m, 'params': p or {}}))
                while True:
                    msg = json.loads(await ws_.recv())
                    if msg.get('id') == i:
                        return msg.get('result', {})

            await send('Page.enable')
            await send('Emulation.setDeviceMetricsOverride',
                       {'width': 1440, 'height': 900, 'deviceScaleFactor': 1, 'mobile': False})
            await send('Page.navigate', {'url': BASE + '/'})
            await asyncio.sleep(3)
            # 登录页不含周报 CSS——从真实 index.html 提取全部 <style> 注入，保证测的是生产样式
            import re as _re
            html = urllib.request.urlopen(BASE + '/', timeout=10).read().decode('utf-8')
            css = '\n'.join(_re.findall(r'<style>([\s\S]*?)</style>', html))
            await send('Runtime.evaluate', {'expression': 'document.head.insertAdjacentHTML("beforeend","<style>"+' + json.dumps(css) + '+"</style>")'})
            pre = await send('Runtime.evaluate', {
                'expression': "(()=>{const s=[...document.querySelectorAll('style')].map(x=>x.textContent).join('');return {hasCSS:s.includes('.wk-view{'),url:location.href}})()",
                'returnByValue': True})
            print('加载校验:', pre.get('result', {}).get('value'))
            r = await send('Runtime.evaluate', {'expression': JS.replace('MOCK_HTML', json.dumps(MOCK)), 'returnByValue': True})
            v = r.get('result', {}).get('value', {})
            print(json.dumps(v, ensure_ascii=False, indent=1))
            ok = v.get('noHScroll') and v.get('tableFits') and v.get('fullVisible')
            print('RESULT:', 'PASS 零滚动+零溢出+完整展示' if ok else 'FAIL')
            shot = await send('Page.captureScreenshot', {'format': 'png'})
            import base64
            out = os.path.join(os.path.dirname(os.path.abspath(__file__)), '.shots', 'wkview_probe.png')
            os.makedirs(os.path.dirname(out), exist_ok=True)
            with open(out, 'wb') as f:
                f.write(base64.b64decode(shot['data']))
            print('shot:', out)
            return 0 if ok else 1
    finally:
        subprocess.run(['taskkill', '/F', '/IM', 'chrome.exe', '/FI', 'WINDOWTITLE eq *'], capture_output=True) if False else None

if __name__ == '__main__':
    sys.exit(asyncio.run(main()))
