"""Local delivery boundaries and recovery. Browser and Blender run separately."""
import base64
import gzip
from http.client import HTTPConnection
from pathlib import Path
import struct
import sys
import tempfile
from threading import Thread
import unittest
from unittest.mock import patch
from urllib.parse import urlencode, urlsplit

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'skills/spacebuilder-agent/scripts'))
from preview_delivery import build_atlas, inventory, open_package, seal_package, sha, standalone, task_binding, tour_stations
from workbench import digest, encoded, make_server, read_json


class PreviewDeliveryTest(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name).resolve()
        self.project = self.root / 'project'
        self.project.mkdir()
        self.output = self.root / 'workbench'
        self.output.mkdir()
        self.catalog = self.root / 'deliveries'
        self.bundle = self.catalog / 'atlas-test'
        self.snapshot = dict(workbench_snapshot_version='1', project_ref='project.json', watch={},
                             tasks=[dict(workbench_task_id='review', plan=None, input_refs=[], label='工作台验收')])
        self.snapshot['snapshot_sha256'] = digest(self.snapshot)
        (self.output/'snapshot.json').write_bytes(encoded(self.snapshot))
        self.spz = self.root / 'demo.spz'
        self.spz.write_bytes(gzip.compress(struct.pack('<4sIIBBBB',b'NGSP',2,10,0,12,0,0)))
        self.video = self.root / 'demo.mp4'
        self.video.write_bytes(b'\x00\x00\x00\x14ftypmp42' + bytes(12))

    def build(self, **sources):
        return build_atlas(self.output,'review',self.bundle,'素材验收','mock task',sources)

    def run_server(self, server):
        thread=Thread(target=server.serve_forever,daemon=True)
        thread.start()
        self.addCleanup(thread.join,5)
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        return server

    def request(self, server, method, ref, headers=None, body=None):
        connection=HTTPConnection('127.0.0.1',server.server_port,timeout=5)
        try:
            connection.request(method,ref,body=body,headers=headers or {})
            response=connection.getresponse()
            return response.status, dict(response.getheaders()), response.read()
        finally:
            connection.close()

    def test_atlas_partial_and_preserve_first_bundle(self):
        result=self.build(spz=self.spz,glb=self.video)
        public=read_json(self.bundle/'manifest.json')
        self.assertEqual(public['artifacts']['spz']['points'],10)
        self.assertEqual(public['artifacts']['glb']['status'],'invalid')
        self.assertEqual(public['artifacts']['video']['status'],'missing')
        self.assertNotIn('world.glb',result['files'])
        self.assertNotIn('editor.js',result['files'])
        self.assertNotIn('delivery.json',result['files'])
        self.assertIn('spark/LICENSE',result['files'])
        with self.assertRaises(ValueError):
            self.build(video=self.video)
        self.assertEqual(open_package(self.bundle),result)

    def test_corrupt_inputs_do_not_create_successful_directory(self):
        self.spz.write_bytes(b'not spz')
        with self.assertRaises(ValueError):
            self.build(spz=self.spz,glb=self.video)
        self.assertFalse(self.bundle.exists())
        self.assertFalse(list(self.catalog.iterdir()))

    def test_cameras_retain_relative_checked_parts_without_remote_metadata(self):
        camera_path=self.root/'cameras.json'
        photo=self.root/'rgb.jpg'
        photo.write_bytes(b'\xff\xd8'+bytes(20))
        frame=dict(camera=dict(extrinsics=dict(coordinateSystem='rub',position=[0,1,2],quaternion=[0,0,0,1]),
                               intrinsics=dict(fx=120,fy=120,cx=64,cy=32,width=128,height=64)),
                   imageAsset=dict(path='rgb.jpg',url='https://ignored.example/private?signature=secret'),
                   depth=dict(depthAsset=dict(path='../original.exr')))
        camera_path.write_bytes(encoded(dict(frames=[frame,{'camera': {}}])))
        result=self.build(cameras=camera_path)
        self.assertNotIn('spark/LICENSE',result['files'])
        public=read_json(self.bundle/'manifest.json')
        self.assertEqual([row['status'] for row in public['cameras']],['partial','invalid'])
        self.assertIn('cameras/1.jpg',result['files'])
        self.assertNotIn('secret',(self.bundle/'manifest.json').read_text(encoding='utf-8'))

    def test_catalog_binding_and_digest(self):
        self.build(video=self.video)
        self.assertEqual(len(list(inventory(self.catalog,self.snapshot))),1)
        other=dict(self.snapshot,snapshot_sha256='0'*64)
        self.assertFalse(list(inventory(self.catalog,other)))
        record=read_json(self.bundle/'delivery.json')
        (self.bundle/'delivery.json').write_bytes(encoded(dict(record,label='手工篡改')))
        self.assertFalse(list(inventory(self.catalog,self.snapshot)))

    def test_standalone_ranges_and_changed_file(self):
        self.build(video=self.video)
        server=self.run_server(standalone(self.bundle,0))
        self.assertEqual(self.request(server,'GET','/')[0],200)
        status,headers,data=self.request(server,'GET','/world.mp4',{'Range':'bytes=4-7'})
        self.assertEqual((status,data),(206,b'ftyp'))
        self.assertEqual(headers['Content-Range'],'bytes 4-7/24')
        self.assertEqual(self.request(server,'GET','/world.mp4',{'Range':'bytes=100-'})[0],416)
        self.assertEqual(self.request(server,'HEAD','/world.mp4')[2],b'')
        self.assertEqual(self.request(server,'GET','/delivery.json')[0],404)
        (self.bundle/'world.mp4').write_bytes(b'manual change')
        self.assertEqual(self.request(server,'GET','/world.mp4')[0],409)
        self.assertEqual(self.request(server,'GET','/')[0],200)

    def test_preview_stations_require_bound_room_and_real_eye_height(self):
        points=[[0,0,.3],[4,0,.3],[4,2,.3],[0,2,.3]]
        rooms=[dict(space_id='room',boundary=points)]
        stop=dict(label='指定机位',room='room',eye=[1,1,1.8],target=[3,1,1.4])
        self.assertEqual(tour_stations([stop],rooms),[stop])
        for wrong in (dict(stop,room='different'),dict(stop,eye=[10,1,1.8]),dict(stop,eye=[1,1,.2])):
            with self.assertRaises(ValueError):
                tour_stations([wrong],rooms)

    def test_workbench_decision_reopen_and_unavailable_cli(self):
        result=self.build(video=self.video)
        with patch('delivery_view.shutil.which',return_value=None):
            server=self.run_server(make_server(self.output,self.project,delivery_root=self.catalog))
            path=urlsplit(server.workbench_url).path+'deliveries/'
            _, page_headers, data = self.request(server,'GET',path)
            self.assertEqual(page_headers['Referrer-Policy'],'same-origin')
            body=data.decode('utf-8')
            self.assertIn('当前环境未发现 CLI',body)
            self.assertIn('本地环境参考',body)
            headers={'Content-Type':'application/x-www-form-urlencoded'}
            record=urlencode(dict(entry='atlas-test',delivery=result['digest'],status='review',
                                  note='等待试验 <深度>',expected=''))
            self.assertEqual(self.request(server,'POST',path+'decision',headers,record)[0],303)
            html=self.request(server,'GET',path)[2].decode('utf-8')
            self.assertIn('用户采用 · 需复核',html)
            self.assertIn('&lt;深度&gt;',html)
            self.assertEqual(self.request(server,'POST',path+'decision',headers,record)[0],409)
            self.assertEqual(self.request(server,'GET',path+'packages/atlas-test/world.mp4')[0],200)

    def test_workbench_import_uses_local_project_files(self):
        self.catalog.mkdir()
        (self.project/'movie.mp4').write_bytes(self.video.read_bytes())
        server=self.run_server(make_server(self.output,self.project,delivery_root=self.catalog))
        path=urlsplit(server.workbench_url).path+'deliveries/'
        form=dict(task='review',entry='world-local',title='可用环境',version='版本一',
                  spz='',glb='',cameras='',video='movie.mp4')
        headers={'Content-Type':'application/x-www-form-urlencoded'}
        self.assertEqual(self.request(server,'POST',path+'import',headers,urlencode(form))[0],303)
        self.assertEqual(self.request(server,'GET',path+'packages/world-local/world.mp4')[2],self.video.read_bytes())
        bad=urlencode(dict(form,entry='world-other',video='../demo.mp4'))
        self.assertEqual(self.request(server,'POST',path+'import',headers,bad)[0],409)
        self.assertFalse((self.catalog/'world-other').exists())

    def test_chisel_preparation_cannot_be_adopted_as_generated_result(self):
        self.bundle.mkdir(parents=True)
        (self.bundle/'index.html').write_text('test', encoding='utf-8')
        artifacts = dict(depth='depth.exr', camera='camera.json', request='request-template.json',
                         evidence='checks.json')
        for ref in artifacts.values():
            (self.bundle/ref).write_bytes(b'fixture')
        public = dict(kind='atlas-chisel-input', label='单机位准备', status='prepared',
                      source={'version': 'native-2', 'provider': 'Blender'}, artifacts=artifacts,
                      view={'label': '入口'}, depth={'width': 1280, 'height': 720})
        record = seal_package(self.bundle,self.bundle,task_binding(self.snapshot,'review'),public)
        server = self.run_server(make_server(self.output,self.project,delivery_root=self.catalog))
        path = urlsplit(server.workbench_url).path+'deliveries/'
        page = self.request(server,'GET',path)[2].decode('utf-8')
        self.assertIn('已准备 · 云端待提交',page)
        self.assertNotIn('保存用户决定',page)
        body = urlencode(dict(entry=self.bundle.name,delivery=record['digest'],status='adopted',
                              note='',expected=''))
        self.assertEqual(self.request(server,'POST',path+'decision',
                                      {'Content-Type':'application/x-www-form-urlencoded'},body)[0],409)
        status,headers,_ = self.request(server,'GET',path+'packages/atlas-test/depth.exr')
        self.assertEqual((status,headers['Content-Type']),(200,'image/x-exr'))

    def test_chisel_offline_preparation_links_to_only_its_completed_result(self):
        binding = task_binding(self.snapshot,'review')
        self.bundle.mkdir(parents=True)
        (self.bundle/'index.html').write_text('test',encoding='utf-8')
        refs = dict(depth='depth.exr',camera='camera.json',request='request-template.json',evidence='checks.json')
        for ref in refs.values():
            (self.bundle/ref).write_bytes(b'fixture')
        source = dict(version='original',provider='Blender')
        prepared = seal_package(self.bundle,self.bundle,binding,dict(kind='atlas-chisel-input',label='单机位准备',
                               status='prepared',source=source,artifacts=refs,view={'label':'入口'},
                               depth={'width':1280,'height':720}))
        for name, predecessor in (('result-right',prepared['digest']),('result-other','unrelated-digest')):
            folder=self.catalog/name
            folder.mkdir()
            (folder/'index.html').write_text('test',encoding='utf-8')
            (folder/'atlas-image.jpg').write_bytes(b'fixture image')
            (folder/'atlas-receipt.json').write_bytes(b'fixture receipt')
            seal_package(folder,folder,binding,dict(kind='atlas-chisel-result',label=name,status='completed',
                         source=dict(source,provider='AtlasChisel'),preparation_digest=predecessor,
                         artifacts={'image':'atlas-image.jpg','receipt':'atlas-receipt.json'},camera={'status':'matched'}))
        server=self.run_server(make_server(self.output,self.project,delivery_root=self.catalog))
        path=urlsplit(server.workbench_url).path+'deliveries/'
        page=self.request(server,'GET',path)[2].decode('utf-8')
        self.assertIn('已准备 · 关联单图已回读',page)
        self.assertIn('href="packages/result-right/" target="_blank" rel="noopener">查看关联单图',page)
        self.assertNotIn('href="packages/result-other/" target="_blank" rel="noopener">查看关联单图',page)
        self.assertIn('用户采用 · 待确认',page)

    def room_reference_fixture(self, source_room='room-a'):
        self.snapshot['tasks'][0].update(
            plan=dict(project_id='project-a', scene_id='scene-a', scene_revision='v1',
                      spaces=[dict(space_id='room-a', label='主房间'), dict(space_id='room-b', label='次房间')]),
            space_ids=['room-a', 'room-b'],
        )
        self.save_snapshot()
        self.bundle.mkdir(parents=True)
        (self.bundle/'index.html').write_text('fixture', encoding='utf-8')
        image = self.bundle/'atlas-image.png'
        image.write_bytes(base64.b64decode(
            'iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mNk+A8AAQUBAScY42YAAAAASUVORK5CYII='))
        camera = dict(intrinsics=dict(width=1, height=1, fx=1., fy=1., cx=.5, cy=.5),
                      extrinsics=dict(coordinateSystem='rub', position=[0, 1, 2], quaternion=[0, 0, 0, 1]))
        receipt = dict(task='atlasChisel', task_version='v1', operation_id='fixture-operation', completed=True,
                       returned_camera=camera, image=dict(ref=image.name, sha256=sha(image), width=1, height=1,
                                                         decode='passed'))
        (self.bundle/'atlas-receipt.json').write_bytes(encoded(receipt))
        manifest = dict(kind='atlas-chisel-result', label='单图', status='completed',
                        source=dict(version='native-v1', model_sha256='1'*64, provider='AtlasChisel'),
                        view=dict(id='overview', label='入口全景', room=source_room),
                        artifacts=dict(image=image.name, receipt='atlas-receipt.json'), camera={'status':'matched'},
                        preparation_digest='preflight')
        record = seal_package(self.bundle, self.bundle, task_binding(self.snapshot, 'review'), manifest)
        return record, image, camera

    def save_snapshot(self):
        self.snapshot.pop('snapshot_sha256', None)
        self.snapshot['snapshot_sha256'] = digest(self.snapshot)
        (self.output/'snapshot.json').write_bytes(encoded(self.snapshot))

    def reference_action(self, server, record):
        path = urlsplit(server.workbench_url).path+'deliveries/room-reference'
        form = urlencode(dict(entry=self.bundle.name, delivery=record['digest']))
        return self.request(server, 'POST', path, {'Content-Type':'application/x-www-form-urlencoded'}, form)

    def test_room_reference_reopens_from_sealed_copy_in_its_own_room(self):
        padding = max(12, 108 - len(str(self.root/'deliveries')) - 1)
        self.catalog = self.root / ('d' * padding) / 'deliveries'
        self.bundle = self.catalog/'atlas-test'
        record, source, camera = self.room_reference_fixture()
        raw = source.read_bytes()
        server = self.run_server(make_server(self.output, self.project, delivery_root=self.catalog))
        status, headers, _ = self.reference_action(server, record)
        self.assertEqual(status, 303)
        href = headers['Location']
        self.assertEqual(self.reference_action(server, record)[1]['Location'], href)
        references = list((self.catalog/'.room-references').glob('*/*/reference.json'))
        self.assertEqual(len(references), 1)
        persisted = read_json(references[0])
        self.assertEqual(persisted['camera'], camera)
        self.assertEqual(persisted['operation']['id'], 'fixture-operation')
        self.assertEqual(persisted['image']['sha256'], sha(source))
        self.assertFalse((self.catalog/'.decisions').exists())
        self.bundle.rename(self.root/'archived-delivery')
        self.snapshot['tasks'][0]['plan']['scene_revision'] = 'v2'
        self.save_snapshot()
        restarted = self.run_server(make_server(self.output, self.project, delivery_root=self.catalog))
        href = urlsplit(restarted.workbench_url).path + 'room-references/?task=review&room=room-a'
        body = self.request(restarted, 'GET', href)[2].decode('utf-8')
        self.assertIn('历史来源', body)
        self.assertIn('fixture-operation', body)
        image_url = href + '&image=' + record['digest']
        self.assertEqual(self.request(restarted, 'GET', image_url)[2], raw)
        self.assertNotIn('fixture-operation', self.request(restarted, 'GET', href.replace('room-a', 'room-b'))[2].decode('utf-8'))
        self.assertEqual(self.request(restarted, 'GET', image_url.replace('room-a', 'room-b'))[0], 409)
        image = references[0].with_name('reference.png')
        image.write_bytes(b'changed')
        self.assertEqual(self.request(restarted, 'GET', image_url)[0], 409)
        self.assertNotIn('<img ', self.request(restarted, 'GET', href)[2].decode('utf-8'))
        image.write_bytes(raw)
        self.assertEqual(self.request(restarted, 'GET', image_url)[2], raw)

    def test_room_reference_refuses_source_room_outside_the_task(self):
        record, _, _ = self.room_reference_fixture(source_room='elsewhere')
        server = self.run_server(make_server(self.output, self.project, delivery_root=self.catalog))
        self.assertEqual(self.reference_action(server, record)[0], 409)
        self.assertFalse((self.catalog/'.room-references').exists())

    def test_room_reference_refuses_changed_w5_bytes_before_registration(self):
        record, source, _ = self.room_reference_fixture()
        source.write_bytes(b'changed')
        server = self.run_server(make_server(self.output, self.project, delivery_root=self.catalog))
        self.assertEqual(self.reference_action(server, record)[0], 409)
        self.assertFalse(list((self.catalog/'.room-references').glob('*/*/reference.json')))
