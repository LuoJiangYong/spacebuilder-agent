"""One read-only project index. Never infer adoption or choose the latest directory."""
from pathlib import Path
import re

from project_changes import read_history
from project_capture import selection, watched_copy
from project_comparison import Comparison
from project_gallery import Gallery, image_bytes
from project_preview import ObjectPreview
from project_review import load_review, require, shape_state
from project_walkthrough import ProjectMovie
from workbench import digest, encoded, local, read_json

INVALID = (ValueError, OSError, KeyError, IndexError, TypeError, AttributeError, OverflowError)
LABELS = {'furniture': '试摆', 'repair': '修复', 'opening': '开口试改'}


class Resume(Comparison):
    def __init__(self, review, snapshot, index, *, media=True, portable=False):
        self.portable = portable
        self.index = Path(index)
        self.snapshot = Path(snapshot)
        plan = self.plan = read_json(self.index)
        sections = ['comparison', 'feedback', 'stills', 'walkthrough']
        core = set(plan) - {'captures', 'merge_index'}
        require(plan['version'] == 1 and plan['review'] == review.snapshot['snapshot_sha256']
                and core == {'version', 'review', *sections[:len(core)-2]} and 'comparison' in plan,
                '请依次指定同一工程的比较、单件、静帧与漫游')
        self.refs = {key: local(review.root, plan[key]['ref']) for key in sections if key in plan}
        super().__init__(review, self.refs['comparison'])
        if portable:
            self.verified = getattr(review, 'handoff_checks', {})
        require(self.signature == plan['comparison']['sha256'], '比较记录与工程目录不符')
        self.signature = self.catalog['signature'] = digest(plan)
        self.catalog['resume'] = True
        for entry in self.catalog['cases']:
            entry.update(a='底版', b=LABELS[entry['kind']])
        self.feedback = plan.get('feedback')
        if self.feedback:
            f = self.feedback
            require(re.fullmatch('i[a-f0-9]{16}', f['revision']) and
                    all(re.fullmatch('[a-f0-9]{64}', f[k]) for k in ('head', 'source')), '需指定反馈版本及来源')
            self.parent, = [c for c in self.cases if c['id'] == f['id'] and c['kind'] == 'furniture']
            self.cases = list(self.cases)
            for left in ('底版', '试摆'):
                self.cases.append(dict(self.parent, pair=left))
                self.catalog['cases'].append(dict(kind='furniture', id=f['id'], a=left, b='试色'))
        self.gallery = self.movie = None
        extra = plan.get('captures', [])
        require(isinstance(extra, list) and len({c['run'] for c in extra}) == len(extra)
                and all(re.fullmatch('[a-f0-9]{64}', c['run']) and local(review.root, c['ref'])
                        for c in extra), '请分别指定独立拍摄记录')
        self.captures, self.tours = {}, {}
        if media:
            self.load_media()

    def check_config(self):
        require(digest(read_json(self.index)) == self.signature
                and digest(read_json(self.config)) == self.plan['comparison']['sha256']
                and load_review(self.snapshot)['snapshot_sha256'] == self.plan['review']
                and all(local(self.review.root, self.plan[k]['ref']) == p for k, p in self.refs.items()),
                '接续目录、底版或比较记录变化')

    def merge_source(self):
        """An added gallery must not rebind a saved composition to a different history."""
        pin = self.plan.get('merge_index')
        if pin is None:
            return self
        source = Resume(self.review, self.snapshot, local(self.review.root, pin['ref']), media=False)
        old = {k:v for k,v in source.plan.items() if k != 'captures'}
        new = {k:v for k,v in self.plan.items() if k not in ('captures','merge_index')}
        require(pin['sha256'] == source.signature and old == new
                and all(c in self.plan.get('captures', []) for c in source.plan.get('captures', [])),
                '展示目录仅可在原合版接续目录上增补同源图影')
        return source

    def load_media(self):
        captures, tours = {}, {}
        for spec in self.plan.get('captures', []):
            try:
                gallery = Gallery(local(self.review.root, spec['ref']), self.review, self.snapshot, None, None,
                                  portable=self.portable)
                doc = gallery.run.definition
                require(doc['still_run_version'] == 'project-2' and doc['run_sha256'] == spec['run']
                        and doc['binding']['base'] == self.base, '独立拍摄记录不符')
                gallery.manifest['resume'] = self.signature
                route = 'capture-'+spec['run']
                old = self.captures.get(route)
                # Keep the verifier's file stamps across visits, never across changed receipts.
                if (old and old.run.folder == gallery.run.folder
                        and {k:v for k,v in old.manifest.items() if k != 'tour'} == gallery.manifest
                        and old.run.definition == doc and old.images == gallery.images):
                    gallery = old
                gallery.manifest.pop('tour', None)
                captures[route] = gallery
                if 'tour' in spec:
                    pin = spec['tour']
                    film = ProjectMovie(local(self.review.root, pin['ref']), gallery)
                    require('chapters' in film.manifest and film.run.definition['run_sha256'] == pin['run'],
                            '跨空间漫游记录不符')
                    tours[route] = film
            except INVALID:
                if 'capture-'+spec['run'] in captures:
                    broken = captures['capture-'+spec['run']].manifest
                    broken.pop('tour', None)
                    broken.pop('walkthrough', None)
                continue
        self.captures, self.tours = captures, tours
        self.catalog['tours'] = list(tours)
        self.catalog['visual'] = [route for route, item in captures.items()
                                  if item.manifest['selected']['kind'] == 'merge']
        gallery = movie = None
        if 'stills' in self.refs:
            try:
                g = Gallery(self.refs['stills'], self.review, self.snapshot, self.refs['feedback'], None,
                            portable=self.portable)
                doc, f = g.run.definition, self.feedback
                link = doc['binding']
                require(doc['run_sha256'] == self.plan['stills']['run'] and link['base'] == self.base
                        and link['head'] == f['head'] and link['edited'] == f['id']
                        and doc['source']['revision'] == f['revision'], '静帧不是所选版本')
                g.manifest['resume'] = self.signature
                gallery = g
                if 'walkthrough' in self.refs:
                    m = ProjectMovie(self.refs['walkthrough'], g)
                    require(m.run.definition['run_sha256'] == self.plan['walkthrough']['run'], '漫游记录不同')
                    movie = m
            except INVALID:
                if gallery:
                    gallery.manifest.pop('walkthrough', None)
        self.gallery, self.movie = gallery, movie

    def source(self):
        f, parent = self.feedback, self.parent
        store = ObjectPreview(self.review, self.refs['feedback'], None, readonly=True)
        store.verified = self.verified
        require(digest(store.spec) == f['source'] and all(store.spec[k] == parent[k]
                for k in ('id', 'head', 'proof')) and not store.busy(), '反馈源或起始试摆不符')
        head, events, stack, draft = store.history()
        # This selection is exactly one accepted tint feedback after the inherited trial.
        require(len(events) >= 4 and events[3]['digest'] == f['head'] and 'feedback' in events[2]
                and events[3]['command']['action'] == 'apply', '未找到指定的试色操作')
        item = events[3]['result']
        require(item['revision'] == f['revision'] and item['placement'] == events[1]['result']['placement'],
                '试色不是选定的同位置版本')
        return store, head, events, stack, draft

    def preview(self, route, send):
        """Expose only the trial and the pinned feedback, never later work or draft contents."""
        try:
            with self.lock:
                self.check_config()
                store, head, events, stack, _ = self.source()
                pair = (events[3]['result'], events[1]['result'])
                if route == 'preview':
                    versions = [dict(store.manifest(events, item), current=item == stack[-1],
                                     exists=store.folder_for(item).is_dir()) for item in pair]
                    data = dict(id=store.identity, versions=versions, readonly=True, pinned=pair[0]['revision'],
                                pending=self.review.pending, failed=bool(self.review.failed))
                    return send(200, encoded(data), 'application/json')
                item = next((v for v in pair if route == 'preview/'+v['revision']+'/model.glb'), None)
                if not item:
                    return send(404)
                require(store.folder_for(item).is_dir(), '未找到独立包')
                _, model = store.checked(events, item)
                require(store.history()[0] == head and store.folder_for(item).is_dir(), '包或版本已变化')
            return send(200, model, 'model/gltf-binary')
        except INVALID:
            return send(409)

    def feedback_view(self):
        store, head, events, stack, draft = self.source()
        item = events[3]['result']
        store.verify_item(events, item)
        manifest = store.manifest(events, item)
        require(store.history()[0] == head and not store.busy(), '核对期间版本变化')
        view = {k:item[k] for k in ('revision', 'model', 'values', 'placement', 'bounds', 'sha')}
        view.update(historical=head != self.feedback['head'], test=manifest['test'], delivery=manifest['delivery'],
                    previous=manifest['previous'], current=stack[-1]['revision'], draft=bool(draft))
        return view, [local(self.review.root, store.rows[store.identity]['file']),
                      local(store.folder, item['revision']+'/scene.glb')]

    def version(self, case):
        if 'pair' in case:
            view, paths = self.feedback_view()
            if case['pair'] == '试摆':
                left, _ = self.version(self.parent)
                require(left['revision'] == view['previous']['revision'], '试摆父版不符')
                view['left'] = left
            return view, paths
        view, paths = super().version(case)
        if 'store' in case:
            directory = local(self.review.root, case['store'])
            base = digest(read_json(local(directory, 'binding.json')))
            head, _, _, _ = read_history(local(directory, base), base)
            view['historical'] = head != case['head']
        return view, paths

    @staticmethod
    def view_records(gallery, state):
        photos = []
        for view in gallery.manifest['views']:
            record = dict(id=view['id'], label=view['label'], subjects=view['subjects'], status=view['status'])
            if 'decision' in view:
                record['decision'] = view['decision']
            if gallery.manifest.get('selected', {}).get('kind') == 'merge':
                record['names'] = {k:gallery.manifest['settings']['materials'][k]['display']
                                   for k in view['subjects']}
            try:
                for member in view['files'].values():
                    image_bytes(gallery.run, gallery.images[member['ref']])
                record['state'] = state
            except INVALID:
                record['state'] = 'blocked'
            photos.append(record)
        return photos

    def photos(self, result, selected):
        gallery = self.gallery
        if not gallery:
            return
        try:
            doc = gallery.run.definition
            if selected:
                require(selected['model'] == doc['source']['sha256']
                        and selected['delivery'] == doc['binding']['delivery']
                        and selected['test'] == doc['binding']['test'], '静帧所用原生版本不同')
            if selected:
                gallery.preview = ObjectPreview(self.review, gallery.store, None, readonly=True)
                gallery.preview.verified = self.verified
            state = gallery.state() if selected else 'history'
            photos = self.view_records(gallery, state)
            result['stills'] = dict(state=state, views=photos, revision=doc['source']['revision'])
            if self.movie:
                for entry in self.movie.assets.values():
                    require(self.matches(local(self.movie.run.folder, entry['ref']), entry['sha256'], True),
                            '漫游文件变化')
                result['walkthrough'] = dict(state=self.movie.state() if selected else 'history',
                                              view=self.movie.manifest['view'], revision=doc['source']['revision'])
        except INVALID:
            return

    def report(self):
        with self.lock:
            result = dict(signature=self.signature, review=self.plan['review'], base=self.base,
                          adoption='pending', cases=[], objects={}, files=len(self.review.snapshot['watch']),
                          completed=self.review.completed, state='checking' if self.review.pending else 'current')
            repairs = {i['id']:i for i in self.data.get('recheck', {}).get('items', [])}
            for key, row in self.rows.items():
                shape = shape_state(row)
                contact = self.data.get('calibration', {}).get('contacts', {}).get(key, {})
                info = result['objects'][key] = dict(label=row['label'], shape=shape, support=contact.get('state'))
                if key in repairs:
                    info['recheck'] = {k:repairs[key][k] for k in ('mode','reason','meets','limit')}
            try:
                self.check_config()
                require(not self.review.failed, '底版来源变化')
            except INVALID:
                result['state'] = 'blocked'
            if result['state'] == 'current':
                try:
                    watched_copy(self.review, self.base, self.data['batches'][-1]['model'])
                    result['selection'] = selection(self.review)
                except INVALID:
                    result['selection'] = None
            selected = None
            for idx, case in enumerate(self.cases):
                entry = dict(self.catalog['cases'][idx], state=result['state'])
                result['cases'].append(entry)
                if result['state'] != 'current':
                    continue
                try:
                    view, _ = self.version(case)
                    for key in ('revision','model','values','previous','test','draft','current'):
                        if key in view:
                            entry[key] = view[key]
                    if view.get('historical') or view.get('left', {}).get('historical'):
                        entry['state'] = 'history'
                    elif not view.get('draft') and case.get('pair', '底版') == '底版':
                        kind = 'feedback' if 'pair' in case else case['kind']
                        entry['selection'] = selection(self.review, kind, case, view)
                    if case.get('pair') == '底版':
                        selected = view
                except INVALID:
                    entry['state'] = 'blocked'
            for key in ('stills','walkthrough'):
                if key in self.refs:
                    result[key] = dict(state='checking' if result['state']=='checking' else 'blocked')
            if result['state'] == 'current' and ('stills' in self.refs or self.plan.get('captures')):
                self.load_media()
                self.photos(result, selected)
            result['captures'] = []
            for spec in self.plan.get('captures', []):
                route = 'capture-'+spec['run']
                g = self.captures.get(route)
                info = dict(route=route, state='checking' if result['state']=='checking' else 'blocked')
                if result['state'] == 'current' and g:
                    state = g.state()
                    info.update(state=state, origin=g.manifest['origin'], selection=g.manifest['selected'],
                                views=self.view_records(g, state))
                if 'tour' in spec:
                    info['tour'] = dict(state='checking' if result['state']=='checking' else 'blocked')
                    if result['state'] == 'current' and route in self.tours:
                        film = self.tours[route]
                        try:
                            if all(self.matches(local(film.run.folder, item['ref']), item['sha256'], True)
                                   for item in film.assets.values()):
                                info['tour'].update(state=film.state(), views=film.manifest['views'])
                        except INVALID:
                            pass
                result['captures'].append(info)
            return result

    @staticmethod
    def states(report):
        items = report['cases'] + [report[k] for k in ('stills', 'walkthrough') if k in report]
        items += report.get('stills', {}).get('views', [])
        for capture in report.get('captures', []):
            items.extend([capture, *capture.get('views', [])])
            if 'tour' in capture:
                items.append(capture['tour'])
        return [report['state'], *(i['state'] for i in items)]

    @staticmethod
    def complete(report):
        return all(value == 'current' for value in Resume.states(report))

    def settled(self):
        """A concurrent stamp refresh can start between the base and the final gallery."""
        for _ in range(3):
            self.review.wait_ready(600)
            report = self.report()
            if 'checking' not in self.states(report):
                break
        return report
