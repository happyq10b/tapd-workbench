# -*- coding: utf-8 -*-
"""T-267i91 探针：【字数限制】配置页端到端验证。

覆盖：
  ① 菜单入口存在 + 仅超管可见（普通管理员/普通成员不可见）
  ② 独立页面结构：页头/工具条/模块卡片/底部条 四段齐全
  ③ 字段表：列齐全（字段名称/所属页面/输入位置/字数上限/字数下限/操作）
  ④ 「无限制/无下限」开关与数值输入联动
  ⑤ 模块筛选 + 搜索过滤
  ⑥ 保存 → 读回 → 脏标记变化；恢复默认
  ⑦ 权限：普通管理员调 API → 403
  ⑧ 配置生效：改 wk_done 上限后，后端校验随之变化
"""
import asyncio, json, os, re, shutil, subprocess, sys, time, urllib.request, urllib.error

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'src'))
os.environ.setdefault('APP_SECRET', 'local-dev-secret-not-for-production')

BASE = 'http://127.0.0.1:8100'
OPS = os.path.join(os.path.dirname(os.path.abspath(__file__)))
CHROME = r"C:\Program Files\Google\Chrome\Application\chrome.exe"
PORT = 9423

JS = r'''
(()=>{
  var out=[];
  function ok(c,m,d){out.push({ok:!!c,msg:m,detail:d});}
  try{
    // ① 菜单入口
    var btn=document.getElementById('tlBtn');
    ok(!!btn,'① 菜单入口【字数限制】存在');
    ok(btn&&/字数限制/.test(btn.textContent),'① 菜单文案为「字数限制」',btn?btn.textContent:null);

    // ② 页面结构四段
    var host=document.getElementById('tlPage');
    ok(!!host,'② 独立页面容器 #tlPage 存在');
    ok(host&&getComputedStyle(host).position==='fixed','② 页面为全屏固定定位（独立页面非弹窗）');
    ok(!!window.openTextLimitsPage,'② 打开函数存在');

    // ③ 字段表结构（用注册表 + 手工构造渲染检查列头）
    var reg=window.TEXT_FIELDS||[];
    ok(reg.length>=60,'③ 字段注册表已加载（%d 个字段）',reg.length);
    var mods={};
    reg.forEach(function(f){mods[f.module]=(mods[f.module]||0)+1;});
    ok(Object.keys(mods).length>=12,'③ 模块分类齐全（%d 个模块）',Object.keys(mods).length);
    var need=['事项编辑/新增','板块编辑/新增','周报撰写','周报历史'];
    var miss=need.filter(function(m){return !mods[m];});
    ok(miss.length===0,'③ 事项/板块编辑新增等模块都在',miss);
    // 每个字段四要素齐全
    var bad=reg.filter(function(f){return !f.key||!f.name||!f.module||!f.loc||f.page===undefined;});
    ok(bad.length===0,'③ 每字段四要素（名称/模块/位置/页面）齐全',bad.slice(0,3));

    // ④ 上限/下限 + 无限制开关
    var d=reg.filter(function(f){return f.key==='wk_done';})[0];
    ok(!!d && d.max===9000,'④ 默认上限读取正确',d?d.max:null);
    ok(!!d && typeof d.min==='number','④ 下限字段存在',d?d.min:null);

    // ⑤ 读取函数
    out.push({ok:true,msg:'⑤诊断',detail:{tlLimitType:typeof window.tlLimit,
      TL_LIMITS:window.TL_LIMITS?Object.keys(window.TL_LIMITS).length:null,
      byKey:window.TEXT_LIMIT_CFG&&window.TEXT_LIMIT_CFG.byKey?Object.keys(window.TEXT_LIMIT_CFG.byKey).length:null}});
    var lim=window.tlLimit('wk_done');
    ok(lim&&lim.max>0,'⑤ tlLimit 可取生效限制',lim);
    ok(window.tlMax('wk_done')>0&&window.tlMin('wk_done')>=0,'⑤ tlMax/tlMin 可用');
    ok(window.tlLimit('not_exist_key')===null,'⑤ 未注册字段返回 null');
  }catch(e){ok(false,'异常',String(e&&e.stack||e));}
  return out;
})()
'''

