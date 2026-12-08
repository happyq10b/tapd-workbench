"""T-267i228 UI 探针（只读，不改业务数据）

用户口径（2026-12-08）：
1) 组员页面列表新增【去向】列（末列）——展示该事项流转到的下一处理人（不同组长）；
   其他角色（含组长「查看内容」）不出现该列。
2) 组员视角流程条「组长」不显示人名。
3) 部门文书 / 中心文书在【合并】右侧有【排序】：按勾选顺序、仅在类别内部重排，
   合并体视为一条不拆分。

断言：
  ① 组员页有 th[data-fld=dest]（文本「去向」）且为最后一列；行内 .wk-destcol 数=行数
  ② 跨组组员（hfc 44 周）去向出现两个不同组长（柯培琳 / 苏春景）
  ③ 组员流程条第 2 环节不出现组长姓名（仅「组长」）
  ④ 组长页无去向列；组长的下级「查看内容」也无去向列
  ⑤ 排序：文书视角下按勾选先后重排类别内部；合并体保持一条、正文不拆分
"""
import asyncio
import json
import os
import shutil
import subprocess
import sys
import time
import urllib.request

PORT = 10698
BASE = 'http://127.0.0.1:8100'
CHROME = r"C:\Program Files\Google\Chrome\Application\chrome.exe"
WEEK = '2026年第44周'
sys.path.insert(0, 'src')
os.environ.setdefault('APP_SECRET', 'local-dev-secret-not-for-production')
from app.app import make_token  # noqa: E402

PROFILE = os.path.join(os.environ.get('TEMP', '.'), 'cdp_i228_%d' % PORT)

