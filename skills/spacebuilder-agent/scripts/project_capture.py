"""Freeze one explicitly selected whole-project native source independently of camera subjects."""
from pathlib import Path

from production_run import seal, sealed
from project_furniture import linear, texture_source
from project_review import Review, load_review, require
from project_stills import check_views
from workbench import digest, file_hash, local, read_json

LABELS = dict(base='整屋底版', furniture='家具试摆', feedback='反馈试色', repair='局部修复', opening='开口试改',
              merge='合版副本')


def selection(review, kind='base', case=None, view=None):
    """A selection carries immutable identities only. It never supplies a filesystem path."""
    snapshot = review.snapshot
    base = snapshot['data']['batches'][-1]['sha']
    ticket = dict(version=1, review=snapshot['snapshot_sha256'], kind=kind,
                  model=base, revision='base-'+base[:16])
    if kind != 'base':
        ticket.update(model=view['model'], revision=view['revision'], id=case['id'])
    return ticket


def watched_copy(review, sha, original):
    paths = [local(review.root, ref) for ref, saved in review.snapshot['watch'].items()
             if saved == sha and ref.lower().endswith('.blend') and ref != original]
    require(len(paths) == 1 and paths[0] != local(review.root, original), '需唯一的已登记原生副本，请核对底版和来源')
    return paths[0]


def opening_layout(layout, view):
    """Use the same two moved jambs as the comparison window. Leave the review untouched."""
    from project_opening import mm
    walls = list(layout['walls'])
    for i, index in enumerate(view['indices']):
        start, end = view['original']['ends'][i], view['proposed']['ends'][i]
        points = [[end/1000 if mm(x) == start else x, y] for x, y in walls[index]['points']]
        walls[index] = dict(walls[index], points=points)
    return dict(layout, walls=walls)


class Capture:
    def __init__(self, review, snapshot, index, ticket, *, merge_store=None, blender=None):
        self.review, self.snapshot, self.ticket = review, snapshot, ticket
        self.data = review.snapshot['data']
        self.batch = self.data['batches'][-1]
        self.kind = ticket['kind']
        require(self.kind in LABELS and ticket['review'] == review.snapshot['snapshot_sha256']
                and type(ticket['version']) is int and ticket['version'] == 1, '选版不属于当前整屋记录')
        if self.kind != 'base':
            from project_resume import Resume
            require(index, '独立方案需指定原接续目录')
            self.resume = Resume(review, snapshot, index, media=False)
        require(bool(merge_store) == (self.kind == 'merge'), '仅合版选拍需要指定对应的合版目录')
        if merge_store:
            from project_visual import open_merge
            self.merge = open_merge(self.resume, merge_store, blender)

    def resolve(self):
        batch = self.batch
        if self.kind == 'base':
            require(self.ticket == selection(self.review), '底版选择或原生摘要变化')
            return watched_copy(self.review, batch['sha'], batch['model']), None, digest(self.ticket)
        app = self.resume
        app.check_config()
        if self.kind == 'merge':
            from project_visual import resolve_merge
            path, self.receipt, self.data = resolve_merge(self.merge, self.ticket, self.review.snapshot['data'])
            return path, None, digest([self.ticket, self.receipt])
        target = self.ticket['id']
        candidates = [c for c in app.cases if c['id'] == target and
                      (c.get('pair') == '底版' if self.kind == 'feedback' else
                       'pair' not in c and c['kind'] == self.kind)]
        require(len(candidates) == 1, '所选独立方案不唯一或缺失')
        case = candidates[0]
        view, paths = app.version(case)
        require(not view.get('historical') and not view.get('draft') and
                self.ticket == selection(self.review, self.kind, case, view), '选版已撤回、过期或内容不一致')
        item = None
        if self.kind == 'repair':
            path = watched_copy(self.review, view['model'], batch['model'])
        elif self.kind == 'opening':
            directory = local(self.review.root, case['store'])
            folder = digest(read_json(local(directory, 'binding.json')))
            path = local(directory, folder+'/'+view['revision']+'/scene.blend')
            layout = opening_layout(self.review.snapshot['data']['layout'], view)
            self.data = dict(self.data, layout=layout)
        else:
            path = local(paths[1].parent, 'scene.blend')
            item = dict(view, id=target, raw=paths[0])
        lineage = digest([case, app.feedback if self.kind == 'feedback' else None, self.ticket])
        return path, item, lineage

    def bind(self, plan, *, cached=False):
        snapshot = self.review.snapshot
        require(load_review(self.snapshot)['snapshot_sha256'] == snapshot['snapshot_sha256'], '拍摄快照变化')
        self.review.scan()
        require(self.review.wait_ready(600), '整屋依据变化或未核完')
        path, item, lineage = self.resolve()
        sha = self.ticket['model']
        if not cached:
            require(file_hash(path) == sha, '原生选版内容变化')
        subjects = check_views(plan, self.data, item, independent=True)
        edited = None
        if item and item['id'] in subjects:
            edited = item['id']
            texture = texture_source(item['raw'].read_bytes())
            subjects[edited].update(tint=linear(item['values']['tint']), images=texture['images'],
                                    triangles=texture['triangles'])
        config = dict(independent=True, subjects=subjects, edited=edited,
                      registered=[r['id'] for r in self.data['rows']])
        if self.kind == 'merge':
            from project_visual import bind_materials
            bind_materials(self.review, self.receipt, subjects)
            require(not self.merge.busy() and self.merge.timeline()[0] == self.ticket['head'], '拍摄期间合版变化')
            config['visual'] = True
        binding = dict(review=snapshot['snapshot_sha256'], base=self.batch['sha'], selection=self.ticket,
                       plan={k:self.batch[k] for k in ('scene_id','scene_revision')}, lineage=lineage, test=True)
        source = dict(revision=self.ticket['revision'], sha256=sha)
        return binding, source, config, path


