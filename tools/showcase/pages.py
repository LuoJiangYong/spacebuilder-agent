"""Build the full static workbench, then optionally preview on loopback. No native input or upload."""
import argparse
import functools
import hashlib
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
import json
from pathlib import Path
import re
import shutil
import subprocess

from preview import ROOT, SITE, PROJECT, build as readme, validate

HERE=Path(__file__).resolve().parent
ASSETS=ROOT/'skills/spacebuilder-agent/assets'
UI=ASSETS/'workbench'
MODULES='review quality library recheck furniture opening compare preview versions merge space object-view example'.split()
VENDOR=('LICENSE','build/three.module.js','build/three.core.js','examples/jsm/controls/OrbitControls.js',
        'examples/jsm/loaders/GLTFLoader.js','examples/jsm/utils/BufferGeometryUtils.js')


def replace(text, old, new):
    if text.count(old)!=1:
        raise ValueError('Workbench source changed. Review static binding for '+old[:60])
    return text.replace(old,new)


def bind(name, text):
    # Keep product files unmodified. Scope the static transport to these imported modules.
    if 'fetch(' in text:
        text="import { requestPage as fetch } from './offline.js';\n"+text
    if name=='review':
        text="import { mountPages } from './show.js';\nimport { recording } from './offline.js';\n"+text
        text=replace(text,'const editor = await furnitureEditor(data, current);',"""const demoRows=data.rows.map(r=>({...r,sha:r.model,displayOnly:true}));
const editor = await furnitureEditor({...data,rows:demoRows}, current);""")
        text=replace(text,'const sections = [',"""mountPages({data, node, button, show, modal, select, sync, byID,
  state:()=>state, viewer:()=>viewer, compare, inspect, directory, persist});
const sections = [
  ['演示案例','guide native studio shots travel exampleLink'], """.rstrip())
        text=replace(text,"location.assign(entry+'/')","recording ? location.assign(entry+'/') : document.getElementById(entry==='stills'?'studio':'movie').click()")
        text=replace(text,"'底版来源一致 · '","'演示快照 · '")
        text=replace(text,'查看原始图纸','查看示意底图').replace('CAD 候选底图','合成平面图').replace('完整 CAD 底图','完整示意底图')
        text=text.replace('原生副本采样','演示几何').replace('仅为副本几何采样','合成采样示意')
    elif name=='library':
        text=replace(text,"const a = node('a', label);","if (!url || !url.startsWith('https://')) continue;\n          const a = node('a', label);")
        text=text.replace('仅保存本项目判断','仅记录本页演练判断')
    elif name=='quality':
        text=text.replace('只写本档跟进。','只在本页演练跟进。').replace('复测只核对封存凭据。','模拟复测不会改变交接记录。')
    elif name=='example':
        text="import { recording } from './offline.js';\n"+text
        text=replace(text,"window.open('show/', '_blank', 'noopener')","location.assign(recording.gallery+'/')")
        text=text.replace('需要修改时，请从本地启动菜单另存编辑，保存退出后核对工作编号。','可回看独立工作副本已核过的参数差异。此处不能修改原生工程。')
        text=replace(text,"history.replaceState(null,'',location.pathname+(base?'':'#base'));",
                     "history.replaceState(null,'',location.pathname+(base?'?view=merged':''));")
    elif name=='preview':
        text="import { feedbackDraft } from './show.js';\n"+text
        text=replace(text,'entry.hidden = readonly;', 'entry.hidden = false;')
        text=replace(text,'entry.hidden = true;', 'entry.hidden = false;')
        text=text.replace('已核对独立包与原生凭据。','展示模型已加载。可切换版本和反馈视角。').replace(' · 有包',' · 演示')
        text=text.replace('仅回看已保存的独立包。整屋定位回到底版，修改请另开原预览工程。','此处回放改色记录。返回整屋后可在试摆中试改。')
        text=replace(text,"feedback(item.current ? state.draft : null);","""feedback(item.current ? state.draft : null);
      feedbackDraft(dlg,item,view,()=>colour('current'));""")
    elif name=='object-view':
        # Procedural, diffuse-only study meshes have no texture maps. Keep the content digest check.
        text=replace(text,"if (!surface?.map || !surface.roughnessMap || surface.color.getHexString() !== item.tint.slice(1)) {",
                     "if (!surface || !item.model || (item.object && (!surface.map || !surface.roughnessMap || surface.color.getHexString() !== item.tint.slice(1)))) {")
        text=replace(text,"surface.color.set(value);","if(item.object) surface.color.set(value); else object.traverse(o=>{if(o.isMesh) o.material.color.copy(o.userData.base).multiply(new T.Color(value));});")
        text=replace(text,"surface = mesh.material;","surface = mesh.material;\n    mesh.userData.base=surface.color.clone();")
    elif name=='space':
        text=replace(text,'Boolean(originals[key])','Boolean(originals[key] || item.synthetic)')
        # Display derivatives retain the measured error, while original comparison files keep the strict check.
        text=replace(text,'(originals[key] ? 0.0001 : 0.01)',
                     '(item.displayOnly ? Math.min(.01, Math.max(.0001,item.display_error_m+.000001)) : originals[key] ? .0001 : .01)')
        text=replace(text,'mat.color.set(tint);',"""mat.userData.base ??= mat.color.clone();
      if (mat.map) mat.color.set(tint);
      else mat.color.copy(mat.userData.base).multiply(new T.Color(tint));""")
    elif name=='furniture':
        text=replace(text,'if (changed) Object.assign(item, {bounds:changed.bounds, placement:changed.placement});',
                     'if (changed) item.bounds=original.get(changed.source).bounds;')
        text=replace(text,'Object.assign(item, {normalization:src.normalization, fit:src.fit});',
                     'Object.assign(item, {normalization:src.normalization, fit:src.fit, placement:src.placement});')
        text=replace(text,'ready = true;',"""for (const [key,r] of Object.entries(state.changes)) {
        viewer.pose(key,placement(original.get(key), r.values),r.values.tint);
      }
      ready = true;""")
        text=replace(text,"'模型试摆'","'家具调整与试摆'")
        text=text.replace('应用到新副本','应用到演示版').replace('应用后重开验证','应用只保留在本页').replace('应用后重测支撑','真实应用需重测支撑')
        text=text.replace("' 个支撑点 · 采用待核'","' 个实测点 · 仅演示'")
    elif name=='opening':
        text=replace(text,"'已独立重开，'+state.current.rays+' 组洞口及接缝射线通过。回退后可另试方案。'",
                     "'演示方案已应用，可回退再试。未进行原生检测。'")
        text=text.replace('重开实测','演示结果').replace('另存试改版','应用到演示版')
    elif name=='merge':
        text=text.replace('原生副本已重开','网页合版演练').replace('选版与空间预检通过。保存时还会检查原生手改、支撑和保护范围。','演示选版可组合。原生冲突、支撑与净空未验证。')
        text=text.replace('预检会核对共同摆放范围。','演练检查选版和重复实例。')
    elif name=='versions':
        text=text.replace('交接清单与当前文件一致','案例快照 · 交接记录').replace('已核对','已载入')
        text=text.replace('这里核对来源、版本与文件。制作决定和现场条件请分别确认。','演练只在本页生效。制作决定和现场条件请分别确认。')
    elif name=='compare':
        text=replace(text,'entry = { ...row, model };',"""entry = { ...row, model };
    if (furniture && item.synthetic) entry.demoTint = (proposed ? item : item.left)?.values?.tint;""")
        text=replace(text,"if (bad.flat().length || disposed)", """layers.forEach((layer,i)=>{
      const r=layer.rows[0];
      if(r?.demoTint) views[i].pose(r.id,r.placement,r.demoTint);
    });
    if (bad.flat().length || disposed)""")
    elif name=='recheck':
        text=text.replace('原生副本已重开 · 单人自审 · 待用户采用','局部复验 · 仅看模型差异')
    return text.replace('来源一致','演示快照').replace('正在核对工程、另存并重开。大工程可能需要几分钟，请保持本地服务运行。','更新演示版本…')


