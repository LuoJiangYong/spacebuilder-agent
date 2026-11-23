"""Private workbench readback and decisions for sealed local preview packages."""
from datetime import datetime, timezone
from pathlib import Path
import shutil

from preview_delivery import ID, build_atlas, build_native, inventory, sha
from production_view import frame, rows, safe
from room_references import RoomReferences
from scene_edit import require, write
from workbench import digest, local, read_json


DECISIONS = {'adopted': '已采用', 'review': '需复核', 'pending': '待确认'}
STILLS = {'pending': '待诊断', 'sampled': '已有样张', 'cropped': '主体超出画幅',
          'rendered': '已出图 · 复渲待验', 'reproduced': '已出图 · 复渲像素一致'}


class Deliveries:
    def __init__(self, root, snapshot_path, snapshot, project_root, edits=None):
        self.root = Path(root).resolve()
        require(self.root.is_dir(), '需要已存在的本地交付目录')
        self.snapshot_path = Path(snapshot_path).resolve()
        self.snapshot = snapshot
        self.project_root = Path(project_root)
        self.edits = edits
        self.room_references = RoomReferences(self.root, snapshot)

    def entries(self):
        return {record['id']: (folder, record) for folder, record in inventory(self.root, self.snapshot)}

    def history(self, record):
        folder = self.root / '.decisions' / record['id']
        result = []
        for path in sorted(folder.glob('d*.json')):
            item = read_json(local(folder, path.name))
            checksum = item.pop('digest', None)
            require(checksum == digest(item) and item['delivery'] == record['digest']
                    and item['sequence'] == len(result)+1, '采用记录来源不一致')
            item['digest'] = checksum
            result.append(item)
        return result

    def adopt(self, record, status, note, expected):
        require(record['kind'] != 'atlas-chisel-input', '准备包尚无可采用的生成成果')
        require(status in DECISIONS and len(note) <= 600, '采用决定或说明超出范围')
        folder = local(self.root, '.decisions/' + record['id'])
        folder.mkdir(parents=True, exist_ok=True)
        lock = folder / '.lock'
        with lock.open('x'):
            pass
        try:
            history = self.history(record)
            latest = history[-1] if history else {}
            require(expected == latest.get('digest',''), '采用记录已变化，请刷新再记录')
            if latest.get('status') == status and latest.get('note') == note:
                return
            item = dict(sequence=len(history)+1, status=status, note=note, delivery=record['digest'],
                        actor='workbench_user', at=datetime.now(timezone.utc).isoformat())
            item['digest'] = digest(item)
            write(folder / f'd{item["sequence"]:08d}.json', item)
        finally:
            lock.unlink()

    def publish(self, folder, record):
        require(self.edits is not None and record['kind'] == 'native', '当前没有匹配的原生应用存储')
        current = self.edits.head()
        require(record['binding']['task_id'] == current['config']['task_id']
                and record['binding']['plan'] == current['plan_ref'], '不能混用其他任务或 C1 的方案')
        manifest = checked_manifest(folder, record)
        revision = current['revision']
        output = self.root / ('model-' + revision[:24])
        if output.is_dir():
            require(self.entries().get(output.name, (None, {}))[1].get('source',{}).get('version') == revision,
                    '本版本交付目录与成功源不一致')
            return
        return build_native(self.snapshot_path, self.edits, output,
                            [record['source']['version']], manifest['tour'])

    def import_atlas(self, values):
        require(ID.fullmatch(values['entry']), '交付目录名使用小写英文、数字和连字符')
        sources = {key: local(self.project_root, values[key]) for key in ('spz','glb','cameras','video') if values[key]}
        return build_atlas(self.snapshot_path, values['task'], self.root/values['entry'],
                           values['title'], values['version'], sources)

    def native_state(self):
        if self.edits is None:
            return None, False
        try:
            state = self.edits.head()
            self.edits.originals()
            return state, False
        except (ValueError, OSError):
            return None, True

    def room_reference_page(self, task_id, room_id, input_health):
        state, changed = self.native_state()
        same_task = self.edits is not None and self.edits.binding['config']['task_id'] == task_id
        return self.room_references.page(task_id, room_id, input_health, state if same_task else None,
                                         same_task and changed)

    def page(self, input_health):
        state, changed = self.native_state()
        warning = ('<p class="notice warning">原生源或已完成文件有变化，已归档成果按历史查看。</p>' if changed else '')
        entries = sorted(self.entries().values(), key=lambda entry: entry[1]['created_at'], reverse=True)
        task_rows = {row['workbench_task_id']: row for row in self.snapshot['tasks']}
        chisel_results = {}
        for folder, record in entries:
            if record['kind'] == 'atlas-chisel-result':
                try:
                    result = checked_manifest(folder, record)
                    if result['status'] == 'completed':
                        chisel_results.setdefault(result['preparation_digest'], record)
                except (OSError, ValueError, KeyError, TypeError):
                    continue
        parts = []
        for folder, record in entries:
            task = task_rows[record['binding']['task_id']]
            try:
                old = any(input_health['files'][ref]['status'] != 'unchanged' for ref in task['input_refs'])
                same_task = self.edits is not None and record['binding']['task_id']==self.edits.binding['config']['task_id']
                native_source = record['kind'] in ('native','stills','walkthrough','atlas-chisel-input',
                                                   'atlas-chisel-result','atlas-walkthrough')
                historical = old or (native_source and same_task and (
                    state is not None and record['source']['version'] != state['revision'] or bool(warning)))
                publish = (not old and not warning and state is not None and record['kind']=='native'
                           and record['binding']['task_id'] == state['config']['task_id'] and historical)
                related = chisel_results.get(record['digest'])
                if related and (related['binding'] != record['binding']
                                or related['source']['version'] != record['source']['version']):
                    related = None
                parts.append(card(folder, record, task, self.history(record), historical, publish,
                                  same_task and state is not None, related))
            except (OSError, ValueError, KeyError, TypeError) as error:
                parts.append(f'<section class="panel"><h2>{safe(record["label"])}</h2>'
                             f'<p class="notice error">{safe(error)}</p></section>')
        cli = '已发现 CLI，项目登录待单独检测' if shutil.which('worldlabs') or shutil.which('worldlabs.cmd') else '当前环境未发现 CLI'
        node = '已发现 Node.js，版本需核对' if shutil.which('node') else '当前环境未发现 Node.js'
        options = ''.join(f'<option value="{safe(key)}">{safe(task["label"])}</option>' for key, task in task_rows.items())
        setup = f"""<section class="panel"><h2>Atlas 本地导入与云端配置</h2>
<details><summary>导入已有 Atlas 文件</summary>
<p>填项目根下的相对路径。其他目录的原件可用 <code>preview_delivery.py atlas</code> 登记。</p>
<form method="post" action="./import">
<label>关联任务 <select name="task">{options}</select></label>
<label>交付目录名 <input name="entry" required maxlength="64" pattern="[a-z0-9][a-z0-9\\-]*"></label>
<label>显示名称 <input name="title" required maxlength="160"></label>
<label>来源版本 <input name="version" required maxlength="160"></label>
<label>SPZ 文件 <input name="spz"></label><label>GLB 文件 <input name="glb"></label>
<label>机位清单 <input name="cameras"></label><label>MP4 文件 <input name="video"></label>
<button>导入为本地交付包</button></form></details>
<details><summary>配置可选的 Atlas 命令行</summary><p>{node}。{cli}。</p>
<p>CLI 需要 Node.js 22+。在 Windows 命令提示符运行 <code>npm install -g @worldlabsai/cli</code>。
在自己的终端配置项目密钥 <code>worldlabs auth login</code>，再用 <code>worldlabs auth status</code> 与
<code>worldlabs tasks list</code> 检查。</p>
<a href="https://docs.atlas.worldlabs.ai/quickstart" target="_blank" rel="noopener noreferrer">Atlas 官方安装说明</a></details></section>"""
        navigation = '<p><a href="../edit/">打开实例调整并导入反馈</a></p>' if self.edits is not None else ''
        cards = ''.join(parts) or '<section class="panel"><p>该工作台还没有已登记的交付包。</p></section>'
        return frame(warning + navigation + cards + setup, '本地项目成果与采用记录', title='质量与交付', forms=True)