JS_MEMBER = r"""
(async () => {
  var sleep=function(ms){return new Promise(function(r){setTimeout(r,ms);});};
  await sleep(1500); switchPage('weekly'); await sleep(2800);
  var out={};
  /* 用 hfc 44 周「统筹2」分片回填编辑器（submitted → 只读，但列照常渲染） */
  var p=await api('/api/weekly/parts?week='+encodeURIComponent('2026年第44周')+'&level=1');
  out.partCount=(p.parts||[]).length;
  if(!p.parts||!p.parts.length)return JSON.stringify(out);
  _wkEditDraftGo(p.parts[0].id);
  await sleep(3600);
  var ths=[].slice.call(document.querySelectorAll('#wkRows table[data-wkcat] tr:first-child th'));
  out.thTexts=ths.map(function(t){return (t.textContent||'').trim();});
  var last=ths.length?ths[ths.length-1]:null;
  var second=ths.length>1?ths[ths.length-2]:null;
  out.destBeforeDel=!!(second&&second.getAttribute('data-fld')==='dest'&&last&&last.getAttribute('data-fld')==='del');
  out.destBadges=[].slice.call(document.querySelectorAll('#wkRows td.wk-destcol .wk-badge')).map(function(b){return (b.textContent||'').trim();});
  out.srcBadges=[].slice.call(document.querySelectorAll('#wkRows td .wk-src-list .wk-badge')).length;
  out.destThCount=document.querySelectorAll('#wkRows th[data-fld=dest]').length;
  out.rowCount=document.querySelectorAll('#wkRows tr:not(:first-child)').length;
  out.destTdCount=document.querySelectorAll('#wkRows td.wk-destcol').length;
  out.destTexts=[].slice.call(document.querySelectorAll('#wkRows td.wk-destcol')).map(function(t){return (t.textContent||'').trim();});
  /* 流程条第 2 环节 */
  var steps=[].slice.call(document.querySelectorAll('#wkTopFlow .wx-step'));
  out.steps=steps.map(function(s){return (s.textContent||'').replace(/\s+/g,'');});
  out.roleKey=(WK.info&&WK.info.ctx)?WK.info.ctx.role_key:'';
  /* ②b 纯组员（无组长岗位）流程条：第 2 环节只显示「组长」，不出现姓名；
        非组员视角仍显示审核人姓名（范围不外溢） */
  var _fb=function(ctx){
    var d=document.createElement('div');
    d.innerHTML=wkFlowBar({ctx:ctx,flow:{steps:[],can_edit:false}});
    return [].slice.call(d.querySelectorAll('.wx-step')).map(function(x){return (x.textContent||'').replace(/\s+/g,'');});
  };
  out.pureMemberSteps=_fb({role_key:'member',level:1,node_id:9,node_name:'费用组',
    reviewer:{name:'柯培琳',role_key:'group_leader'},
    my_roles:[{role_key:'member',level:1,node_id:9,node_name:'费用组',pick:'member'}]});
  /* 无看板组长被剔除后：组员的链不经过组长 → 该环节整段不渲染（序号顺延） */
  out.noLeaderSteps=_fb({role_key:'member',level:1,node_id:9,node_name:'预算组',
    reviewer:{name:'柯培琳',role_key:'dept_clerk'},
    my_roles:[{role_key:'member',level:1,node_id:9,node_name:'预算组',pick:'member'}]});
  out.clerkSteps=_fb({role_key:'group_leader',level:2,node_id:9,node_name:'费用组',
    reviewer:{name:'庄文婷',role_key:'dept_clerk'},
    my_roles:[{role_key:'group_leader',level:2,node_id:9,node_name:'费用组',pick:'group_leader@9'}]});
  /* ⑥ 去向跟随事项链接：未选链接 → 「—」；选链接后显示该链接的下一处理人 */
  wkAddRow('年度重点工作'); await sleep(300);
  var tds=[].slice.call(document.querySelectorAll('#wkRows td.wk-destcol'));
  out.emptyDest=tds.length?(tds[tds.length-1].textContent||'').trim():null;
  WK._cardIdx=WK._cardIdx||{};
  WK._cardIdx['1162069799000068969']={card_name:'月度经营分析',board_name:'经营分析工作',owner:'贺凡成',dest:'柯培琳'};
  WK.rows[WK.rows.length-1].src_card='1162069799000068969';
  wkRefreshRows(); await sleep(300);
  var tds2=[].slice.call(document.querySelectorAll('#wkRows td.wk-destcol'));
  out.linkedDest=tds2.length?(tds2[tds2.length-1].textContent||'').trim():null;
  /* ⑤ 排序：临时切到文书口径 + 合成数据（不落库） */
  var _origRk=WK.info.ctx.role_key;
  WK.info.ctx.role_key='dept_clerk';
  WK.rows=[
    {category:'年度重点工作',board:'A1',item:'',progress:'1. 甲\n2. 乙',src_card:'x1',_grp:'mg'},
    {category:'年度重点工作',board:'B',item:'',progress:'丙',src_card:'x2'},
    {category:'年度重点工作',board:'C',item:'',progress:'丁',src_card:'x3'},
    {category:'日常重点工作',board:'D',item:'',progress:'戊',src_card:'x4'},
    {category:'日常重点工作',board:'E',item:'',progress:'己',src_card:'x5'}
  ];
  WK.pickAll=1; WK.pickSel=[WK.rows[2],WK.rows[0],WK.rows[4]];
  wkSortRows('年度重点工作');
  out.sortedYear=WK.rows.filter(function(r){return r.category==='年度重点工作';}).map(function(r){return r.board;});
  out.sortedDaily=WK.rows.filter(function(r){return r.category==='日常重点工作';}).map(function(r){return r.board;});
  var mg=WK.rows.filter(function(r){return r._grp==='mg';})[0];
  out.mgIntact=!!(mg&&mg.progress==='1. 甲\n2. 乙'&&mg._grp==='mg');
  out.catOrder=WK.rows.map(function(r){return r.category+':'+r.board;});
  /* 排序按钮可见性：文书有、组长无 */
  WK.pickAll=1;
  WK.info.ctx.role_key='dept_clerk'; wkRefreshRows(); await sleep(300);
  var btns=[].slice.call(document.querySelectorAll('.wk-catbtns button')).map(function(b){return b.textContent.trim();});
  out.catBtns=btns;
  WK.info.ctx.role_key='group_leader'; wkRefreshRows(); await sleep(300);
  var btns2=[].slice.call(document.querySelectorAll('.wk-catbtns button')).map(function(b){return b.textContent.trim();});
  out.catBtnsLeader=btns2;
  WK.info.ctx.role_key=_origRk;
  return JSON.stringify(out);
})()
"""

