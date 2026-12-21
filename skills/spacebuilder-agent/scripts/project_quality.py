"""Version-bound project findings and append-only, evidence-gated follow-up."""
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path
from threading import Lock

from part_review import score
from project_intake import read_archive, verify
from project_review import require, shape_state
from route_plan import publish
from workbench import digest, encoded, file_hash, local, read_json


def findings(data):
    rows = data['rows']
    definitions, checks = {}, {}
    items = []
    def add(group, target, label, result, detail, next_step, *, row=None, tab=None, proof=None):
        owner = row or {}
        items.append(dict(key=digest([group,target]), group=group, target=target, label=label,
                          result=result, detail=detail, next=next_step, instance=owner.get('id'),
                          asset=owner.get('asset'), room=owner.get('room'), version=owner.get('version'),
                          tab=tab, proof=proof))

    cal = data.get('calibration')
    if data['assumed']:
        add('basis','scale','图纸尺度','assumed','图纸单位仍为暂估，配准残差不等于实测误差。',
            '核对图纸单位、标尺和独立尺寸链。',tab='base' if cal else None)
    if not cal:
        add('basis','calibration','安装与结构','missing','未绑定同版原生测点。','在同摘要副本核对结构、宿主与安装方向。')
    repairs = data.get('recheck', {})
    revised = {i['id']:i for i in repairs.get('items', [])}
    for row in rows:
        state = shape_state(row)
        identity = row['id']
        if row.get('asset'):
            key = (row['batch'], row['asset'])
            require(definitions.setdefault(key, state) == state, '同批资产外形记录不一致')
        if state not in ('passed','native'):
            fix = revised.get(identity)
            proof = None
            if fix:
                proof = dict(mode=fix['mode'], version=fix['version'], operation=repairs['operation'],
                             meets=fix['meets'], reason=fix['reason'], limit=fix['limit'],
                             sha=fix['sha'], total=fix['total'], views=len(fix['views']))
            add('shape', identity, row['label'], state, '底版外形失败' if state=='failed' else '缺少外形检查',
                '核对原位与同机位证据，再复测。' if fix else '补同版多视图，区分遮挡和模型缺陷。',
                row=row, proof=proof)
        for check in row.get('checks', []):
            if check['id'] != 'shape' and check['status'] in ('failed','not_checked'):
                name = {'fit':'试摆','origin':'原点','glb':'交换件'}.get(check['id'], check['id'])
                add('asset', [identity, check['id']], row['label'], check['status'], name+' · 原检查记录',
                    '对照原批次资产、坐标和试摆凭据。',row=row)
    checks.update(definitions=dict(Counter(definitions.values())),
                  instances=dict(Counter(map(shape_state, rows))))
    if cal:
        op, seat, base = cal['opening'], cal['corner'], cal['structure']
        by_id = {r['id']:r for r in rows}
        history = {o['asset']:o['name'] for o in (op, seat)}
        require(len(history)==2 and not history.keys() & by_id.keys()
                and set(cal['contacts']) == by_id.keys() | history.keys(), '支撑身份与整屋不符')
        contacts = cal['contacts']
        checks.update(contacts=dict(Counter(c['state'] for c in contacts.values())), historical=len(history))
        missed = sum(not a['matched'] for a in cal['drawing']['anchors'])
        if missed:
            add('basis','anchors','图纸端点','missing',f'{missed} 个端点缺同层匹配。','检查图层和独立核对点。',tab='base')
        for wall in base['walls']:
            if wall['mismatch']:
                add('basis',['wall',wall['index']],wall['name'],'mismatch',
                    f"投影面积差 {wall['area']-wall['expected']:+.3f} m²",'核对内环和叠墙。',tab='base')
        for index in base['missing']:
            add('basis',['missing',index],f'草稿墙段 {index}','missing','未映射到已核墙段。','核对筛选范围与原生墙段。',tab='base')
        add('basis',op['asset'],op['name'],'review',
            f"洞口 {op['width']*1000:.1f} mm · 柜内净宽 {op['available']*1000:.1f} mm · 差 {op['deficit']*1000:.1f} mm",
            '核对门洞高度、对中后的楼板边界和开启净空，勿按宽度整体拉伸。',tab='opening')
        add('basis',seat['asset'],seat['name'],'review',
            '两翼实面间距 · '+' / '.join(f"{min(w['gaps'])*1000:.1f} mm" for w in seat['wings']),
            '核对两翼安装面、饰面和窗边间隙。',tab='seat')
        for key, c in contacts.items():
            if c['state']=='touch':
                continue
            row = by_id.get(key)
            label = row['label'] if row else history[key]
            gap = '无有效距离' if c['low'] is None else f"{1000*c['low']:+.2f} 至 {1000*c['high']:+.2f} mm"
            add('support',key,label,c['state'],f"{c['host']} · 命中 {c['hits']}/{c['total']} · {gap}",
                '按支撑方向复核宿主和测点，区分预留、穿插和缺面。', row=row,
                tab='contacts' if row else ('opening' if key==op['asset'] else 'seat'))
    require(len({i['key'] for i in items}) == len(items), '问题身份重复')
    return checks, items


