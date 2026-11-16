"""Reopen the F3 integration in a fresh native W5 and Atlas acceptance workspace."""
import argparse
import copy
import json
from pathlib import Path
import shutil
import sys


def prepare(args):
    sys.path.insert(0, str(args.scripts.resolve()))
    from preview_delivery import build_atlas, build_native
    from scene_edit import EditStore, initialise
    from workbench import build, read_json

    output = args.output.resolve()
    output.mkdir(parents=True, exist_ok=False)
    project = output / 'project'
    shutil.copytree(args.source, project)
    config = read_json(project / 'instance-project.json')
    task_id = config['task_id']
    plan = read_json(project / config['plan'])
    record = dict(workbench_version='1', label='双资产空间交付', default_task=task_id, tasks=[
        dict(workbench_task_id=task_id, label='双资产集成复核与交付', plan=config['plan'],
             space_ids=[room['space_id'] for room in plan['spaces']], assets=config['records'])
    ])
    workbench = project / 'workbench.json'
    workbench.write_text(json.dumps(record, ensure_ascii=False, indent=2)+'\n', encoding='utf-8')
    snapshot = output / 'workbench'
    build(workbench, project, snapshot)
    store_path = output / 'edits'
    initialise(project / 'instance-project.json', project, store_path, args.blender)
    store = EditStore(store_path, args.blender)
    prior = store.head()
    room = plan['spaces'][0]['space_id']
    tour = [dict(label='入口向室内', room=room, eye=[.65,.6,1.9], target=[2.5,.95,1.1]),
            dict(label='室内回望', room=room, eye=[3.2,1.5,1.9], target=[1.0,1.1,1.2])]
    bundles = output / 'deliveries'
    original = build_native(snapshot, store, bundles/'reviewed-original', tour=tour, run_path=args.run)
    assert [round_['total'] for round_ in original['quality']['rounds']]==['6.750','8.175']
    row = next(item for item in prior['native']['instances'] if item['instance_id']=='trial-console-01')
    target = copy.deepcopy(row['matrix'])
    target[0][3] += .12
    request = dict(edit_version='1', operation_id='acceptance-furniture-option',
                   base_revision=prior['revision'], operations=[dict(type='transform', instance_id=row['instance_id'],
                       matrix=target, support=row['support'], expected_revisions={row['instance_id']:row['instance_revision']})])
    draft = store.save(request['operations'], store.draft()['digest'])
    preview = store.preview(request)
    result = store.apply(request, preview['preview_digest'])
    assert set(d['instance_id'] for d in preview['diff'])=={'trial-console-01','trial-lamp-01'}
    assert not store.draft()['operations'] and draft['operations']
    build_native(snapshot, store, bundles/'comparison', [prior['revision']], tour=tour)
    if args.atlas_star:
        start = args.atlas_star
        model = start / '07-3D资产'
        build_atlas(snapshot, task_id, bundles/'atlas-starry-night', '星月夜 · Atlas', 'Hermes 2026-11-13',
                    dict(spz=next(model.glob('*.spz')), glb=next(model.glob('*.glb')),
                         cameras=next(model.glob('*/cameras.json')), video=next((start/'04-成片').glob('*-X.mp4'))))
    if args.atlas_hall:
        hall = args.atlas_hall / '07-3D资产'
        incoming = project / 'incoming'
        incoming.mkdir()
        shutil.copyfile(hall/'machang-hall-2M.spz', incoming/'hall.spz')
        build_atlas(snapshot, task_id, bundles/'atlas-hall', '广州马场会客厅 · Atlas', 'Hermes 2026-11-14',
                    dict(spz=hall/'machang-hall-2M.spz'))
    store.originals()
    print(json.dumps(dict(output=str(output), initial=prior['revision'], alternate=result['revision'],
                          bundles=sorted(path.name for path in bundles.iterdir())), ensure_ascii=False))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('output', type=Path)
    parser.add_argument('--source', type=Path, required=True)
    parser.add_argument('--blender', type=Path, required=True)
    parser.add_argument('--run', type=Path, required=True)
    parser.add_argument('--atlas-star', type=Path)
    parser.add_argument('--atlas-hall', type=Path)
    parser.add_argument('--scripts', type=Path,
                        default=Path(__file__).resolve().parents[1]/'skills/spacebuilder-agent/scripts')
    prepare(parser.parse_args())


if __name__ == '__main__':
    main()
