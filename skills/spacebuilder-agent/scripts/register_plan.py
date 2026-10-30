"""Register an explicitly annotated, planar C1 into a new C1 snapshot. No OCR or Blender."""
import argparse
import copy
import hashlib
from html import escape
import json
import math
from pathlib import Path
import sys

from jsonschema import Draft202012Validator
from jsonschema.exceptions import ValidationError
from validate_contracts import validate

SCHEMA = Path(__file__).resolve().parents[1] / 'assets/schemas/plan-registration.schema.json'
FACTORS = {'m': 1.0, 'cm': 0.01, 'mm': 0.001}


def encoded(value):
    return (json.dumps(value, ensure_ascii=False, sort_keys=True, indent=2, allow_nan=False) + '\n').encode('utf-8')


def digest(data):
    return hashlib.sha256(data).hexdigest()


def require(condition, message):
    if not condition:
        raise ValueError(message)


def finite(value):
    if isinstance(value, dict):
        for item in value.values():
            finite(item)
    elif isinstance(value, list):
        for item in value:
            finite(item)
    elif isinstance(value, float):
        require(math.isfinite(value), 'Non-finite registration number')


def source_file(root, ref):
    require(isinstance(ref, str) and bool(ref), 'Source file reference required')
    require(not any(c in ref for c in ':\\%?#') and not any(ord(c) < 32 for c in ref), 'Unsafe source path')
    require(not ref.startswith('/') and all(p not in ('', '.', '..') for p in ref.split('/')), 'Unsafe source path')
    path = (root / ref).resolve()
    require(path.is_relative_to(root.resolve()), 'Source escapes package root')
    require(path.is_file(), 'Source file missing: ' + ref)
    return path


def valid_polygon(points):
    """Reject degenerate/self-intersecting annotated room boundaries, including touches."""
    p = [tuple(v[:2]) for v in points]
    if p[0] == p[-1]:
        p.pop()
    require(len(p) >= 3 and len(set(p)) == len(p), 'Room boundary has repeated/insufficient vertices')
    area = sum(a[0]*b[1] - b[0]*a[1] for a, b in zip(p, p[1:] + p[:1]))
    require(math.isfinite(area) and area != 0, 'Room boundary has zero/invalid area')
    def cross(a, b, c):
        return (b[0]-a[0])*(c[1]-a[1]) - (b[1]-a[1])*(c[0]-a[0])
    def on(a, b, c):
        return cross(a, b, c) == 0 and all(min(a[k], b[k]) <= c[k] <= max(a[k], b[k]) for k in (0, 1))
    edges = list(zip(p, p[1:] + p[:1]))
    for i, (a, b) in enumerate(edges):
        for j, (c, d) in enumerate(edges[i+1:], i+1):
            if j == i+1 or (i == 0 and j == len(edges)-1):
                continue
            intersects = (cross(a,b,c)*cross(a,b,d) < 0 and cross(c,d,a)*cross(c,d,b) < 0)
            require(not intersects and not any((on(a,b,c), on(a,b,d), on(c,d,a), on(c,d,b))), 'Self-intersecting room boundary')


