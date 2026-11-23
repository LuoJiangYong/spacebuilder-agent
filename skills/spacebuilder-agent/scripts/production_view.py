"""Render the sealed local production record and its fixed evidence."""
import base64
from datetime import datetime
import hashlib
from html import escape

from batch_preparation import image_file
from workbench import ASSETS


VIEWS = {'front.png': '固定正面', 'back.png': '固定背面', 'assembly.png': '空间固定机位'}
DIMENSIONS = {'intent': '设计意图', 'proportions': '比例与安装', 'legibility': '图证可读性'}
CHECK_LABELS = {'file_read': '原生读取', 'local_origin': '局部原点', 'dimensions': '尺寸',
                'editable_response': '节点响应', 'exchange': 'GLB回读', 'native_reopen': '原生独立重开',
                'support': '落地与台面支撑'}
CSS = """
.execution { max-width: 1080px; margin: auto; }
.execution .panel { padding: 16px 20px; margin-bottom: 16px; }
.execution header { margin-bottom: 18px; }
.execution header a { display: inline-block; padding-block: 6px; margin-right: 16px; }
.execution h1 { margin-top: 4px; }
.execution h2 { margin-bottom: 6px; }
.execution h3 { margin-top: 12px; }
.execution a { color: var(--action); }
.execution .summary { display: grid; grid-template-columns: repeat(auto-fit,minmax(min(100%,210px),1fr)); gap: 8px 22px; margin: 0; }
.execution .round { margin-top: 8px; padding-block: 4px; border-top: 1px solid var(--line); }
.execution .round summary { overflow-wrap: anywhere; }
.execution .views { display: grid; grid-template-columns: repeat(auto-fit,minmax(min(100%,230px),1fr)); gap: 12px; }
.execution figure { margin: 8px 0; }
.execution img { display: block; width: 100%; height: auto; max-width: 600px; background: var(--muted); border-radius: 6px; }
.execution figcaption { color: var(--secondary); padding-top: 5px; }
.execution ul { padding-left: 22px; }
.execution li, .execution p { overflow-wrap: anywhere; }
"""


def safe(value):
    return escape(str(value))


def time_label(value):
    return datetime.fromisoformat(value).astimezone().strftime('%Y-%m-%d %H:%M:%S %z')


def rows(items):
    return '<dl class="summary">' + ''.join(
        f'<div><dt>{safe(label)}</dt><dd>{safe(value)}</dd></div>' for label, value in items
    ) + '</dl>'


def review_html(review):
    report = review['report']
    total = review['total'] if review['total'] is not None else '未形成'
    verdict = '独立审稿通过' if review['accepted'] else '保留候选'
    scope = '完整审稿' if report['scope'] == 'full' else '专项复测'
    scores = ''.join(
        f'<li>{safe(DIMENSIONS.get(key, key))} {safe(score["value"] if score["value"] is not None else "未知")} · '
        f'{safe(score["observation"])}（{VIEWS[score["evidence"]]}）</li>'
        for key, score in report['scores'].items()
    )
    issues = ''.join(
        f'<li><code>{safe(issue["issue_id"])}</code> · '
        f'{"已关闭" if issue["state"] == "closed" else "未关闭"}'
        f'{" · 阻断" if issue["blocking"] else ""} · {safe(issue["observation"])}'
        f'<small>{VIEWS[issue["evidence"]]} · 关闭条件 {safe(issue["close_when"])}</small></li>'
        for issue in report['issues']
    )
    still_open = '、'.join(issue['issue_id'] for issue in review['open_issues'])
    return (f'<h3>{scope} · {verdict}</h3>'
            f'<p>{safe(report["reviewer"])} · 总分 {safe(total)} · '
            f'技术硬项 {"通过" if review["technical_passed"] else "未通过"}</p>'
            f'<p>{safe(report["notes"])}</p>'
            + (f'<ul>{scores}{issues}</ul>' if scores or issues else '')
            + (f'<p>当前未关闭问题 {safe(still_open)}</p>' if still_open else ''))


