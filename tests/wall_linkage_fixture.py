"""Create explicit F5 project input, including a native C3 asset, in a new folder."""
import argparse
import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import sys


ROOT = Path(__file__).resolve().parents[1]
DEFAULT_SKILL = ROOT / 'skills/spacebuilder-agent'


def read(path):
    return json.loads(path.read_text(encoding='utf-8'))


def raw(value):
    return (json.dumps(value, ensure_ascii=False, indent=2, sort_keys=True, allow_nan=False) + '\n').encode('utf-8')


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def declarations(skill=DEFAULT_SKILL):
    examples = skill / 'assets/examples'
    base = examples / 'space-base-demo'
    plan, config = read(base / 'plan.json'), read(base / 'config.json')
    plan['scene_revision'] = config['plan_ref']['scene_revision'] = 'f5-room-r1'
    measures = {m['measure_id']: m for m in plan['measures']}
    measures['room-width']['confirmation'] = 'user_confirmed'  # Synthetic state carried forward by the test.
    sid = 'synthetic-structure'
    evidence = ('合成案例设计说明。南、东、北、西四面为单层非承重隔墙，正交对接。'
                '合成楼板允许随外缘改版。图纸净长宽和已列轴线共同定义原几何。\n').encode('utf-8')
    plan['sources'].append(dict(source_id=sid, kind='user_statement', local_ref='inputs/structure.txt',
                                sha256=hashlib.sha256(evidence).hexdigest()))
    layout = dict(profile='rectangular_butt_joint', room='room-a', slab='floor', slab_source_ref=sid,
                  walls=[dict(id=e + '-wall', structure='partition', source_ref=sid)
                         for e in ('south', 'east', 'north', 'west')],
                  clear_measures=dict(x='room-width', y='room-depth'),
                  anchor_bindings={'south-support': dict(role='inner_wall_plane', offset_m=2.2, height_m=1.2)})
    plan['anchors'].append(dict(anchor_id='south-support', owner_id='south-wall', kind='plane', frame_id='scene',
                                 geometry=dict(type='plane', point=[2., 0, 1.5], normal=[0, 1, 0]),
                                 measure_refs=['wall-height', 'wall-thickness'], source_refs=[sid]))
    plan['anchors'].append(dict(anchor_id='window-opening', owner_id='window', kind='opening', frame_id='scene',
                                 geometry=dict(type='opening', center=[4.1, 1., 1.75], right=[0, 1, 0], up=[0, 0, 1],
                                               width_ref='window-width', height_ref='window-height'),
                                 measure_refs=['window-width', 'window-height'], source_refs=[sid]))
    tasks = [read(examples / f'spatial-context-demo/consumer-{letter}.json') for letter in ('a', 'b')]
    for task in tasks:
        task['plan_ref']['scene_revision'] = plan['scene_revision']
        task['exclusions'] = ['用于直墙设计联动合成验证']
    a, b = tasks
    a['label'] = '合成贴墙件'
    a['target_dimensions']['width'] = {'measure_ref': 'room-width'}
    a['protected_dimensions'].append('width')
    a['asset_anchors'][0]['geometry'] = dict(type='plane', normal=[0, -1, 0], point=[0, -.05, 0])
    a['installation'][0].update(relation='align_plane', target_anchor='south-support',
                                tolerance=dict(value=.001, unit='m', basis='合成案例设计公差'))
    a['acceptance'] = [dict(check_id='wall-contact', description='原版数值墙面接触', required=True, method='anchor_distance')]
    b['label'] = '合成落地件任务'
    return plan, config, layout, tasks, evidence


def translation(x=0, y=0, z=0):
    return [[1, 0, 0, x], [0, 1, 0, y], [0, 0, 1, z], [0, 0, 0, 1]]


def assembly_for(plan, task, root):
    pref = task['plan_ref']
    asset = dict(asset_id=task['asset_id'], asset_revision='a1')
    frame = dict(plan['coordinate_frame'], frame_id='asset-local')
    model_ref = 'room.blend'
    model_sha = sha(root / model_ref)
    return dict(contract_version='0.1', project_id=plan['project_id'], receipt_id='f5-assembly', **asset,
                task_ref={k: task[k] for k in ('task_id', 'task_revision', 'design_revision')},
                source_files=[dict(file_ref='inputs/panel.blend', format='blend', sha256=sha(root / 'inputs/panel.blend'))],
                source_frame=dict(frame, frame_id='source'), normalized_frame=frame,
                normalization=dict(from_frame='source', to_frame='asset-local', matrix=translation(), applied_by='pipeline',
                                   already_applied=True, target_origin=[0, 0, 0], evidence_ref='inputs/native-asset.json'),
                observed=dict(dimensions=dict(width=.2, depth=.1, height=.2), parts=[], anchors=task['asset_anchors'],
                              triangles=12, materials=0, textures=0, native_editability='mesh_only'),
                instances=[dict(instance_id='f5-panel-01', asset_ref=asset, room_ref='room-a', plan_ref=pref,
                                instance_revision='i1', fit=dict(from_frame='asset-local', to_frame='panel', matrix=translation()),
                                placement=dict(from_frame='panel', to_frame='scene', matrix=translation(2, .05, 1.5)))],
                outputs=[dict(artifact_id='f5-room', file_ref=model_ref, sha256=model_sha, format='blend', purpose='editable_scene',
                              derivation=dict(plan_ref=pref, asset_revision='a1'))],
                checks=[dict(check_id='wall-contact', status='passed', evidence_ref='inputs/native-asset.json',
                             method='anchor_distance', measured=0., threshold=.001, unit='m', plan_ref=pref, asset_revision='a1')],
                user_review={'status': 'pending'}, lifecycle='assembled', issues=[])


