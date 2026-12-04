# -*- coding: utf-8 -*-
"""T-267i120 探针：架构管理按权限默认展开/折叠。

用户要求（2026-12-04）：进入架构管理后，无对应架构权限的节点默认**折叠**，有权限则**展开**。

断言：
  ① 超管型（in_my_scope 全 false，但 can_manage_node=true）→ **不折叠**（关键回归点）
  ② 完全无权限（四个能力位全 false）→ 节点全部折叠
  ③ 部分权限（某部门 in_my_scope=true）→ 只展开该链路，其余折叠
  ④ 仅 can_config_bind=true 也视为有权限（不折叠）
  ⑤ 仅 can_add_child=true 也视为有权限（不折叠）
"""
import asyncio, json, os, re, shutil, subprocess, time, urllib.request

PORT = 9459
CHROME = r"C:\Program Files\Google\Chrome\Application\chrome.exe"
BASE = 'http://127.0.0.1:8100'
OPS = os.path.dirname(os.path.abspath(__file__))

JS = r'''
(()=>{
  var out=[];
  function ok(c,m,d){out.push({ok:!!c,msg:m,detail:d===undefined?null:d});}
  try{
    if(typeof ME==='undefined'||!ME) ME={username:'probe',display_name:'探针',is_super:true};

    function mk(flags){
      /* flags: {id:[in_scope,manage,add,bind]} */
      var arr=[];
      Object.keys(flags).forEach(function(id){
        var f=flags[id];
        arr.push({id:+id,parent_id:id>1?1:0,name:'N'+id,node_type:id===1?'center':'group',
          in_my_scope:!!f[0],can_manage_node:!!f[1],can_add_child:!!f[2],can_config_bind:!!f[3]});
      });
      return arr;
    }

    /* ① 超管：in_my_scope 全 false，但 can_manage_node=true → 一个都不折 */
    window.ORG_FLAT=mk({1:[0,1,1,1],2:[0,1,1,1],3:[0,1,1,1]});
    window.WG_COLLAPSED=new Set();
    applyOrgDefaultFold();
    ok(WG_COLLAPSED.size===0,'① 超管（in_my_scope=false 但可管理）→ 全部展开、不折叠',
       {collapsed:Array.from(WG_COLLAPSED)});

    /* ② 完全无权限 → 全折叠 */
    window.ORG_FLAT=mk({1:[0,0,0,0],2:[0,0,0,0],3:[0,0,0,0]});
    window.WG_COLLAPSED=new Set();
    applyOrgDefaultFold();
    ok(WG_COLLAPSED.size===2 && !WG_COLLAPSED.has(1),
       '② 四个能力位全 false → 只有非根节点折叠（顶层中心始终展开）',
       {n:WG_COLLAPSED.size,collapsed:Array.from(WG_COLLAPSED)});

    /* ③ 部分权限：只有 2 号（某部门）有管辖 */
    window.ORG_FLAT=mk({1:[0,0,0,0],2:[1,0,0,0],3:[0,0,0,0]});
    window.WG_COLLAPSED=new Set();
    applyOrgDefaultFold();
    ok(!WG_COLLAPSED.has(2),'③ 有管辖权限的节点 → 展开',{collapsed:Array.from(WG_COLLAPSED)});
    ok(WG_COLLAPSED.has(3),'③b 无权限的兄弟节点 → 折叠',{collapsed:Array.from(WG_COLLAPSED)});
    ok(WG_COLLAPSED.size===1 && WG_COLLAPSED.has(3),
       '③c 只有无权限的兄弟节点被折叠（根节点不折）',{n:WG_COLLAPSED.size});

    /* ④ 仅 can_config_bind */
    window.ORG_FLAT=mk({1:[0,0,0,0],2:[0,0,0,1]});
    window.WG_COLLAPSED=new Set();
    applyOrgDefaultFold();
    ok(!WG_COLLAPSED.has(2),'④ 仅 can_config_bind=true → 视为有权限、展开',{collapsed:Array.from(WG_COLLAPSED)});

    /* ⑤ 仅 can_add_child */
    window.ORG_FLAT=mk({1:[0,0,0,0],2:[0,0,1,0]});
    window.WG_COLLAPSED=new Set();
    applyOrgDefaultFold();
    ok(!WG_COLLAPSED.has(2),'⑤ 仅 can_add_child=true → 视为有权限、展开',{collapsed:Array.from(WG_COLLAPSED)});

    /* ⑥ 重复调用是幂等的（不会累积脏状态） */
    window.ORG_FLAT=mk({1:[0,0,0,0],2:[1,0,0,0]});
    window.WG_COLLAPSED=new Set([99]);
    applyOrgDefaultFold();
    applyOrgDefaultFold();
    ok(!WG_COLLAPSED.has(99),'⑥ 重复调用幂等（脏 id 被清空）',
       {collapsed:Array.from(WG_COLLAPSED)});

    /* ⑦ 真实场景（wwn：部门长，仅核算部有权限）——
       期望：根展开、核算部及下属 5 组展开、其余 4 个部门折叠 */
    window.ORG_FLAT=[
      {id:1,parent_id:0,node_type:'center',name:'财务中心',in_my_scope:false,can_manage_node:false,can_add_child:false,can_config_bind:false},
      {id:2,parent_id:1,node_type:'dept',name:'管理部',in_my_scope:false,can_manage_node:false,can_add_child:false,can_config_bind:false},
      {id:3,parent_id:1,node_type:'dept',name:'总账部',in_my_scope:false,can_manage_node:false,can_add_child:false,can_config_bind:false},
      {id:4,parent_id:1,node_type:'dept',name:'核算部',in_my_scope:true,can_manage_node:false,can_add_child:true,can_config_bind:true},
      {id:41,parent_id:4,node_type:'group',name:'费用组',in_my_scope:true,can_manage_node:false,can_add_child:true,can_config_bind:true},
      {id:42,parent_id:4,node_type:'group',name:'收入组',in_my_scope:true,can_manage_node:false,can_add_child:true,can_config_bind:true},
      {id:5,parent_id:1,node_type:'dept',name:'资金部',in_my_scope:false,can_manage_node:false,can_add_child:false,can_config_bind:false},
      {id:6,parent_id:1,node_type:'dept',name:'商务部',in_my_scope:false,can_manage_node:false,can_add_child:false,can_config_bind:false}
    ];
    window.WG_COLLAPSED=new Set();
    applyOrgDefaultFold();
    var col=Array.from(WG_COLLAPSED).sort(function(a,b){return a-b;});
    ok(!WG_COLLAPSED.has(1),'⑦ 顶层「财务中心」不折叠（否则整棵树只剩一行）',{collapsed:col});
    ok(!WG_COLLAPSED.has(4)&&!WG_COLLAPSED.has(41)&&!WG_COLLAPSED.has(42),
       '⑦b 有权限的核算部及其小组 → 展开',{collapsed:col});
    ok(WG_COLLAPSED.has(2)&&WG_COLLAPSED.has(3)&&WG_COLLAPSED.has(5)&&WG_COLLAPSED.has(6),
       '⑦c 无权限的其余 4 个部门 → 折叠',{collapsed:col});
    ok(col.join(',')==='2,3,5,6','⑦d 折叠集合恰为 2,3,5,6',col);

    /* ⑧ 真实场景（lsy：组长，仅「成本组」有权限，其部门「核算部」无权限）——
       期望：核算部**因下级有权限而展开**、成本组展开、其他部门折叠 */
    window.ORG_FLAT=[
      {id:1,parent_id:0,node_type:'center',name:'财务中心',in_my_scope:false,can_manage_node:false,can_add_child:false,can_config_bind:false},
      {id:2,parent_id:1,node_type:'dept',name:'管理部',in_my_scope:false,can_manage_node:false,can_add_child:false,can_config_bind:false},
      {id:4,parent_id:1,node_type:'dept',name:'核算部',in_my_scope:false,can_manage_node:false,can_add_child:false,can_config_bind:false},
      {id:7,parent_id:4,node_type:'group',name:'收入组',in_my_scope:false,can_manage_node:false,can_add_child:false,can_config_bind:false},
      {id:8,parent_id:4,node_type:'group',name:'成本组',in_my_scope:true,can_manage_node:false,can_add_child:true,can_config_bind:true},
      {id:5,parent_id:1,node_type:'dept',name:'资金部',in_my_scope:false,can_manage_node:false,can_add_child:false,can_config_bind:false}
    ];
    window.WG_COLLAPSED=new Set();
    applyOrgDefaultFold();
    var col8=Array.from(WG_COLLAPSED).sort(function(a,b){return a-b;});
    ok(!WG_COLLAPSED.has(4),'⑧ 组长只有小组权限 → 其**上级部门「核算部」自动展开**',{collapsed:col8});
    ok(!WG_COLLAPSED.has(8),'⑧b 自己负责的「成本组」展开',{collapsed:col8});
    ok(!WG_COLLAPSED.has(1),'⑧c 顶层「财务中心」仍展开',{collapsed:col8});
    ok(WG_COLLAPSED.has(2)&&WG_COLLAPSED.has(5)&&WG_COLLAPSED.has(7),
       '⑧d 无权限的部门与兄弟小组折叠',{collapsed:col8});
    ok(col8.join(',')==='2,5,7','⑧e 折叠集合恰为 2,5,7',col8);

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
    tmp = os.path.join(OPS, '.shots', 'probe_i120.html')
    os.makedirs(os.path.join(OPS, '.shots'), exist_ok=True)
    open(tmp, 'w', encoding='utf-8').write(page)

    profile = os.path.join(os.environ.get('TEMP', '.'), 'cdp_i120_%d' % PORT)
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