def round_html(run, entry, reviews, expanded):
    op = entry['operation_id']
    result = entry.get('outcome')
    request = entry['request']
    actor = request.get('producer', request.get('integrator'))
    status = '原操作待核'
    content = ''
    if result:
        data = result['data']
        if result['status'] == 'failed':
            status = '执行失败'
            content = '<p class="notice error">' + safe(data['reason']) + '</p>'
        else:
            status = '独立审稿通过' if reviews and reviews[-1]['accepted'] else (
                '待返修或复测' if reviews else '候选待独立审稿')
            if 'asset_revision' in data:
                status = data['asset_revision'] + ' · ' + status
            checks = rows((CHECK_LABELS[key], '通过' if value == 'passed' else '未通过')
                          for key, value in data['checks'].items())
            figures = []
            for ref, title in VIEWS.items():
                if ref in result['files']:
                    preview = image_file(run.job(op), ref, result['files'][ref])['preview']
                    figures.append(f'<figure><img src="{safe(preview)}" alt="{title}"><figcaption>{title}</figcaption></figure>')
            files = ('asset.blend', 'asset.glb', 'receipt.json', 'repair-context.json', 'assembly.blend',
                     'assembly.glb', 'assembly-reopen.json', 'instance-project.json', 'reframe-native.json')
            available = ' · '.join(ref for ref in files if ref in result['files'])
            prior = data.get('repair_from')
            assembly_source = data.get('source_assembly')
            source = ''
            if assembly_source:
                source = (f'<p>补拍镜头 {safe(data["view"]["lens_mm"])} mm · 原模型 '
                          f'<code>{safe(run.job(assembly_source) / "assembly.blend")}</code></p>')
            contacts = ''.join(
                f'<li>{safe(instance_id)} · 支撑 {safe(contact["surface_id"])} · '
                f'{safe(contact["samples"])} 个实际接触采样点</li>'
                for instance_id, contact in data.get('contacts', {}).items()
            )
            content = (checks + source + (f'<p>修复依据 <code>{safe(prior)}</code></p>' if prior else '')
                       + (f'<ul>{contacts}</ul>' if contacts else '')
                       + f'<div class="views">{"".join(figures)}</div>'
                       + f'<p>封存产物 <code>{available}</code></p>'
                       + f'<small>产物摘要 <code>{safe(result["outcome_sha256"])}</code></small>'
                       + ''.join(review_html(review) for review in reviews))
    span = time_label(entry['started_at'])
    if 'finished_at' in entry:
        span += ' 至 ' + time_label(entry['finished_at'])
    return (f'<details class="round"{" open" if expanded else ""}><summary>'
            f'{safe(status)} · {safe(op)}</summary><p>执行者 {safe(actor)}</p>'
            f'<small>{safe(span)}</small>'
            f'<small>操作目录 <code>{safe(run.job(op))}</code></small>{content}</details>')


def page(run):
    state = run.public()
    stale = state['source_error']
    remaining = state['remaining_seconds']
    minutes, seconds = divmod(remaining, 60)
    source = state['plan_ref']
    budget = f'{minutes} 分 {seconds} 秒'
    facts = [('空间版本', source['scene_revision']), ('开始时间', time_label(state['started_at'])),
             ('原窗口剩余（刷新核对）', budget), ('每件最多尝试', state['standard']['attempts_per_asset']),
             ('复评预留', f'{state["standard"]["reserve_seconds"] // 60} 分钟'),
             ('冻结标准摘要', state['standard_sha256'])]
    evidence_time = state['evidence_remaining_seconds']
    if evidence_time is not None:
        extra_minutes, extra_seconds = divmod(evidence_time, 60)
        facts.extend((('补拍复评窗口剩余', f'{extra_minutes} 分 {extra_seconds} 秒'),
                      ('接续依据', state['evidence_window']['instruction'])))
    notice = ''
    if stale:
        notice = f'<p class="notice error" role="status">来源已变化或不可读。以下为历史证据。{safe(stale)}</p>'
    elif state['pending']:
        notice = f'<p class="notice warning" role="status">原操作 <code>{safe(state["pending"])}</code> 待核，先恢复该操作。</p>'
    elif state['accepted']:
        notice = '<p class="notice" role="status">空间集成已通过本批独立审稿。用户采用待记录。</p>'
    elif evidence_time:
        notice = '<p class="notice" role="status">已接续原集成的补拍与独立复评。</p>'
    elif remaining <= state['standard']['reserve_seconds']:
        notice = '<p class="notice warning" role="status">已到生产时间边界，保留已封存的候选和审稿。</p>'
    groups = []
    for task in state['tasks']:
        task_id = task['task_id']
        title = task['label']
        jobs = [job for job in state['jobs'].values() if job['request'].get('task_id') == task_id]
        latest = state['candidates'].get(task_id, {}).get('operation_id')
        revision = f'{task["task_revision"]} / {task["design_revision"]}'
        groups.append((title, jobs, latest, f'{task_id} · 任务 / 设计 {revision}'))
    assembly = state['assembly']
    assembly_jobs = [job for job in state['jobs'].values() if job['request']['action'] in ('integrate', 'reframe')]
    adopted = ' · '.join(assembly['data']['candidate_ids']) if assembly else ''
    assembly_note = f'采用候选 {adopted}' if adopted else '两件当前候选须通过独立完整审稿和硬项'
    groups.append(('空间集成', assembly_jobs, assembly['operation_id'] if assembly else None, assembly_note))
    sections = []
    for title, jobs, latest, description in groups:
        rounds = ''.join(round_html(run, job, state['reviews'].get(job['operation_id'], []),
                                   job['operation_id'] == latest or job is jobs[-1]) for job in jobs)
        sections.append(f'<section class="panel"><h2>{safe(title)}</h2><p>{safe(description)}</p>'
                        f'{rounds or "<p>尚无执行回执</p>"}</section>')
    return frame(f'{notice}<section class="panel" aria-label="执行依据">{rows(facts)}</section>{"".join(sections)}',
                 state['task_id'])


