"""Immutable intake for partial sources or an existing whole review, with an optional predecessor."""
import argparse
from pathlib import Path
import sys

from project_review import Review, load_review, require
from workbench import digest, encoded, file_hash, local, read_json


def read_archive(folder):
    record = read_json(Path(folder)/'intake.json')
    key = record.pop('digest')
    require(record['version'] == 1 and digest(record) == key, '档案记录有变化')
    return dict(record, digest=key)


def describe(root, project, sources, *, review=None, previous=None, plan=None, registration=None):
    """Never infer a physical scale or a scene from a supplied filename."""
    root = Path(root).resolve()
    require(project.strip() and project == project.strip() and len(project) <= 120, '请明确工程标识')
    require(bool(plan) == bool(registration), '平面草稿和配准说明需一起指定')
    require((sources or review or plan) and len(sources) == len(set(sources)), '请提供明确且不重复的本次资料')
    files = {}
    def pin(ref):
        path = local(root, ref)
        require(path.is_file() and path.stat().st_size > 0, '资料为空或缺失')
        files[ref] = file_hash(path)
        return path

    for ref in sources:
        pin(ref)
    record = dict(version=1, project=project, files=files, sources=sources, previous=None,
                  review=None, plan=plan, registration=registration, scale='unknown',
                  field='unknown', missing=[])
    if previous:
        parent = read_archive(local(root, previous))
        require(parent['project'] == project, '前一档案属于其他工程')
        record['previous'] = dict(ref=previous, digest=parent['digest'])
    if plan:
        from register_plan import register
        draft, spec = read_json(pin(plan)), read_json(pin(registration))
        require(draft['project_id'] == project, '平面草稿与工程标识不符')
        result, report, _ = register(draft, spec, package_root=root)
        for src in report['source_receipts']:
            if src['status'] == 'read':
                ref = src['original_ref']
                pin(ref)
                require(src['sha256'] == files[ref], '图纸来源变化')
        record['scale'] = report['output_frame']['scale_status']
        record['plan_basis'] = {k:report[k] for k in ('input_plan_ref','output_plan_ref','status',
                                'output_frame','dimension_checks','scale_factor','scale_units')}
        record['plan_basis']['unresolved'] = result['unresolved']
        if report['status'] == 'needs_review':
            record['missing'].append('平面尺寸链有冲突，暂停依赖尺寸的定位与建模')
    if review:
        snap = load_review(local(root, review))
        data = snap['data']
        require(data['project'] == project, '整屋快照与工程标识不符')
        require(not plan, '配准草稿与整屋记录请分别建档，用前一档案关联，不能代替整屋尺度')
        record['review'] = dict(ref=review, snapshot=snap['snapshot_sha256'], base=data['batches'][-1]['sha'])
        record['scale'] = 'assumed' if data['assumed'] else 'known'
        if 'calibration' not in data:
            record['missing'].append('缺同版安装与支撑测量')
    else:
        record['missing'].append('尚未绑定整屋快照，不能核对原生位置或安装')
    if record['scale'] != 'known':
        record['missing'].append('补可靠标尺、单位和独立尺寸链，暂不确认真实尺寸')
    record['missing'].append('现场条件待核')
    return dict(record, digest=digest(record))


def verify(record, root):
    """Check original sources all the way to the earliest linked intake."""
    seen = set()
    while True:
        require(record['digest'] not in seen, '前档引用重复')
        seen.add(record['digest'])
        prior = record['previous']
        current = describe(root, record['project'], record['sources'],
                           review=(record['review'] or {}).get('ref'),
                           previous=(prior or {}).get('ref'),
                           plan=record['plan'], registration=record['registration'])
        require(current == record, '来源或前一档案已变化，请恢复后重核或另建版本')
        if not prior:
            return len(seen)
        record = read_archive(local(root, prior['ref']))
        require(record['digest'] == prior['digest'], '核对期间前档发生变化')


def create(folder, root, project, sources, **options):
    record = describe(root, project, sources, **options)
    folder = Path(folder)
    folder.mkdir(parents=True, exist_ok=False)
    with (folder/'intake.json').open('xb') as stream:
        stream.write(encoded(record))
    require(read_archive(folder) == record, '新档案回读失败')
    return record


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest='command', required=True)
    init = commands.add_parser('init')
    init.add_argument('--project', required=True)
    init.add_argument('--source', dest='sources', action='append', default=[])
    for key in ('review', 'previous', 'plan', 'registration'):
        init.add_argument('--'+key)
    for cmd in (init, commands.add_parser('check')):
        cmd.add_argument('folder', type=Path)
        cmd.add_argument('--root', type=Path, required=True)
    args = vars(parser.parse_args())
    mode, folder, root = args.pop('command'), args.pop('folder'), args.pop('root').resolve()
    try:
        if mode == 'init':
            result = create(folder, root, **args)
        else:
            result = read_archive(folder)
            verify(result, root)
            if result['review']:
                from project_quality import Quality
                snapshot = local(root, result['review']['ref'])
                review = Review(load_review(snapshot), root)
                require(review.wait_ready(600), '整屋依据变化或未核完')
                result = Quality(review, folder).report()
                require(result['state'] == 'current', '档案或整屋来源未通过')
        print(encoded(result).decode('utf8'), end='')
    except (ValueError, TypeError, KeyError, IndexError, OSError, AttributeError) as error:
        parser.exit(1, '建档或核对失败 · '+str(error)+'\n')


if __name__ == '__main__':
    main()
