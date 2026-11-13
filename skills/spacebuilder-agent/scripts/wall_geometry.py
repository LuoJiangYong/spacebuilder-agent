"""C1 geometry for one axis-aligned room with explicit butt joints."""
import copy
import math

from build_spatial_context import plan_ref, unique
from scene_edit import require, schema


EPS = 1e-7
MIN_WEB = .001
MIN_SOLID = 3e-5
MAX_DESIGN_M = 10000
AXES = (0, 1, 0, 1)
SIGNS = (1, 1, -1, -1)
CONTROLS = ('start', 'end', 'line', 'thickness', 'height')


def near(a, b, tolerance=EPS):
    return len(a) == len(b) and all(abs(x - y) <= tolerance for x, y in zip(a, b))


def point(axis, along, line, z):
    return [along, line, z] if axis == 0 else [line, along, z]


def direction(index):
    return point(AXES[index], SIGNS[index], 0, 0)


def layout_geometry(layout, lines, sizes, z):
    require(all(-MAX_DESIGN_M <= v <= MAX_DESIGN_M for v in [*lines, z, *(v for size in sizes for v in size)]),
            '超出当前原生米制编辑范围')
    south, east, north, west = lines
    ds, de, dn, dw = [size[0] / 2 for size in sizes]
    inner = [west + dw, south + ds, east - de, north - dn]
    outer = [west - dw, south - ds, east + de, north + dn]
    x0, y0, x1, y1 = inner
    ox0, oy0, ox1, oy1 = outer
    require(all(math.isfinite(v) for v in inner + outer) and
            all(math.isfinite(v) and v > MIN_WEB for v in (x1 - x0, y1 - y0, ox1 - ox0, oy1 - oy0)),
            '内墙面相交、室内净尺寸不足或超出数值范围')
    ends = ((ox0, ox1), (y0, y1), (ox1, ox0), (y1, y0))
    walls = {}
    for index, spec in enumerate(layout['walls']):
        a, b = ends[index]
        axis, sign = AXES[index], SIGNS[index]
        length = sign * (b - a)
        depth, height = sizes[index]
        require(all(math.isfinite(v) and v >= MIN_WEB for v in (length, depth, height)), '墙段尺寸过小或超出数值范围')
        origin = point(axis, a, lines[index], z)
        walls[spec['id']] = dict(origin=origin, direction=direction(index), length=length,
                                 thickness=depth, height=height)
    return dict(walls=walls, boundary=[[x0, y0, z], [x1, y0, z], [x1, y1, z], [x0, y1, z]],
                clear=dict(x=x1 - x0, y=y1 - y0), slab=dict(origin=[ox0, oy0, z], length=ox1 - ox0, width=oy1 - oy0))


def evidenced_source(plan, sid, readable):
    source = next((s for s in plan['sources'] if s['source_id'] == sid), {})
    return sid in readable and source.get('kind') in ('cad', 'dimension_document', 'user_statement')


def metric(measure, plan, readable):
    scale = {'m': 1, 'cm': .01, 'mm': .001}.get(measure['unit'])
    require(scale is not None and measure['value'] is not None
            and measure['basis'] in ('drawing', 'measured', 'design')
            and any(evidenced_source(plan, sid, readable) for sid in measure['source_refs']),
            '尺寸缺少可读取的米制依据 · ' + measure['measure_id'])
    return measure['value'] * scale


def opening_rows(layout, built, lines, geometry, baseline=None):
    rows = {}
    indices = {w['id']: i for i, w in enumerate(layout['walls'])}
    inner = geometry['boundary']
    for eid, opening in built.items():
        if opening['type'] != 'opening':
            continue
        host = opening['host_id']
        i = indices[host]
        axis, sign = AXES[i], SIGNS[i]
        wall = geometry['walls'][host]
        semantic_start = lines[(i - 1) % 4]
        native_start = wall['origin'][axis]
        params = dict(opening['params'])
        along = (baseline[eid]['along'] if baseline is not None else
                 params['offset'] + sign * (native_start - semantic_start))
        params['offset'] = along - sign * (native_start - semantic_start)
        u, width = params['offset'], params['width']
        low, high = params['sill'], params['sill'] + params['height']
        clear_start = sign * (inner[i][axis] - native_start)
        clear_end = sign * (inner[(i + 1) % 4][axis] - native_start)
        require(u >= clear_start + MIN_WEB - EPS and u + width <= clear_end - MIN_WEB + EPS
                and high <= wall['height'] - MIN_WEB + EPS
                and width >= MIN_WEB and params['height'] >= MIN_WEB and (low == 0 or low >= MIN_SOLID),
                '洞口尺寸超出宿主可用区、可验证范围或侵入接缝 · ' + eid)
        start = point(axis, native_start + sign * u, lines[i], wall['origin'][2] + low)
        center = point(axis, start[axis] + sign * width / 2, lines[i], start[2] + params['height'] / 2)
        rows[eid] = dict(host_id=host, along=along, direction=wall['direction'], start=start, center=center,
                         cutter_depth=wall['thickness'] + .02, **params)
    return rows


