"""Read-only project selection over two independent synthetic stores."""
import json
import shutil
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]/'skills/spacebuilder-agent/scripts'))
import test_object_preview as fixture
from project_furniture import Furniture
from project_resume import Resume
from project_capture import Capture
from project_review import Review, load_review
from workbench import digest, encoded, make_server, read_json


class ProjectResumeTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        root = self.root = Path(tmp.name).resolve()
        obj = self.obj = fixture.PreviewTests()
        self.addCleanup(obj.doCleanups)
        raw = fixture.triangle()
        key = 'private-chair'
        (root/'test.glb').write_bytes(raw)
        (root/'base.blend').write_bytes(b'original')
        m = [[1,0,0,0],[0,1,0,0],[0,0,1,0],[0,0,0,1]]
        row = dict(id=key,asset='private-asset',label='Chair',file='test.glb',sha=fixture.sha(raw),
                   placement=m,fit=m,normalization=m,bounds=[[0,0,0],[1,1,1]])
        base = fixture.sha(b'original')
        snap = dict(review_version=1, data=dict(rows=[row],batches=[dict(sha=base)]),
                    watch={'test.glb':row['sha'],'base.blend':base})
        review = digest(snap)
        (root/'review.json').write_bytes(encoded(dict(snap,snapshot_sha256=review)))
        self.review = Review(load_review(root), root)
        self.assertTrue(self.review.wait_ready())
        obj.binding = dict(version=1, review=review, model='base.blend', instances=[dict(id=key)])
        obj.setUp()
        store = obj.store
        shutil.copytree(obj.root, root/'trial')
        case = dict(kind='furniture', id=key, store='trial', head=store.spec['head'], proof=store.spec['proof'])
        comparison = dict(version=1,review=review,base=base,cases=[case])
        (root/'compare.json').write_bytes(encoded(comparison))
        obj.command('draft')
        with patch.object(Furniture,'apply',side_effect=obj.native):
            obj.command('apply')
        head, _, stack, _ = store.history()
        self.selected = stack[-1]
        self.path = store.folder/self.selected['revision']
        self.plan = dict(version=1, review=review, comparison=dict(ref='compare.json',sha256=digest(comparison)),
                         feedback=dict(ref='feedback',id=key,source=digest(store.spec),
                                       head=head,revision=self.selected['revision']))
        self.index = root/'index.json'
        # The synthetic preview has no task/Blender installation. Only its constructor is substituted.
        factory = patch('project_resume.ObjectPreview',return_value=store)
        self.ctor = factory.start()
        self.addCleanup(factory.stop)
        self.app = self.open()

    def open(self):
        self.index.write_bytes(encoded(self.plan))
        return Resume(self.review, self.root, self.index)

    def get(self, name):
        return self.app.get('comparison/'+name, lambda *response:response)

    def test_each_pair_serves_exact_exchange_bytes(self):
        report = self.app.report()
        self.assertTrue(self.app.complete(report))
        self.assertTrue(self.ctor.call_args.kwargs['readonly'])
        self.assertNotIn(str(self.root), str(report))
        self.assertEqual(report['adoption'],'pending')
        self.assertEqual(self.get('0/a')[1], self.get('1/a')[1])
        self.assertEqual(self.get('0/b')[1], self.get('2/a')[1])
        self.assertEqual(self.get('1/b')[1], self.get('2/b')[1])
        self.assertNotEqual(self.get('2/a')[1], self.get('2/b')[1])
        pair = json.loads(self.get('2')[1])
        self.assertEqual(pair['placement'],pair['left']['placement'])
        self.assertNotEqual(pair['values']['tint'],pair['left']['values']['tint'])

    def test_missing_or_changed_artifacts_only_block_dependent_views(self):
        for name in ('scene.glb','scene.blend','assembly.json','reopen.json','apply.json'):
            p = self.path/name
            raw = p.read_bytes()
            p.unlink()
            self.assertEqual(self.get('2'),(409,))
            self.assertEqual(self.get('0')[0],200)
            self.assertFalse(p.exists())
            p.write_bytes(b'changed')
            self.assertFalse(self.app.complete(self.app.report()))
            p.write_bytes(raw)
            self.assertTrue(self.app.complete(self.app.report()))

    def test_undo_keeps_pinned_version_as_history(self):
        self.obj.command('undo')
        report = self.app.report()
        self.assertFalse(self.app.complete(report))
        self.assertEqual(report['cases'][1]['state'],'history')
        self.assertEqual(report['cases'][1]['current'],self.obj.first['revision'])
        self.assertEqual(json.loads(self.get('1')[1])['model'],self.selected['model'])

    def test_exported_trial_and_feedback_are_bound_to_distinct_sources(self):
        report=self.app.report()
        self.assertIsNone(report['selection'])
        self.assertNotIn('selection',report['cases'][2])
        for i,kind in enumerate(('furniture','feedback')):
            ticket=report['cases'][i]['selection']
            self.assertEqual(ticket['kind'],kind)
            self.assertNotIn('store',ticket)
            src = Capture(self.review,self.root,self.index,ticket)
            path, item, _=src.resolve()
            self.assertEqual(fixture.sha(path.read_bytes()),ticket['model'])
            self.assertEqual(item['revision'],ticket['revision'])
        self.obj.command('undo')
        with self.assertRaises(ValueError):
            src.resolve()
        self.assertNotIn('selection',self.app.report()['cases'][1])

    def test_missing_independent_gallery_does_not_hide_the_trial(self):
        self.plan['captures']=[dict(ref='missing',run='a'*64)]
        report=self.open().report()
        self.assertEqual(report['captures'][0]['state'],'blocked')
        self.assertEqual(report['cases'][0]['state'],'current')
        self.plan['captures']*=2
        with self.assertRaises(ValueError):
            self.open()

    def test_preview_reads_only_two_explicit_packages_and_never_rebuilds(self):
        get = lambda name:self.app.preview(name, lambda *args:args)
        doc = json.loads(get('preview')[1])
        self.assertTrue(doc['readonly'])
        self.assertEqual(len(doc['versions']),2)
        self.assertNotIn('draft',doc)
        member = 'preview/'+doc['pinned']+'/model.glb'
        self.assertEqual(get('preview/'+doc['pinned']+'/scene.blend'), (404,))
        self.assertEqual(get(member),(409,))
        package = self.obj.store.folder_for(self.selected)
        self.assertFalse(package.exists())
        self.obj.command('build')
        self.assertEqual(get(member)[1], (package/'model.glb').read_bytes())
        (package/'model.glb').write_bytes(b'broken')
        self.assertEqual(get(member),(409,))
        self.assertEqual((package/'model.glb').read_bytes(),b'broken')

    def test_rejects_wrong_events_and_out_of_order_chain(self):
        f = self.plan['feedback']
        for key in ('source','head','revision'):
            previous = f[key]
            f[key] = 'i'+'3'*16 if key=='revision' else '0'*64
            self.assertEqual(self.open().report()['cases'][1]['state'],'blocked')
            f[key] = previous
        self.open()
        event = self.obj.store.folder/'event-0000003.json'
        event.rename(event.with_name('event-0000005.json'))
        self.assertEqual(self.get('1'),(409,))
        self.assertEqual(self.get('0')[0],200)

    def test_project_pins_and_writer_exclusion(self):
        with self.assertRaises(ValueError):
            make_server(self.root,self.root,resume=self.index,library_store=self.root/'notes')
        self.assertFalse((self.root/'notes').exists())
        self.index.write_bytes(b'{}')
        self.assertEqual(self.get('1'),(409,))
        self.assertEqual(self.app.report()['state'],'blocked')
        self.plan['review']='another'
        with self.assertRaises(ValueError):
            self.open()
        self.plan['comparison']['ref']='../foreign'
        self.plan['review']=read_json(self.root/'review.json')['snapshot_sha256']
        with self.assertRaises(ValueError):
            self.open()

    def test_missing_delivery_does_not_hide_independent_trial(self):
        self.plan.update(stills=dict(ref='missing',run='c'*64),walkthrough=dict(ref='walk',run='d'*64))
        report = self.open().report()
        self.assertEqual(report['stills']['state'],'blocked')
        self.assertEqual(report['walkthrough']['state'],'blocked')
        self.assertEqual(report['cases'][0]['state'],'current')
        self.assertFalse((self.root/'missing').exists())
