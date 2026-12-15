"""Bind measured structure and installation samples to a new read-only review."""
import math
from pathlib import Path

from project_review import load_review, require
from workbench import changed, digest, encoded, file_hash, health, local, read_json


EPS = 1e-5  # numerical coincidence in m, never an installation tolerance


def scalar(value):
    require(type(value) in (int, float) and math.isfinite(value), 'Expected finite coordinate')
    return value


def span(mesh, axis):
    values = [scalar(p[axis]) for p in mesh['vertices']]
    return [min(values), max(values)]


def plane_area(mesh, *, bottom=False):
    vertices = mesh['vertices']
    z = span(mesh, 2)[0 if bottom else 1]
    area = 0
    for face in mesh['faces']:
        require(all(type(i) is int and 0 <= i < len(vertices) for i in face), 'Invalid mesh index')
        a, b, c = [vertices[i] for i in face]
        if all(abs(v[2]-z) <= EPS for v in (a, b, c)):
            area += abs((b[0]-a[0])*(c[1]-a[1]) - (b[1]-a[1])*(c[0]-a[0])) / 2
    require(bottom or area > 0, 'Missing horizontal face')
    return area


def profile_error(mesh, ring):
    points = [v[:2] for v in mesh['vertices']]
    return max(min(math.dist(v, q) for q in other)
               for group, other in [(points, ring), (ring, points)] for v in group)


def structure(spec, meshes, layout):
    floor, finish, ceiling = [meshes[spec[k]] for k in ('floor', 'finish', 'ceiling')]
    levels = [span(m, 2) for m in (floor, finish, ceiling)]
    walls = []
    profiles = spec['wall_profiles']
    require(profiles and len(set(profiles.values())) == len(profiles), 'Ambiguous wall mapping')
    for name, idx in profiles.items():
        require(type(idx) is int and 0 <= idx < len(layout['walls']), 'Unknown wall')
        source = layout['walls'][idx]
        mesh = meshes[name]
        delta = profile_error(mesh, source['points'])
        area = plane_area(mesh)
        z = span(mesh, 2)
        walls.append(dict(name=name, index=idx, error=delta, area=area, expected=source['area'],
                          holes=len(source['holes']), z=z,
                          mismatch=delta > EPS or abs(source['area']-area) > EPS or
                          abs(z[0]-levels[0][1]) > EPS or abs(z[1]-levels[2][0]) > EPS))
    glass = []
    for name, ends in zip(spec['glass'], layout['glass'], strict=True):
        mesh = meshes[name]
        axis = int(abs(ends[1][1]-ends[0][1]) > abs(ends[1][0]-ends[0][0]))
        center = sum(span(mesh, 1-axis))/2
        error = max(max(abs(a-b) for a, b in zip(span(mesh, axis), sorted(p[axis] for p in ends))),
                    max(abs(p[1-axis]-center) for p in ends))
        glass.append(dict(name=name, error=error, z=span(mesh, 2)))
    return dict(levels=levels, walls=walls, glass=glass, surfaces=[spec[k] for k in ('floor','finish','ceiling')],
                floor_area=plane_area(floor), floor_error=profile_error(floor, layout['floor']),
                ceiling_error=profile_error(ceiling, layout['floor']), underside_area=plane_area(ceiling, bottom=True),
                storey=scalar(spec['floor_to_floor']), clear=levels[2][0]-levels[0][1],
                closure=levels[2][1]-levels[0][1]-spec['floor_to_floor'],
                missing=sorted(set(range(len(layout['walls'])))-set(profiles.values())))


def drawing(spec, segments, project, graph):
    origin, scale = spec['origin'], scalar(spec['units_per_m'])
    require(scale > 0 and origin == graph['coordinates']['cad_origin'][:2], 'Wrong CAD origin or scale')
    def convert(p):
        return [(v-o)/scale for v, o in zip(p[:2], origin, strict=True)]
    op = spec['opening']
    door = segments[op['line']]
    layer = door['layer'].rsplit('$', 1)[0]
    require('DOOR' in door['layer'].upper(), 'Expected a door line')
    edges = sorted(map(convert, door['points']))
    a, b = edges
    require(abs(a[1]-b[1]) <= EPS and b[0]-a[0] > EPS, 'Expected door along X')
    for idx, point in zip(op['jambs'], edges, strict=True):
        jamb = segments[idx]
        p, q = map(convert, jamb['points'])
        require(jamb['layer'].rsplit('$', 1)[0] == layer and 'WALL' in jamb['layer'].upper()
                and abs(p[0]-q[0]) <= EPS and abs(p[1]-q[1]) > EPS
                and min(math.dist(x, point) for x in (p, q)) <= EPS, 'CAD jamb not connected')
    # Only endpoints in the same design layer family. Coincident unrelated plans are not controls.
    candidates = [(convert(p), i) for i, seg in enumerate(segments)
                  if seg['layer'].rsplit('$', 1)[0] == layer and seg['layer'].endswith(('WALL', 'WINDOW'))
                  for p in seg['points']]
    anchors = []
    for item in project['controls'] + project['probes']:
        error, index, endpoint = min((math.dist(item[:2], p), i, p) for p, i in candidates)
        anchors.append(dict(xy=item[:2], segment=index, endpoint=endpoint, error=error,
                            matched=error <= graph['coordinates']['snap_tolerance_m']))
    return dict(edges=edges, layer=layer, line=op['line'], jambs=op['jambs'], anchors=anchors,
                origin=origin, units_per_m=scale, snap=graph['coordinates']['snap_tolerance_m'])


