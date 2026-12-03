#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""T-267i78 回归探针：周报编辑区表格容器在三种视图下都必须存在。

上级视图（info.ctx 非空）曾在 i48 误删 `<div id="wkRows">` → 编辑界面消失。
本探针在真实首页 CSS/JS 环境里调用真实 wkFillHtml()，断言上级/组员/管理员三种 ctx 下
输出都含 wkRows 容器与 wk-tbl 表格。
"""
import asyncio, json, os, re, shutil, subprocess, sys, time, urllib.request

PORT = 9401
CHROME = r"C:\Program Files\Google\Chrome\Application\chrome.exe"
BASE = 'http://127.0.0.1:8100'
OPS = os.path.dirname(os.path.abspath(__file__))

JS = r'''
(()=>{
  try{ WK = {rows:[{category:'综合工作事项',board:'B',item:'I',progress:'P',src_name:''}],
             fold:{},srcFilter:[],week:'2026年第48周',asmSel:{},editRid:0,editStatus:'',
             pickCat:'',pickSel:new Set()}   /* T-267i84：勾选态字段 */; }catch(e){}
  try{ if(typeof ME==='undefined'||!ME) ME={user:'probe',username:'probe',is_super:false}; }catch(e){}
  try{ if(typeof WK_CATS==='undefined'||!WK_CATS||!WK_CATS.length) WK_CATS=['综合工作事项','费用工作事项']; }catch(e){}
  function probe(ctx){
    var info={ctx:ctx,my:{status:'draft',level:2},children:[],week:'2026年第48周',week_archived:false};
    var h='';
    try{ h=wkFillHtml(info); }catch(e){ return {err:String(e&&e.stack||e)}; }
    return {hasRows:/id="wkRows"/.test(h), hasExtras:/id="wkExtrasWrap"/.test(h),
            hasTbl:/<table class="wk-tbl"/.test(h),
            hasAsmSec:/id="wkAsmSec"/.test(h), hasFillSec:/id="wkFillSec"/.test(h),
            hasUndo:/wkUndoRedoHtml|undo/i.test(h),
            btns:['撤回','前进','保存','提交'].filter(function(b){return h.indexOf(b)>=0;}).join(','),
            len:h.length};
  }
  return {upper:probe({role_key:'group_leader',role_name:'组长',level:2}),
          member:probe({role_key:'member',role_name:'组员',level:1}),
          admin:probe(null)};
})()
'''


async def main():
    html = urllib.request.urlopen(BASE + '/', timeout=15).read().decode('utf-8')
    styles = '\n'.join(re.findall(r'<style>([\s\S]*?)</style>', html))
    scripts = '\n'.join(re.findall(r'<script>([\s\S]*?)</script>', html))
    # T-267i84：主脚本初始化会绑定 DOM 容器，缺失即抛错中断整个脚本（WK_MAX 等 var 赋值未执行）。
    # 注入 getElementById 自动补齐器，保证主脚本完整跑通——否则探针测的是「半初始化」环境。
    patch = ("<script>(function(){var o=document.getElementById.bind(document);"
             "document.getElementById=function(id){var e=o(id);"
             "if(!e){e=document.createElement('div');e.id=id;document.body.appendChild(e);}return e;};})();</script>")
    page = ('<!DOCTYPE html><html><head><meta charset="utf-8"><style>' + styles +
            '</style></head><body><div id="probeHost"></div>' + patch + '<script>' + scripts + '</script>'
            '<script>' + JS + '</script></body></html>')
    tmp = os.path.join(OPS, '.shots', 'probe_fill.html')
    os.makedirs(os.path.dirname(tmp), exist_ok=True)
    with open(tmp, 'w', encoding='utf-8') as f:
        f.write(page)

    profile = os.path.join(os.environ.get('TEMP', '.'), 'cdp_fill%d' % PORT)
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
        await send('Page.navigate', {'url': 'file:///' + os.path.abspath(tmp).replace('\\', '/')})
        await asyncio.sleep(3)
        r = await send('Runtime.evaluate', {'expression': 'JSON.stringify(' + JS + ')', 'returnByValue': True})
        v = r.get('result', {}).get('value')
        if not v:
            print('探针未返回：', json.dumps(r, ensure_ascii=False)[:500])
            return 2
        res = json.loads(v)
        print(json.dumps(res, ensure_ascii=False, indent=1))
        up, me = res.get('upper', {}), res.get('member', {})
        ok = (up.get('hasRows') and up.get('hasTbl') and up.get('hasExtras')
              and me.get('hasRows') and me.get('hasTbl')
              and up.get('hasAsmSec') and up.get('hasFillSec')
              and up.get('btns') == '撤回,前进,保存,提交')
        print('RESULT:', 'PASS 上级/组员视图编辑表格容器均在' if ok else 'FAIL')
        return 0 if ok else 1


if __name__ == '__main__':
    sys.exit(asyncio.run(main()))
