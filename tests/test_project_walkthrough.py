"""Synthetic source, camera, receipt and local playback contracts. No project files."""
from http.client import HTTPConnection
from pathlib import Path
import runpy
import sys
import tempfile
import threading
from types import SimpleNamespace
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]/'skills/spacebuilder-agent/scripts'))
import portable_movie
import project_walkthrough as project
import render_walkthrough as runner
from preview_object import sha
from production_run import seal
from project_gallery import pair_movie
from render_stills import Stills
from test_project_stills import png
from test_render_walkthrough import specification
from walkthrough_path import pose
from workbench import encoded, make_server, read_json


class ProjectWalk(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name).resolve()
        self.folder = self.root/'photos'
        self.folder.mkdir()
        plan = self.plan = specification()
        plan['recipe'].update(width=960, height=660)
        self.layout = dict(floor=[[0,0],[5,0],[5,4],[0,4]], height=2.8)
        view = dict(id='chosen', room=plan['room'], subjects=plan['subjects'], label='室内全景')
        spec = dict(views=[view, dict(view, id='unused')], recipe=plan['recipe'])
        doc = seal(self.folder/'render-run.json', dict(still_run_version='project-1',
            source=dict(revision='private-id',sha256='a'*64), paths=dict(blender='test'),
            plan=spec, binding=dict(review='private-record', test=True)), 'run_sha256')
        self.photo = Stills(self.folder)
        self.contact = [dict(instance_id='fixture-1', status='passed', samples=5, offset=0.)]
        for name in ('sample','final','repeat'):
            (self.folder/name).write_bytes(b'photo')
            seal(self.folder/(name+'.json'), dict(phase=name, run_sha256=doc['run_sha256'],
                settings=dict(frame=35), contacts=self.contact, files={name:sha(b'photo')}, selected=['chosen'],
                views=dict(chosen=dict(framing=dict(status='passed'),image=dict(pixel_sha256='b'*64)))),
                'receipt_sha256')
        self.native = dict(sha='e'*64)
        self.args = SimpleNamespace(blender='dummy', stills=self.folder, view='chosen',
                                    run=self.root/'walk', spec=self.root/'plan.json')
        self.args.spec.write_bytes(encoded(self.plan))
        def load(stills, blender):
            stills.preview = SimpleNamespace(data=dict(layout=self.layout))
            return dict(native=self.native, config={}), self.folder/'model'
        patcher = patch.object(Stills, 'active', load)
        patcher.start()
        self.addCleanup(patcher.stop)

    def open(self):
        project.initialise(self.args)
        return runner.Walkthrough(self.args.run)

    def test_concave_perimeter_not_only_endpoints(self):
        layout = dict(self.layout, floor=[[0,0],[1,0],[1,1],[2,1],[2,0],[5,0],[5,3],[0,3]])
        with self.assertRaisesRegex(ValueError, '边缘'):
            project.check_floor(self.plan, layout)
        self.plan['stops'][-1]['eye'][2] = 2.2
        with self.assertRaisesRegex(ValueError, '眼高'):
            project.check_floor(self.plan, self.layout)

    def test_shot_must_have_actual_reproduction_and_match_subjects(self):
        self.assertEqual(project.anchor(self.photo, 'chosen', self.plan)['frame'], 35)
        for key, value in [('room','other'), ('subjects',['other'])]:
            with self.assertRaisesRegex(ValueError, '静帧房间和主体'):
                project.anchor(self.photo, 'chosen', dict(self.plan, **{key:value}))
        with self.assertRaisesRegex(ValueError, '出图'):
            project.anchor(self.photo, 'unused', self.plan)
        (self.folder/'repeat.json').unlink()
        with self.assertRaisesRegex(ValueError, '复渲'):
            self.open()
        self.assertFalse(self.args.run.exists())

    def test_frozen_photography_and_resolution_pair(self):
        runner.check_motion(self.plan)
        with self.assertRaisesRegex(ValueError, '640'):
            runner.prepare(self.plan, {}, {})
        self.plan['recipe']['width'] = 640
        with self.assertRaises(ValueError):
            runner.check_motion(self.plan)
        self.plan['recipe']['seed'] += 1
        with self.assertRaisesRegex(ValueError, '光照'):
            project.anchor(self.photo, 'chosen', self.plan)

    def test_changed_photo_blocks_production_and_parallel_render_declined(self):
        walk = self.open()
        with patch.object(runner, 'native') as native:
            with self.assertRaisesRegex(ValueError, '单进程'):
                walk.render('dummy','x','y',30,False,2)
            (self.folder/'final').write_bytes(b'changed')
            with self.assertRaisesRegex(ValueError, '静帧产物'):
                walk.sample('dummy', 30, False)
            native.assert_not_called()

    def test_reject_unsupported_visibility_and_frame_drift(self):
        walk = self.open()
        state, _ = walk.active('dummy')
        lock = walk.definition['blender']
        result = dict(source_capture=self.native, scene_frame=35, build=lock['build'], blender=lock['version'],
                      contacts=self.contact, route=dict(segments=[dict(status='passed',clearance_m=.4)],clearance_m=.2),
                      excluded=[], framing_audit=dict(cropped_frames=[]),
                      visibility={str(i):dict(pixels=10000,hits={'fixture-1':300}) for i in walk.samples},
                      projections={str(i):dict(status='passed') for i in range(1,25)})
        project.check_capture(walk,result,state,None)
        result['visibility']['12']['hits'].clear()
        with self.assertRaisesRegex(ValueError,'遮挡'):
            project.check_capture(walk,result,state,None)
        with self.assertRaisesRegex(ValueError,'场景时刻'):
            project.check_capture(walk,dict(result,scene_frame=36),state,None)
        with self.assertRaisesRegex(ValueError,'落地'):
            project.check_capture(walk,dict(result,contacts=[]),state,None)
        with self.assertRaisesRegex(ValueError,'渲染范围'):
            project.check_capture(walk,dict(result,excluded=['other']),state,result)
        wrong = dict(pose=dict(frame=12),framing=dict(status='cropped'))
        with self.assertRaisesRegex(ValueError,'构图'):
            project.check_capture(walk,dict(result,frames=[wrong]),state,result)

    def receipts(self, *, mismatch=False):
        walk = self.open()
        segment = dict(status='passed', object='private-obstacle', clearance_m=.32,lower_bound=False)
        route = dict(status='passed',segments=[segment],clearance_m=.2)
        def frames(stage, nums):
            path = walk.attempt(stage)
            path.mkdir()
            rows = []
            for n in nums:
                file = path/f'frame-{n:04d}.png'
                file.write_bytes(png(8,6))
                rows.append(dict(pose=pose(walk.plan['stops'],n), framing=dict(status='passed'),
                    ref=walk.rel(file), sha256=sha(file.read_bytes()), pixel_sha256=f'{n:064x}'))
            if mismatch and stage == 'recheck':
                rows[1]['pixel_sha256'] = '7'*64
            contacts = self.contact + [dict(instance_id='other-room', status='passed')]
            return path, dict(frames=rows, blender='5.3.0', route=route, contacts=contacts, excluded=[],
                              framing_audit=dict(checked=24,cropped_frames=[]))
        for stage, nums in [('sample',walk.samples),*walk.chunks()]:
            path, data = frames(stage, nums)
            walk.complete(stage,path,native=data)
        attempt = walk.attempt('encode')
        attempt.mkdir()
        movie = attempt/'walkthrough.mp4'
        movie.write_bytes(b'0123456789')
        media = dict(sha256=sha(movie.read_bytes()), full_decode='passed', frames=24, fps=24)
        walk.complete('render',attempt,media=dict(media,ref=walk.rel(movie)),frames=data['frames'],reused_chunks=[])
        path, data = frames('recheck',walk.samples)
        walk.complete('recheck',path,native=data,media=media)
        return walk

    def test_mismatched_second_render_cannot_leave_run(self):
        walk = self.receipts(mismatch=True)
        with self.assertRaisesRegex(ValueError, '像素'):
            walk.package(self.root/'copy')
        self.assertFalse((self.root/'copy').exists())

    def test_combined_delivery_rejects_wrong_run_version_and_unselected_anchor(self):
        walk=self.receipts()
        self.assertEqual(pair_movie(self.photo,walk,['chosen']),0)
        with self.assertRaises(ValueError):
            pair_movie(self.photo,walk,['unused'])
        for key,value in [('source',{}),('stills',str(self.root)),('binding',{}),
                          ('anchor',dict(view='chosen',run='a'*64))]:
            with self.subTest(key),patch.dict(walk.definition,{key:value}),self.assertRaises(ValueError):
                pair_movie(self.photo,walk,['chosen'])

    def test_source_drift_marks_history_but_mismatched_gallery_refused(self):
        walk = self.receipts()
        gallery = SimpleNamespace(run=self.photo, manifest={}, state=lambda:'current',
                                  portable=False, paths=dict(snapshot=None))
        player = project.ProjectMovie(walk.folder, gallery)
        self.assertEqual(player.state(), 'current')
        self.assertEqual(player.manifest['contacts'], 1)
        self.assertTrue(player.manifest['test'])
        self.assertEqual(gallery.manifest['walkthrough'], 'chosen')
        (self.folder/'repeat').write_bytes(b'changed')
        self.assertEqual(player.state(), 'history')
        self.photo.definition['source']['revision']='old'
        with self.assertRaisesRegex(ValueError,'图库来源'):
            project.ProjectMovie(walk.folder, gallery)
        with self.assertRaisesRegex(ValueError,'静帧任务'):
            make_server(self.folder,self.root,walkthrough_run=walk.folder)

    def test_portable_payload_range_damage_and_restoration(self):
        walk = self.receipts()
        target = self.root/'movie'
        public = walk.package(target)
        self.assertEqual(public['adoption'],'pending')
        self.assertEqual(read_json(target/'manifest.json'),public)
        for secret in ('private-', 'room-a','fixture-1','stops','scene.blend'):
            self.assertNotIn(secret,encoded(public).decode())
        launch = runpy.run_path(str(target/'start.py'))
        checks = dict(launch['MEMBERS'], **{'start.py':sha((target/'start.py').read_bytes())})
        http = launch['server'](target, checks)
        self.addCleanup(http.server_close)
        t = threading.Thread(target=http.serve_forever,daemon=True)
        t.start()
        self.addCleanup(http.shutdown)
        def request(name='walkthrough.mp4', method='GET', **headers):
            conn = HTTPConnection('127.0.0.1',http.server_port,timeout=5)
            try:
                conn.request(method,'/'+name,headers=headers)
                r = conn.getresponse()
                return r.status, r.read(), r.getheader('Content-Range')
            finally:
                conn.close()
        self.assertEqual(request(Range='bytes=2-5'),(206,b'2345','bytes 2-5/10'))
        self.assertEqual(request(method='HEAD',Range='bytes=7-'),(206,b'','bytes 7-9/10'))
        self.assertEqual(request(Range='bytes=11-')[0],416)
        self.assertEqual(request(Origin='https://invalid.example')[0],403)
        self.assertEqual(request('start.py')[0],404)
        self.assertEqual(request(method='POST')[0],405)
        media = target/'walkthrough.mp4'
        before = media.read_bytes()
        media.write_bytes(before[::-1])
        self.assertEqual(request()[0],409)
        self.assertEqual(request('frame-0001.png')[0],200)
        media.write_bytes(before)
        self.assertEqual(request()[:2],(200,before))
        (target/'extra').write_bytes(b'test')
        with self.assertRaisesRegex(ValueError,'额外'):
            portable_movie.server(target,checks)

    def test_damage_to_non_key_frame_blocks_new_package(self):
        walk = self.receipts()
        (walk.folder/walk.receipt('render')['frames'][4]['ref']).write_bytes(b'changed')
        with self.assertRaisesRegex(ValueError,'已变化'):
            walk.package(self.root/'again')
        self.assertFalse((self.root/'again').exists())
