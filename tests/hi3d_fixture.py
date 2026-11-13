"""Freeze one locally authored reference with the actual preparation workflow."""
import argparse
import json
from pathlib import Path
import shutil
import sys


def make_fixture(skill, output, image):
    sys.path.insert(0, str(skill / 'scripts'))
    from batch_preparation import CHECKS, HI3D_LABEL, PreparationStore
    from route_plan import RouteStore
    from workbench import build, encoded

    output.mkdir(parents=True, exist_ok=False)
    examples = skill / 'assets/examples'
    project = output / 'project'
    shutil.copytree(examples / 'space-base-demo', project)
    ref = 'synthetic-side-table' + image.suffix.lower()
    shutil.copyfile(image, project / ref)
    task = json.loads((examples / 'spatial-context-demo/consumer-a.json').read_text(encoding='utf-8'))
    task.update(task_id='hi3d-side-table-task', asset_id='hi3d-side-table', label='双层边几 · 合成参考',
                intent='design', parts=[], references=[],
                asset_anchors=[], installation=[], unresolved=[], category='furniture',
                exclusions=['合成试验，交付独立 GLB；绝对尺度、背面遮挡补全与安装另验。'])
    task['production'] = dict(route='direct_blender', status='planned')
    task['target_dimensions'] = {
        axis: dict(measure_id='hi3d-table-' + axis, quantity='length', value=value, unit='m',
                   basis='design', confirmation='unconfirmed', source_refs=['space-base-spec'],
                   reason='合成参考的设计意图')
        for axis, value in zip(('width', 'depth', 'height'), (.90, .44, .72))
    }
    task['protected_dimensions'] = list(task['target_dimensions'])
    task['deliverables'] = dict(required=['independent_glb'], preferred=['pbr_materials'])
    task['acceptance'] = [
        dict(check_id='file_read', description='独立 Blender 读取 GLB', method='file_read', required=True),
        dict(check_id='visual', description='参考对照检查', method='visual', required=False),
    ]
    (project / 'task.json').write_bytes(encoded(task))
    task_id = 'hi3d-pilot'
    project_record = dict(workbench_version='1', label='Hi3D MCP 合成验证', default_task=task_id,
                          tasks=[dict(workbench_task_id=task_id, label='双层边几 · 单图生成',
                                      plan='plan.json', space_ids=['room-a'], assets=[dict(task='task.json')])])
    (project / 'project.json').write_bytes(encoded(project_record))
    view = output / 'view'
    snapshot = build(project / 'project.json', project, view)
    assert not snapshot['tasks'][0]['errors'], snapshot['tasks'][0]['errors']
    records = output / 'records'
    route = RouteStore(snapshot, project, records)
    draft = route.state(task_id)['draft']
    draft['project_defaults'] = dict(reference_modes=['restore'], image_generation='off',
                                     production_route='auto_service')
    route.save(task_id, draft, None)
    route_revision = route.state(task_id)['revision_sha256']
    preparation = PreparationStore(route)
    document = preparation.state(task_id)['document']
    settings = document['assets'][task['task_id']]
    settings.update(tool_choice='set', tool_preference=HI3D_LABEL, requested_views=['hero'])
    candidate = preparation.inspect(task_id, task['task_id'], ref, 'hero', 'original', task['design_revision'])
    candidate.update(reviewer='/root', checks={key: 'passed' for key in CHECKS},
                     notes='已查看合成三分之四视图。暖棕双层板、圆角、深石墨支撑和层间空隙可见。'
                           '背面细节与实物尺度待验，按单图生成允许补全遮挡部分。')
    settings.update(candidates=[candidate], adopted_ids=[candidate['candidate_id']])
    adopted = preparation.adopt(task_id, document, task['task_id'])
    saved = preparation.save(task_id, adopted['document'], None, route_revision)
    frozen = preparation.freeze(task_id, saved['revision_sha256'], route_revision)
    assert frozen['current']
    (output / 'frozen-package.json').write_bytes(encoded(frozen))
    return dict(view=str(view), project=str(project), records=str(records), package_id=frozen['operation_id'],
                workbench_task=task_id, asset_task=task['task_id'])


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ('skill', 'output', 'image'):
        parser.add_argument('--' + name, type=Path, required=True)
    args = parser.parse_args()
    result = make_fixture(args.skill.resolve(strict=True), args.output.resolve(), args.image.resolve(strict=True))
    print(json.dumps(result, ensure_ascii=False))


if __name__ == '__main__':
    main()