def register(plan, registration, *, package_root):
    """Return new plan, provenance report, and a self-contained bundle of frozen bytes."""
    errors = validate(plan)
    require(not errors, '\n'.join(errors))
    schema = json.loads(SCHEMA.read_text(encoding='utf-8'))
    Draft202012Validator(schema).validate(registration)
    finite(registration)
    pref = {k: plan[k] for k in ('project_id', 'scene_id', 'scene_revision')}
    require(registration['plan_ref'] == pref, 'Registration plan version mismatch')
    f = plan['coordinate_frame']
    require(f['unit'] == 'relative' and f['scale_status'] == 'unknown' and f['up'] == 'Z' and f['forward'] == '-Y', 'Input must be an unregistered relative Z-up/-Y C1')
    require(registration['input_frame_id'] == f['frame_id'], 'Input frame mismatch')
    require(registration['output_frame_id'] != f['frame_id'], 'Output frame must be new')
    require(registration['output_revision'] != plan['scene_revision'], 'Output scene_revision must be new')
    sources = {s['source_id']: s for s in plan['sources']}
    primary = sources.get(registration['source_ref'])
    require(primary is not None and primary['kind'] in ('image', 'cad', 'dimension_document'), 'Registration needs an original plan source, not a generated reference')
    require('local_ref' in primary and not primary['local_ref'].startswith('resource:'), 'Plan source must be a readable package file')
    require('sha256' in primary, 'Plan annotations must bind a frozen source sha256')
    root = Path(package_root).resolve()
    output = copy.deepcopy(plan)
    bundle, source_receipts, frozen_paths = {}, [], []
    for source in output['sources']:
        ref = source.get('local_ref')
        if not ref or ref.startswith('resource:'):
            source_receipts.append(dict(source_id=source['source_id'], status='not_read', reason='statement or unresolved resource; not file verification'))
            continue
        path = source_file(root, ref)
        data = path.read_bytes()
        sha = digest(data)
        require('sha256' not in source or source['sha256'] == sha, 'Source hash mismatch: ' + source['source_id'])
        # The frozen input C1 keeps its original refs; replay it with --package-root inputs/.
        name = 'inputs/' + ref
        bundle[name] = data
        frozen_paths.append((path, sha))
        source.update(local_ref=name, sha256=sha)
        source_receipts.append(dict(source_id=source['source_id'], status='read', original_ref=ref, file_ref=name, sha256=sha))
    rid = registration['registration_id']
    input_id, config_id = rid + '-input', rid + '-config'
    require(input_id not in sources and config_id not in sources, 'Registration evidence source ID collision')
    bundle['input-plan.json'], bundle['registration.json'] = encoded(plan), encoded(registration)
    output['sources'] += [dict(source_id=sid, kind='user_statement', local_ref=name, sha256=digest(bundle[name]), description=desc)
                          for sid, name, desc in [(input_id, 'input-plan.json', '上游C1规范化快照，非现场测绘'), (config_id, 'registration.json', '明确控制点与统一缩放的平面配准说明，非实测认证')]]
    measures = {m['measure_id']: m for m in plan['measures']}
    verified = {s['source_id'] for s in source_receipts if s['status']=='read' and sources[s['source_id']].get('sha256')}
    def evidence_available(m):
        return m['basis'] not in ('drawing', 'measured') or all(s in verified or (sources[s]['kind']=='user_statement' and bool(sources[s].get('description'))) for s in m['source_refs'])
    def target(mid):
        m = measures.get(mid)
        require(m is not None and m['quantity'] == 'length', 'Unknown/non-length measure: ' + mid)
        if m['value'] is None or m['unit'] == 'relative':
            return m, None
        require(m['unit'] in FACTORS, 'Unsupported calibration unit')
        return m, m['value'] * FACTORS[m['unit']]
    origin = registration['origin']
    sign = -1 if registration['source_y_axis'] == 'down' else 1
    dx, dy = registration['x_axis_point'][0]-origin[0], (registration['x_axis_point'][1]-origin[1])*sign
    length = math.hypot(dx, dy)
    require(math.isfinite(length) and length > 0, 'Origin and X direction points must differ')
    scale, status, calibration = 1.0, 'unknown', None
    if registration['calibration'] is not None:
        c = registration['calibration']
        m, value = target(c['measure_ref'])
        span = math.dist(c['from'], c['to'])
        require(math.isfinite(span) and span > 0, 'Calibration points must differ')
        if value is not None:
            require(math.isfinite(value) and value > 0, 'Invalid metric calibration length')
            require(evidence_available(m), 'Calibration evidence contains an unread/unfrozen resource')
            scale = value / span
            status = 'assumed' if m['basis'] in ('assumed', 'inferred') else 'known'
        calibration = dict(measure_ref=m['measure_id'], value_m=value, basis=m['basis'], confirmation=m['confirmation'], source_refs=m['source_refs'][:], source_span=span)
    require(math.isfinite(scale) and scale > 0, 'Invalid registration scale')
    ex, ey = dx/length, dy/length
    a, b, c, d = scale*ex, scale*ey*sign, -scale*ey, scale*ex*sign
    tx, ty = -a*origin[0]-b*origin[1], -c*origin[0]-d*origin[1]
    determinant = a*d - b*c
    require(math.isfinite(determinant) and determinant != 0, 'Singular registration transform')
    forward = [[a,b,tx], [c,d,ty], [0,0,1]]
    inverse = [[d/determinant,-b/determinant,(b*ty-d*tx)/determinant], [-c/determinant,a/determinant,(c*tx-a*ty)/determinant], [0,0,1]]
    finite([forward, inverse])
    locations = []
    def point(p, owner, field, object_kind):
        require(len(p) == 3 and p[2] == 0, 'F1-A only accepts planar z=0 points; elevations remain separate measures')
        result = [a*p[0]+b*p[1]+tx, c*p[0]+d*p[1]+ty, 0]
        finite(result)
        locations.append(dict(object_id=owner, object_kind=object_kind, field=field, source_ref=registration['source_ref'], source_point=p[:], target_point=result[:]))
        return result
    def vector(v):
        require(abs(sum(x*x for x in v)-1) < 1e-6, 'Geometry direction must be a unit vector')
        return [(a*v[0]+b*v[1])/scale, (c*v[0]+d*v[1])/scale, v[2]]
    def geometry(g, owner, object_kind):
        if g is not None:
            for key in ('point', 'origin', 'center'):
                if key in g:
                    g[key] = point(g[key], owner, key, object_kind)
            for key in ('normal', 'direction', 'right', 'up'):
                if key in g:
                    g[key] = vector(g[key])
    for space in output['spaces']:
        if space['boundary'] is not None:
            require(registration['source_ref'] in space['source_refs'], 'Room coordinates must refer to the selected plan source')
            valid_polygon(space['boundary'])
            space['boundary'] = [point(p, space['space_id'], 'boundary/' + str(i), 'space') for i, p in enumerate(space['boundary'])]
            space['source_refs'] = list(dict.fromkeys([*space['source_refs'], config_id]))
        space['frame_id'] = registration['output_frame_id']
    for element in output['elements']:
        if element['geometry'] is not None:
            linked = [s for s in output['spaces'] if s['space_id'] in element['space_refs']]
            require(bool(linked) and all(registration['source_ref'] in s['source_refs'] for s in linked), 'Element coordinates must belong to the selected plan source')
        geometry(element['geometry'], element['element_id'], 'element')
    for anchor in output['anchors']:
        if anchor['geometry'] is not None:
            require(registration['source_ref'] in anchor['source_refs'], 'Anchor coordinates must refer to the selected plan source')
        geometry(anchor['geometry'], anchor['anchor_id'], 'anchor')
        anchor['frame_id'] = registration['output_frame_id']
        if anchor['geometry'] is not None:
            anchor['source_refs'] = list(dict.fromkeys([*anchor['source_refs'], config_id]))
    require(bool(locations), 'No annotated planar locations to register')
    output['scene_revision'] = registration['output_revision']
    output['coordinate_frame'].update(frame_id=registration['output_frame_id'], unit='relative' if status == 'unknown' else 'm', scale_status=status)
    issue_ids = {i['issue_id'] for i in output['unresolved']}
    def issue(iid, object_id, reason, blocks):
        require(iid not in issue_ids, 'Registration issue ID collision: ' + iid)
        issue_ids.add(iid)
        output['unresolved'].append(dict(issue_id=iid, object_id=object_id, reason=reason, blocks=blocks, resolution='复核原图标注、尺度/畸变与来源；保留原版本后更新配准'))
    if status == 'unknown':
        issue(rid + '-scale', plan['scene_id'], '缺可靠尺度，输出仍为相对坐标，不将图上单位当米', ['metric_placement'])
    checks = []
    check_ids = set()
    for check in registration['dimension_checks']:
        require(check['check_id'] not in check_ids, 'Duplicate dimension check_id')
        check_ids.add(check['check_id'])
        m, expected = target(check['measure_ref'])
        span = math.dist(check['from'], check['to'])
        require(math.isfinite(span) and span > 0, 'Dimension check points must differ')
        observed = span*scale if status != 'unknown' else None
        error = abs(observed-expected) if observed is not None and expected is not None else None
        result = 'not_checked' if error is None or not evidence_available(m) else ('passed' if error <= check['tolerance_m'] else 'failed')
        checks.append(dict(**check, status=result, method='planar_distance_consistency', observed_m=observed, expected_m=expected, error_m=error, evidence_available=evidence_available(m), basis=m['basis'], confirmation=m['confirmation']))
        if result == 'failed':
            issue(rid + '-' + check['check_id'], m['measure_id'], '平面配准后的尺寸链与原数值冲突；未覆盖原尺寸', ['metric_placement', 'space_building'])
    errors = validate(output)
    require(not errors, '\n'.join(errors))
    report = dict(registration_version='1', registration_id=rid, input_plan_ref=pref,
                  output_plan_ref={k: output[k] for k in pref}, input_frame_id=f['frame_id'], output_frame=output['coordinate_frame'],
                  source_y_axis=registration['source_y_axis'], source_receipts=source_receipts, replay_package_root='inputs',
                  scale_factor=scale, scale_units='relative_per_drawing_unit' if status == 'unknown' else 'm_per_drawing_unit',
                  calibration=calibration, forward_2d=forward, inverse_2d=inverse, locations=locations, dimension_checks=checks,
                  status='needs_review' if any(c['status']=='failed' for c in checks) else ('relative_only' if status=='unknown' else ('draft' if status=='assumed' else 'registered')),
                  limits=['Planar explicit annotations only; no OCR/DWG interpretation or image-content verification.',
                          'One uniform scale does not establish absence of perspective or anisotropic distortion.',
                          'Dimension consistency is arithmetic under stated assumptions, not site/installation acceptance.',
                          'No 3D geometry, Blender, user adoption or downstream runtime verified.'])
    for path, sha in frozen_paths:
        require(digest(path.read_bytes()) == sha, 'Source changed during registration')
    return output, report, bundle


