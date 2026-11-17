"""Stills provenance, phase selection and W5 consumption."""
import copy
from pathlib import Path
import struct
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'skills/spacebuilder-agent/scripts'))
from delivery_view import card
from preview_delivery import open_package, sha
from production_run import seal
from render_stills import Stills, check_plan
from workbench import read_json


class RenderStillsTest(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name).resolve()
        self.folder = self.root/'stills'
        self.folder.mkdir()
        self.camera = dict(id='wide',label='室内全景',room='room-a',eye=[1,1,1.55],target=[3,1,.9],
                           lens_mm=25,subjects=['table-i'],margin=.04)
        self.spec = dict(still_render_version='1',label='室内静帧',recipe=dict(width=800,height=600,samples=24,
                        seed=1,world_strength=.3,lights=[dict(eye=[1,1,2],target=[3,1,.9],power_w=100,
                        size_m=1,colour=[1,1,1])]),views=[self.camera,dict(self.camera,id='tight',lens_mm=90)])
        self.binding = dict(task_id='task',snapshot_sha256='a'*64,plan={'scene_revision':'space-r3'})
        seal(self.folder/'render-run.json',dict(still_run_version='1',binding=self.binding,plan=self.spec,
             source=dict(revision='b'*64,sha256='c'*64), edit_store='unused',snapshot='unused'),'run_sha256')
        self.stills = Stills(self.folder)
        self.worker_calls = []

    def png(self, folder, ref, fingerprint='1'*64):
        size = (800,600)
        (folder/ref).write_bytes(b'\x89PNG\r\n\x1a\n\x00\x00\x00\x0dIHDR'+struct.pack('>II',*size))
        return dict(ref=ref,width=size[0],height=size[1],samples=24,pixel_sha256=fingerprint,seconds=1)

    def worker(self, _blender, _model, _config, phase, attempt, **kw):
        self.worker_calls.append(phase)
        attempt.mkdir()
        views = {}
        for view in kw['views']:
            iid = view['id']
            row = dict(framing=dict(status='cropped' if iid=='tight' else 'passed'))
            if phase=='sample':
                row['diagnostic'] = self.png(attempt,iid+'-diagnostic.png')
                if iid!='tight':
                    row['sample'] = self.png(attempt,iid+'-sample.png')
            else:
                row['image'] = self.png(attempt,iid+'.png')
            views[iid] = row
        return dict(phase=phase,geometry='matched',settings=dict(engine='Cycles',device='CPU',blender='fixture',
                    transform='AgX'),contacts=[],views=views)

    def execute(self, phase, choices=(), *, worker=None):
        source = dict(config={},native={})
        with patch.object(self.stills,'active',return_value=(source,self.root/'mock.blend')):
            with patch('render_stills.native',side_effect=worker or self.worker):
                return self.stills.execute(phase,self.root/'mock',choices)

    def test_recipe_validates_real_room_and_subject(self):
        task = dict(space_ids=['room-a'],plan=dict(spaces=[dict(space_id='room-a',boundary=[[0,0,0],[4,0,0],[4,3,0],[0,3,0]])]))
        state = dict(native=dict(instances=[dict(instance_id='table-i',room_ref='room-a')]))
        self.assertEqual(check_plan(self.spec,state,task),self.spec)
        bad = copy.deepcopy(self.spec)
        bad['views'][1]['subjects']=['unknown']
        with self.assertRaisesRegex(ValueError,'主体'):
            check_plan(bad,state,task)
        bad = copy.deepcopy(self.spec)
        bad['views'][0]['eye']=[5,1,1.55]
        with self.assertRaisesRegex(ValueError,'所属房间'):
            check_plan(bad,state,task)

    def test_production_requires_checked_sample_and_selected_views(self):
        with self.assertRaisesRegex(ValueError,'先完成'):
            self.execute('final',['wide'])
        samples = self.execute('sample')
        self.assertEqual(samples['views']['tight']['framing']['status'],'cropped')
        self.assertNotIn('sample',samples['views']['tight'])
        with self.assertRaisesRegex(ValueError,'合格样张'):
            self.execute('final',['tight'])
        self.assertEqual(self.worker_calls,['sample'])
        self.assertFalse((self.folder/'final.json').exists())

    def test_repeat_uses_exact_selection_and_does_not_replay_completed_work(self):
        self.execute('sample')
        final = self.execute('final',['wide'])
        self.assertEqual(self.execute('final',['wide']),final)
        repeat = self.execute('repeat')
        self.assertEqual(repeat['selected'],['wide'])
        self.assertEqual(self.execute('repeat'),repeat)
        self.assertEqual(self.worker_calls,['sample','final','repeat'])
        self.assertEqual([view['status'] for view in self.stills.public()['views']],['reproduced','cropped'])

    def test_mismatched_repeat_preserves_checked_final_and_allows_retry(self):
        self.execute('sample')
        original = self.execute('final',['wide'])

        def different(*args, **kw):
            output = self.worker(*args,**kw)
            output['views']['wide']['image']['pixel_sha256']='2'*64
            return output

        with self.assertRaisesRegex(ValueError,'像素摘要'):
            self.execute('repeat',worker=different)
        self.assertEqual(self.stills.receipt('final'), original)
        self.assertIsNone(self.stills.receipt('repeat'))
        self.assertEqual(self.stills.public()['failures'],['repeat'])
        self.execute('repeat')
        self.assertEqual(self.stills.public()['views'][0]['status'],'reproduced')

    def test_source_drift_after_native_render_cannot_publish(self):
        self.execute('sample')
        source = (dict(config={},native={}),self.root/'mock.blend')
        with patch.object(self.stills,'active',side_effect=[source,ValueError('原生版本已变化')]):
            with patch('render_stills.native',side_effect=self.worker):
                with self.assertRaisesRegex(ValueError,'版本已变化'):
                    self.stills.execute('final',self.root/'mock',['wide'])
        self.assertIsNone(self.stills.receipt('final'))
        self.assertEqual(self.stills.public()['failures'],['final'])
        self.assertEqual(self.stills.public()['views'][0]['status'],'sampled')

    def test_lock_preserves_the_current_writer(self):
        (self.folder/'writer.lock').write_text('live',encoding='utf-8')
        with self.assertRaisesRegex(ValueError,'running'):
            self.execute('sample')
        self.assertFalse(self.worker_calls)
        self.assertEqual((self.folder/'writer.lock').read_text(encoding='utf-8'),'live')

    def test_checked_artifacts_make_portable_view_and_unverified_label(self):
        self.execute('sample')
        self.execute('final',['wide'])
        self.execute('repeat')
        output = self.root/'stills-package'
        record = self.stills.package(output)
        self.assertEqual(open_package(output),record)
        self.assertEqual(record['files']['images/wide-final.png'],sha(output/'images/wide-final.png'))
        main = read_json(output/'manifest.json')
        self.assertEqual(main['views'][0]['files']['final']['ref'],'images/wide-final.png')
        rendered = card(output,record,{'label':'室内'},[],False,False)
        self.assertIn('已归档源版本',rendered)
        self.assertIn('复渲像素一致',rendered)
        self.assertIn('主体超出画幅',rendered)
        (output/'images/wide-final.png').unlink()
        self.assertIn('静帧文件需复核',card(output,record,{'label':'室内'},[],True,False))

    def test_modified_source_output_cannot_be_repacked(self):
        sample = self.execute('sample')
        report = self.folder/sample['views']['wide']['sample']['ref']
        report.write_bytes(b'manual drift')
        with self.assertRaisesRegex(ValueError,'产物已变化'):
            self.stills.package(self.root/'corrupt')
        self.assertFalse((self.root/'corrupt').exists())
