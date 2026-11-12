"""Build and freeze an actual synthetic F2-B handoff for the local F3 trial."""
import argparse
import copy
import json
from pathlib import Path
import shutil
import subprocess
import sys


def make_fixture(skill, output, blender):
    sys.path.insert(0, str(skill / 'scripts'))
    from batch_preparation import PreparationStore
    from production_run import initialise
    from route_plan import RouteStore
    from workbench import build, encoded

    output.mkdir(parents=True, exist_ok=False)
    examples = skill / 'assets/examples'
    project = output / 'project'
    shutil.copytree(examples / 'space-base-demo', project)
    plan = json.loads((project / 'plan.json').read_text(encoding='utf-8'))
    with (output / 'base-build.log').open('xb') as log:
        subprocess.run([sys.executable, '-B', '-X', 'utf8', str(skill / 'scripts/build_space.py'),
                        str(project / 'plan.json'), '--config', str(project / 'config.json'),
                        '--blender', str(blender), '--output', str(project / 'base.blend')],
                       stdout=log, stderr=subprocess.STDOUT, check=True, timeout=120)
    template = json.loads((examples / 'spatial-context-demo/consumer-a.json').read_text(encoding='utf-8'))
    workbench_id = 'dual-assets'
    paths, specs = [], []
    assets = [
        ('trial-console', '双层边几', 'furniture', (.90, .44, .72), None,
         '暖木桌面与下层层板，深石墨四角支架，薄桌面带圆角，底脚齐平。'),
        ('trial-lamp', '暖白织物台灯', 'lighting', (.28, .28, .42), 'trial-console-task',
         '浅米暖白织物锥形灯罩，开口下缘可见，深石墨细灯柱与圆底座。'),
    ]
    for asset_id, label, category, dims, host_task, intent in assets:
        task = copy.deepcopy(template)
        task_id = asset_id + '-task'
        task.update(task_id=task_id, task_revision='t1', asset_id=asset_id, batch_id='trial-f3', label=label,
                    category=category, exclusions=['合成设计尺寸，现场安装与用户采用分别记录'], parts=[], references=[],
                    protected_dimensions=['width', 'depth', 'height'], installation=[], asset_anchors=[])
        task['acceptance'] = [dict(check_id='file_read', description='独立进程读取资产文件', method='file_read', required=True)]
        task['target_dimensions'] = {
            name: dict(measure_id=f'{asset_id}-{name}', quantity='length', value=value, unit='m', basis='design',
                       confirmation='unconfirmed', source_refs=['space-base-spec'], reason='合成设计目标')
            for name, value in zip(('width', 'depth', 'height'), dims)
        }
        filename = asset_id + '.json'
        (project / filename).write_bytes(encoded(task))
        paths.append(dict(task=filename))
        specs.append(dict(task_id=task_id, xy=[2.55, 1.2], host_task=host_task, visual_intent=intent))
    doc = dict(workbench_version='1', label='双资产协作生产', default_task=workbench_id,
               tasks=[dict(workbench_task_id=workbench_id, label='双层边几与台灯', plan='plan.json',
                           space_ids=['room-a'], base=dict(model='base.blend', report='base.blend.report.json'),
                           assets=paths)])
    (project / 'project.json').write_bytes(encoded(doc))
    snapshot_dir = output / 'view'
    snapshot = build(project / 'project.json', project, snapshot_dir)
    assert snapshot['tasks'][0]['plan'] == plan and not snapshot['tasks'][0]['errors'], snapshot['tasks'][0]['errors']
    records = output / 'records'
    route = RouteStore(snapshot, project, records)
    draft = route.state(workbench_id)['draft']
    draft['project_defaults'] = dict(reference_modes=['reuse_only'], image_generation='off', production_route='direct_blender')
    route.save(workbench_id, draft, None)
    route_revision = route.state(workbench_id)['revision_sha256']
    prep = PreparationStore(route)
    prep_doc = prep.state(workbench_id)['document']
    saved = prep.save(workbench_id, prep_doc, None, route_revision)
    frozen = prep.freeze(workbench_id, saved['revision_sha256'], route_revision)
    standard = dict(standard_version='1', room_ref='room-a', floor_id='floor', tolerance_m=.001, samples=10,
                    wall_seconds=7200, reserve_seconds=600, attempts_per_asset=2, assets=specs,
                    assembly_view=[[1.23, .35, 1.49], [2.55, 1.2, .81]], total_min=7,
                    scoring=dict(
                        intent=dict(description='材质、颜色和部件落实冻结设计意图', weight=.45, minimum=7),
                        proportions=dict(description='比例、构形和安装关系在固定机位可判断', weight=.35, minimum=7),
                        legibility=dict(description='图证足够看清轮廓、部件和接合', weight=.20, minimum=7)))
    (output / 'standard.json').write_bytes(encoded(standard))
    (output / 'frozen-package.json').write_bytes(encoded(frozen))
    run = output / 'run'
    initialise(snapshot_dir, project, records, workbench_id, frozen['operation_id'], standard, '/root', run)
    return dict(run=str(run), project=str(project), view=str(snapshot_dir), records=str(records))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ('skill', 'output', 'blender'):
        parser.add_argument('--' + name, type=Path, required=True)
    args = parser.parse_args()
    result = make_fixture(args.skill.resolve(strict=True), args.output.resolve(), args.blender.resolve(strict=True))
    print(json.dumps(result, ensure_ascii=False))


if __name__ == '__main__':
    main()