def initialise_selection(args):
    paths = dict(snapshot=str(args.snapshot.resolve()), root=str(args.project_root.resolve()),
                 blender=str(args.blender.resolve()), index=str(args.resume.resolve()) if args.resume else None)
    require(args.blender.is_file(), '缺少本机 Blender')
    plan, ticket = read_json(args.spec), read_json(args.selection)
    review = Review(load_review(args.snapshot), Path(paths['root']))
    if getattr(args, 'merge_store', None):
        paths['merge'] = str(args.merge_store.resolve())
    source = Capture(review, args.snapshot, paths['index'], ticket,
                     merge_store=paths.get('merge'), blender=args.blender)
    binding, model, _, _ = source.bind(plan)
    definition = dict(still_run_version='project-2', paths=paths, binding=binding, source=model, plan=plan)
    args.run.mkdir(parents=True, exist_ok=False)
    return seal(args.run/'render-run.json', definition, 'run_sha256')


def active_selection(run, blender, *, review=None, reading=None):
    doc = run.definition
    require(reading is None or (review is not None and blender is None), '迁移定位仅支持只读核对')
    paths = doc['paths'] if reading is None else reading
    record = run.folder/'render-run.json'
    require(sealed(record, 'run_sha256') == doc, '拍摄任务已变化')
    if blender is not None:
        require(Path(blender).resolve() == Path(paths['blender']) and Path(blender).is_file(), '拍摄环境与选版记录不同')
    if not hasattr(run, 'preview') or getattr(run, '_reading', None) != reading:
        snapshot = Path(paths['snapshot'])
        source = review or Review(load_review(snapshot), Path(paths['root']))
        run.preview = Capture(source, snapshot, paths['index'], doc['binding']['selection'],
                              merge_store=paths.get('merge'), blender=paths['blender'])
        run._reading = reading
    binding, source, config, path = run.preview.bind(run.plan, cached=review is not None)
    require(binding == doc['binding'] and source == doc['source'] and sealed(record, 'run_sha256') == doc,
            '拍摄期间选版或机位有变化，请留存历史并另建任务')
    sample = run.receipt('sample')
    return dict(config=config, native=sample['settings']['capture'] if sample else None), path
