# -*- coding: utf-8 -*-
"""T-267i123 探针：点行只预览、按【编辑】才进入编辑。

用户要求（2026-12-04）：点击行本身仅预览，不进入编辑；只有点编辑按钮才进入编辑。

断言：
  ① 点行（selectOrgNode）→ 标题「预览：xxx」、保存/取消按钮隐藏、容器带 org-preview 只读态
  ② 点行后 WG_EDIT_ID=0（非编辑态，保存逻辑不会误触发）
  ③ 长按【编辑】→ 标题「编辑：xxx」、保存按钮出现、只读态 class 被移除、WG_EDIT_ID=该节点
  ④ 预览态下输入框被 pointer-events 禁用（CSS 生效）
"""
import asyncio, json, os, re, shutil, subprocess, time, urllib.request

PORT = 9461
CHROME = r"C:\Program Files\Google\Chrome\Application\chrome.exe"
BASE = 'http://127.0.0.1:8100'
OPS = os.path.dirname(os.path.abspath(__file__))

JS = r'''
(()=>{
  var out=[];
  function ok(c,m,d){out.push({ok:!!c,msg:m,detail:d===undefined?null:d});}
  try{
    if(typeof ME==='undefined'||!ME) ME={username:'probe',display_name:'探针',is_super:true};

    /* DOM 兜底：缺失的 id 自动补 div */
    (function(){
      var orig=document.getElementById.bind(document);
      document.getElementById=function(id){
        var e=orig(id);
        if(!e){e=document.createElement('div');e.id=id;document.body.appendChild(e);}
        return e;
      };
    })();

    /* stub 掉与节点信息无关的重活 */
    window.renderOrgRoles=function(){};
    window.paintOrgSelection=function(){};
    window.rebuildWgParentOptions=function(){};
    window.renderBoardChecks=function(){};
    window.nodeBoardScope=function(){return [];};
    window.parentBoardLimit=function(){return null;};
    window.acquireEditLock=function(){return Promise.resolve(true);};
    window.releaseEditLock=function(){};
    window.toast=function(){};

    window.ORG_TYPE_NAMES={center:'中心',dept:'部门',group:'常规小组',special:'专项'};
    window.ORG_FLAT=[{id:8,parent_id:4,node_type:'group',name:'成本组',wg_boards:'B1',
                      can_config_bind:true,in_my_scope:true}];
    window.ORG_SELECTED=0;window.WG_EDIT_ID=0;

    /* ① 点行 = 预览 */
    selectOrgNode(8);
    var title=document.getElementById('g_form_title').textContent;
    var box=document.getElementById('g_form_box');
    var sub=document.getElementById('g_submit_btn');
    var can=document.getElementById('g_cancel_edit');
    ok(title==='预览：成本组','① 点行标题为「预览：成本组」',title);
    ok(sub.style.display==='none','①b 预览态隐藏「保存」按钮',sub.style.display);
    ok(can.style.display==='none','①c 预览态隐藏「取消编辑」按钮',can.style.display);
    ok(box.classList.contains('org-preview'),'①d 配置区进入只读态（org-preview）',box.className);

    /* ② 非编辑态 */
    ok(WG_EDIT_ID===0,'② 点行后 WG_EDIT_ID=0（不会误触发保存）',{editId:WG_EDIT_ID});
    ok(ORG_SELECTED===8,'②b 节点仍被选中（高亮/预览对象正确）',{sel:ORG_SELECTED});

    /* ③ 只读态 CSS 生效（输入框不可交互） */
    var nm=document.getElementById('g_new_name');
    var pe=getComputedStyle(nm).pointerEvents;
    ok(pe==='none','③ 预览态下输入框不可交互（pointer-events:none）',{pointerEvents:pe});

    /* ④ 长按【编辑】→ 进入编辑 */
    editWg(8);
    var t2=document.getElementById('g_form_title').textContent;
    ok(t2==='编辑：成本组','④ 进入编辑后标题为「编辑：成本组」',t2);
    ok(sub.style.display==='','④b 编辑态显示「保存」按钮',sub.style.display);
    ok(can.style.display==='','④c 编辑态显示「取消编辑」',can.style.display);
    ok(!box.classList.contains('org-preview'),'④d 只读态 class 已移除',box.className);
    ok(WG_EDIT_ID===8,'④e WG_EDIT_ID 指向该节点（可保存）',{editId:WG_EDIT_ID});
    var pe2=getComputedStyle(nm).pointerEvents;
    ok(pe2!=='none','④f 编辑态输入框恢复可交互',{pointerEvents:pe2});

    return out;
  }catch(e){ok(false,'探针异常',String(e&&e.stack||e));return out;}
})()
'''


async def main():
    html = urllib.request.urlopen(BASE + '/', timeout=15).read().decode('utf-8')
    styles = '\n'.join(re.findall(r'<style>([\s\S]*?)</style>', html))
    scripts = '\n'.join(re.findall(r'<script>([\s\S]*?)</script>', html))
    page = ('<!DOCTYPE html><html><head><meta charset="utf-8"><style>' + styles + '</style></head><body>'
            '<div id="g_form_box"><input id="g_new_name"><button id="g_submit_btn"></button>'
            '<span id="g_cancel_edit"></span><span id="g_form_title"></span></div>'
            + '<script>' + scripts + '</script><script>' + JS + '</script></body></html>')
    tmp = os.path.join(OPS, '.shots', 'probe_i123.html')
    os.makedirs(os.path.join(OPS, '.shots'), exist_ok=True)
    open(tmp, 'w', encoding='utf-8').write(page)

    profile = os.path.join(os.environ.get('TEMP', '.'), 'cdp_i123_%d' % PORT)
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
        await send('Emulation.setDeviceMetricsOverride', {'width': 1600, 'height': 1000,
                                                          'deviceScaleFactor': 1, 'mobile': False})
        await send('Page.navigate', {'url': 'file:///' + os.path.abspath(tmp).replace('\\', '/')})
        await asyncio.sleep(2.5)
        r = await send('Runtime.evaluate', {'expression': 'JSON.stringify(' + JS + ')', 'returnByValue': True})
        raw_v = r.get('result', {}).get('value')
        if raw_v is None:
            print('PROBE ERROR:', json.dumps(r, ensure_ascii=False)[:600])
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