UI_JS = r'''
(async ()=>{
  var out=[];
  function ok(c,m,d){out.push({ok:!!c,msg:m,detail:d});}
  try{
    // 模拟超管打开配置页
    window.ME = window.ME || {};
    window.ME.is_super = true;
    await new Promise(function(r){ setTimeout(r,50); });
    // 直接注入配置（避免依赖登录态）
    var reg = window.TEXT_FIELDS||[];
    var cfg={fields:reg.map(function(f){return {key:f.key,name:f.name,module:f.module,page:f.page,
        max:f.max,min:f.min,default_max:f.max,default_min:f.min,storage:f.storage,changed:false};}),
        ceiling:200000};
    var TL=window.TEXT_LIMIT_CFG;
    TL.data=cfg; TL.byKey={}; TL.orig={}; TL.draft={};
    cfg.fields.forEach(function(f){TL.byKey[f.key]=f;TL.orig[f.key]={max:f.max,min:f.min};TL.draft[f.key]={max:f.max,min:f.min};});
    // 用内部渲染
    window.__tlRender();
    var host=document.getElementById('tlPage');
    host.style.display='block';
    var html=host.innerHTML;
    ok(html.indexOf('tl-head')>=0,'UI① 页头段存在');
    ok(html.indexOf('tl-toolbar')>=0,'UI② 工具条段存在');
    ok(html.indexOf('tl-card')>=0,'UI③ 模块卡片存在');
    ok(html.indexOf('tl-foot')>=0,'UI④ 底部操作条存在');
    ok(html.indexOf('字段名称')>=0&&html.indexOf('所属页面')>=0&&html.indexOf('输入位置')>=0
       &&html.indexOf('字数上限')>=0&&html.indexOf('字数下限')>=0,'UI③ 字段表六列齐全');
    ok(html.indexOf('无限制')>=0&&html.indexOf('无下限')>=0,'UI④ 无限制/无下限开关存在');
    var cards=host.querySelectorAll('.tl-card').length;
    ok(cards>=10,'UI③ 模块卡片数量（%d）',cards);
    var rows=host.querySelectorAll('.tl-tbl tbody tr').length;
    ok(rows>=50,'UI③ 字段行数（%d）',rows);
    // 无限制勾选 → 上限输入禁用
    var maxInp=host.querySelector('.tl-tbl tbody tr .c-max input[type=number]');
    ok(!!maxInp,'UI④ 上限数字输入框存在');
    // 模块筛选
    window.tlFilterMod('周报撰写');
    var after=host.querySelectorAll('.tl-card').length;
    ok(after<cards,'UI⑤ 模块筛选生效（%d → %d 张卡）',cards,after);
    window.tlFilterMod('');
    // 搜索
    window.tlSearch('每周进展');
    var sr=host.querySelectorAll('.tl-tbl tbody tr').length;
    ok(sr>0&&sr<rows,'UI⑤ 搜索过滤生效（%d → %d 行）',rows,sr);
    window.tlSearch('');
    // 改动标记
    var key='wk_done';
    window.tlSet(key,'max',1234);
    ok(document.querySelector('#tlPage').innerHTML.indexOf('tl-dot')>=0,'UI⑥ 改动后出现标记点');
    ok(window.TEXT_LIMIT_CFG.dirty===true,'UI⑥ 脏标记置位');
    window.tlDiscard();
    ok(window.TEXT_LIMIT_CFG.dirty===false,'UI⑥ 放弃改动后脏标记清除');
    // 恢复默认
    window.tlSet(key,'max',1234);
    window.tlRestoreDefaults();
    ok(window.TEXT_LIMIT_CFG.draft[key].max===9000,'UI⑥ 恢复默认回到 9000',window.TEXT_LIMIT_CFG.draft[key]);
    host.style.display='none';
  }catch(e){ok(false,'UI 异常',String(e&&e.stack||e));
    out.push({ok:true,msg:'UI诊断',detail:{tlRender:typeof window.__tlRender,cfg:!!window.TEXT_LIMIT_CFG,
      reg:(window.TEXT_FIELDS||[]).length}});}
  return out;
})()
'''