JS_LEADER = r"""
(async () => {
  var sleep=function(ms){return new Promise(function(r){setTimeout(r,ms);});};
  await sleep(1500);
  /* 上一页 beforeunload 会写入 wkTmpDraft → 进周报页会弹「恢复临时保存」挡住装载，先清掉 */
  try{localStorage.removeItem('wkTmpDraft');}catch(e){}
  var _mk=document.querySelector('.wx-dialog-mask'); if(_mk)_mk.remove();
  switchPage('weekly'); await sleep(6500);
  var out={};
  /* kpl 兼组员/组长：默认锚最低岗位（组员）→ 显式切到组长视角 */
  var rl=((WK.info&&WK.info.ctx&&WK.info.ctx.my_roles)||[]).filter(function(r){return r.role_key==='group_leader';})[0];
  out.myRoles=(WK.info&&WK.info.ctx)?(WK.info.ctx.my_roles||[]).map(function(r){return r.role_key+'@'+r.node_id;}):null;
  out.curPage=(typeof CUR_PAGE!=='undefined')?CUR_PAGE:'';
  out.wkNull=(WK.info===null||WK.info===undefined);
  if(rl){WK.role=rl.pick||'group_leader';wkLoadPage();await sleep(5500);}
  out.roleKey=(WK.info&&WK.info.ctx)?WK.info.ctx.role_key:'';
  out.destThCount=document.querySelectorAll('#wkRows th[data-fld=dest]').length;
  out.destTdCount=document.querySelectorAll('#wkRows td.wk-destcol').length;
  out.thTexts=[].slice.call(document.querySelectorAll('#wkRows table[data-wkcat] tr:first-child th')).map(function(t){return (t.textContent||'').trim();});
  /* 组长的「查看内容」：历史页展开下级周报 */
  document.getElementById('wktHis').click(); await sleep(2500);
  WK_H.yearSel={'2026':true};
  Object.keys(WK_H.sel||{}).forEach(function(k){delete WK_H.sel[k];});
  WK_H.sel['2026年第44周']=true;
  wkHistRender(); await sleep(1200);
  var btn=[].slice.call(document.querySelectorAll('#histBody button')).filter(function(b){var t=b.textContent.trim();return t==='查看内容'||t==='审核';})[0];
  out.hasViewBtn=!!btn;
  if(btn){btn.click();await sleep(2500);}
  var vt=document.querySelector('#histBody .wk-view');
  out.viewHasDest=vt?((vt.textContent||'').indexOf('去向')>=0):null;
  out.viewThs=vt?[].slice.call(vt.querySelectorAll('th')).map(function(t){return (t.textContent||'').trim();}):[];
  return JSON.stringify(out);
})()
"""


async def run_page(ws_send, token, js):
    await ws_send('Network.setCookie', {'name': 'tk', 'value': token, 'domain': '127.0.0.1',
                                        'path': '/', 'httpOnly': False, 'sameSite': 'Lax'})
    await ws_send('Page.navigate', {'url': BASE + '/?v=%d' % int(time.time() * 1000)})
    await asyncio.sleep(6)
    # 等脚本就绪（SPA 主脚本加载完 switchPage 才存在）
    for _ in range(20):
        r0 = await ws_send('Runtime.evaluate', {'expression': "typeof switchPage",
                                               'returnByValue': True})
        if (r0.get('result') or {}).get('value') == 'function':
            break
        await asyncio.sleep(1)
    else:
        r1 = await ws_send('Runtime.evaluate', {'expression': "location.href+' | '+document.title",
                                               'returnByValue': True})
        print('页面未就绪:', (r1.get('result') or {}).get('value'))
    r = await ws_send('Runtime.evaluate', {'expression': js, 'returnByValue': True,
                                          'awaitPromise': True})
    if r.get('exceptionDetails'):
        print('JS ERROR:', json.dumps(r['exceptionDetails'], ensure_ascii=False)[:600])
    return json.loads((r.get('result') or {}).get('value') or '{}')


