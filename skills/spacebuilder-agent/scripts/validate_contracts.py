"""Validate a C1/C2/C3 snapshot bundle; never opens referenced assets or runs Blender."""
import argparse
import json
import math
from pathlib import Path
import re
import sys

from jsonschema import Draft202012Validator
from referencing import Registry, Resource

SCHEMAS = Path(__file__).resolve().parents[1] / 'assets' / 'schemas'


def validate(plan, task=None, assembly=None):
    errors = []
    def require(condition, message):
        if not condition:
            errors.append(message)

    registry = Registry()
    schemas = {}
    for name in ('common', 'space-plan', 'asset-task', 'asset-assembly'):
        path = SCHEMAS / (name + '.schema.json')
        schema = json.loads(path.read_text(encoding='utf-8'))
        Draft202012Validator.check_schema(schema)
        schema['$id'] = path.as_uri()
        schemas[name] = schema
        registry = registry.with_resource(path.as_uri(), Resource.from_contents(schema))
    for name, data in [('space-plan', plan), ('asset-task', task), ('asset-assembly', assembly)]:
        if data is not None:
            for error in Draft202012Validator(schemas[name], registry=registry).iter_errors(data):
                errors.append(f'{name}/{"/".join(map(str, error.absolute_path))}: {error.message}')
    if errors:
        return errors
    require(assembly is None or task is not None, 'assembly requires its task')
    if errors:
        return errors

    def unique(items, key, label):
        ids = [x[key] for x in items]
        require(len(ids) == len(set(ids)), f'{label}: duplicate {key}')
        return {x[key]: x for x in items}

    def walk(value, key=''):
        if isinstance(value, dict):
            for k, v in value.items():
                walk(v, k)
        elif isinstance(value, list):
            for v in value:
                walk(v, key)
        elif isinstance(value, float):
            require(math.isfinite(value), 'non-finite number')
        elif isinstance(value, str) and key in ('local_ref', 'file_ref', 'evidence_ref'):
            # resource: is an opaque ID, never resolved by this checker.
            valid = bool(re.fullmatch(r'resource:[A-Za-z0-9._-]+', value))
            if not valid:
                valid = (not value.startswith(('/', '\\')) and not re.search(r'[:\\%?#\x00-\x1f]', value)
                         and all(p not in ('', '.', '..') for p in value.split('/')))
            require(valid, f'unsafe package reference: {value!r}')
    for data in (plan, task, assembly):
        walk(data)

    def frame(f):
        require(f['up'].lstrip('-') != f['forward'].lstrip('-'), 'frame axes must differ')
        require((f['unit'] == 'relative') == (f['scale_status'] == 'unknown'), 'unknown scale requires relative unit')
    frame(plan['coordinate_frame'])
    sources = unique(plan['sources'], 'source_id', 'sources')
    measures = unique(plan['measures'], 'measure_id', 'measures')
    spaces = unique(plan['spaces'], 'space_id', 'spaces')
    elements = unique(plan['elements'], 'element_id', 'elements')
    anchors = unique(plan['anchors'], 'anchor_id', 'anchors')
    unique(plan['unresolved'], 'issue_id', 'unresolved')
    owners = set(spaces) | set(elements)
    require(not set(spaces) & set(elements), 'space and element IDs collide')
    def refs(values, known, label):
        for v in values:
            require(v in known, f'{label}: unresolved {v}')
    def measure(m):
        refs(m['source_refs'], sources, 'measure source')
        if m['basis'] in ('measured', 'drawing'):
            require(bool(m['source_refs']), 'measured/drawing requires source')
            require(all(sources.get(s, {}).get('kind') != 'generated_reference' for s in m['source_refs']), 'generated reference is not measured/drawing evidence')
    for m in measures.values():
        measure(m)
    refs(plan['scope']['spaces'], spaces, 'scope')
    for s in spaces.values():
        require(s['frame_id'] == plan['coordinate_frame']['frame_id'], 'space frame mismatch')
        refs(s['source_refs'], sources, 'space source')
    for e in elements.values():
        refs(e['space_refs'], spaces, 'element space')
        refs(e['measure_refs'], measures, 'element measure')

    def check_anchors(items, owner_ids, frame_id, measure_map):
        for a in items.values():
            require(a['owner_id'] in owner_ids, 'anchor owner missing')
            require(a['frame_id'] == frame_id, 'anchor frame mismatch')
            refs(a['measure_refs'], measure_map, 'anchor measure')
            refs(a['source_refs'], sources, 'anchor source')
            g = a['geometry']
            if g is None:
                continue
            require(g['type'] == a['kind'], 'anchor kind/geometry mismatch')
            for key in ('normal', 'direction', 'right', 'up'):
                if key in g:
                    require(abs(sum(x*x for x in g[key]) - 1) < 1e-6, 'anchor direction must be unit vector')
            if g['type'] == 'opening':
                require(abs(sum(x*y for x,y in zip(g['right'], g['up']))) < 1e-6, 'opening axes must be orthogonal')
                refs([g['width_ref'], g['height_ref']], measure_map, 'opening measure')
            if g['type'] == 'corner':
                require(len(set(g['plane_refs'])) == 2, 'corner requires distinct planes')
                for p in g['plane_refs']:
                    require(p in items and items[p]['kind'] == 'plane', 'corner plane missing')
    check_anchors(anchors, owners, plan['coordinate_frame']['frame_id'], measures)
    pref = {k: plan[k] for k in ('scene_id', 'scene_revision')}
    if task is None:
        return errors
    require(task['project_id'] == plan['project_id'], 'task project mismatch')
    require(task['plan_ref'] == pref, 'task plan revision mismatch')
    local_measures = dict(measures)
    target_measures = {}
    for axis, d in task['target_dimensions'].items():
        if 'measure_ref' in d:
            refs([d['measure_ref']], measures, 'target dimension')
        else:
            measure(d)
            require(d['basis'] in ('design', 'unknown'), 'inline target must be independent design or unknown')
            require(d['measure_id'] not in local_measures, 'inline measure ID collision')
            local_measures[d['measure_id']] = d
        m = measures.get(d.get('measure_ref'), d)
        target_measures[axis] = m
        require(m.get('quantity') == 'length', 'target dimension requires length measure')
    parts = unique(task['parts'], 'part_id', 'parts')
    aa = unique(task['asset_anchors'], 'anchor_id', 'asset anchors')
    # Task local frame is stable and distinct from the scene frame.
    check_anchors(aa, set(parts) | {task['asset_id']}, 'asset-local', local_measures)
    for i in task['installation']:
        refs([i['source_anchor']], aa, 'installation source')
        refs([i['target_anchor']], anchors, 'installation target')
        kind = {'align_opening':'opening', 'fit_corner':'corner', 'on_floor':'plane', 'align_plane':'plane'}[i['relation']]
        require(aa.get(i['source_anchor'], {}).get('kind') == kind and anchors.get(i['target_anchor'], {}).get('kind') == kind, 'installation anchor kind mismatch')
    unique(task['references'], 'reference_id', 'references')
    acceptance = unique(task['acceptance'], 'check_id', 'acceptance')
    gen = task['reference_generation']
    require(len(gen['requested_views']) == len(set(gen['requested_views'])), 'duplicate requested view')
    require(gen['choice'] == gen['effective_choice'], 'choice must record winning specificity')
    if gen['choice'] != 'on':
        require(gen['status'] == 'not_requested', 'disabled/undecided generation must not run')
    else:
        require('execution' in gen and bool(gen['requested_views']), 'enabled generation requires execution and views')
    for r in task['references']:
        refs([r['source_ref']], sources, 'reference source')
        require(r['design_revision'] == task['design_revision'], 'reference design revision mismatch')
        if r['origin'] == 'generated':
            require(sources.get(r['source_ref'], {}).get('kind') == 'generated_reference', 'generated reference provenance mismatch')
    if gen['status'] in ('generated', 'checked'):
        require(any(r['origin'] == 'generated' for r in task['references']), 'generated status requires generated references')
        generated = [r for r in task['references'] if r['origin'] == 'generated']
        for r in generated:
            require('local_ref' in sources.get(r['source_ref'], {}), 'generated image requires file/resource reference')
        if gen['status'] == 'checked':
            require(all(r['status'] == 'checked' for r in generated), 'checked generation contains unchecked/conflicting image')
            require(set(gen['requested_views']) <= {r['view'] for r in generated if r['status']=='checked'}, 'checked generation missing requested views')
    if gen['status'] == 'needs_revision' or any(r['status'] == 'needs_revision' for r in task['references']):
        require(task['production']['status'] in ('planned','needs_revision'), 'inconsistent views block production')
    if task['production']['route'] == 'hybrid':
        require(bool(parts) and all('route' in p and p['route'] != 'hybrid' for p in parts.values()), 'hybrid requires concrete part routes')
    if assembly is None:
        return errors
    require(assembly['project_id'] == plan['project_id'], 'assembly project mismatch')
    require(assembly['task_ref'] == {k: task[k] for k in ('task_id','task_revision','design_revision')}, 'receipt task revision mismatch')
    require(assembly['asset_id'] == task['asset_id'], 'receipt asset mismatch')
    unique(assembly['source_files'], 'file_ref', 'source files')
    checks = unique(assembly['checks'], 'check_id', 'checks')
    instances = unique(assembly['instances'], 'instance_id', 'instances')
    unique(assembly['outputs'], 'artifact_id', 'outputs')
    for name in ('source_frame','normalized_frame'):
        if name in assembly:
            frame(assembly[name])
    def matrix(t):
        require(t['matrix'][3] == [0,0,0,1], 'transform must be affine')
        m = t['matrix']
        determinant = (m[0][0]*(m[1][1]*m[2][2]-m[1][2]*m[2][1])
                       -m[0][1]*(m[1][0]*m[2][2]-m[1][2]*m[2][0])
                       +m[0][2]*(m[1][0]*m[2][1]-m[1][1]*m[2][0]))
        require(math.isfinite(determinant) and determinant != 0, 'transform must be invertible')
    if 'normalization' in assembly:
        n = assembly['normalization']; matrix(n)
        require(n['from_frame'] == assembly['source_frame']['frame_id'] and n['to_frame'] == assembly['normalized_frame']['frame_id'], 'normalization frame mismatch')
        require(n['already_applied'] is True, 'recorded normalization must be applied exactly once')
        require(assembly['normalized_frame'] == {**plan['coordinate_frame'], 'frame_id':'asset-local'}, 'normalized frame must match project conventions')
    if instances:
        require('normalization' in assembly, 'instances require normalization record')
    if 'observed' in assembly:
        observed_anchors = unique(assembly['observed']['anchors'], 'anchor_id', 'observed anchors')
        check_anchors(observed_anchors, set(parts) | {task['asset_id']}, 'asset-local', local_measures)
    for i in instances.values():
        require(i['asset_ref'] == {k: assembly[k] for k in ('asset_id','asset_revision')}, 'instance asset version mismatch')
        require(i['plan_ref'] == pref, 'instance plan revision mismatch')
        refs([i['room_ref']], spaces, 'instance room')
        matrix(i['fit']); matrix(i['placement'])
        require(i['fit']['from_frame'] == 'asset-local' and i['fit']['to_frame'] == i['placement']['from_frame'] and i['placement']['to_frame'] == plan['coordinate_frame']['frame_id'], 'instance transform chain mismatch')
    for c in checks.values():
        refs([c['check_id']], acceptance, 'check definition')
        require(c['plan_ref'] == pref and c['asset_revision'] == assembly['asset_revision'], 'stale check version')
        if c['status'] in ('passed', 'failed'):
            require(c['method'] == acceptance.get(c['check_id'], {}).get('method'), 'check method mismatch')
        method = acceptance.get(c['check_id'], {}).get('method')
        if c['status'] == 'passed' and method in ('dimension_measurement', 'protected_dimension_measurement'):
            axes = task['protected_dimensions'] if method == 'protected_dimension_measurement' else list(target_measures)
            require(bool(axes), 'dimension pass requires explicit target dimensions')
            require(plan['coordinate_frame']['scale_status'] == 'known', 'metric dimension pass requires known scale')
            for axis in axes:
                m = target_measures[axis]
                require(m['value'] is not None and m['unit'] != 'relative' and m['basis'] in ('measured', 'drawing', 'design'),
                        'metric dimension pass requires evidenced targets: '+axis)
                require(assembly.get('observed', {}).get('dimensions', {}).get(axis) is not None,
                        'dimension pass requires observed dimension: '+axis)
        if c['status'] == 'passed' and acceptance.get(c['check_id'], {}).get('method') in ('anchor_distance','fit_corner','align_opening'):
            require(plan['coordinate_frame']['scale_status'] == 'known', 'precise installation cannot pass unknown/assumed scale')
            require(bool(task['installation']) and 'observed' in assembly, 'installation pass requires installation and observations')
            observed = {a['anchor_id']:a for a in assembly.get('observed',{}).get('anchors',[])}
            for i in task['installation']:
                require(i['tolerance'] is not None and anchors.get(i['target_anchor'],{}).get('geometry') is not None and observed.get(i['source_anchor'],{}).get('geometry') is not None, 'installation pass missing tolerance or geometry')
    if assembly['lifecycle'] in ('checked','assembled'):
        require(all(not a['required'] or k in checks for k,a in acceptance.items()), 'required checks must have explicit statuses')
    if assembly['user_review']['status'] != 'pending':
        require(all(k in assembly['user_review'] for k in ('scope','evidence_ref')), 'user review requires scope and evidence')
    for o in assembly['outputs']:
        require(o['derivation'] == {'asset_revision':assembly['asset_revision'],'plan_ref':pref}, 'output derivation mismatch')
    return errors


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('plan', type=Path)
    parser.add_argument('--task', type=Path)
    parser.add_argument('--assembly', type=Path)
    args = parser.parse_args()
    try:
        data = [json.loads(p.read_text(encoding='utf-8-sig')) if p else None for p in (args.plan,args.task,args.assembly)]
        errors = validate(*data)
    except (OSError, ValueError) as exc:
        errors = [str(exc)]
    print(json.dumps({'valid':not errors,'errors':errors,'scope':'contract_only'},ensure_ascii=False,indent=2))
    return 1 if errors else 0


if __name__ == '__main__':
    sys.exit(main())