def hi3d_page(run):
    state = run.public()
    binding = state['definition']
    task = state['task'] or {}
    quote = state['quote']
    recovered = state['receipt']
    downloaded = state['download']
    statuses = {'queued': '原任务排队', 'running': '原任务生成中', 'success': '服务完成，等待下载',
                'failed': '原任务失败', 'cancelled': '原任务取消', 'unknown': '原任务状态待核'}
    if recovered:
        status = 'GLB 已回收并写入 C3'
    elif downloaded:
        status = '已下载，等待独立读取'
    elif task:
        status = statuses[task['status']]
    elif state['claim']:
        status = '原提交响应待核'
    elif quote:
        if not state['quote_current']:
            status = '原报价已到期'
        else:
            status = '已取得报价，等待用户确认' if quote['can_submit'] else '当前报价无法提交'
    elif state['upload']:
        status = '已上传冻结参考，等待报价'
    else:
        status = '已冻结参考，等待宿主调用'
    notice = f'<p class="notice" role="status">{status}</p>'
    if state['source_error']:
        notice += f'<p class="notice warning">历史执行记录。{safe(state["source_error"])}</p>'
    ref = binding['reference']
    preview = image_file(run.directory, ref['file_ref'], ref['sha256'])['preview']
    request = binding['request']
    facts = [('任务版本', binding['task_ref']['task_revision']), ('空间版本', binding['plan_ref']['scene_revision']),
             ('请求', f'{request["version"]} · 高质 · 模型与贴图 · PBR · 私有'),
             ('冻结参考摘要', ref['sha256'])]
    if quote:
        facts += [('报价积分', quote['points']), ('报价编号', quote['quote_id'])]
        if quote.get('expires_at'):
            facts.append(('报价有效期', time_label(quote['expires_at'])))
    if task:
        facts.append(('原服务任务', task['task_id']))
    if 'progress' in task:
        facts.append(('服务进度', f'{task["progress"]:g}%'))
    if 'actual_points' in task:
        facts.append(('实际积分', task['actual_points']))
    model = task.get('model_page_url')
    link = (f'<p><a href="{safe(model)}" target="_blank" rel="noopener noreferrer">在 Hi3D 查看原模型</a></p>'
            if model else '')
    content = (f'{notice}<section class="panel"><h2>{safe(binding["label"])}</h2>{rows(facts)}'
               f'{link}<figure><img src="{safe(preview)}" alt="已采用参考"><figcaption>已采用参考</figcaption></figure></section>')
    if downloaded:
        content += ('<section class="panel"><h2>本地回收</h2>'
                    + rows((('GLB', run.directory / downloaded['file_ref']),
                            ('字节', downloaded['bytes']), ('SHA256', downloaded['files'][downloaded['file_ref']])))
                    + '</section>')
    if recovered:
        receipt = recovered['receipt']
        content += ('<section class="panel"><h2>C3 与实际检查</h2>'
                    + rows((('回收回执', run.directory / recovered['folder'] / 'receipt.json'),
                            ('网格三角面', receipt['observed']['triangles']), ('材质', receipt['observed']['materials']),
                            ('贴图检查', '通过' if recovered['texture_files'] == 'passed' else '需核对'),
                            ('安装、绝对尺度与用户采用', '待验')))
                    + '</section>')
    names = dict(upload='上传参考', quote='服务报价', claim='登记提交', submit='收到原任务', observe='查询原任务',
                 download='下载模型', receipt='登记 C3')
    history = ''.join(f'<li>{names[event["kind"]]} · {safe(time_label(event["recorded_at"]))}</li>'
                      for event in state['history'])
    if history:
        content += f'<details class="panel"><summary>执行历史</summary><ol>{history}</ol></details>'
    return frame(content, binding['task_id'])


def frame(content, subtitle, *, title='执行与回收', forms=False, image_files=False, refresh='./'):
    style = (ASSETS / 'workbench' / 'workbench.css').read_text(encoding='utf-8') + CSS
    sha = base64.b64encode(hashlib.sha256(style.encode()).digest()).decode('ascii')
    form_source = "'self'" if forms else "'none'"
    image_source = "data: 'self'" if image_files else "data:"
    policy = f"default-src 'none'; style-src 'sha256-{sha}'; img-src {image_source}; base-uri 'none'; form-action {form_source}"
    return f"""<!doctype html>
<html lang="zh-CN"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<meta http-equiv="Content-Security-Policy" content="{policy}"><link rel="icon" href="data:,">
<title>spacebuilder · {safe(title)}</title><style>{style}</style></head>
<body><main class="execution" id="main"><header>
<a href="../">返回工作台</a><a href="{safe(refresh)}">刷新记录</a><h1>{safe(title)}</h1><p>{safe(subtitle)}{' · 只读' if not forms else ''}</p>
</header>{content}</main></body></html>"""
