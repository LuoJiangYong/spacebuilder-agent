"""A single unconfirmed design overlay for a measured, axis-aligned gap and adjacent walls."""
import math
from pathlib import Path
import secrets
import shutil

from project_changes import ProjectChanges, run_native
from project_furniture import crosses, inside, intersects, rectangle
from project_review import require
from route_plan import publish
from workbench import digest, encoded, file_hash, local, read_json

EPS = .00001


def mm(x):
    n = round(x*1000)
    require(abs(n/1000-x) < EPS, '本入口只支持整毫米墙端')
    return n


def span(points, index):
    values = [p[index] for p in points]
    return min(values), max(values)


def dimensions(profiles, ends, guard):
    """Constrain motion to existing straight tails. No extrapolation around a return."""
    left, right, neighbor = profiles
    a, b = map(mm, ends)
    y1, y2 = span(right, 1)
    seam = max(p[0] for p in right)
    require(a < b < mm(seam) and y1 < y2 and len(set(map(tuple, right))) == 4
            and set(map(tuple, right)) == {(x, y) for x in (b/1000, seam) for y in (y1, y2)},
            '右墙须是完整的水平直墙段')
    tips = [p[1] for p in left if mm(p[0]) == a]
    require(max(mm(p[0]) for p in left) == a and sorted(tips) == [y1,y2], '左墙端与开口不符')
    require(any(u == [seam, y1] and v == [seam, y2] or u == [seam, y2] and v == [seam, y1]
                for u, v in zip(neighbor, neighbor[1:]+neighbor[:1]))
            and min(p[0] for p in neighbor) == seam, '找不到完整邻墙接缝')
    stop = max(mm(p[0]) for p in left if mm(p[0]) < a)
    require(b/1000 < guard < seam, '缺少右墙安装边界')
    return dict(start=a, width=b-a, low=stop+1, high=math.ceil(guard*1000-EPS)-1-(b-a),
                seam=mm(seam), sides=[y1, y2], guard=guard*1000)


def difference(info, values):
    require(isinstance(values, dict) and set(values) == {'x'} and type(values['x']) is int,
            '只接受开口左端的绝对 X 整数毫米')
    x = values['x']
    require(info['low'] <= x <= info['high'], '超出转角或侵入挂件保护范围')
    end = x+info['width']
    lo, hi = info['gap']
    return dict(ends=[x, end], offset=x-info['start'], length=info['seam']-end,
                clearance=info['guard']-end, overlap=max(0, min(end,hi)-max(x,lo)),
                deficit=info['width']-(hi-lo))


def free_gap(data, indices, ends, sides):
    (a, b), (y, v) = ends, sides
    area = [(a,y),(b,y),(b,v),(a,v)]
    center = ((a+b)/2,(y+v)/2)
    layout = data['layout']
    require(inside(center, layout['floor']) and not crosses(area, layout['floor']), '开口超出板面')
    for i, wall in enumerate(layout['walls']):
        if i not in indices:
            require(not crosses(area, wall['points']) and not inside(center, wall['points']), '其他墙段占用开口')
    require(not any(intersects(area, line) for line in layout['glass']), '玻璃占用开口')
    require(not any(intersects(area, rectangle(row['bounds'])) for row in data['rows']), '登记物件占用开口')