def native_asset(root):
    import bpy
    from mathutils import Vector
    bpy.ops.mesh.primitive_cube_add(size=1, location=(2, .05, 1.5))
    panel = bpy.context.object
    panel.name = '合成贴墙件'
    for vertex in panel.data.vertices:
        for i, scale in enumerate((.2, .1, .2)):
            vertex.co[i] *= scale
    panel['instance_id'], panel['asset_id'], panel['asset_revision'] = 'f5-panel-01', 'context-a', 'a1'
    panel['memo'] = '原始独立资产，保留位置用于复核'
    bpy.data.libraries.write(str(root / 'inputs/panel.blend'), {panel})
    wall = next(o for o in bpy.context.scene.objects if o.get('spacebuilder_id') == 'south-wall')
    wall.active_material.node_tree.nodes['SB_Surface'].inputs['粗糙度'].default_value = .27
    bpy.context.view_layer.update()
    ev = wall.evaluated_get(bpy.context.evaluated_depsgraph_get())
    inv = ev.matrix_world.inverted()
    hit, at, _, _ = ev.ray_cast(inv @ Vector((2, .2, 1.5)), inv.to_3x3() @ Vector((0, -1, 0)), distance=.3)
    if not hit or abs((ev.matrix_world @ at).y) > 3e-5:
        raise ValueError('Fixture contact did not match the actual evaluated wall')
    (root / 'inputs/native-asset.json').write_bytes(raw(dict(sample_world=list(ev.matrix_world @ at), panel=panel.name)))
    bpy.ops.wm.save_as_mainfile(filepath=str(root / 'room.blend'), check_existing=False)


def create(root, skill, blender):
    root.mkdir(parents=True)
    base = skill / 'assets/examples/space-base-demo'
    for ref in ('inputs/drawing.svg', 'input-plan.json', 'registration.json', 'registered-plan.json', 'design-spec.md'):
        (root / ref).parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(base / ref, root / ref)
    plan, config, layout, tasks, evidence = declarations(skill)
    for name, value in (('plan.json', plan), ('config.json', config), ('wall-task.json', tasks[0]), ('floor-task.json', tasks[1])):
        (root / name).write_bytes(raw(value))
    (root / 'inputs/structure.txt').write_bytes(evidence)
    scripts = skill / 'scripts'
    build = [sys.executable, '-X', 'utf8', str(scripts / 'build_space.py'), str(root / 'plan.json'),
             '--config', str(root / 'config.json'), '--blender', str(blender), '--output', str(root / 'structure.blend')]
    asset = [str(blender), '--background', '--factory-startup', '--disable-autoexec', str(root / 'structure.blend'),
             '--python-exit-code', '1', '--python', str(Path(__file__).resolve()), '--', '--asset', str(root)]
    for name, command in (('build', build), ('asset', asset)):
        result = subprocess.run(command, capture_output=True, encoding='utf-8', errors='replace', timeout=120)
        (root / (name + '.log')).write_text(result.stdout + result.stderr, encoding='utf-8')
        result.check_returncode()
    # Asset/material addition preserves the structural report's evaluated evidence. Rebind to the actual bytes.
    report = read(root / 'structure.blend.report.json')
    report['output_sha256'] = sha(root / 'room.blend')
    (root / 'room.blend.report.json').write_bytes(raw(report))
    records = [{'task': 'wall-task.json', 'assembly': 'assembly.json'}, {'task': 'floor-task.json'}]
    spec = dict(wall_project_version='1', task_id='f5-room', plan='plan.json', config='config.json', model='room.blend',
                report='room.blend.report.json', layout=layout, records=records)
    (root / 'wall-project.json').write_bytes(raw(spec))
    (root / 'assembly.json').write_bytes(raw(assembly_for(plan, tasks[0], root)))
    workbench_task = dict(workbench_task_id=spec['task_id'], label='合成房间 A', plan=spec['plan'], space_ids=['room-a'],
                          assets=records, base=dict(model=spec['model'], report=spec['report']))
    workbench = dict(workbench_version='1', label='空间工作台', default_task=spec['task_id'], tasks=[workbench_task])
    (root / 'workbench.json').write_bytes(raw(workbench))


if __name__ == '__main__':
    if '--asset' in sys.argv:
        native_asset(Path(sys.argv[-1]))
    else:
        parser = argparse.ArgumentParser(description=__doc__)
        parser.add_argument('root', type=Path)
        parser.add_argument('--skill', type=Path, default=DEFAULT_SKILL)
        parser.add_argument('--blender', type=Path, required=True)
        args = parser.parse_args()
        create(args.root.resolve(), args.skill.resolve(), args.blender.resolve())