def shell(site):
    html=(UI/'review.html').read_text('utf8')
    html=replace(html,'<header>',"""<header>
 <select id="case" aria-label="切换演示案例">
  <option value="home">合成整屋</option>
  <option value="daylight">日光客厅</option>
 </select>""")
    html=replace(html,'<div class="grow"></div>',"""<div class="grow"></div>
 <button id="guide" aria-haspopup="dialog">操作导览</button>""")
    html=replace(html,'<button id="quality"',"""<button id="exampleLink" hidden>合版与手改</button>
 <button id="native">Blender 面板</button>
 <button id="studio">试色与成图</button>
 <button id="shots" hidden>整屋机位</button>
 <button id="travel" hidden>跨空间漫游</button>
 <button id="movie" hidden>原版短片</button>
 <button id="quality" """.rstrip())
    html=html.replace("base-uri 'none'", "frame-src 'self'; media-src 'self'; base-uri 'none'")
    html=replace(html,'</head>','<link rel="stylesheet" href="show.css">\n</head>')
    html=html.replace('CAD 底图','示意底图').replace('重新核对所有来源','刷新演示记录')
    html=replace(html,'<script type="module" src="review.js"></script>',
                 '<script type="module" src="start.js"></script>')
    (site/'index.html').write_text(html,encoding='utf8')
    for name in re.findall(r'href="([\w-]+\.css)"',html):
        shutil.copyfile((HERE if name=='show.css' else UI)/name,site/name)
    for name in MODULES:
        src=(ASSETS/'delivery' if name=='object-view' else UI)/(name+'.js')
        (site/src.name).write_text(bind(name,src.read_text('utf8')), encoding='utf8')
    for name in ('offline.js','start.js','show.js'):
        shutil.copyfile(HERE/name,site/name)
    for name in VENDOR:
        target=site/'vendor'/name
        target.parent.mkdir(parents=True,exist_ok=True)
        shutil.copyfile(ASSETS/'instance-editor/vendor'/name,target)