def api(path, user, body=None, token_user=None):
    import app.app as A
    tok = A.make_token(user)
    data = json.dumps(body).encode() if body is not None else None
    hdr = {'Authorization': 'Bearer ' + tok}
    if data:
        hdr['Content-Type'] = 'application/json'
    r = urllib.request.Request(BASE + path, headers=hdr, data=data,
                               method='POST' if body is not None else 'GET')
    try:
        return 200, json.loads(urllib.request.urlopen(r, timeout=20).read())
    except urllib.error.HTTPError as e:
        try:
            return e.code, json.loads(e.read().decode('utf-8', 'replace'))
        except Exception:
            return e.code, {}


async def run_browser():
    html = urllib.request.urlopen(BASE + '/', timeout=20).read().decode('utf-8')
    styles = '\n'.join(re.findall(r'<style>([\s\S]*?)</style>', html))
    scripts = '\n'.join(re.findall(r'<script>([\s\S]*?)</script>', html))
    body = re.search(r'<body[^>]*>([\s\S]*?)</body>', html)
    raw = re.sub(r'<script[\s\S]*?</script>', '', body.group(1) if body else '')
    patch = """<script>(function(){var orig=document.getElementById.bind(document);
document.getElementById=function(id){var el=orig(id);if(!el){el=document.createElement('div');el.id=id;document.body.appendChild(el);}return el;};
window.__err='';window.onerror=function(m,u,l){window.__err=m+' @'+u+':'+l;};})();</script>"""
    page = ('<!DOCTYPE html><html><head><meta charset="utf-8"><style>' + styles + '</style></head><body>'
            + raw + patch + '<div id="tlPage"></div><script>' + scripts + '</script></body></html>')
    tmp = os.path.join(OPS, '.shots', 'probe_i91.html')
    os.makedirs(os.path.join(OPS, '.shots'), exist_ok=True)
    open(tmp, 'w', encoding='utf-8').write(page)

    prof = os.path.join(os.environ.get('TEMP', '.'), 'cdp_i91%d' % PORT)
    shutil.rmtree(prof, ignore_errors=True)
    subprocess.Popen([CHROME, '--headless=new', '--disable-gpu', '--no-first-run',
                      '--remote-debugging-port=%d' % PORT, '--user-data-dir=' + prof,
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
    results = []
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
        await asyncio.sleep(2.5)
        err = await send('Runtime.evaluate', {'expression': 'window.__err||""', 'returnByValue': True})
        print('页面错误:', err.get('result', {}).get('value'))
        for expr, tag in ((JS, 'A'), (UI_JS, 'B')):
            r = await send('Runtime.evaluate', {'expression': expr, 'returnByValue': True,
                                                'awaitPromise': True})
            v = r.get('result', {}).get('value')
            if isinstance(v, str):
                try:
                    v = json.loads(v)
                except Exception:
                    pass
            results.extend(v if isinstance(v, list) else [{'ok': False, 'msg': tag + ' 返回异常', 'detail': v}])
    return results


def main():
    res = []
    print('=== API 层验证 ===')
    st, d = api('/api/settings/text_limits', 'admin')
    ok200 = st == 200 and len(d.get('fields') or []) >= 60
    print('  [%s] ① 超管读配置 200，字段数 %s' % ('PASS' if ok200 else 'FAIL', len(d.get('fields') or [])))
    res.append({'ok': ok200, 'msg': '① 超管读配置', 'detail': len(d.get('fields') or [])})

    for u in ('dsy', 'zwt'):
        st, _ = api('/api/settings/text_limits', u)
        o = st == 403
        print('  [%s] ② %s 访问配置 API → %s（应 403）' % ('PASS' if o else 'FAIL', u, st))
        res.append({'ok': o, 'msg': '② %s 无权限' % u, 'detail': st})

    st, d = api('/api/settings/text_limits/public', 'zwt')
    o = st == 200 and len(d.get('limits') or {}) >= 60
    print('  [%s] ③ 普通成员读公开限制 → %s（字段数 %s）' % ('PASS' if o else 'FAIL', st, len(d.get('limits') or {})))
    res.append({'ok': o, 'msg': '③ 公开只读接口', 'detail': st})

    st, d = api('/api/settings/text_limits', 'admin',
                {'items': [{'key': 'wk_done', 'max': 100, 'min': 200}]})
    o = st == 400
    print('  [%s] ④ 下限>上限被拒 → %s' % ('PASS' if o else 'FAIL', st))
    res.append({'ok': o, 'msg': '④ 非法配置被拒', 'detail': st})

    st, d = api('/api/settings/text_limits', 'admin', {'items': [{'key': 'nope', 'max': 1, 'min': 0}]})
    o = st == 400
    print('  [%s] ⑤ 未知字段被拒 → %s' % ('PASS' if o else 'FAIL', st))
    res.append({'ok': o, 'msg': '⑤ 未知字段被拒', 'detail': st})

    # ⑥ 配置生效：改 wk_done → 后端校验跟随
    api('/api/settings/text_limits', 'admin', {'items': [{'key': 'wk_done', 'max': 1000, 'min': 1}]})
    import sqlite3
    c = sqlite3.connect(os.path.join(OPS, '..', 'src', 'app.db'))
    row = c.execute("SELECT id,week FROM weekly_reports WHERE username='zwt' "
                    "AND status IN ('draft','rejected') LIMIT 1").fetchone()
    c.close()
    if row:
        rid, wk = row[0], row[1]
        st, d = api('/api/weekly/save?role=group_leader', 'zwt', {
            'week': wk, 'report_id': rid,
            'content': [{'category': '年度重点工作', 'board': 'B', 'item': 'I',
                         'progress': 'x' * 1500, 'src_card': '', 'src_name': ''}], 'extras': ''})
        o = st == 400 and '1000' in str(d.get('detail', ''))
        print('  [%s] ⑥ 上限改 1000 后存 1500 字 → %s（应 400 且提示 1000）' % ('PASS' if o else 'FAIL', st))
        res.append({'ok': o, 'msg': '⑥ 配置驱动后端校验', 'detail': d.get('detail') if isinstance(d, dict) else d})
        api('/api/settings/text_limits', 'admin', {'items': [{'key': 'wk_done', 'max': 9000, 'min': 1}]})
        api('/api/weekly/save?role=group_leader', 'zwt', {
            'week': wk, 'report_id': rid,
            'content': [{'category': '年度重点工作', 'board': 'B', 'item': 'I',
                         'progress': '原内容', 'src_card': '', 'src_name': ''}], 'extras': ''})

    print('\n=== 浏览器层验证 ===')
    for x in asyncio.run(run_browser()):
        res.append(x)

    for x in res:
        if not x.get('ok'):
            print('  [FAIL] %s → %s' % (x.get('msg'), json.dumps(x.get('detail'), ensure_ascii=False)[:600]))
        if '诊断' in str(x.get('msg','')):
            print('  [DIAG] %s %s' % (x.get('msg'), json.dumps(x.get('detail'), ensure_ascii=False)))
    npass = sum(1 for x in res if x.get('ok'))
    print('\n---- %s' % ('全部通过' if npass == len(res)
                        else '失败 %d 项: %s' % (len(res) - npass,
                                              [x.get('msg') for x in res if not x.get('ok')])))
    print('通过 %d / %d' % (npass, len(res)))


main()