async def main():
    import websockets

    fails = 0
    total = [0]

    def ok(cond, label, extra=None):
        nonlocal fails
        total[0] += 1
        print(('PASS ' if cond else 'FAIL ') + label
              + ((' | ' + json.dumps(extra, ensure_ascii=False)) if extra is not None else ''))
        if not cond:
            fails += 1

    shutil.rmtree(PROFILE, ignore_errors=True)
    proc = subprocess.Popen(
        [CHROME, '--headless=new', '--disable-gpu', '--no-first-run',
         '--remote-debugging-port=%d' % PORT, '--user-data-dir=' + PROFILE,
         '--no-proxy-server', '--window-size=1440,980', 'about:blank'],
        stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    try:
        for _ in range(60):
            try:
                urllib.request.urlopen('http://127.0.0.1:%d/json/version' % PORT, timeout=2)
                break
            except Exception:
                time.sleep(0.5)
        targets = json.loads(urllib.request.urlopen('http://127.0.0.1:%d/json' % PORT, timeout=5).read())
        ws_url = [x['webSocketDebuggerUrl'] for x in targets if x.get('type') == 'page'][0]
        async with websockets.connect(ws_url, max_size=40 * 1024 * 1024) as ws:
            seq = 0

            async def send(method, params=None):
                nonlocal seq
                seq += 1
                await ws.send(json.dumps({'id': seq, 'method': method, 'params': params or {}}))
                while True:
                    msg = json.loads(await ws.recv())
                    if msg.get('id') == seq:
                        return msg.get('result', {})

            await send('Page.enable'); await send('Runtime.enable'); await send('Network.enable')
            await send('Emulation.setDeviceMetricsOverride',
                       {'width': 1440, 'height': 980, 'deviceScaleFactor': 1, 'mobile': False})
            await send('Network.setCacheDisabled', {'cacheDisabled': True})

            d = await run_page(send, make_token('hfc'), JS_MEMBER)
            if not d:
                ok(False, '组员页探针无返回')
            else:
                ok(d.get('roleKey') == 'member', '组员视角加载', d.get('roleKey'))
                ok(d.get('destBeforeDel') and d.get('destThCount', 0) >= 1,
                   '① 组员页【去向】在来源之后、删除之前', d.get('thTexts'))
                ok(len(d.get('destBadges') or []) >= 2,
                   '①c 去向列与来源同款徽标样式', d.get('destBadges'))
                ok(d.get('destTdCount') == d.get('rowCount') and d.get('rowCount', 0) > 0,
                   '①b 每行都有去向单元格', {'td': d.get('destTdCount'), 'rows': d.get('rowCount')})
                ok(len(set(d.get('destTexts') or [])) >= 2,
                   '② 跨组组员出现不同组长', d.get('destTexts'))
                steps = d.get('steps') or []
                ok(len(steps) >= 2 and ('组长' in steps[1]) and ('柯培琳' not in steps[1]),
                   '③ 组员流程条「组长」不显示人名', steps)
                ok((d.get('pureMemberSteps') or ['', ''])[1] == '2组长',
                   '③b 纯组员流程条第2环节=组长（无姓名）', d.get('pureMemberSteps'))
                ok('庄文婷' in ''.join(d.get('clerkSteps') or []),
                   '③c 非组员视角仍显示审核人姓名', d.get('clerkSteps'))
                ok(d.get('noLeaderSteps') == ['1我·组员', '2柯培琳（部门文书）', '3部门长', '4中心文书'],
                   '③d 链不经过组长时该节点不渲染', d.get('noLeaderSteps'))
                ok(d.get('emptyDest') == '—', '⑥ 未选事项链接时去向=「—」', d.get('emptyDest'))
                ok('柯培琳' in (d.get('linkedDest') or ''), '⑥b 选链接后去向跟随链接', d.get('linkedDest'))
                ok(d.get('sortedYear') == ['C', 'A1', 'B'], '⑤ 类别内按勾选顺序重排', d.get('sortedYear'))
                ok(d.get('sortedDaily') == ['D', 'E'], '⑤b 其他类别不受影响', d.get('sortedDaily'))
                ok(bool(d.get('mgIntact')), '⑤c 合并体保持一条且正文不拆分', d.get('mgIntact'))
                _bt = d.get('catBtns') or []
                ok(bool(_bt) and set(_bt) == {'合并', '排序'} and len(_bt) % 2 == 0,
                   '⑤d 文书类别按钮=合并+排序', _bt)
                ok('排序' not in (d.get('catBtnsLeader') or []),
                   '⑤e 组长无【排序】按钮', d.get('catBtnsLeader'))

            d2 = await run_page(send, make_token('kpl'), JS_LEADER)
            if not d2:
                ok(False, '组长页探针无返回')
            else:
                ok(d2.get('roleKey') == 'group_leader', '组长视角加载',
                   {'role': d2.get('roleKey'), 'roles': d2.get('myRoles'), 'cur': d2.get('curPage'), 'null': d2.get('wkNull')})
                ok(d2.get('destThCount') == 0 and d2.get('destTdCount') == 0,
                   '④ 组长页无【去向】列', d2.get('thTexts'))
                ok(d2.get('viewHasDest') is False,
                   '④b 组长「查看内容」无【去向】列', d2.get('viewThs'))
    finally:
        try:
            subprocess.run(['taskkill', '/PID', str(proc.pid), '/F'],
                           stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        except Exception:
            pass
        time.sleep(0.4)
        shutil.rmtree(PROFILE, ignore_errors=True)
    print('---- 汇总: PASS %d / FAIL %d' % (total[0] - fails, fails))
    return fails


if __name__ == '__main__':
    sys.exit(1 if asyncio.run(main()) else 0)