class Opening(ProjectChanges):
    artifacts = [('study.json', 'record'), ('reopen.json', 'proof')]

    def __init__(self, review, store, blender):
        self.review = review
        self.directory = Path(store).resolve()
        self.blender = Path(blender).resolve()
        config = read_json(local(self.directory, 'binding.json'))
        snapshot = review.snapshot
        require(config['version'] == 1 and config['mode'] == 'opening_study' and self.blender.is_file()
                and config['review'] == snapshot['snapshot_sha256'], '需显式绑定同版开口研究与 Blender')
        self.base = digest(config)
        data = snapshot['data']
        cal = data['calibration']
        op = cal['opening']
        batch = data['batches'][-1]
        self.model = local(review.root, config['model'])
        self.original = snapshot['watch'][config['model']]
        require(self.model.suffix.lower() == '.blend' and batch['sha'] == self.original
                and self.model != local(review.root, batch['model']), '需末批同摘要独立副本')
        spec = read_json(local(review.root, cal['config']))
        report = read_json(local(review.root, cal['report']))
        require(report['model_sha256'] == spec['model_sha256'] == self.original
                and report['config_sha256'] == snapshot['watch'][cal['config']]
                and spec['opening']['walls'] == op['jambs'] and spec['opening']['asset'] == op['asset'],
                '开口测量与原生依据不符')
        self.inputs = {config['model'], batch['model'], snapshot['project_ref'], cal['config'], cal['report'],
                       *spec['sources']}
        names = [*op['jambs'], config['neighbor']]
        ids = config['wall_ids']
        require(len(names) == len(set(names)) == len(set(ids.values())) == 3 and set(names) == set(ids)
                and all(isinstance(s, str) and s for s in ids.values()), '三段墙须有独立原生身份')
        walls = {w['name']: w for w in cal['structure']['walls']}
        indices = [spec['wall_profiles'][k] for k in names]
        require(len(set(indices)) == 3 and all(not walls[k]['mismatch'] and walls[k]['index'] == i
                and not walls[k]['holes'] and walls[k]['z'] == walls[names[1]]['z']
                for k,i in zip(names, indices)), '墙高、内环、映射或面积异常')
        profiles = [data['layout']['walls'][i]['points'] for i in indices]
        require(all(r[0] == r[-1] for r in profiles), '墙轮廓未闭合')
        profiles = [r[:-1] for r in profiles]
        cabinet = op['asset']
        mounts, affected, limits = {}, [], []
        for key, mount in spec['mounts'].items():
            host = mount['host']
            if host not in names and key != cabinet:
                continue
            rec = report['measurements'][key]
            require(rec['name'] == mount['root'], '挂件身份不符')
            index = names.index(host) if host in names else None
            mounts[key] = dict(**rec, **mount, host_index=index)
            if key == cabinet:
                continue
            row, = [r for r in data['rows'] if r['id'] == key]
            contact = cal['contacts'][key]
            require(index in (1,2) and rec['instance'] == key and contact['host'] == host
                    and contact['hits'] == contact['total'] > 0, '存在未覆盖的挂件或左墙依赖')
            if index == 1:
                require(mount['axis'] == 1, '挂件须位于直墙侧面')
                limits.append(rec['bounds'][0][0])
            affected.append(dict(id=key, task=row['task'], host=ids[host], label=row['label'],
                                 bounds=rec['bounds'], samples=contact['hits'], gap=contact['low']*1000,
                                 review='not_checked'))
        require(limits and cabinet in mounts and len(op['profile']) >= 2, '缺少柜体切面或挂件保护范围')
        info = dimensions(profiles, op['ends'], min(limits))
        free_gap(data, indices[:2], op['ends'], info['sides'])
        self.identity = ids[names[1]]
        self.rows = {self.identity: info}
        self.info = dict(info, id=self.identity, names=names, ids=[ids[k] for k in names], indices=indices, profiles=profiles,
                         gap=[x*1000 for x in op['gap']], levels=walls[names[1]]['z'], cabinet=op['name'],
                         cabinet_bounds=op['bounds'], affected=affected, line=cal['drawing']['line'])
        self.request = dict(ends=op['ends'], sides=info['sides'], seam=info['seam']/1000, levels=self.info['levels'],
                            floor=spec['floor'], mounts=mounts, cabinet=cabinet, heights=spec['opening']['levels'],
                            walls=[dict(name=k, id=ids[k], **report['structure'][k]) for k in names])
        self.folder = self.directory/self.base
        self.folder.mkdir(exist_ok=True)
        require(not self.folder.is_symlink(), '版本目录异常')
        self.verified = {}

    def state(self):
        state = super().state()
        state['info'] = self.info
        if state['current']:
            current = state['current']
            proof = read_json(local(self.folder, current['revision']+'/reopen.json'))
            require(proof['operation'] == current['revision'] and [mm(x) for x in proof['measured']['ends']] == current['difference']['ends'],
                    '独立重开凭据已变化')
            state['actual'] = [mm(x) for x in proof['measured']['ends']]
        if state['draft']:
            state['preview'] = difference(self.info, state['draft']['values'])
        return state

    def check_draft(self, identity, values, changes):
        require(not changes, '请先回退试改版，再从底版比较另一方案')
        require(difference(self.info, values)['offset'], '目标与原件相同')

    def apply(self, stack, draft):
        self.check_draft(draft['id'], draft['values'], stack)
        delta = difference(self.info, draft['values'])
        src = self.verify(stack)
        require(shutil.disk_usage(self.folder).free > src.stat().st_size*1.3, '空间不足以另存整屋')
        revision = 'w'+secrets.token_hex(8)
        folder = self.folder/revision
        folder.mkdir()
        request = dict(self.request, revision=revision, source=str(src), shift=delta['offset']/1000)
        measured = run_native(self.blender, folder, request, 'blender_opening.py')
        require([mm(x) for x in measured['ends']] == delta['ends'] and
                all(mm(x) == self.info['seam'] for x in measured['seam']), '开口或邻墙复验不符')
        model = file_hash(folder/'scene.blend')
        study = dict(revision=revision, review=self.review.snapshot['snapshot_sha256'], base_scene=self.original,
                     model=model, draft_operation=draft['operation'], scope='design_study', target_unit='mm',
                     status='unconfirmed', structure='unknown', adoption='pending',
                     source=self.info, target=delta, measured_m=measured,
                     pending=['cabinet_alignment','mounting','door_swing','load_bearing','site_verification'])
        publish(folder/'study.json', encoded(study))
        result = dict(id=self.identity, revision=revision, values=draft['values'], model=model, difference=delta,
                      proof=file_hash(folder/'reopen.json'),
                      record=digest(study), rays=len(measured['rays']))
        self.verify(stack)
        self.verify([result], inputs=False)
        return result
