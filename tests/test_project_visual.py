"""Production review gates and immutable selection on a synthetic project."""
from pathlib import Path
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]/'skills/spacebuilder-agent/scripts'))
import test_project_stills as stills
from production_run import seal
from project_gallery import catalogue, release
from project_visual import (bind_materials, check_exposure, merge_choice, open_merge,
                            resolve_merge, review_state, submit_review)
from render_stills import Stills
from workbench import encoded, file_hash


class VisualSourceTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.folder = root = Path(tmp.name).resolve()
        self.store = store = Mock(folder=root, base='a'*64)
        self.current = dict(revision='m'+'b'*16, model='c'*64)
        store.review = SimpleNamespace(root=root, snapshot={'snapshot_sha256':'d'*64})
        self.ticket = merge_choice(store.review, store.base, 'v1', self.current)
        store.busy.return_value = False
        store.timeline.return_value = ('v1', [], [], self.current, False)
        store.inputs.return_value = {'one':dict(slot=dict(id='x'), source=dict(id='y'), item=dict(sha='abc'))}
        (root/self.current['revision']).mkdir()
        (root/self.current['revision']/'scene.blend').write_bytes(b'scene')
        (root/'texture.glb').write_bytes(b'texture')
        self.data = dict(rows=[dict(id='x', placement='original'), dict(id='y', asset='source',
                         file='texture.glb', sha=file_hash(root/'texture.glb'))])
        store.review.snapshot['data'] = self.data
        self.changed = dict(bounds=[[0,0,0],[1,1,1]], placement='shift', tint=[1,.5,1,1], triangles=4)
        store.receipt.return_value = dict(objects=[dict(id='x',source='y',revision='one',sha='abc')],
                                          revision=self.current['revision'], measured=dict(x=self.changed))

    def test_immutable_identity_and_changed_pose(self):
        _, receipt, data = resolve_merge(self.store, self.ticket, self.data)
        self.assertEqual('shift',data['rows'][0]['placement'])
        self.assertEqual('original',self.data['rows'][0]['placement'])
        self.assertNotIn('file', self.ticket)
        subjects = {'x':{}}
        with patch('project_visual.texture_source', return_value=dict(images=['a','b'],triangles=4)):
            bind_materials(self.store.review, receipt, subjects)
        self.assertEqual('y',subjects['x']['source'])
        self.assertFalse(subjects['x']['shared'])
        self.assertEqual([1,.5,1,1], subjects['x']['tint'])

    def test_extra_path_wrong_version_head_or_binding(self):
        for field in ('path','model','head','binding','revision','review','kind'):
            with self.subTest(field=field), self.assertRaises(ValueError):
                resolve_merge(self.store,dict(self.ticket,**{field:'other'}),self.data)

    def test_busy_and_withdrawn(self):
        self.store.busy.return_value = True
        with self.assertRaises(ValueError):
            resolve_merge(self.store,self.ticket,self.data)
        self.store.busy.return_value = False
        self.store.timeline.return_value = ('v1', [], [], None, False)
        with self.assertRaises(ValueError):
            resolve_merge(self.store,self.ticket,self.data)

    def test_wrong_donor_or_manual(self):
        obj = self.store.receipt.return_value['objects'][0]
        for source, rev in [('x','one'),('x','unknown')]:
            obj.update(source=source,revision=rev)
            with self.assertRaises(ValueError):
                resolve_merge(self.store,self.ticket,self.data)

    def test_changed_glb_cannot_supply_texture(self):
        (self.folder/'texture.glb').write_bytes(b'substitution')
        with self.assertRaisesRegex(ValueError, '贴图'):
            bind_materials(self.store.review,self.store.receipt.return_value,{'x':{}})

    def test_readback_never_creates_missing_store(self):
        (self.folder/'binding.json').write_bytes(encoded({}))
        before = sorted(self.folder.iterdir())
        with self.assertRaises((ValueError, OSError)):
            open_merge(None,self.folder,None)
        self.assertEqual(before, sorted(self.folder.iterdir()))