class Quality:
    """Keep source, observation, follow-up and adoption independent."""
    def __init__(self, review, folder):
        self.review = review
        self.folder = Path(folder).absolute()
        self.record = read_archive(self.folder)
        binding = self.record['review']
        snap = review.snapshot
        require(binding and binding['snapshot']==snap['snapshot_sha256']
                and binding['base']==snap['data']['batches'][-1]['sha']
                and self.record['project']==snap['data']['project'], '档案与整屋快照不符')
        self.version = self.record['digest']
        self.data = snap['data']
        self.summary, rows = findings(self.data)
        self.items = {r['key']:r for r in rows}
        self.log = self.folder/'events'
        self.lock = Lock()
        self.safe()

    def safe(self):
        require(not any(p.is_symlink() or p.resolve()!=p for p in (self.log, *self.log.parents))
                and (not self.log.exists() or self.log.is_dir()), '跟进目录必须为独立本机目录')
        require(read_archive(self.folder)==self.record, '原档案有变化')

    def test_proof(self, item):
        group = self.data['recheck']
        key = item['instance']
        row, = [r for r in self.data['rows'] if r['id']==key]
        fix, = [r for r in group['items'] if r['id']==key]
        repair = fix['mode']=='repair'
        snap = self.review.snapshot
        total, meets = score(fix['scores'], group['rubric'])
        require(group['base']==self.record['review']['base'] and group['scene'] in snap['watch'].values()
                and fix['mode'] in ('repair','evidence') and repair==(fix['sha']!=row['sha'])
                and total==fix['total'] and meets==fix['meets'] and fix['samples']>=3
                and len({v['original'] for v in fix['views']}) >= 2,
                '复验依据与选定版本不符')
        hashes = {row['sha'], fix['sha']}
        for angle in fix['views']:
            require(bool(angle['candidate'])==repair, '对照图缺少对应版本')
            hashes.add(angle['original'])
            if repair:
                hashes.add(angle['candidate'])
        paths = {sha:ref for ref,sha in snap['watch'].items() if sha in hashes}
        require(set(paths)==hashes and all(file_hash(local(self.review.root, ref))==sha for sha,ref in paths.items()),
                '模型或复验图变化')
        return meets

    def advance(self, item, stage, action, source):
        if action=='attach':
            require(source and source in self.record['sources'], '只能引用建档时登记的资料')
        else:
            require(source=='', '动作不接受额外资料')
        if action=='reopen':
            require(stage not in ('open','reopened'), '尚无可重开的跟进')
            return 'reopened'
        require(stage not in ('verified','failed'), '先重新打开本项')
        if action=='request':
            return 'waiting'
        if action=='attach':
            return 'evidence'
        if action=='link':
            require(item['proof'] and stage!='ready', '缺少同版复验或已经关联')
            return 'ready'
        require(action=='retest' and stage=='ready' and item['proof'], '请先关联该问题的复验')
        return 'verified' if item['proof']['meets'] else 'failed'

    def history(self):
        self.safe()
        head = self.version
        stages, events = {}, []
        for n, path in enumerate(sorted(self.log.glob('*.json')),1):
            require(path.name==f'{n:08}.json' and not path.is_symlink() and path.is_file(), '跟进序号缺失或文件异常')
            event = read_json(path)
            sha = event.pop('digest')
            key = event['key']
            require(event['previous']==head and sha==digest(event) and key in self.items
                    and event['issue']==digest(self.items[key]), '跟进记录版本或内容不符')
            stages[key] = self.advance(self.items[key], stages.get(key,'open'),event['action'],event['source'])
            require(stages[key]==event['stage'], '跟进状态与动作不符')
            head = sha
            events.append(event)
        return head, stages, events

    def state(self):
        with self.review.lock:
            if self.review.failed:
                return 'history'
            if self.review.pending:
                return 'checking'
        try:
            verify(self.record, self.review.root)
        except (ValueError, OSError, KeyError, TypeError):
            return 'history'
        return 'current'

    def affected(self, failed):
        """Identify direct evidence links. Unmapped dependencies still invalidate the archive."""
        changed = {self.review.snapshot['watch'][ref] for ref in failed}
        if not changed:
            return set()
        affected = set()
        for row in self.data['rows']:
            if changed.intersection([row.get('sha'),row.get('model'),*row.get('references',[])]):
                affected.add(row['id'])
        group = self.data.get('recheck', {})
        for fix in group.get('items', []):
            if changed.intersection([fix['sha'],group['scene']]) or any(
                    changed.intersection([v['original'],v['candidate']]) for v in fix['views']):
                affected.add(fix['id'])
        return affected

    def report(self):
        head, stages, events = self.history()
        with self.review.lock:
            failed = set(self.review.failed)
        affected = self.affected(failed)
        return dict(state=self.state(),version=self.version,head=head,summary=self.summary,
                    sources=self.record['sources'],previous=self.record['previous'],missing=self.record['missing'],
                    items=[dict(r,stage=stages.get(k,'open'),affected=r['instance'] in affected)
                           for k,r in self.items.items()],events=events)

    def save(self, payload):
        require(isinstance(payload,dict) and set(payload)=={'head','version','key','action','source','note'}
                and all(isinstance(v,str) for v in payload.values()) and 0<len(payload['note'].strip())<=400,
                '请填写本次跟进说明，最多 400 字')
        with self.lock:
            head, stages, history = self.history()
            key, action = payload['key'],payload['action']
            require(payload['version']==self.version and payload['head']==head and key in self.items,
                    '工程或跟进版本已变化，请重新核对')
            item = self.items[key]
            stage = self.advance(item,stages.get(key,'open'),action,payload['source'])
            # A periodic stamp scan can coincide with the click. Wait for its actual verdict.
            require(self.review.wait_ready(10) and self.state()=='current','档案异常或核对中，暂停写入')
            if action in ('link','retest'):
                require(self.test_proof(item)==item['proof']['meets'], '复测结果不符')
            self.review.scan()
            require(self.review.wait_ready(10) and self.state()=='current','来源有变化或检查未完成')
            self.safe()
            event = dict(previous=head,key=key,issue=digest(item),action=action,source=payload['source'],
                         note=payload['note'].strip(),stage=stage,at=datetime.now(timezone.utc).isoformat())
            event['digest'] = digest(event)
            publish(self.log/f'{len(history)+1:08}.json',encoded(event))
            return self.report()
