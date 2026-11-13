"""Rebind C2/C3 to the new C1 and record review needs without moving asset meshes."""
import copy

from build_spatial_context import plan_ref, unique
from scene_edit import require
from validate_contracts import validate
from wall_geometry import AXES, SIGNS, EPS, near


def anchor_geometry(anchor, binding, layout, design):
    eid = anchor['owner_id']
    if eid in design['openings']:
        row = design['openings'][eid]
        if anchor['kind'] == 'axis':
            return dict(type='axis', origin=row['start'], direction=row['direction'])
        if anchor['kind'] == 'opening':
            return dict(type='opening', center=row['center'], right=row['direction'], up=[0, 0, 1],
                        width_ref=anchor['geometry']['width_ref'], height_ref=anchor['geometry']['height_ref'])
    if eid == layout['slab'] and anchor['kind'] == 'plane' and anchor['geometry']:
        geometry = anchor['geometry']
        if near(geometry['normal'], [0, 0, 1]) and abs(geometry['point'][2] - design['z']) <= EPS:
            return geometry
    if binding is not None and eid in design['geometry']['walls'] and anchor['kind'] == 'plane':
        i = next(i for i, wall in enumerate(layout['walls']) if wall['id'] == eid)
        axis, sign = AXES[i], SIGNS[i]
        wall = design['geometry']['walls'][eid]
        offset, height = binding['offset_m'], binding['height_m']
        if (EPS < offset < wall['length'] - EPS and EPS < height < wall['height'] - EPS):
            normal = [-wall['direction'][1], wall['direction'][0], 0]
            origin = wall['origin']
            p = [origin[k] + offset * wall['direction'][k] + normal[k] * wall['thickness'] / 2 for k in range(3)]
            p[2] += height
            inner = design['geometry']['boundary']
            distance = sign * (p[axis] - inner[i][axis])
            span = sign * (inner[(i + 1) % 4][axis] - inner[i][axis])
            if EPS < distance < span - EPS:
                return dict(type='plane', point=p, normal=normal)
    return None


def matches_geometry(a, b):
    return b is not None and a.keys() == b.keys() and all(
        near(v, b[k]) if isinstance(v, list) else v == b[k] for k, v in a.items())


def support_locks(plan, layout, design):
    anchors = unique(plan['anchors'], 'anchor_id')
    for aid, binding in layout.get('anchor_bindings', {}).items():
        require(aid in anchors, '锚点绑定指向不存在的 C1 锚点 · ' + aid)
        anchor = anchors[aid]
        require(anchor['owner_id'] in design['geometry']['walls'] and anchor['kind'] == 'plane',
                '内墙面锚点绑定需要明确墙段和面锚点 · ' + aid)
        old = anchor['geometry']
        require(old is None or matches_geometry(old, anchor_geometry(anchor, binding, layout, design)),
                '内墙面锚点绑定与原几何不符 · ' + aid)


def update_anchors(plan, layout, base, target, selected, measures):
    bindings = layout.get('anchor_bindings', {})
    anchors = unique(plan['anchors'], 'anchor_id')
    require(set(bindings) <= set(anchors), '锚点绑定指向不存在的 C1 锚点')
    affected = set(selected)
    if base['geometry']['boundary'] != target['geometry']['boundary']:
        affected.add(layout['room'])
    replacements = {(m['owner'], m['old_measure']): m['new_measure'] for m in measures}
    changes = []
    sid = plan['sources'][-1]['source_id']
    for aid, anchor in anchors.items():
        eid = anchor['owner_id']
        if eid not in affected:
            continue
        before = anchor['geometry']
        old = anchor_geometry(anchor, bindings.get(aid), layout, base) if before else None
        require(aid not in bindings or before is None or matches_geometry(before, old),
                '内墙面锚点绑定与原几何不符 · ' + aid)
        after = anchor_geometry(anchor, bindings.get(aid), layout, target) if before and matches_geometry(before, old) else None
        refs = [replacements.get((eid, mid), mid) for mid in anchor['measure_refs']]
        if after != before or refs != anchor['measure_refs']:
            anchor.update(geometry=after, measure_refs=refs, source_refs=[*anchor['source_refs'], sid])
        # A resize can affect the usable area even when a reference plane stays in place.
        changes.append(dict(anchor_id=aid, owner_id=eid, before=before, after=after,
                            status='recheck' if after is not None else 'unresolved'))
    dirty = {change['anchor_id'] for change in changes}
    for aid, anchor in anchors.items():
        g = anchor['geometry']
        if g and g['type'] == 'corner' and dirty.intersection(g['plane_refs']):
            anchor.update(geometry=None, source_refs=[*anchor['source_refs'], sid])
            changes.append(dict(anchor_id=aid, owner_id=anchor['owner_id'], before=g, after=None, status='unresolved'))
    return changes