def support(item, record, meshes=None):
    axis, sign = item['axis'], item['sign']
    require(axis in (0, 1, 2) and sign in (-1, 1) and record['samples'], 'Invalid support direction or samples')
    gaps, patches = [], item.get('patches')
    if patches is not None:
        require(axis == 2 and sign == -1 and len(patches) == len(record['samples'])
                and patches[0][0] == item['host'], 'Unbound rim samples')
    for index, (point, surface) in enumerate(record['samples']):
        if patches:
            host, x, y = patches[index]
            require(host in meshes and [x, y] == point[:2], 'Wrong support patch')
            if point[2] is None:
                require(surface is None, 'Missing rim')
                continue
        require(len(point) == 3 and all(scalar(lo)-EPS <= scalar(v) <= scalar(hi)+EPS
                for lo, v, hi in zip(record['bounds'][0], point, record['bounds'][1], strict=True)),
                'Contact outside evaluated mesh')
        require(patches or abs(point[axis]-record['bounds'][int(sign > 0)][axis]) <= .0005+EPS,
                'Not an extreme point')
        if surface is not None:
            if axis == 2 and sign == 1 and abs(scalar(surface)-span(meshes[item['host']], 2)[0]) > EPS:
                # An open extrusion can return the far cap instead of an underside.
                continue
            gaps.append((scalar(surface)-point[axis])*sign)
    n = len(record['samples'])
    return dict(host=item['host'], patches=list(dict.fromkeys(p[0] for p in patches or [])),
                mode=item['mode'], axis=axis, sign=sign, total=n, hits=len(gaps),
                low=min(gaps) if gaps else None, high=max(gaps) if gaps else None,
                state='missing' if len(gaps) != n else 'overlap' if min(gaps) < -EPS else
                      'gap' if min(gaps) > EPS else 'touch')


def opening(op, record, cad, meshes, finish):
    lo, hi = record['bounds']
    left, right = [meshes[k] for k in op['walls']]
    ends = [span(left, 0)[1], span(right, 0)[0]]
    for mesh, x, point in zip([left, right], ends, cad['edges'], strict=True):
        side = [v for v in mesh['vertices'] if abs(v[0]-x) <= EPS]
        require(abs(point[0]-x) <= cad['snap'] and
                min(abs(v[1]-point[1]) for v in side) <= cad['snap'] and
                any(all(abs(mesh['vertices'][i][0]-x) <= EPS for i in tri) for tri in mesh['faces']),
                'Opening face not tied to CAD jamb')
    width = ends[1]-ends[0]
    require(width > 0 and len(set(op['levels'])) >= 2, 'Need distinct opening levels')
    profile = []
    for z, segments in zip(op['levels'], record['sections'], strict=True):
        require(lo[2] < z < hi[2], 'Section outside cabinet')
        before = [scalar(b) for a, b in segments if b < op['seed']]
        after = [scalar(a) for a, b in segments if a > op['seed']]
        require(before and after and not any(a <= op['seed'] <= b for a, b in segments),
                'Opening missing or blocked at a measured level')
        profile.append([z, max(before), min(after)])
    a, b = max(x[1] for x in profile), min(x[2] for x in profile)
    require(a < b and len(set(op['stations'])) >= 2, 'Ambiguous opening')
    tops = []
    for x, spans in zip(op['stations'], record['lintels'], strict=True):
        require(a < x < b and spans and spans[0][0] > max(op['levels']), 'Missing or blocked lintel')
        tops.append(scalar(spans[0][0]))
    shift = (sum(ends)-a-b)/2
    return dict(name=record['name'], parts=record['parts'], bounds=record['bounds'], ends=ends, width=width, profile=profile,
                jambs=op['walls'], height=min(tops)-finish, gap=[a, b], available=b-a, shift=shift,
                bottom=lo[2]-finish, back=min(v[1] for mesh in [left, right] for v in mesh['vertices'])-hi[1],
                depth=hi[1]-lo[1], top=hi[2], spill=lo[0]+shift,
                overlap=max(0, min(b, ends[1])-max(a, ends[0])), deficit=width-(b-a))


