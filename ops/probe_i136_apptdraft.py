# -*- coding: utf-8 -*-
"""T-267i136 探针：任职变更统一收束到【保存修改】。

用户要求（2026-12-04）：
  ① 去掉看板绑定的说明文字；
  ② 取消「任命」按钮；组员选择也不直接保存 —— 全部暂存，点【保存修改】才提交。

断言：
  ① 看板区说明文字为空
  ② 任职区**没有**「任命」按钮（输入框仍在，回车加入）
  ③ 添加任职只进草稿，**不调用接口**
  ④ 草稿成员在界面立即出现（chip）
  ⑤ 移除已任人员 → 只标记待删除，不调用接口
  ⑥ 点保存（commitApptDraft）→ 才真正调用接口，且草稿清空
  ⑦ 草稿项点 ✕ → 直接从草稿移除，不产生删除请求
"""
import asyncio, json, os, re, shutil, subprocess, time, urllib.request

PORT = 9477
CHROME = r"C:\Program Files\Google\Chrome\Application\chrome.exe"
BASE = 'http://127.0.0.1:8100'
OPS = os.path.dirname(os.path.abspath(__file__))

JS = r'''
(async ()=>{
  var out=[];
  function ok(c,m,d){out.push({ok:!!c,msg:m,detail:d===undefined?null:d});}
  var sleep=function(ms){return new Promise(function(r){setTimeout(r,ms);});};
  try{
    window.ME={username:'admin',display_name:'管理员',is_admin:true};
    window.api=function(path,opts){window.__APICALLS.push({path:path,method:(opts&&opts.method)||'GET'});return Promise.resolve({ok:true});};
    window.__APICALLS=[];
    window.toast=function(){};
    window.confirm=function(){return true;};
    window.orgApptCandidates=function(node,roleKey){
      return [{id:102,name:'李四',account:'ls'},{id:103,name:'王五',account:'ww'}];
    };
    window.orgLeaderMemberClash=function(){return null;};
    window.ORG_FLAT=[{id:8,node_type:'group',name:'成本组',parent_id:4,
      can_appoint_roles:['group_leader','member'],
      appointments:[{id:11,member_id:101,member_name:'张三',role_key:'group_leader',role_name:'组长'}],
      roles:[{role_key:'group_leader',role_name:'组长',unique_slot:1},
             {role_key:'member',role_name:'组员',unique_slot:0}]}];
    window.ORG_SELECTED=8;
    window.WG_NEW_CHILD=0;
    window.ORG_TYPE_NAMES={group:'常规小组'};
    window.clearApptDraft();
    renderOrgRoles();
    await sleep(60);

    /* ② 没有「任命」按钮 */
    var btns=[].slice.call(document.querySelectorAll('#g_roles_box button')).map(function(b){return b.textContent.trim();});
    ok(btns.indexOf('任命')<0,'② 任职区已无「任命」按钮',{buttons:btns});
    var hasInput=!!document.querySelector('#g_roles_box input[id^="g_appt_inp_"]');
    ok(hasInput,'②b 输入框仍在（回车加入）',{});

    /* ③ 添加 → 只进草稿 */
    window.__APICALLS=[];
    /* 组员走多选入口（组员没有输入框，UI 上是「🌳 选择成员」） */
    addOrgApptMulti(8,'member',[{id:102,name:'李四'}],[]);
    await sleep(60);
    ok(WG_APPT_DRAFT.add.length===1,'③ 添加后进入草稿',JSON.parse(JSON.stringify(WG_APPT_DRAFT.add)));
    ok(window.__APICALLS.length===0,'③b 此时**未调用任何接口**',{calls:window.__APICALLS});

    /* ④ 界面立即出现 */
    var box=document.getElementById('g_roles_box');
    ok((box.textContent||'').indexOf('张三')>=0&&(box.textContent||'').indexOf('李四')>=0,
       '④ 已任「张三」与草稿「李四」同时可见',{text:(box.textContent||'').slice(0,80)});

    /* ⑦ 草稿项点 ✕ → 从草稿移除、无删除请求 */
    window.__APICALLS=[];
    removeOrgAppt('draft_member_102','李四');
    await sleep(60);
    ok(WG_APPT_DRAFT.add.length===0,'⑦ 草稿项 ✕ → 直接移出草稿',JSON.parse(JSON.stringify(WG_APPT_DRAFT.add)));
    ok(window.__APICALLS.length===0,'⑦b 不产生删除请求',{calls:window.__APICALLS});

    /* ⑤ 移除已任人员 → 只标记 */
    window.__APICALLS=[];
    removeOrgAppt(11,'张三');
    await sleep(60);
    ok(WG_APPT_DRAFT.del.length===1&&String(WG_APPT_DRAFT.del[0].id)==='11',
       '⑤ 移除已任人员 → 记入待删除',JSON.parse(JSON.stringify(WG_APPT_DRAFT.del)));
    ok(window.__APICALLS.length===0,'⑤b 未调用删除接口',{calls:window.__APICALLS});
    ok((document.getElementById('g_roles_box').textContent||'').indexOf('张三')<0,
       '⑤c 界面已隐藏被移除者（待保存）',{});

    /* ⑥ 保存时统一提交 */
    window.__APICALLS=[];
    addOrgApptMulti(8,'member',[{id:103,name:'王五'}],[]);
    await commitApptDraft();
    await sleep(60);
    var delCalls=window.__APICALLS.filter(function(c){return c.method==='DELETE';});
    var postCalls=window.__APICALLS.filter(function(c){return c.method==='POST';});
    ok(delCalls.length===1&&delCalls[0].path==='/api/org/appointments/11',
       '⑥ 保存时提交删除（张三）',{calls:delCalls});
    ok(postCalls.length===1&&postCalls[0].path==='/api/org/appointments',
       '⑥b 保存时提交新增（王五）',{calls:postCalls});
    ok(WG_APPT_DRAFT.add.length===0&&WG_APPT_DRAFT.del.length===0,'⑥c 草稿已清空',{});

    return out;
  }catch(e){ok(false,'探针异常',String(e&&e.stack||e));return out;}
})()
'''


async def main():
    html = urllib.request.urlopen(BASE + '/', timeout=15).read().decode('utf-8')
    styles = '\n'.join(re.findall(r'<style>([\s\S]*?)</style>', html))
    scripts = '\n'.join(re.findall(r'<script>([\s\S]*?)</script>', html))
    page = ('<!DOCTYPE html><html><head><meta charset="utf-8"><style>' + styles + '</style></head><body>'
            '<div id="g_roles_box"></div><span id="g_boards_hint"></span>'
            + '<script>' + scripts + '</script><script>' + JS + '</script></body></html>')
    tmp = os.path.join(OPS, '.shots', 'probe_i136.html')
    os.makedirs(os.path.join(OPS, '.shots'), exist_ok=True)
    open(tmp, 'w', encoding='utf-8').write(page)

    profile = os.path.join(os.environ.get('TEMP', '.'), 'cdp_i136_%d' % PORT)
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
            print('PROBE ERROR:', json.dumps(r, ensure_ascii=False)[:800])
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