def check_meshes(meshes):
    from apartment import ITEMS, LABELS, metadata
    allowed={*LABELS,'cart2'} | {item[0] for room in ITEMS.values() for item in room}
    found={p.name for p in meshes.iterdir()}
    expected={'items.json'}|{key+suffix for key in allowed for suffix in ('.glb','0.webp')}
    expected.update(key+'1.webp' for key in ('cart','cart2','basin'))
    if expected!=found or any(p.resolve()!=p.absolute() or not p.is_file() for p in meshes.iterdir()):
        raise ValueError('Invalid synthetic inventory')
    manifest=json.loads((meshes/'items.json').read_bytes())
    if set(manifest)!=allowed:
        raise ValueError('Unexpected asset key')
    for key in allowed:
        raw=(meshes/(key+'.glb')).read_bytes()
        metadata(raw)
        if hashlib.sha256(raw).hexdigest()!=manifest[key]['sha']:
            raise ValueError('Changed mesh')
    for name in expected:
        if name.endswith('.webp'):
            data=(meshes/name).read_bytes()
            if data[:4]!=b'RIFF' or data[8:12]!=b'WEBP' or any(k in data for k in (b'EXIF',b'XMP ')):
                raise ValueError('Unexpected image')
    return allowed


def build(output, meshes):
    from apartment import assemble
    from scenarios import scenarios
    validate(SITE)
    allowed=check_meshes(meshes)
    readme(output,workbench=True)
    site=output/PROJECT
    # Keep README links valid under the Pages project prefix.
    for name in ('daylight.gif','daylight.webp'):
        shutil.copyfile(ROOT/'docs/media'/name,output/name)
    page=output/'index.html'
    html=page.read_text('utf8')
    html=re.sub(r'(\.\./)+docs/media/(daylight\.\w+)',r'\2',html)
    page.write_text(html,encoding='utf8')
    shell(site)
    media=site/'media'
    media.mkdir()
    runtime=json.loads((ASSETS/'release.json').read_bytes())
    lock=json.loads((ASSETS/'blender-lock.json').read_bytes())
    runtime['blender']={k:lock[k] for k in ('version','build')}
    runtime['panel']=hashlib.sha256((ASSETS.parent/'scripts/control_panel.py').read_bytes()).hexdigest()
    for scene in ('home','daylight'):
        data=assemble(meshes,media,scene=='home')
        for row in data['rows']:
            row['references']=[row['asset']+'0.webp']
        for item in data.get('library',{}).get('items',[]):
            item['image']=item['key']+'0.webp'
        book=scenarios(data,meshes,scene=='home')
        book['runtime']={k:runtime[k] for k in ('blender','panel','version')}
        (site/(scene+'.json')).write_text(json.dumps(book,ensure_ascii=False,separators=(',',':')),encoding='utf8')
    for key in allowed:
        for i in range(2 if key in ('cart','cart2','basin') else 1):
            name=key+str(i)+'.webp'
            shutil.copyfile(meshes/name,media/name)
    for name in ('daylight','home'):
        data=json.loads((site/(name+'.json')).read_bytes())
        if 'recording' in data or not all(r.get('synthetic') for r in data['data']['rows']):
            raise ValueError('Non-synthetic records')
    if sum(f.stat().st_size for f in site.rglob('*') if f.is_file())>14*1024**2:
        raise ValueError('Full workbench exceeds 14 MiB')
    print(site/'index.html')


class Static(SimpleHTTPRequestHandler):
    def list_directory(self,path):
        self.send_error(404)

    def send_head(self):
        if self.headers.get('Host')!='127.0.0.1:'+str(self.server.server_port):
            return self.send_error(400)
        path=Path(self.translate_path(self.path))
        if path.is_dir():
            path=path/'index.html'
        if path.resolve()!=path.absolute() or not path.is_relative_to(self.directory):
            return self.send_error(404)
        return super().send_head()

    def copyfile(self, source, outputfile):
        try:
            super().copyfile(source,outputfile)
        except ConnectionError:
            self.close_connection=True

    def end_headers(self):
        self.send_header('Cache-Control','no-cache')
        self.send_header('Referrer-Policy','no-referrer')
        super().end_headers()


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output',type=Path,required=True)
    parser.add_argument('--blender',type=Path)
    parser.add_argument('--port',type=int)
    args=parser.parse_args()
    root=args.output.resolve()
    if args.blender:
        generated=root.with_name(root.name+'-source')
        subprocess.run([str(args.blender),'-b','--factory-startup','--disable-autoexec','--python-exit-code','1',
                        '--python',str(HERE/'daylight_mesh.py'),'--',str(generated)],check=True)
        build(root,generated/'meshes')
    if args.port is not None and (root/PROJECT/'home.json').is_file():
        handler=functools.partial(Static,directory=str(root))
        with ThreadingHTTPServer(('127.0.0.1',args.port),handler) as server:
            print(f'http://127.0.0.1:{server.server_port}/{PROJECT}/',flush=True)
            server.serve_forever()
