"""Read a local project across directories, without granting editing authority."""
import argparse
from hashlib import sha256
from pathlib import Path
from threading import Lock
import webbrowser

from production_run import sealed
from project_gallery import finish_files, include_clip, release
from project_intake import read_archive, verify
from project_merge import Merge
from project_quality import Quality
from project_resume import INVALID, Resume
from project_review import Review, load_review, require
from project_walkthrough import receiver_files
from workbench import digest, encoded, file_hash, local


def verify_bundle(folder, expected):
    """Require the exact receiver tree. No launch or import from the transfer."""
    require(folder.is_dir() and {p.name for p in folder.iterdir()} == set(expected),
            '接收包存在多余文件或缺件')
    hashes = {}
    for name, raw in expected.items():
        path = folder/name
        require(path.resolve() == path and not path.is_symlink() and path.is_file()
                and path.stat().st_size == len(raw), '接收文件路径或尺寸异常')
        hashes[name] = sha256(raw).hexdigest()
        require(file_hash(path) == hashes[name], '接收内容变化，请恢复对应版本')
    return digest(hashes)


def deliveries(root, links, project, selection):
    """Rebuild the expected neutral bundles from the approved gallery and its own clip."""
    key = 'capture-'+links['capture']
    gallery, film = project.captures.get(key), project.tours.get(key)
    require(gallery and film and film.gallery is gallery and gallery.manifest['selected'] == selection,
            '所选图影与合版不一致')
    stills = gallery.run
    choices = stills.receipt('final')['selected']
    views = film.run.definition['anchor']['tour']['views']
    keys = [k for k in stills.known if k in choices]
    require(set(views) <= set(keys) and views[0] == film.manifest['view'], '缺少导览机位')
    doc, files = release(stills, stills.public())
    include_clip(stills, doc, files, film.run, choices, keys.index(views[0]))
    finish_files(doc, files, True)
    combined = verify_bundle(local(root, links['show']), files)
    _, movie = receiver_files(film.run, stills)
    alone = verify_bundle(local(root, links['tour']), movie)
    return dict(show=combined, tour=alone, views=len(keys), frames=doc['clip']['frames'],
                movie=doc['clip']['sha256'], capture=links['capture'])


def check_links(root, links):
    keys = ('dossier', 'index', 'merge', 'capture', 'show', 'tour')
    require(isinstance(links, dict) and set(links) in [set(keys[:n]) for n in (1,2,3,6)],
            '请按档案、接续目录、合版和成套图影指定交接范围')
    for k, ref in links.items():
        if k == 'capture':
            require(isinstance(ref, str) and len(ref) == 64 and set(ref) <= set('0123456789abcdef'),
                    '请明确指定图集的完整任务摘要')
        else:
            require(isinstance(ref, str) and local(root, ref) == root/ref, '请使用共同根下的原目录层级')


