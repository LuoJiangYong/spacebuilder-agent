"""Bind an entrance and two reviewed views to one continuous project camera move."""
import math
import re

from project_review import require
from project_visual import approved, visual
from walkthrough_path import pose, sample_frames


def bind_views(stills, view, plan):
    tour = plan['tour']
    first, second = view, tour['second_view']
    require(visual(stills) and second in stills.known and second != first,
            '跨空间导览需两张同版合版成图')
    other = stills.known[second]
    require(other['room'] == plan['room'] and set(other['subjects']) != set(plan['subjects']),
            '请选择抵达空间的两个不同展示区域')
    head = approved(stills, [first, second])
    _, middle, last = sample_frames(plan['frames'])
    start, end = tour['turn']
    require(all(type(n) is int for n in (start, end))
            and middle + 3 <= start < end <= last - 3 and end-start <= last/4,
            '转场需在中景之后，前后保留完整展示帧')
    previous = None
    for n in range(1, last+1):
        current = pose(plan['stops'], n)
        if previous:
            def direction(p):
                return math.atan2(p['target'][1]-p['eye'][1], p['target'][0]-p['eye'][0])
            yaw = math.remainder(direction(current)-direction(previous), math.tau)
            require(abs(yaw) <= math.radians(3) and math.dist(current['eye'],previous['eye']) <= .09
                    and abs(current['lens_mm']-previous['lens_mm']) <= .75, '镜头变化过快，请调整路线或时长')
        previous = current
    return dict(review=head, views=[first, second], subjects=other['subjects'])


def passage(plan, data, subjects):
    """One transverse crossing between two calibrated, axis-aligned wall faces."""
    tour = plan['tour']
    a, b = tour['opening']
    require((a[0] == b[0]) != (a[1] == b[1]), '开口须沿同一直墙横向或纵向取点')
    u = 0 if a[0] == b[0] else 1
    v, line = 1-u, a[u]
    left, right = sorted((a[v], b[v]))
    wall_rows = {row['index']: row for row in data['calibration']['structure']['walls']}
    sides = []
    for at in (left, right):
        hits = []
        for i, wall in enumerate(data['layout']['walls']):
            pts = wall['points']
            for p,q in zip(pts, pts[1:]+pts[:1]):
                if p[v] == q[v] == at and min(p[u],q[u]) <= line <= max(p[u],q[u]) and p != q:
                    hits.append(wall_rows[i])
        require(len(hits) == 1 and not hits[0]['mismatch'] and hits[0]['error'] <= .001,
                '开口边界未唯一对应校准墙段')
        sides.append(hits[0]['name'])
    require(sides[0] != sides[1], '需要开口两侧不同墙段')
    # Never bridge a wall return or glazing between two genuine but unrelated jambs.
    for edge in [w['points'] for w in data['layout']['walls']] + data['layout']['glass']:
        for p,q in zip(edge, edge[1:]+edge[:1]):
            if min(p[u],q[u]) <= line <= max(p[u],q[u]):
                if p[u] == q[u]:
                    require(max(p[v],q[v]) <= left or min(p[v],q[v]) >= right, '开口内有墙或玻璃')
                else:
                    at = p[v]+(q[v]-p[v])*(line-p[u])/(q[u]-p[u])
                    require(not left < at < right, '开口内有墙或玻璃')
    rows = {r['id']:r for r in data['rows']}
    require(tour['from_instance'] in rows and all(k in rows for k in subjects), '空间参照未登记')
    origin = rows[tour['from_instance']]
    first, mid, last = sample_frames(plan['frames'])
    start = plan['stops'][0]['eye']
    sign = 1 if start[u] > line else -1
    def side(p):
        return (p[u]-line)*sign
    lo, hi = origin['bounds']
    require(origin['room'] != plan['room'] and min(side(lo),side(hi)) > 0
            and math.hypot(*(max(lo[i]-start[i], start[i]-hi[i], 0) for i in (0,1))) <= 2
            and all(rows[k]['room'] == plan['room'] and max(map(side,rows[k]['bounds'])) < 0
                    for k in subjects), '出发参照与抵达主体须分属开口两侧的不同空间')
    radius = plan['clearance_m']
    stops = plan['stops']
    require(side(start) > radius and side(stops[-1]['eye']) < -radius
            and all(side(s['eye']) for s in stops), '起止机位需穿过开口，不得落在分界线上')
    crossings = [(x['eye'],y['eye']) for x,y in zip(stops, stops[1:]) if side(x['eye'])*side(y['eye']) < 0]
    require(len(crossings) == 1, '路线须且仅穿过该开口一次')
    p,q = crossings[0]
    at = p[v]+(q[v]-p[v])*side(p)/(side(p)-side(q))
    require(left+radius < at < right-radius and side(pose(stops,mid)['eye']) < -radius,
            '相机未从开口内部通过或到达太晚')
    frame = next(n for n in range(first,last+1) if side(pose(stops,n)['eye']) < 0)
    return dict(entry=data['rooms'][origin['room']], room=data['rooms'][plan['room']],
                walls=sides, width=right-left, position=at, frame=frame)


def check_native(plan, tour, result):
    route = result['route']
    require(set(tour['passage']['walls']) <= {s['object'] for s in route['surfaces']},
            '原生扫掠未覆盖两侧墙体')
    for k, framing in result['projections'].items():
        start,end = plan['tour']['turn']
        n = int(k)
        expected = plan['subjects'] if n < start else tour['subjects']
        if start <= n <= end:
            require(framing.get('transition') is True and framing.get('in_frame')
                    and set(framing['in_frame']) <= set(plan['subjects'] + tour['subjects']),
                    '转场中没有主体入画')
        else:
            require(set(framing['subjects']) == set(expected), '镜头与导览主体不符')


def chapters(doc):
    tour = doc['anchor']['tour']
    labels = [tour['passage']['entry'], *tour['labels']]
    require(all(re.fullmatch(r'[\u3400-\u9fffA-Za-z0-9 ·（）—-]{1,60}', s) for s in labels),
            '请核对导览展示名称')
    start,end = doc['plan']['tour']['turn']
    boundaries = [1, tour['passage']['frame'], (start+end)//2]
    return [dict(frame=n, label=label, start=at)
            for n,label,at in zip(sample_frames(doc['plan']['frames']), labels, boundaries)]