def checked_manifest(folder, record):
    path = local(folder, 'manifest.json')
    require(sha(path) == record['files']['manifest.json'], '交付清单已变化或缺失')
    return read_json(path)


def file_status(folder, record, ref):
    try:
        path = local(folder, ref)
        if not path.is_file():
            return '文件缺失'
        return '文件摘要一致' if sha(path) == record['files'][ref] else '文件已变化'
    except (OSError, ValueError, KeyError):
        return '不可读取'


def quality_html(record, historical):
    quality = record['quality']
    if quality is None or not quality['rounds']:
        return '<p>本交付版本待完整审稿与质量复核。</p>'
    entries = quality['rounds']
    trend = ' → '.join(str(row['total']) for row in entries if row['scope']=='full' and row['total'] is not None)
    latest = entries[-1]
    if historical:
        judgment = '历史审稿 · 当前源待复核'
    elif latest['scope'] == 'full' and latest['accepted']:
        judgment = '本版本有独立完整审稿通过记录'
    else:
        judgment = '待完整审稿或复测'
    result = f'<p>{judgment} · 完整审稿分数 {safe(trend or "待评分")}</p>'
    result += rows([('原审稿文件摘要', quality['reviewed_sha256']), ('交付副本摘要', quality['model_sha256']),
                    ('标准摘要', quality['standard_sha256'])])
    for review in entries:
        details = rows([('审稿人', review['reviewer']), ('轮次', review['id']),
                        ('范围', '完整审稿' if review['scope']=='full' else '专项复测'), ('总分', review['total'])])
        checks = ''.join(f'<li>{safe(key)} · {safe(value)}</li>' for key, value in review['checks'].items())
        scores = ''.join(f'<li>{safe(key)} · {safe(value["value"])} · {safe(value["observation"])}</li>'
                         for key, value in review['scores'].items())
        issues = ''.join(f'<li>{safe(issue["issue_id"])} · {safe(issue["state"])} · '
                         f'{safe(issue["observation"])} · {safe(issue["close_when"])}</li>' for issue in review['issues'])
        evidence = ''.join(f'<figure><img loading="lazy" src="{safe(item["preview"])}" alt="审稿机位图">'
                           f'<figcaption>{safe(ref)} · <code>{safe(item["sha256"])}</code></figcaption></figure>'
                           for ref, item in review['evidence'].items() if item['preview'].startswith('data:image/png;base64,'))
        result += (f'<details><summary>{safe(review["reviewer"])} · {safe(review["id"])}</summary>'
                   f'{details}<ul>{checks}{scores}{issues}</ul>{evidence}</details>')
    return result


