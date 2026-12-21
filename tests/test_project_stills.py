"""Synthetic whole-project photography, source drift and read-only delivery."""
import copy
from pathlib import Path
import struct
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch
import zlib

sys.path.insert(0, str(Path(__file__).resolve().parents[1]/'skills/spacebuilder-agent/scripts'))
from preview_object import sha
from production_run import seal
from project_gallery import catalogue, Gallery, release
from project_stills import check_views, clean_png
from render_stills import Stills
from workbench import digest, encoded, make_server, read_json
from project_capture import Capture, initialise_selection, opening_layout, selection
from project_review import Review, load_review


def png(width, height, info=b''):
    def chunk(kind, raw):
        return struct.pack('>I', len(raw))+kind+raw+struct.pack('>I', zlib.crc32(kind+raw))
    ihdr = struct.pack('>IIBBBBB', width, height, 8, 2, 0, 0, 0)
    text = (chunk(b'tEXt', info)+chunk(b'eXIf', info)) if info else b''
    stream = zlib.compress((b'\0'+b'\x10\x20\x30'*width)*height)
    return b'\x89PNG\r\n\x1a\n'+chunk(b'IHDR', ihdr)+text+chunk(b'IDAT', stream)+chunk(b'IEND', b'')


class ProjectStillsTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name).resolve()
        self.folder = self.root/'private'
        self.folder.mkdir()
        self.row = dict(id='private-id', room='r1', label='木椅', asset='chair',
                        bounds=[[1, 1, 0], [2, 2, 1]], placement='placement')
        self.item = dict(self.row, bounds=[[2, 1, 0], [3, 2, 1]], placement='latest')
        self.data = dict(rows=[self.row], layout=dict(floor=[[0,0],[5,0],[5,4],[0,4]], height=3,
                         walls=[dict(points=[[3,2],[4,2],[4,3],[3,3]], holes=[])]),
                         calibration=dict(contacts={'private-id': dict(state='touch', hits=4, total=4, axis=2,
                            sign=-1, mode='floor', host='floor')}))
        view = dict(id='wide', label='室内全景', room='r1', eye=[1,3,1.6], target=[2.5,1.6,.4],
                    lens_mm=25, subjects=['private-id'], margin=.04)
        recipe = dict(width=800, height=600, samples=24, seed=1, world_strength=.3,
                      lights=[dict(eye=[1,1,2], target=[3,1,.9], power_w=100, size_m=1, colour=[1,1,1])])
        self.spec = dict(still_render_version='1', label='private-title', recipe=recipe,
                         views=[view, dict(view, id='tight', label='裁切', lens_mm=90),
                                dict(view, id='blocked', label='遮挡', lens_mm=36)])
        self.binding = dict(plan={'scene_revision':'private-plan'}, test=True, review='a'*64)
        seal(self.folder/'render-run.json', dict(still_run_version='project-1', binding=self.binding, plan=self.spec,
             source=dict(revision='private-revision', sha256='b'*64), paths=dict(blender='stub')), 'run_sha256')
        self.run = Stills(self.folder)
        self.calls = []

    def worker(self, _blender, _model, _config, phase, attempt, **kw):
        self.assertEqual(kw['worker'], 'blender_project_stills.py')
        self.calls.append(phase)
        attempt.mkdir()

        def photo(name, scale, samples):
            w, h = 800*scale//100, 600*scale//100
            (attempt/name).write_bytes(png(w, h, b'source\0private-name'))
            return dict(ref=name, width=w, height=h, samples=samples, pixel_sha256='c'*64, seconds=2)

        views = {}
        for view in kw['views']:
            key = view['id']
            status = {'wide':'passed','tight':'cropped','blocked':'obstructed'}[key]
            frame = dict(status=status, subjects={'private-id':dict(inside=key!='tight')}, excluded=['private-mesh'])
            row = views[key] = dict(framing=frame)
            if phase == 'sample':
                frame['visibility'] = dict(pixels=30000, hits={'private-id':2 if key=='blocked' else 400})
                row['diagnostic'] = photo(key+'-diagnostic.png', 28, 4)
                if status == 'passed':
                    row['sample'] = photo(key+'-sample.png', 40, 8)
            else:
                row['image'] = photo(key+'.png', 100, 24)
        return dict(phase=phase, geometry='matched', views=views, settings=dict(engine='Cycles'),
                    contacts=[dict(instance_id='private-id', status='passed', samples=4, offset=.0001)])

    def execute(self, phase, choices=(), worker=None):
        with patch.object(self.run, 'active', return_value=({'config':{}, 'native':{}}, self.root/'source')):
            with patch('render_stills.native', side_effect=worker or self.worker):
                return self.run.execute(phase, 'stub', choices)

    def test_subject_uses_applied_pose_and_checks_eye(self):
        actual = check_views(self.spec, self.data, self.item)
        self.assertEqual(actual['private-id']['placement'], 'latest')
        for eye in ([2.5,1.4,.5], [3.2,2.3,1], [1,3,3], [-1,2,1], [2.5,1.6,2]):
            with self.subTest(eye=eye), self.assertRaises(ValueError):
                self.spec['views'][0]['eye'] = eye
                check_views(self.spec, self.data, self.item)

    def prepare_selection(self):
        source = self.root/'source.blend'
        copy_path = self.root/'copy.blend'
        source.write_bytes(b'native')
        copy_path.write_bytes(source.read_bytes())
        model = sha(source.read_bytes())
        self.data['batches'] = [dict(model=source.name,sha=model,scene_revision='r1',scene_id='s')]
        snap = dict(review_version=1,data=self.data,watch={source.name:model,copy_path.name:model})
        (self.root/'review.json').write_bytes(encoded(dict(snap,snapshot_sha256=digest(snap))))
        review = Review(load_review(self.root),self.root)
        self.assertTrue(review.wait_ready())
        args = SimpleNamespace(snapshot=self.root,project_root=self.root,blender=Path(sys.executable),
                               spec=self.root/'plan.json',selection=self.root/'choice.json',
                               run=self.root/'single',resume=None)
        args.selection.write_bytes(encoded(selection(review)))
        args.spec.write_bytes(encoded(dict(self.spec,views=self.spec['views'][:1])))
        return review,args,copy_path

    def test_base_copy_needs_no_editor_or_other_subject(self):
        review,args,path = self.prepare_selection()
        doc = initialise_selection(args)
        self.assertEqual(doc['binding']['selection'],selection(review))
        self.assertNotIn('store',doc['paths'])
        run = Stills(args.run)
        state,actual = run.active(args.blender)
        self.assertEqual(actual,path)
        self.assertIsNone(state['config']['edited'])
        self.assertEqual(list(state['config']['subjects']),['private-id'])
        self.assertIsNone(state['native'])
        with self.assertRaises(FileExistsError):
            initialise_selection(args)
        path.write_bytes(b'drift')
        with self.assertRaises(ValueError):
            run.active(args.blender)
        path.write_bytes(b'native')
        self.assertEqual(run.active(args.blender)[1],path)

    def test_missing_or_ambiguous_native_copy_cannot_fall_back_to_original(self):
        review,args,path = self.prepare_selection()
        c = Capture(review,args.snapshot,None,selection(review))
        review.snapshot['watch']['third.blend']=c.ticket['model']
        with self.assertRaises(ValueError):
            c.resolve()
        del review.snapshot['watch']['third.blend'], review.snapshot['watch'][path.name]
        with self.assertRaises(ValueError):
            c.resolve()

    def test_choice_rejects_foreign_review_version_and_supplied_path(self):
        review,args,_ = self.prepare_selection()
        for patch_fields in (dict(review='f'*64),dict(model='c'*64),dict(path='source.blend'),
                             dict(revision='latest'),dict(version=True),dict(kind='feedback')):
            with self.subTest(patch_fields),self.assertRaises(ValueError):
                Capture(review,args.snapshot,None,dict(selection(review),**patch_fields)).resolve()

    def test_selection_preserves_legacy_inclusion_and_offscreen_collision_checks(self):
        other = dict(self.item, id='other', bounds=[[3,3,0],[4,4,2]])
        self.data['rows'].append(other)
        with self.assertRaises(ValueError):
            check_views(self.spec,self.data,other)
        result=check_views(self.spec,self.data,other,independent=True)
        self.assertEqual(list(result),['private-id'])
        moved = dict(other,bounds=[[.9,2.9,0],[1.1,3.1,2]])
        with self.assertRaises(ValueError):
            check_views(self.spec,self.data,moved,independent=True)
        self.data['calibration']['contacts']['private-id']['state']='gap'
        with self.assertRaises(ValueError):
            check_views(self.spec,self.data,None,independent=True)

    def test_jamb_extension_checks_selected_wall_and_preserves_review(self):
        layout=self.data['layout']
        frozen=copy.deepcopy(layout)
        view=dict(indices=[0],original=dict(ends=[3000]),proposed=dict(ends=[900]))
        changed=opening_layout(layout,view)
        self.assertEqual(layout,frozen)
        self.assertEqual(changed['walls'][0]['points'][0],[.9,2])
        for y in (2,2.5,3):
            self.spec['views'][0]['eye'][1] = y
            check_views(self.spec,self.data,None,independent=True)
            with self.subTest(y=y), self.assertRaises(ValueError):
                check_views(self.spec,dict(self.data,layout=changed),None,independent=True)

    def test_independent_capture_requires_identical_native_record_on_final(self):
        self.prepare_selection()
        self.run.definition['still_run_version']='project-2'
        def worker(*args,**kw):
            result=self.worker(*args,**kw)
            result['settings']['capture']=dict(sha=('a' if args[3]=='sample' else 'b')*64,
                                               objects=3,meshes=2,packed=1)
            return result
        self.execute('sample',worker=worker)
        with self.assertRaises(ValueError):
            self.execute('final',['wide'],worker=worker)
        self.assertFalse((self.folder/'final.json').exists())

    def test_pack_filter_declines_duplicate_missing_and_unverified_frames(self):
        self.execute('sample')
        self.execute('final',['wide'])
        self.execute('repeat')
        for choices in ([],['wide','wide'],['tight'],['absent'],['wide','blocked']):
            with self.assertRaises(ValueError):
                release(self.run,self.run.public(),choices)
        public,files = release(self.run,self.run.public(),['wide'])
        self.assertEqual(list(files),['view-01.png'])
        self.assertNotIn('private',str(public))

    def test_room_identity_and_support_are_required(self):
        for change in ({'subjects':['other']}, {'room':'r2'}, {'id':'tight'}):
            spec = copy.deepcopy(self.spec)
            spec['views'][0].update(change)
            with self.assertRaises(ValueError):
                check_views(spec, self.data, self.item)
        self.data['calibration']['contacts']['private-id']['hits'] -= 1
        with self.assertRaises(ValueError):
            check_views(self.spec, self.data, self.item)

    def test_project_declines_unselected_or_blocked_views(self):
        self.execute('sample')
        for choice in ([], ['wide','tight'], ['blocked'], ['unknown']):
            with self.assertRaises(ValueError):
                self.execute('final', choice)
        self.assertEqual(self.calls, ['sample'])

    def test_mask_and_placement_evidence_required(self):
        def fake(*args, **kw):
            result = self.worker(*args, **kw)
            result['views']['wide']['framing']['visibility']['hits'].clear()
            return result
        with self.assertRaises(ValueError):
            self.execute('sample', worker=fake)
        self.assertFalse((self.folder/'sample.json').exists())
        self.assertTrue(list(self.folder.glob('attempts/*/failure.json')))
        self.execute('sample')
        self.assertEqual(self.run.public()['failures'], ['sample'])

    def test_resumption_checks_stage_environment_and_contacts(self):
        self.execute('sample')
        for field in ('settings', 'coverage', 'filename', 'offset'):
            def drift(*args, **kw):
                result = self.worker(*args, **kw)
                if field == 'coverage':
                    result['views']['wide']['framing']['excluded'] = []
                elif field == 'filename':
                    result['views']['wide']['image']['ref'] = 'another.png'
                elif field == 'settings':
                    result['settings']['threads'] = 30
                else:
                    result['contacts'][0]['offset'] = .004
                return result
            with self.assertRaises(ValueError):
                self.execute('final', ['wide'], drift)
            self.assertFalse((self.folder/'final.json').exists())
        final = self.execute('final', ['wide'])
        self.assertEqual(self.execute('final', ['wide']), final)
        self.assertEqual(len(self.calls), 6)

    def test_source_change_during_render_never_seals(self):
        with patch.object(self.run, 'active', side_effect=[({'config':{},'native':{}}, 'model'), ValueError('changed')]):
            with patch('render_stills.native', side_effect=self.worker), self.assertRaisesRegex(ValueError, 'changed'):
                self.run.execute('sample', 'stub')
        self.assertFalse((self.folder/'sample.json').exists())

    def test_png_metadata_only_and_invalid_crc(self):
        path = self.root/'out.png'
        raw = png(5,3,b'path\0private')
        path.write_bytes(raw)
        clean_png(path)
        self.assertEqual(path.read_bytes(), png(5,3))
        for corrupt in (raw[:-1], raw+b'other', raw.replace(b'private',b'changed')):
            path.write_bytes(corrupt)
            with self.assertRaises(ValueError):
                clean_png(path)

    def test_only_reproduced_images_can_leave_private_run(self):
        self.execute('sample')
        self.execute('final', ['wide'])
        with self.assertRaises(ValueError):
            release(self.run, self.run.public())
        self.execute('repeat')
        destination = self.root/'pictures'
        with patch('project_gallery.active') as active:
            result = self.run.package(destination)
            self.assertEqual(active.call_count, 2)
        self.assertTrue(result['test'])
        self.assertEqual(result['adoption'], 'pending')
        self.assertEqual(read_json(destination/'manifest.json'), result)
        self.assertEqual([p.name for p in destination.glob('*.png')], ['view-01.png'])
        self.assertEqual((destination/'view-01.png').read_bytes(), png(800, 600))
        self.assertNotIn(b'private', encoded(result))
        self.assertNotIn(b'eye', encoded(result))
        self.assertNotIn(b'blocked', encoded(result))
        self.assertIn(b"'image/png'", (destination/'start.py').read_bytes())

    def test_gallery_reads_only_verified_images_and_survives_damage(self):
        self.execute('sample')
        gallery = Gallery.__new__(Gallery)
        gallery.run = self.run
        gallery.manifest, gallery.images = catalogue(self.run, self.data)
        def get(name):
            return gallery.get(name, lambda code, *args: code)
        for name in ('../render-run.json', 'wide-sample.png?copy', 'sample.json', 'wide-objects.png', 'wide-final.png'):
            self.assertEqual(get(name), 404)
        self.assertEqual(get('wide-sample.png'), 200)
        path = self.folder/gallery.images['wide-sample.png']['ref']
        image = path.read_bytes()
        path.write_bytes(png(2,2))
        self.assertEqual(get('wide-sample.png'), 409)
        self.assertEqual(get('wide-diagnostic.png'), 200)
        with self.assertRaises(ValueError):
            self.run.receipt('sample')
        path.write_bytes(image)
        self.assertEqual(get('wide-sample.png'), 200)

    def test_changed_or_missing_native_version_blocks_reissue(self):
        self.execute('sample')
        self.execute('final', ['wide'])
        self.execute('repeat')
        dest = self.root/'pictures'
        with patch('project_gallery.active', side_effect=[None, ValueError('source moved')]), self.assertRaises(ValueError):
            self.run.package(dest)
        self.assertFalse(dest.exists())
        self.assertEqual(self.run.public()['views'][0]['status'], 'reproduced')

    def test_cancelled_status_request_does_not_mask_real_errors(self):
        gallery = Gallery.__new__(Gallery)
        with patch('workbench.load_snapshot', return_value={}), patch('workbench.html', return_value=''):
            with make_server(self.root, self.root) as server:
                handler = Mock(close_connection=False)
                handler.wfile.write.side_effect = ConnectionAbortedError()
                server.RequestHandlerClass.respond(handler, 200, encoded('checking'), 'application/json')
                self.assertTrue(handler.close_connection)
                handler.wfile.write.side_effect = OSError('unexpected')
                with self.assertRaisesRegex(OSError, 'unexpected'):
                    server.RequestHandlerClass.respond(handler, 200, b'image', 'image/png')
        with patch.object(gallery, 'state', side_effect=ValueError('broken version')):
            with self.assertRaises(ValueError):
                gallery.get('state', Mock())