def wall_layout(plan, manifest, layout, readable):
    """Prove that explicit topology, C1 and existing builder controls agree."""
    room = layout['room']
    require(plan['coordinate_frame']['scale_status'] == 'known', '空间尺度未知或暂估')
    require(len(plan['spaces']) == 1 and plan['scope']['spaces'] == [room], '当前仅支持单房间闭合直墙')
    space = plan['spaces'][0]
    require(space['space_id'] == room and any(evidenced_source(plan, sid, readable) for sid in space['source_refs']),
            '室内边界缺少可读几何依据')
    built = unique(manifest['elements'], 'element_id')
    specs = unique(layout['walls'], 'id')
    walls = [built.get(eid) for eid in specs]
    slab = built.get(layout['slab'])
    require(set(specs) == {eid for eid, e in built.items() if e['type'] == 'wall'}
            and set(specs) == {e['element_id'] for e in plan['elements'] if e['kind'] == 'wall'}
            and slab and slab['type'] == 'slab' and {slab['element_id']} == {e['element_id'] for e in built.values() if e['type'] == 'slab'}
            and all(e['space_refs'] == [room] for e in built.values()), '缺少独立的四面直墙和一块矩形楼板，或存在共享墙／分支')
    require({e['element_id'] for e in plan['elements'] if e['kind'] == 'opening'}
            == {eid for eid, e in built.items() if e['type'] == 'opening'}, '存在未绑定的门窗洞口')
    require(not any(e['element_id'] not in built and e['geometry'] is not None for e in plan['elements']),
            '房间内存在未绑定的明确构件几何')
    elements = unique(plan['elements'], 'element_id')
    measures = unique(plan['measures'], 'measure_id')
    z = slab['origin'][2]
    require(slab['params']['thickness'] >= MIN_SOLID, '楼板过薄，缺少可验证的求值厚度')
    lines = []
    sizes = []
    for index, wall in enumerate(walls):
        axis = AXES[index]
        require(near(elements[wall['element_id']]['geometry']['direction'], direction(index))
                and abs(wall['origin'][2] - z) <= EPS, '直墙轴线顺序、水平朝向或底标高不支持 · ' + wall['element_id'])
        lines.append(wall['origin'][1 - axis])
        sizes.append([wall['params'][k] for k in ('thickness', 'height')])
    for e in built.values():
        for mid in e['source_binding']['dimensions'].values():
            metric(measures[mid], plan, readable)
        if e['type'] in ('wall', 'slab'):
            levels = [measures[mid] for mid in elements[e['element_id']]['measure_refs']
                      if measures[mid]['quantity'] == 'offset']
            require(any(abs(metric(level, plan, readable) - z) <= EPS for level in levels),
                    '墙底或楼板顶缺少同一标高依据 · ' + e['element_id'])
    geometry = layout_geometry(layout, lines, sizes, z)
    require(space['boundary'] is not None and len(space['boundary']) == 4
            and all(near(a, b) for a, b in zip(space['boundary'], geometry['boundary'])), 'C1 室内边界与墙内面不一致')
    require(abs(slab['angle']) <= EPS and near(slab['origin'], geometry['slab']['origin'])
            and near([slab['params'][k] for k in ('length', 'width')], [geometry['slab'][k] for k in ('length', 'width')]),
            '楼板外缘与墙体外缘不一致')
    require(len(set(layout['clear_measures'].values())) == 2, '房间净尺寸需要独立的 X 和 Y 尺寸依据')
    for axis, mid in layout['clear_measures'].items():
        require(mid in measures and measures[mid]['quantity'] == 'length'
                and abs(metric(measures[mid], plan, readable) - geometry['clear'][axis]) <= EPS,
                '房间净尺寸链与 C1 不一致 · ' + axis)
    for eid, wall in geometry['walls'].items():
        require(near(wall['origin'], built[eid]['origin']) and abs(wall['length'] - built[eid]['params']['length']) <= EPS,
                '墙段端部与约定接缝不一致 · ' + eid)
    opening = opening_rows(layout, built, lines, geometry)
    require(len({o['host_id'] for o in opening.values()}) == len(opening), '当前每面墙只支持一个矩形洞口')
    return dict(lines=lines, sizes=sizes, z=z, geometry=geometry, openings=opening)