def still_details(folder, record, manifest):
    stage = manifest['settings']
    checks = manifest['checks']
    recipe = manifest['recipe']
    attempts = '、'.join(manifest['failures']) or '无'
    caption = [('实际渲染环境', f"{stage['engine']} · {stage['device']} · Blender {stage['blender']}"),
               ('正式出图配方', f"{recipe['width']}×{recipe['height']} · {recipe['samples']} samples · {stage['transform']}"),
               ('原生', '几何与材质读回一致' if checks['geometry']=='matched' else '待核'),
               ('失败尝试', attempts)]
    contacts = ''.join(f'<li>{safe(row["instance_id"])} · '
                       + (f'{safe(row["kind"])} · {row["samples"]} 点 · 偏差 {row["offset"]*1000:.5f} mm'
                          if row['status']=='passed' else '待核') + '</li>'
                       for row in checks['contacts'])
    views = []
    for view in manifest['views']:
        files = {role: file_status(folder,record,image['ref']) for role,image in view['files'].items()}
        outcome = STILLS[view['status']]
        if any(check!='文件摘要一致' for check in files.values()):
            outcome = '静帧文件需复核'
        roles = {'diagnostic':'诊断图','sample':'样张','final':'正式静帧'}
        details = rows((roles[role],check) for role,check in files.items())
        views.append(f'<details><summary>{safe(view["label"])} · {safe(outcome)}</summary>{details}</details>')
    return rows(caption) + (f'<ul>{contacts}</ul>' if contacts else '') + ''.join(views)