def target_measure_changes(task, measures):
    """An old shared dimension is ambiguous across owners. Keep its target and flag review."""
    by_old = {}
    for m in measures:
        by_old.setdefault(m['old_measure'], []).append(m['new_measure'])
    changes = []
    for role, target in task['target_dimensions'].items():
        mid = target.get('measure_ref')
        if mid in by_old:
            changes.append(dict(role=role, original_measure=mid, candidates=by_old[mid],
                                protected=role in task['protected_dimensions'], status='recheck'))
    return changes


def downstream(original_plan, plan, records, layout, base, target, anchor_changes, measures):
    """The report describes scope changes, with old check IDs and original evidence references."""
    pref = {k: plan[k] for k in ('scene_id', 'scene_revision')}
    dirty_anchors = {row['anchor_id'] for row in anchor_changes}
    room_changed = base['geometry'] != target['geometry']
    updated = []
    impacts = []
    for record in records:
        task = copy.deepcopy(record['task'])
        prior_review = any(i['issue_id'] == 'wall-linkage-review' for i in task['unresolved'])
        task['plan_ref'] = pref
        task['task_revision'] += '.' + plan['scene_revision']
        aid = task['task_id']
        supports = [dict(target_anchor=i['target_anchor'], relation=i['relation'], status='recheck')
                    for i in task['installation'] if i['target_anchor'] in dirty_anchors]
        dimensions = target_measure_changes(task, measures)
        if (supports or dimensions) and not prior_review:
            task['unresolved'].append(dict(issue_id='wall-linkage-review', object_id=aid,
                reason='墙体联动改变了该任务的安装依据或共享尺寸，沿用原规格与保护值等待复核',
                blocks=['installation_acceptance'], resolution='核对同版 wall-changes.json 的锚点、尺寸和原检查'))
        assembly = copy.deepcopy(record.get('assembly'))
        instances = []
        stale_checks = []
        if assembly:
            assembly['task_ref'] = {k: task[k] for k in ('task_id', 'task_revision', 'design_revision')}
            assembly['receipt_id'] += '.' + plan['scene_revision']
            for item in assembly['instances']:
                item['plan_ref'] = pref
                if item['room_ref'] == layout['room'] and (room_changed or supports or dimensions):
                    instances.append(dict(instance_id=item['instance_id'], instance_revision=item['instance_revision'],
                                          status='recheck', placement='preserved'))
            reason = '墙体设计版本变化，需按新空间复核'
            # All former evaluated checks belonged to the parent C1. No old result is re-attested.
            for check in assembly['checks']:
                check['plan_ref'] = pref
                if check['status'] in ('passed', 'failed'):
                    stale_checks.append({k: v for k, v in check.items() if k != 'plan_ref'})
                    check.update(status='not_checked', reason=reason)
                    for key in ('method', 'evidence_ref', 'measured', 'threshold', 'unit'):
                        check.pop(key, None)
            assembly['user_review'] = {'status': 'pending'}
            assembly['outputs'] = []
        require(not validate(plan, task, assembly), '派生 C1/C2/C3 契约不一致 · ' + aid)
        updated.append(dict(task=task, assembly=assembly))
        impacts.append(dict(task_id=aid, previous_task_revision=record['task']['task_revision'],
                            task_revision=task['task_revision'], previous_plan=plan_ref(original_plan),
                            previous_receipt=record['assembly']['receipt_id'] if assembly else None,
                            receipt_id=assembly['receipt_id'] if assembly else None,
                            supports=supports, dimensions=dimensions, instances=instances,
                            checks=stale_checks, previous_outputs=record['assembly']['outputs'] if assembly else [],
                            status='recheck' if prior_review or supports or dimensions or instances or stale_checks else 'rebound'))
    return updated, impacts