def control_target(index, role):
    if role in ('start', 'end'):
        return ('line', (index + (-1 if role == 'start' else 1)) % 4)
    return (role, index)


def capability(plan, layout, readable, native):
    try:
        require(not native['profile_issues'], '原生参数或拓扑不支持 · ' + ' / '.join(native['profile_issues']))
        base = wall_layout(plan, native['manifest'], layout, readable)
        global_lock = None
    except ValueError as exc:
        base, global_lock = None, str(exc)
    locks = {}
    labels = dict(partition='隔墙缺少可读结构依据', unknown='结构未知', load_bearing='承重墙', exterior='外墙')
    for spec in layout['walls']:
        sid = spec.get('source_ref')
        if spec['structure'] != 'partition' or not evidenced_source(plan, sid, readable):
            locks[spec['id']] = labels[spec['structure']]
    return dict(base=base, global_lock=global_lock, locks=locks,
                slab_lock=None if evidenced_source(plan, layout.get('slab_source_ref'), readable) else '楼板外缘缺少设计调整依据')


def control_rows(layout, ability, manifest):
    by_id = unique(manifest['elements'], 'element_id')
    base = ability['base']
    rows = []
    for i, spec in enumerate(layout['walls']):
        eid = spec['id']
        row = by_id.get(eid, {})
        controls = {}
        own_lock = ability['global_lock'] or ability['locks'].get(eid)
        if base:
            values = dict(start=base['lines'][(i - 1) % 4], end=base['lines'][(i + 1) % 4],
                          line=base['lines'][i], thickness=base['sizes'][i][0], height=base['sizes'][i][1])
            for name, value in values.items():
                axis = 1 - AXES[i] if name == 'line' else AXES[i]
                lock = own_lock
                if name != 'height':
                    _, moving = control_target(i, name)
                    for j in (moving, (moving - 1) % 4, (moving + 1) % 4):
                        linked = layout['walls'][j]['id']
                        if not lock and linked in ability['locks']:
                            lock = '联动墙段 ' + linked + ' · ' + ability['locks'][linked]
                    lock = lock or ability['slab_lock']
                controls[name] = dict(value=value, axis='XY'[axis] if name in ('start', 'end', 'line') else None, lock=lock)
        rows.append(dict(element_id=eid, label=row.get('display_name') or eid, structure=spec['structure'],
                         source_ref=spec.get('source_ref'), lock=own_lock, controls=controls))
    return rows


def solve(layout, native, ability, operations):
    require(not ability['global_lock'], ability['global_lock'])
    base = ability['base']
    rows = unique(control_rows(layout, ability, native['manifest']), 'element_id')
    indices = {eid: i for i, eid in enumerate(rows)}
    lines, sizes = copy.deepcopy((base['lines'], base['sizes']))
    seen = set()
    for op in operations:
        eid, role = op['element_id'], op['control']
        require(eid in rows, '未知墙段 · ' + eid)
        lock = rows[eid]['controls'][role]['lock']
        require(not lock, f'{eid} · {lock}')
        require(all(-MAX_DESIGN_M <= op[k] <= MAX_DESIGN_M for k in ('from', 'to')), '目标值超出当前原生米制编辑范围')
        old = rows[eid]['controls'][role]['value']
        require(abs(old - op['from']) <= EPS, '草稿原值已过期 · ' + eid + '/' + role)
        require(abs(old - op['to']) > EPS, '目标与原值相同 · ' + eid + '/' + role)
        key = control_target(indices[eid], role)
        require(key not in seen, '所选命令写入同一连接墙线或参数，请保留一个目标')
        seen.add(key)
        target, i = key
        if target == 'line':
            lines[i] = op['to']
        else:
            sizes[i][int(target == 'height')] = op['to']
    # Keep the directed edge identities and reject reversed or collapsed loops.
    geometry = layout_geometry(layout, lines, sizes, base['z'])
    for eid, wall in geometry['walls'].items():
        if wall != base['geometry']['walls'][eid]:
            require(eid not in ability['locks'], f'联动墙段已锁定 · {eid} · {ability["locks"].get(eid)}')
    require(geometry['slab'] == base['geometry']['slab'] or not ability['slab_lock'], ability['slab_lock'])
    built = unique(native['manifest']['elements'], 'element_id')
    openings = opening_rows(layout, built, lines, geometry, base['openings'])
    return dict(lines=lines, sizes=sizes, z=base['z'], geometry=geometry, openings=openings)


