"""Project transfer over synthetic sources, including fresh roots and stale receipts."""
import json
from pathlib import Path
import shutil
import sys
import tempfile
from threading import Lock, Thread
from types import SimpleNamespace
import unittest
from unittest.mock import Mock
import urllib.error
import urllib.request

sys.path.insert(0, str(Path(__file__).resolve().parents[1]/'skills/spacebuilder-agent/scripts'))
from project_gallery import Gallery, reading_paths, relocated
from project_handoff import Handoff, check_links, verify_bundle
from project_intake import create, read_archive, verify
from project_merge import Merge
from project_resume import Resume
from project_swap import SwapTrials
from workbench import digest, encoded, file_hash, make_server, read_json


class TransferTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.area = Path(directory.name).resolve()
        self.root = root = self.area/'North Wing'
        root.mkdir()
        (root/'drawing.png').write_bytes(b'initial source')
        self.first = create(root/'initial',root,'wing-A',['drawing.png'])
        (root/'structure.blend').write_bytes(b'separate')
        (root/'whole').mkdir()
        sha = file_hash(root/'structure.blend')
        files = {'structure.blend':sha}
        for name in ('before.glb','after.glb','repaired.blend'):
            (root/name).write_bytes(name.encode())
            files[name] = file_hash(root/name)
        fix = dict(id='fixed',mode='repair',sha=files['after.glb'],version='alternate',
                   reason='test',limit='sample',meets=True)
        data = dict(project='wing-A', batches=[dict(model='structure.blend',sha=sha)],
                    rooms={'entry':'Hall'}, rows=[dict(id='fixed',label='Wall',sha=files['before.glb'])],
                    assumed=True,recheck=dict(base=sha,scene=files['repaired.blend'],
                                               operation='local-repair',items=[fix]))
        snap = dict(review_version=1, watch=files, data=data,
                    media={v:k for k,v in files.items() if k.endswith('.glb')})
        review = digest(snap)
        (root/'whole/review.json').write_bytes(encoded(dict(snap,snapshot_sha256=review)))
        create(root/'follow',root,'wing-A',[],review='whole',previous='initial')
        cases = dict(version=1,review=review,base=sha,cases=[dict(kind='repair',id='fixed')])
        (root/'compare.json').write_bytes(encoded(cases))
        plan = dict(version=1,review=review,comparison=dict(ref='compare.json',sha256=digest(cases)))
        (root/'resume.json').write_bytes(encoded(plan))
        self.links = dict(dossier='follow',index='resume.json')
        self.entry = root/'handoff.json'

    def freeze(self):
        return Handoff(self.root,self.links).freeze(self.entry)

    def test_partial_only_remains_partial(self):
        app = Handoff(self.root,dict(dossier='initial'))
        evidence = app.freeze(self.entry)
        self.assertEqual(set(evidence['facts']),{'intake'})
        self.assertEqual(evidence['facts']['intake']['scale'],'unknown')
        self.assertIsNone(Handoff.open(self.root,self.entry).review)
        with self.assertRaises(ValueError):
            Handoff(self.root,dict(self.links,dossier='initial'))

    def test_migrate_and_check_original_independence(self):
        before = self.freeze()
        dest = self.area/'迁移 副本'
        shutil.copytree(self.root,dest)
        (self.root/'structure.blend').write_bytes(b'changed')
        self.assertEqual(Handoff.open(dest,dest/'handoff.json').inspect(),before)
        self.assertNotIn(str(self.root),str(read_json(self.entry)))
        self.assertEqual(before['facts']['quality']['instances'],1)
        self.assertEqual(before['facts']['intake']['count'],2)
        self.assertNotIn('delivery',before['facts'])
        self.assertEqual(Handoff.open(self.root,self.entry).inspect()['state'],'blocked')

    def test_early_evidence_rechecked_and_recovers(self):
        self.freeze()
        app = Handoff.open(self.root,self.entry)
        original = self.root/'drawing.png'
        raw = original.read_bytes()
        original.write_bytes(b'other input')
        self.assertEqual(app.inspect()['stage'],'资料建档')
        original.write_bytes(raw)
        self.assertEqual(app.inspect()['state'],'current')

    def test_third_intake_cannot_hide_deleted_input(self):
        c = create(self.root/'third',self.root,'wing-A',[],review='whole',previous='follow')
        self.assertEqual(verify(c,self.root),3)
        (self.root/'drawing.png').unlink()
        with self.assertRaises(ValueError):
            verify(read_archive(self.root/'third'),self.root)

    def test_cannot_overwrite_entry(self):
        self.freeze()
        original = self.entry.read_bytes()
        with self.assertRaises(FileExistsError):
            self.freeze()
        self.assertEqual(self.entry.read_bytes(),original)

    def test_project_mismatch(self):
        self.freeze()
        dest = self.area/'B'
        shutil.copytree(self.root,dest)
        create(dest/'alternate',dest,'wing-B',['drawing.png'])
        shutil.copyfile(dest/'alternate/intake.json',dest/'follow/intake.json')
        with self.assertRaises(ValueError):
            Handoff.open(dest,dest/'handoff.json')

    def test_entry_drift_after_open(self):
        self.freeze()
        app = Handoff.open(self.root,self.entry)
        data = read_json(self.entry)
        data['links']['dossier']='initial'
        self.entry.write_bytes(encoded(data))
        self.assertEqual(app.inspect()['state'],'blocked')
        with self.assertRaises(ValueError):
            Handoff.open(self.root,self.entry)

    def test_bounds_and_incomplete_scope(self):
        for links in (dict(dossier='../x'),dict(dossier='follow',merge='bad'),dict(dossier='/foreign'),
                      dict(self.links,show='out'),dict(self.links,merge='a',capture='invalid',show='b',tour='c')):
            with self.subTest(links=links), self.assertRaises(ValueError):
                check_links(self.root,links)

    def test_foreign_absolute_paths_are_only_lexical(self):
        for base,sub in [('X:\\archive\\house','X:\\archive\\house\\group\\studio'),
                         ('/original/project','/original/project/group/studio')]:
            self.assertEqual(relocated(self.root,base,sub), self.root/'group/studio')
        self.assertEqual(reading_paths(dict(root='/past',snapshot='/past/whole',
                           blender='/external/tool',index=None),self.root),
                         dict(root=self.root,snapshot=self.root/'whole',index=None,blender=None))

    def test_rejects_neighbouring_and_parent_paths(self):
        for base,ref in [('/old','/older/a'),('/old','/old/../old/a'),('/old','other'),
                         ('C:\\home','D:\\home\\a'),('relative','relative/b'),('/old','/old')]:
            with self.subTest(ref=ref), self.assertRaises(ValueError):
                relocated(self.root,base,ref)

    def test_receiver_forbids_extras_and_same_size_changes(self):
        folder = self.root/'delivery'
        folder.mkdir()
        (folder/'file').write_bytes(b'good')
        expected = {'file':b'good'}
        pin = verify_bundle(folder,expected)
        (folder/'file').write_bytes(b'fail')
        with self.assertRaises(ValueError):
            verify_bundle(folder,expected)
        (folder/'file').write_bytes(b'good')
        self.assertEqual(pin,verify_bundle(folder,expected))
        (folder/'private').mkdir()
        with self.assertRaises(ValueError):
            verify_bundle(folder,expected)

    def test_no_writer_or_native_action_without_explicit_mode(self):
        host = SimpleNamespace(blender=None)
        for fn,args in [(Merge.save,({},)),(Merge.build,([],None)),
                        (SwapTrials.save,({},)),(SwapTrials.apply,([],{}))]:
            with self.subTest(fn=fn.__name__),self.assertRaises(ValueError):
                fn(host,*args)

    def test_pending_nested_views_are_rechecked_without_promoting_failures(self):
        def result(state):
            return dict(state='current',cases=[],captures=[dict(state='current',tour=dict(state=state))])
        host = SimpleNamespace(review=Mock(),states=Resume.states,
                               report=Mock(side_effect=[result('checking'),result('history')]))
        self.assertFalse(Resume.complete(Resume.settled(host)))
        self.assertEqual(host.report.call_count,2)
        review = SimpleNamespace(pending=True,failed={})
        def finish(_timeout):
            review.pending = False
            review.failed['source'] = 'changed'
            return False
        review.wait_ready = Mock(side_effect=finish)
        gallery = SimpleNamespace(portable=False, lock=Lock(), review=review,
                                  run=SimpleNamespace(definition={}))
        self.assertEqual(Gallery.state(gallery),'checking')
        review.wait_ready.assert_not_called()
        gallery.portable = True
        self.assertEqual(Gallery.state(gallery),'history')
        review.wait_ready.assert_called_once()

    def test_handoff_server_rejects_combined_writers(self):
        self.freeze()
        app = Handoff.open(self.root,self.entry)
        with self.assertRaises(ValueError):
            make_server(app.snapshot,app.root,handoff=app,quality_store=app.dossier)

    def test_readonly_http_and_late_source_drift(self):
        before = self.freeze()
        app = Handoff.open(self.root,self.entry)
        with make_server(app.snapshot,app.root,handoff=app) as server:
            thread = Thread(target=server.serve_forever,daemon=True)
            thread.start()
            try:
                url = server.workbench_url
                def get(name):
                    with urllib.request.urlopen(url+name,timeout=10) as resp:
                        return json.load(resp)
                self.assertEqual(get('handoff'),before)
                self.assertTrue(get('quality')['readonly'])
                for name in ('quality','merge','preview','handoff'):
                    with self.assertRaises(urllib.error.HTTPError) as err:
                        urllib.request.urlopen(url+name,data=b'{}',timeout=10)
                    self.assertEqual(err.exception.code,405)
                    err.exception.close()
                (self.root/'drawing.png').write_bytes(b'other')
                self.assertEqual(get('handoff')['state'],'blocked')
            finally:
                server.shutdown()
                thread.join()