def walkthrough_details(folder, record, manifest):
    media, route = manifest['media'], manifest['route']
    file_check = file_status(folder, record, media['ref'])
    proof_check = file_status(folder, record, manifest['evidence'])
    media_rows = [
        ('实际视频', f'{media["width"]}×{media["height"]} · {media["frames"]} 帧 · '
                    f'{media["fps"]} fps · {media["duration_s"]:.3f} 秒 · H.264'),
        ('文件回读', file_check),
    ]
    verified = media['full_decode']=='passed' and file_check==proof_check=='文件摘要一致'
    if manifest['kind'] == 'atlas-walkthrough':
        operation = manifest['operation']
        require(operation['task'] == 'atlasGenerate' and operation['state'] == 'SUCCEEDED', 'Atlas 镜头状态无效')
        return rows(media_rows + [
            ('云端原操作', f'{operation["id"]} · {operation["version"]}'),
            ('按序返回机位', f'{manifest["matched_cameras"]}/{media["frames"]} 对齐'),
            ('全片解码与回执', '已通过' if verified else '本地文件需复核'),
            ('原生路线最小净空', f'{route["minimum_clearance_m"]:.3f} 米（要求 {route["clearance_required_m"]:.2f} 米）'),
        ])
    closest = min(route['segments'], key=lambda row: row['clearance_m'])
    return rows(media_rows + [
        ('独立重开与全片解码', '已通过 · 原生复核帧 ' + '、'.join(map(str, manifest['rechecked_frames']))
         if verified else '本地文件需复核'),
        ('实际路线最小净空', f'{closest["clearance_m"]:.3f} 米（要求 {route["clearance_m"]:.2f} 米） · {closest["object"]}'),
        ('渲染环境', f'Blender {manifest["blender"]} · {manifest["build"]}'),
        ('同任务失败与恢复', f'{len(manifest["failed_attempts"])} 次失败尝试 · '
                              f'复用 {len(manifest["reused_chunks"])} 个已核验帧段'),
    ])