def validate_selection(request, state):
    schema('wall-edit.schema.json', request)
    require(request['base_revision'] == state['revision'], '源版本已变，请重读当前模型并复核草稿')
    require(bool(request['operations']), '请选择至少一项变更')


def rebind_plan(plan, config, layout, base, target, intent_sha, intent_ref):
    """Keep prior measures as evidence and bind changed controls to new design measures."""
    plan, config, layout = copy.deepcopy((plan, config, layout))
    # Include the parent request digest so an operation ID from an earlier store cannot alias a revision.
    revision = 'wall-' + intent_sha[:20]
    plan.update(scene_revision=revision, intent='design')
    config['plan_ref'] = plan_ref(plan)
    sid = revision + '-source'
    require(sid not in {s['source_id'] for s in plan['sources']}, '设计来源身份冲突')
    plan['sources'].append(dict(source_id=sid, kind='user_statement', local_ref=intent_ref, sha256=intent_sha,
                                description='工作台所选墙体设计目标、连接计算和原版本记录'))
    existing_ids = {m['measure_id'] for m in plan['measures']}
    elements = unique(plan['elements'], 'element_id')
    revisions = []

    def measure(owner, role, old_id, value, quantity='length'):
        mid = f'{revision}-m{len(revisions) + 1:02d}'
        require(mid not in existing_ids, '设计尺寸身份冲突')
        plan['measures'].append(dict(measure_id=mid, value=value, unit='m', quantity=quantity, basis='design',
                                     confirmation='unconfirmed', source_refs=[sid], reason='直墙联动计算 · ' + role))
        revisions.append(dict(owner=owner, role=role, old_measure=old_id, new_measure=mid, value=value, unit='m'))
        return mid

    geo = target['geometry']
    selected = set()
    for binding in config['bindings']:
        eid, kind = binding['element_id'], binding['type']
        if kind == 'wall':
            old, new = base['geometry']['walls'][eid], geo['walls'][eid]
        elif kind == 'slab':
            old, new = base['geometry']['slab'], geo['slab']
        else:
            old, new = base['openings'][eid], target['openings'][eid]
        element = elements[eid]
        if old != new:
            selected.add(eid)
        if 'origin' in old and old['origin'] != new['origin']:
            element['geometry']['origin'] = new['origin'][:]
        dimensions = binding['dimensions']
        replaced = set()
        for role, old_id in dimensions.items():
            if role in old and abs(old[role] - new[role]) > EPS:
                dimensions[role] = measure(eid, role, old_id, new[role], 'offset' if role == 'offset' else 'length')
                replaced.add(old_id)
        if replaced:
            element['measure_refs'] = [mid for mid in element['measure_refs'] if mid not in replaced or mid in dimensions.values()]
            element['measure_refs'] += [mid for mid in dimensions.values() if mid not in element['measure_refs']]
    selected.update(eid for eid, row in target['openings'].items() if row['host_id'] in selected)
    space = plan['spaces'][0]
    if space['boundary'] != geo['boundary']:
        space['boundary'] = copy.deepcopy(geo['boundary'])
        space['source_refs'].append(sid)
    for axis, old_id in layout['clear_measures'].items():
        if abs(base['geometry']['clear'][axis] - geo['clear'][axis]) > EPS:
            layout['clear_measures'][axis] = measure(layout['room'], 'clear_' + axis, old_id, geo['clear'][axis])
    return plan, config, layout, revisions, selected