def preview(report):
    """Two diagnostic point panels, not an altered original image or workbench."""
    lines = ['<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1000 560">',
             '<rect width="1000" height="560" fill="#f8fafc"/><g font-family="sans-serif" font-size="12" fill="#172033">',
             '<text x="20" y="25">2D registration only / ' + escape(report['status']) + '</text>']
    for column, field in enumerate(('source_point', 'target_point')):
        values = [p[field] for p in report['locations']]
        xs, ys = [p[0] for p in values], [p[1] for p in values]
        extent = max(max(xs)-min(xs), max(ys)-min(ys))
        require(math.isfinite(extent), 'Diagnostic extent is not finite')
        zoom = 400 / extent if extent > 0 else 1
        label = 'source / drawing units' if column == 0 else 'C1 / ' + report['output_frame']['unit'] + ' / ' + report['output_frame']['scale_status']
        lines.append(f'<text x="{20+column*500}" y="52">{escape(label)}</text>')
        def screen(p):
            x = 35+column*500+(p[0]-min(xs))*zoom
            y = 85+((max(ys)-p[1]) if column or report['source_y_axis']=='up' else (p[1]-min(ys)))*zoom
            require(math.isfinite(x) and math.isfinite(y), 'Diagnostic coordinate is not finite')
            return x,y
        boundaries = {}
        for item in report['locations']:
            if item['field'].startswith('boundary/'):
                boundaries.setdefault(item['object_id'], []).append(screen(item[field]))
        for points in boundaries.values():
            coords = ' '.join(f'{x:.4f},{y:.4f}' for x,y in points)
            lines.append(f'<polygon points="{coords}" fill="#e9e5fa" stroke="#6d5ce7" stroke-width="1.5"/>')
        labels = set()
        for item in report['locations']:
            p = item[field]
            x,y = screen(p)
            identity = item['object_kind'] + ':' + item['object_id']
            title = escape(identity + ' / ' + item['field'] + ' / ' + str(p[:2]))
            lines.append(f'<circle cx="{x:.4f}" cy="{y:.4f}" r="3" fill="#6d5ce7"><title>{title}</title></circle>')
            if identity not in labels:
                lines.append(f'<text x="{x+5:.4f}" y="{y+14+len(labels)*13:.4f}">{escape(identity)}</text>')
                labels.add(identity)
    lines += ['<text x="20" y="540">Points are annotations; original sources remain separate. No 3D or site acceptance.</text></g></svg>']
    return ('\n'.join(lines) + '\n').encode('utf-8')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('plan', type=Path)
    parser.add_argument('--registration', type=Path, required=True)
    parser.add_argument('--package-root', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True, help='New self-contained output directory; never overwritten')
    args = parser.parse_args()
    try:
        require(not args.output.exists(), 'Output directory must be new')
        require(args.output.parent.is_dir(), 'Output parent directory must exist')
        raw_plan, raw_registration = args.plan.read_bytes(), args.registration.read_bytes()
        plan, reg = [json.loads(b.decode('utf-8-sig')) for b in (raw_plan, raw_registration)]
        result, report, bundle = register(plan, reg, package_root=args.package_root)
        require(args.plan.read_bytes() == raw_plan and args.registration.read_bytes() == raw_registration, 'Input changed during registration')
        bundle['plan.json'] = encoded(result)
        bundle['registration.svg'] = preview(report)
        report['input_file_sha256'] = dict(plan=digest(raw_plan), registration=digest(raw_registration))
        report['artifacts'] = {name: digest(data) for name, data in bundle.items()}
        args.output.mkdir()
        for name, data in bundle.items():
            path = args.output / name
            path.parent.mkdir(parents=True, exist_ok=True)
            with path.open('xb') as stream:
                stream.write(data)
            require(path.read_bytes() == data, 'Output read-back mismatch: ' + name)
        require(not validate(json.loads((args.output/'plan.json').read_text(encoding='utf-8'))), 'Output C1 validation failed')
        # Written last after all referenced artifacts have been read back.
        report_file = args.output / 'registration-report.json'
        with report_file.open('xb') as stream:
            stream.write(encoded(report))
        require(json.loads(report_file.read_text(encoding='utf-8')) == report, 'Report read-back mismatch')
    except (OSError, ValueError, KeyError, TypeError, ArithmeticError, ValidationError) as exc:
        print(str(exc), file=sys.stderr)
        return 1
    print(json.dumps(dict(output=str(args.output), status=report['status'], scope='planar_registration_only'), ensure_ascii=False))
    return 0


if __name__ == '__main__':
    sys.exit(main())