class VisualReviewTests(unittest.TestCase):
    def setUp(self):
        fx = stills.ProjectStillsTest()
        fx.setUp()
        self.addCleanup(fx.doCleanups)
        self.data = fx.data
        folder = fx.root/'visual'
        folder.mkdir()
        definition = dict(fx.run.definition, still_run_version='project-2',
                          binding=dict(fx.binding, selection=dict(kind='merge')))
        del definition['run_sha256']
        seal(folder/'render-run.json', definition, 'run_sha256')
        self.run = fx.run = Stills(folder)

        def worker(*args, **kwargs):
            result = fx.worker(*args, **kwargs)
            result['settings'].update(capture=dict(sha='b'*64,objects=4,meshes=2,packed=2),
                materials={'private-id':dict(source='private-id',images=['a','b'],triangles=2)})
            for row in result['views'].values():
                for role in ('sample','image'):
                    if role in row:
                        img = row[role]
                        img.update(exposure=dict(levels=[.09,.5,.98],dark=2,bright=2,pixels=img['width']*img['height']))
            return result

        fx.execute('sample',worker=worker)
        fx.execute('final',['wide'],worker=worker)
        fx.execute('repeat',worker=worker)
        self.run.active = Mock()
        state = review_state(self.run)
        self.row = dict(id='wide', sha256=state['proof']['images']['wide'], decision='pass',
                        material='private fabric',lighting='warm',composition='clear',limits='test')
        self.cmd = dict(action='review',head=state['head'],proof=state['proof']['id'],views=[self.row])

    def test_pending_revise_then_pass_with_private_notes(self):
        with self.assertRaisesRegex(ValueError,'待审'):
            release(self.run,self.run.public())
        first = submit_review(self.run,dict(self.cmd, views=[dict(self.row,decision='revise')]))
        with self.assertRaisesRegex(ValueError,'退修'):
            release(self.run,self.run.public())
        submit_review(self.run, dict(self.cmd,head=first['head']))
        doc, files = release(self.run,self.run.public())
        self.assertNotIn('private',str(doc))
        self.assertEqual('pending',doc['adoption'])
        self.assertEqual(['view-01.png'], list(files))
        gallery, _ = catalogue(self.run,self.data)
        self.assertEqual('pass',gallery['views'][0]['decision'])
        self.assertNotIn('decision',gallery['views'][1])
        self.assertEqual(2,gallery['review']['count'])

    def test_duplicate_and_stale_submission(self):
        first = submit_review(self.run,self.cmd)
        self.assertEqual(first,submit_review(self.run,self.cmd))
        with self.assertRaisesRegex(ValueError,'重新读取'):
            submit_review(self.run,dict(self.cmd,views=[dict(self.row,material='changed')]))

    def test_wrong_proof_decision_or_view(self):
        for row in [dict(id='tight'),dict(sha256='wrong'),dict(limits=' '),dict(material='x'*401),
                    dict(decision='adopt'),dict(path='bad')]:
            with self.subTest(row=row), self.assertRaises(ValueError):
                submit_review(self.run,dict(self.cmd,views=[dict(self.row,**row)]))
        for fields in [dict(proof='other'),dict(views=[]),dict(views=[self.row,self.row])]:
            with self.assertRaises(ValueError):
                submit_review(self.run,dict(self.cmd,**fields))
        self.assertFalse((self.run.folder/'reviews').exists())

    def test_changed_notes_and_missing_sequence_block_release(self):
        state = submit_review(self.run,self.cmd)
        submit_review(self.run,dict(self.cmd,head=state['head'],views=[dict(self.row,decision='revise')]))
        entry = self.run.folder/'reviews/event-0000001.json'
        entry.write_bytes(entry.read_bytes().replace(b'pass',b'fail'))
        with self.assertRaises(ValueError):
            release(self.run,self.run.public())
        entry.unlink()
        with self.assertRaises(ValueError):
            review_state(self.run)

    def test_failed_source_cannot_register(self):
        self.run.active.side_effect = ValueError('drift')
        with self.assertRaisesRegex(ValueError,'drift'):
            submit_review(self.run,self.cmd)
        self.assertEqual(0,review_state(self.run)['count'])

    def test_image_damage_after_approval(self):
        submit_review(self.run,self.cmd)
        view = self.run.receipt('repeat')['views']['wide']
        (self.run.folder/view['image']['ref']).write_bytes(b'damaged')
        with self.assertRaises(ValueError):
            review_state(self.run)

    def test_swapped_label_or_file_cannot_borrow_approval(self):
        submit_review(self.run,self.cmd)
        for key, value in [('label','另一张'),('lens_mm',52),('files',dict(final={'ref':'other.png'}))]:
            data = self.run.public()
            data['views'][0][key] = value
            with self.assertRaisesRegex(ValueError, '审稿记录'):
                release(self.run,data)

    def test_luma_clipping_and_flat_frame(self):
        img = self.run.receipt('final')['views']['wide']['image']
        for change in (dict(pixels=1),dict(levels=[0,.01,.02]),dict(dark=-1),dict(bright=260000),
                       dict(levels=[.1,.05,.2])):
            with self.assertRaises(ValueError):
                check_exposure(dict(img,exposure=dict(img['exposure'],**change)))