def card(folder, record, task, history, historical, publish, current=False, related=None):
    main = checked_manifest(folder, record)
    url = 'packages/' + record['id'] + '/'
    kind = record['kind']
    status = '历史来源' if historical else (
        '本地环境参考' if kind=='atlas' else '当前交付来源' if current else '已归档源版本')
    summary = rows([('任务', task['label']), ('来源', main['source'].get('provider','Blender')),
                    ('版本', record['source']['version']), ('来源状态', status)])
    if kind == 'atlas-chisel-input':
        require(main['status'] == 'prepared', 'AtlasChisel 准备包状态无效')
        depth = main['depth']
        artifacts = main['artifacts']
        phase = '已准备 · 关联单图已回读' if related else '已准备 · 云端待提交'
        checks = [('准备状态', phase), ('机位', main['view']['label']),
                  ('深度规格', f'{depth["width"]}×{depth["height"]} · 线性米制 EXR')]
        checks.extend((label, file_status(folder, record, artifacts[key])) for label, key in (
            ('EXR', 'depth'), ('相机', 'camera'), ('请求模板', 'request'), ('投影检查', 'evidence')))
        link = (f' · <a href="packages/{related["id"]}/" target="_blank" rel="noopener">查看关联单图</a>'
                if related else '')
        return (f'<section class="panel"><h2>{safe(record["label"])}</h2>{summary}{rows(checks)}'
                f'<p><a href="{url}" target="_blank" rel="noopener">打开单机位准备包</a>{link}</p></section>')
    details = ''
    can_reference = False
    if kind == 'atlas':
        checks = [(key.upper(), file_status(folder, record, item['ref']) if item.get('ref') else
                   '未提供' if item['status']=='missing' else '文件格式无效') for key,item in main['artifacts'].items()]
        cameras = main['cameras']
        count = sum(row['status']=='checked' and all(file_status(folder, record, i['ref'])=='文件摘要一致'
                    for i in row['files'].values()) for row in cameras)
        checks.append(('机位资料', f'{count}/{len(cameras)} 机位资料齐全'))
    elif kind == 'native':
        checks = [(f'GLB 版本 {item["number"]}', file_status(folder, record, item['model'])) for item in main['variants']]
        details = quality_html(record,historical)
    elif kind == 'stills':
        checks = []
        details = still_details(folder,record,main)
    elif kind == 'atlas-chisel-result':
        require(main['status'] == 'completed', 'AtlasChisel 成图状态无效')
        refs = main['artifacts']
        camera = '已对齐' if main['camera']['status'] == 'matched' else '机位有差异，待复核'
        image_status = file_status(folder, record, refs['image'])
        receipt_status = file_status(folder, record, refs['receipt'])
        checks = [('任务状态', '云端单图已完成'), ('返回机位', camera),
                  ('生成图', image_status), ('操作回执', receipt_status)]
        can_reference = (main.get('view', {}).get('room') in task.get('space_ids', [])
                         and image_status == receipt_status == '文件摘要一致')
    else:
        checks = []
        details = walkthrough_details(folder,record,main)
    latest = history[-1] if history else {}
    options = ''.join(f'<option value="{key}"{" selected" if key==latest.get("status","pending") else ""}>{text}</option>'
                      for key,text in DECISIONS.items())
    inputs = (f'<input type="hidden" name="entry" value="{record["id"]}">'
              f'<input type="hidden" name="delivery" value="{record["digest"]}">')
    publish_form = (f'<form method="post" action="./publish">{inputs}'
                    '<button>构建当前版预览</button></form>') if publish else ''
    reference_form = (f'<form method="post" action="./room-reference">{inputs}'
                      '<button>加入房间方案参考</button></form>') if can_reference else ''
    decisions = ''.join(f'<li>{safe(item["at"])} · {DECISIONS[item["status"]]} · {safe(item["note"])}</li>'
                        for item in history)
    open_label = {'stills': '打开静帧', 'walkthrough': '打开原生漫游',
                  'atlas-walkthrough': '打开 Atlas 短镜头',
                  'atlas-chisel-result': '打开 Atlas 成图对照'}.get(kind, '打开本交付预览')
    return f"""<section class="panel">
<h2>{safe(record['label'])}</h2>{summary}{rows(checks) if checks else ''}
<p><a href="{url}" target="_blank" rel="noopener">{open_label}</a></p>{publish_form}{reference_form}
{details}
<details><summary>用户采用 · {DECISIONS[latest.get('status','pending')]}</summary>
<form method="post" action="./decision">{inputs}<input type="hidden" name="expected" value="{safe(latest.get('digest',''))}">
<label>决定 <select name="status">{options}</select></label>
<label>采用或复核说明 <input name="note" maxlength="600" value="{safe(latest.get('note',''))}"></label>
<button>保存用户决定</button></form><ul>{decisions}</ul></details></section>"""