def corner(spec, record, meshes):
    wings = []
    for side, pairs in zip(spec['sides'], record['wings'], strict=True):
        axis, stations = side['axis'], side['stations']
        require(axis in (0, 1) and len(set(stations)) >= 2 and len(pairs) == len(stations)
                and stations == sorted(stations), 'Invalid wing stations')
        gaps = [scalar(a)-scalar(b) for a, b in pairs]
        slope = (gaps[-1]-gaps[0])/(stations[-1]-stations[0])
        wings.append(dict(**side, gaps=gaps, angle=math.degrees(math.atan(slope)),
                          plane=span(meshes[side['host']], axis)[1]))
    require(sorted(w['axis'] for w in wings) == [0, 1], 'Need two perpendicular wings')
    return dict(name=record['name'], parts=record['parts'], wings=wings, bounds=record['bounds'])


def calibrate(spec, report, snapshot, project, graph, segments):
    data = snapshot['data']
    require(spec['calibration_version'] == report['probe_version'] == 1
            and 'calibration' not in data and spec['review_sha256'] == snapshot['snapshot_sha256']
            and report['model_sha256'] == spec['model_sha256'] == data['batches'][-1]['sha'],
            'Stale review, native model or measurement')
    mounts, measures = spec['mounts'], report['measurements']
    rows = {row['id']: row for row in data['rows']}
    extra = {spec[k]['asset'] for k in ('opening', 'corner')}
    require(len(extra) == 2 and not extra.intersection(rows) and set(mounts) == set(measures) == rows.keys() | extra
            and len({x['root'] for x in mounts.values()}) == len(mounts), 'Incomplete or ambiguous scope')
    meshes = report['structure']
    require(set(meshes) == set(spec['structure']), 'Incomplete structure')
    contacts = {}
    for key, item in mounts.items():
        record = measures[key]
        require(record['name'] == item['root'] and record['parts'] > 0, 'Wrong root')
        if key in rows:
            require(record['instance'] == key and all(abs(scalar(x)-y) <= 1e-5
                    for a, b in zip(record['matrix'], rows[key]['placement'], strict=True)
                    for x, y in zip(a, b, strict=True)), 'Instance or placement mismatch')
        else:
            require(record['asset'] == key and not record['instance'], 'Expected historical asset root')
        contacts[key] = support(item, record, meshes)
    base = structure(spec, meshes, data['layout'])
    cad = drawing(spec, segments, project, graph)
    op, seat = spec['opening'], spec['corner']
    door = opening(op, measures[op['asset']], cad, meshes, base['levels'][1][1])
    door['spill'] -= span(meshes[spec['floor']], 0)[0]
    controls = sorted(cad['anchors'][:2], key=lambda a: a['xy'][0])
    if all(a['matched'] for a in controls):
        def chain(points):
            require(points == sorted(points), 'Controls must bracket door')
            return [b-a for a, b in zip(points, points[1:])]
        cad['chain'] = dict(
            drawing=chain([controls[0]['endpoint'][0], *(p[0] for p in cad['edges']), controls[1]['endpoint'][0]]),
            model=chain([controls[0]['xy'][0], *door['ends'], controls[1]['xy'][0]]))
    return dict(version=1, basis=spec['review_sha256'], blender=report['blender'], build=report['build'],
                structure=base, drawing=cad, contacts=contacts, opening=dict(**door, asset=op['asset']),
                corner=dict(**corner(seat, measures[seat['asset']], meshes), asset=seat['asset']),
                field_status='unknown')


def build_calibration(base, root, config, measured, output):
    root = Path(root).resolve()
    snapshot = load_review(base)
    watch = dict(snapshot['watch'])

    def bind(path):
        ref = Path(path).resolve().relative_to(root).as_posix()
        source = local(root, ref)
        sha = file_hash(source)
        require(sha and watch.setdefault(ref, sha) == sha, 'Conflicting evidence')
        return ref

    source = bind(Path(base)/'review.json')
    require(read_json(local(root, source)) == snapshot, 'Base changed while loading')
    spec_ref, report_ref = bind(config), bind(measured)
    spec, report = read_json(local(root, spec_ref)), read_json(local(root, report_ref))
    require(report['config_sha256'] == watch[spec_ref] and spec['segments'] in spec['sources'],
            'Unbound calibration or drawing')
    for ref, sha in spec['sources'].items():
        require(sha and watch.setdefault(ref, sha) == sha, 'Evidence pins disagree')
    project = read_json(local(root, snapshot['project_ref']))
    graph = read_json(local(root, project['geometry']))
    result = calibrate(spec, report, snapshot, project, graph, read_json(local(root, spec['segments'])))
    result.update(config=spec_ref, report=report_ref)
    snapshot['data']['calibration'] = result
    snapshot['watch'] = watch
    snapshot.pop('snapshot_sha256')
    snapshot['snapshot_sha256'] = digest(snapshot)
    conflicts = changed(snapshot, health(snapshot, root))
    require(not conflicts, 'Source changed: ' + str(conflicts))
    output.mkdir(parents=True, exist_ok=False)
    with (output/'review.json').open('xb') as f:
        f.write(encoded(snapshot))
    return load_review(output)