class Handoff:
    """Bind the existing intake, versions and receiver files. No alternative source of model state."""
    def __init__(self, root, links, *, entry=None):
        self.root = Path(root).resolve()
        check_links(self.root, links)
        self.links, self.entry = links, entry
        self.lock = Lock()
        self.dossier = local(self.root, links['dossier'])
        self.intake = read_archive(self.dossier)
        binding = self.intake['review']
        self.snapshot = self.review = self.quality = self.resume = self.merge = None
        if binding:
            self.snapshot = local(self.root, binding['ref'])
            snapshot = load_review(self.snapshot)
            self.review = Review(snapshot, self.root)
            # Reuse only checks tied to an unchanged file stamp and expected digest
            # within this read-only session. Each cold open starts from scratch.
            self.review.handoff_checks = {}
            self.quality = Quality(self.review, self.dossier)
        if 'index' in links:
            require(binding, '部分资料尚未绑定整屋，不可接版本目录')
            self.resume = Resume(self.review, self.snapshot, local(self.root, links['index']), portable=True)
            self.resume.catalog['handoff'] = True
        if 'merge' in links:
            self.merge = Merge(self.resume.merge_source(), local(self.root, links['merge']), None)
            require(self.merge.quality and self.merge.quality.folder == self.dossier, '合版与质量档案不匹配')
            self.resume.catalog['merge'] = True

    @classmethod
    def open(cls, root, file):
        entry = sealed(Path(file), 'sha256')
        require(entry['version'] == 1 and set(entry) == {'version','links','facts','sha256'}, '交接清单版本异常')
        session = cls(root, entry['links'], entry=(Path(file), entry))
        require(session.intake['digest'] == entry['facts']['intake']['digest'], '工程档案与交接清单不符')
        return session

    def inspect(self):
        with self.lock:
            return self._inspect()

    def _inspect(self):
        facts = {}
        stage = '资料建档'
        try:
            if self.entry:
                file, expected = self.entry
                require(sealed(file, 'sha256') == expected, '交接清单已变化')
            intake = read_archive(self.dossier)
            require(intake == self.intake, '工程建档已变化')
            count = verify(intake, self.root)
            facts['intake'] = dict(project=intake['project'], digest=intake['digest'], count=count,
                                   scale=intake['scale'], field=intake['field'], missing=intake['missing'])
            if self.review:
                stage = '整屋与质量'
                self.review.scan()
                require(self.review.wait_ready(600), '整屋来源有变化或尚未读完')
                data = self.review.snapshot['data']
                report = self.quality.report()
                require(report['state'] == 'current', '质量档案或底版变化')
                facts['quality'] = dict(snapshot=intake['review']['snapshot'], head=report['head'],
                                        files=len(self.review.snapshot['watch']), rooms=len(data['rooms']),
                                        instances=len(data['rows']), batches=len(data['batches']),
                                        events=len(report['events']), findings=len(report['items']),
                                        verified=sum(i['stage']=='verified' for i in report['items']))
            if self.resume:
                stage = '版本与图影来源'
                versions = self.resume.settled()
                require(Resume.complete(versions), '版本、归档或图影来源不全，请在工程版本中核对')
                require(not any(item.get('draft') for item in versions['cases']), '仍有未处理草稿')
                facts['versions'] = dict(index=self.resume.signature, base=versions['base'],
                                         cases=len(versions['cases']), galleries=len(versions['captures']),
                                         feedback=bool(self.resume.feedback), original_movie='walkthrough' in versions)
            if self.merge:
                stage = '合版与手改'
                state = self.merge.state()
                require(not state['busy'] and state['current'] and self.merge.quality.report()['head']
                        == facts['quality']['head'], '合版已回退、正在写入或跟进版本不一致')
                facts['merge'] = dict(selection=state['selection'], adoption=state['adoption'],
                                      changes=len(state['current']['objects']), manual=bool(state['current']['manual']))
            if 'capture' in self.links:
                stage = '接收包与成片'
                facts['delivery'] = deliveries(self.root, self.links, self.resume, state['selection'])
            if self.entry:
                stage = '交接版本'
                require(expected['facts'] == facts and sealed(file, 'sha256') == expected, '工程已有变化，请保留旧清单并重新交接')
            return dict(state='current', facts=facts)
        except INVALID as exc:
            # No local paths or raw exception details in the browser.
            message = str(exc) if type(exc) is ValueError and not any(
                c in str(exc) for c in ('/',chr(92),':')) else '缺少依赖或记录损坏，请核对目录与原件'
            return dict(state='blocked', stage=stage, error=message, facts=facts)

    def freeze(self, path):
        report = self.inspect()
        if report['state'] != 'current':
            raise ValueError(report['stage']+' · '+report['error'])
        item = dict(version=1, links=self.links, facts=report['facts'])
        with Path(path).open('xb') as out:
            out.write(encoded(dict(item, sha256=digest(item))))
        require(sealed(Path(path), 'sha256')['sha256'] == digest(item), '交接清单回读失败')
        return report


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    commands = cli.add_subparsers(dest='mode', required=True)
    freeze, check, serve = (commands.add_parser(k) for k in ('freeze','check','serve'))
    for cmd in (freeze, check, serve):
        cmd.add_argument('entry', type=Path)
        cmd.add_argument('--root', required=True, type=Path)
    for name in ('dossier','index','merge','capture','show','tour'):
        freeze.add_argument('--'+name, required=name=='dossier')
    serve.add_argument('--quiet', action='store_true')
    serve.add_argument('--port', type=int, default=0)
    args = vars(cli.parse_args())
    root, entry, mode = args.pop('root'), args.pop('entry'), args.pop('mode')
    try:
        if mode == 'freeze':
            report = Handoff(root, {k:v for k,v in args.items() if v is not None}).freeze(entry)
        else:
            session = Handoff.open(root, entry)
            if mode == 'serve':
                from workbench import make_server
                require(session.resume, '通过 check 查看档案，整屋工作台需要接续目录')
                with make_server(session.snapshot, session.root, args['port'], handoff=session) as server:
                    print(server.workbench_url, flush=True)
                    if not args['quiet']:
                        webbrowser.open(server.workbench_url)
                    server.serve_forever()
                return 0
            report = session.inspect()
        print(encoded(report).decode('utf8'), end='')
        return int(report['state'] != 'current')
    except INVALID as exc:
        cli.exit(1, '交接核对失败 · '+str(exc)+'\n')


if __name__ == '__main__':
    raise SystemExit(main())
