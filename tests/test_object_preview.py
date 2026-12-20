"""No case files. Exercise the receiver, feedback and private version history together."""
from contextlib import closing
import http.client
import json
from pathlib import Path
import struct
import sys
import tempfile
import threading
from types import SimpleNamespace
import unittest
from unittest.mock import patch
import zlib

sys.path.insert(0, str(Path(__file__).resolve().parents[1]/'skills/spacebuilder-agent/scripts'))
import portable_preview
from preview_object import display_glb, packed_png, sha
from project_furniture import Furniture, NEUTRAL, exchange, linear, target
from project_preview import ObjectPreview, decode_feedback
from workbench import digest, encoded


def png(extra=b''):
    def chunk(kind, data):
        return struct.pack('>I', len(data))+kind+data+struct.pack('>I', zlib.crc32(kind+data))
    header = struct.pack('>IIBBBBB', 1,1,8,2,0,0,0)
    text = chunk(b'tEXt', extra) if extra else b''
    return (b'\x89PNG\r\n\x1a\n'+chunk(b'IHDR',header)+text+
            chunk(b'IDAT',zlib.compress(b'\0\xaa\xbb\xcc'))+chunk(b'IEND',b''))


def triangle():
    views, tail = [], bytearray()
    for value in (struct.pack('<3I',0,1,2), struct.pack('<9f',0,0,0,1,0,0,0,1,0),
                  struct.pack('<6f',0,0,1,0,0,1), png(), png()):
        views.append(dict(buffer=0,byteOffset=len(tail),byteLength=len(value)))
        tail.extend(value)
        tail.extend(bytes(-len(tail)%4))
    tail.extend(b'private-data')
    pbr = dict(baseColorTexture=dict(index=0),metallicRoughnessTexture=dict(index=1))
    doc = dict(asset=dict(version='2.0',generator='private'), extras=dict(token='private'),
               nodes=[dict(name='private',mesh=0)], materials=[dict(pbrMetallicRoughness=pbr)],
               textures=[dict(source=i) for i in range(2)],
               images=[dict(bufferView=i,mimeType='image/png') for i in (3,4)],
               buffers=[dict(byteLength=len(tail))],bufferViews=views,
               meshes=[dict(extras=dict(file_path='/private'),primitives=[
                   dict(material=0,attributes=dict(POSITION=1,TEXCOORD_0=2),indices=0)])],
               accessors=[dict(componentType=5125,type='SCALAR',count=3,bufferView=0),
                          dict(componentType=5126,type='VEC3',count=3,bufferView=1,min=[0]*3,max=[1,1,0]),
                          dict(componentType=5126,type='VEC2',count=3,bufferView=2)])
    head = encoded(doc)
    head += b' '*(-len(head)%4)
    return (struct.pack('<4sIII4s',b'glTF',2,28+len(head)+len(tail),len(head),b'JSON')+
            head+struct.pack('<I4s',len(tail),b'BIN\0')+tail)


def wrap(data):
    payload = json.dumps(data)
    return dict(payload=payload,sha256=sha(payload.encode()))


class DisplayTests(unittest.TestCase):
    def test_rebuild_discards_names_extras_and_unreferenced_bytes(self):
        model = display_glb(triangle(),'#43afbb')
        self.assertNotIn(b'private',model)
        self.assertEqual(model.count(png()),2)
        n, = struct.unpack_from('<I',model,12)
        doc = json.loads(model[20:20+n])
        self.assertEqual(doc['materials'][0]['pbrMetallicRoughness']['baseColorFactor'],linear('#43afbb'))
        self.assertEqual(doc['accessors'][0]['count'],3)
        self.assertEqual(doc['nodes'],[{'mesh':0}])

    def test_png_rejects_metadata_bad_crc_and_trailing_data(self):
        data = png()
        self.assertEqual(packed_png(data+b' '*(-len(data)%4)),data)
        for candidate in (png(b'source\0private'),data[:-1],data+b'X',data[:-1]+b'x'):
            with self.assertRaises(ValueError):
                packed_png(candidate)


class PreviewTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        store = self.store = ObjectPreview.__new__(ObjectPreview)
        self.root = store.directory = Path(temp.name).resolve()
        binding = getattr(self, 'binding', {'version':1})
        store.base = digest(binding)
        (self.root/'binding.json').write_bytes(encoded(binding))
        store.packages = self.root/'packages'
        store.folder = self.root/store.base
        store.folder.mkdir()
        store.inputs, store.verified = set(), {}
        store.original = 'a'*64
        store.review = SimpleNamespace(root=self.root, pending=False, failed={}, wait_ready=lambda timeout=30:True,
                                       snapshot={'watch':{}})
        store.identity = 'private-chair'
        self.raw = triangle()
        (self.root/'test.glb').write_bytes(self.raw)
        matrix = [[1,0,0,0],[0,1,0,0],[0,0,1,0],[0,0,0,1]]
        row = self.row = dict(id=store.identity,asset='private-asset',file='test.glb',sha=sha(self.raw),
                              placement=matrix,fit=matrix,normalization=matrix,bounds=[[0,0,0],[1,1,1]])
        store.rows = {store.identity:row}
        store.data = dict(rows=[row],layout=dict(floor=[[-2,-2],[2,-2],[2,2],[-2,2]],walls=[],glass=[]))
        draft = dict(action='draft',id=store.identity,values=dict(NEUTRAL,x=30),operation='1'*32,head=store.base)
        event = dict(command=draft,result=None)
        (store.folder/'event-0000001.json').write_bytes(encoded(dict(event,digest=digest(event))))
        self.first = self.native([],draft)
        event = dict(command=dict(action='apply',head=digest(event),operation='2'*32),result=self.first)
        (store.folder/'event-0000002.json').write_bytes(encoded(dict(event,digest=digest(event))))
        origin = store.folder/self.first['revision']
        store.spec = dict(version=1,head=digest(event),test=True,id=store.identity,label='Chair',
                          proof=sha((origin/'reopen.json').read_bytes()))
        (self.root/'source.json').write_bytes(encoded(store.spec))
        self.package = store.folder_for(self.first)
        self.command('build')
        self.manifest = json.loads((self.package/'manifest.json').read_bytes())
        self.feedback = {k:self.manifest[k] for k in ('version','revision','test','object','delivery','tint')}
        self.feedback.update(operation='4'*32,proposed='#44ff44',
                             view=dict(eye=[1,0,1],target=[0,0,0],fov=36,aspect='4:3',projection='perspective'))

    def native(self, stack, draft):
        key = 'i'+str(len(stack)+1)*16
        folder = self.store.folder/key
        folder.mkdir()
        values = draft['values']
        measured = dict(tint=linear(values['tint']),placement=target(self.row, values),bounds=self.row['bounds'],triangles=1)
        proof = encoded(dict(operation=key,measured=measured))
        (folder/'apply.json').write_bytes(proof)
        (folder/'reopen.json').write_bytes(proof)
        glb = exchange(self.raw,measured['tint'],self.row,key,measured['placement'])
        (folder/'scene.glb').write_bytes(glb)
        (folder/'scene.blend').write_bytes(key.encode())
        transform = dict(matrix=measured['placement'])
        receipt = dict(asset_id=self.row['asset'],normalization=dict(matrix=self.row['normalization']),
                       instances=[dict(instance_id=self.row['id'],instance_revision=key,placement=transform,
                                       fit=dict(matrix=self.row['fit']))],
                       outputs=[dict(format='blend',sha256=sha(key.encode())),dict(format='glb',sha256=sha(glb))])
        (folder/'assembly.json').write_bytes(encoded(receipt))
        return dict(id=self.row['id'],revision=key,model=sha(key.encode()),values=values,record=digest(receipt),
                    sha=sha(glb),**measured)

    def command(self, action, **opts):
        if action in ('draft','check'):
            opts.setdefault('feedback',json.dumps(wrap(self.feedback)))
        elif action != 'build':
            opts.setdefault('operation',{'apply':'5','undo':'6','discard':'7'}[action]*32)
        return self.store.save(dict({'action':action,'head':self.store.history()[0]},**opts))

    def test_preview_contains_no_private_authoring_files_or_ids(self):
        self.assertNotIn('private',json.dumps(self.manifest))
        self.assertTrue((self.package/'vendor/LICENSE').is_file())
        self.assertFalse(any(f.suffix == '.blend' or f.name in ('assembly.json','binding.json','TransformControls.js')
                             for f in self.package.rglob('*')))
        self.assertNotIn(b'private-chair',(self.package/'start.py').read_bytes())
        self.assertEqual(self.command('build')['head'],self.store.spec['head'])

    def test_feedback_is_bound_to_version_object_and_scope(self):
        for key, value in dict(delivery='0'*64,revision='other',test=1,object='other',tint='#000000',
                               proposed='#ffffff',operation='bad',position=[1,2,3]).items():
            with self.subTest(key=key), self.assertRaises(ValueError):
                decode_feedback(wrap(dict(self.feedback,**{key:value})),self.manifest)

    def test_invalid_view_or_corrupt_envelope(self):
        for change in [dict(eye=[0]*3),dict(eye=[True,1,2]),dict(target=[1,0,0]),dict(fov=55),
                       dict(eye=[float('inf'),0,2]),dict(aspect='1:1'),dict(extra='path')]:
            view = dict(self.feedback['view'],**change)
            with self.assertRaises(ValueError):
                self.command('check',feedback=json.dumps(wrap(dict(self.feedback,view=view))))
        envelope = wrap(self.feedback)
        envelope['payload'] += ' '
        with self.assertRaises(ValueError):
            self.command('draft',feedback=json.dumps(envelope))

    def test_preflight_no_write_replay_after_discard_rejected(self):
        self.assertEqual(self.command('check')['feedback'],self.feedback)
        self.assertEqual(self.store.history()[0],self.store.spec['head'])
        self.command('draft')
        self.assertEqual(self.store.history()[3]['values'],dict(NEUTRAL,x=30,tint='#44ff44'))
        with self.assertRaises(ValueError):
            self.command('draft')
        self.command('discard')
        with self.assertRaises(ValueError):
            self.command('draft')

    def test_reopen_redeliver_old_source_and_undo_boundary(self):
        with self.assertRaises(ValueError):
            self.command('undo')
        self.command('draft')
        with patch.object(Furniture,'apply',side_effect=self.native):
            state = self.command('apply')
        self.assertEqual(state['versions'][0]['view'],self.feedback['view'])
        self.assertFalse(state['versions'][0]['exists'])
        new = self.command('build')['versions'][0]
        self.assertEqual(new['previous']['revision'],self.first['revision'])
        with self.assertRaises(ValueError):
            self.command('check')
        self.assertEqual(self.command('undo')['versions'][1]['revision'],self.first['revision'])
        self.assertTrue((self.store.packages/new['folder']).is_dir())
        with self.assertRaises(ValueError):
            self.command('check')
        with self.assertRaises(ValueError):
            self.command('undo')

    def test_draft_survives_failed_native_and_changes_to_package(self):
        draft = self.command('draft')
        with patch.object(Furniture,'apply',side_effect=ValueError('failed')), self.assertRaises(ValueError):
            self.command('apply')
        (self.package/'extra.txt').write_bytes(b'bad')
        with self.assertRaises(ValueError):
            self.command('apply')
        self.assertEqual(self.store.snapshot_state(),draft)
        (self.package/'extra.txt').unlink()
        self.assertIsNone(self.command('discard')['draft'])

    def test_rehashed_draft_cannot_change_pose_or_add_hidden_fields(self):
        self.command('draft')
        path = self.store.folder/'event-0000003.json'
        record = json.loads(path.read_bytes())
        record.pop('digest')
        for field in ('position', 'view'):
            bad = json.loads(json.dumps(record))
            if field == 'position':
                bad['command']['values']['x'] += 1
            else:
                bad['feedback']['view']['name'] = 'private'
            path.write_bytes(encoded(dict(bad,digest=digest(bad))))
            with self.assertRaises(ValueError):
                self.store.history()

    def test_package_never_trusts_changed_manifest_or_launcher_hashes(self):
        (self.package/'start.py').write_text('print("wrong")',encoding='utf8')
        with self.assertRaises(ValueError):
            self.command('check')
        with self.assertRaises(ValueError):
            self.command('build')

    def test_changed_proof_source_or_package_is_not_silently_rebuilt(self):
        origin = self.store.folder/self.first['revision']
        for f in (origin/'scene.blend',origin/'scene.glb',origin/'reopen.json',origin/'assembly.json',
                  self.package/'model.glb',self.root/'test.glb',self.package/'manifest.json'):
            original = f.read_bytes()
            f.write_bytes(original+b'!')
            with self.assertRaises((OSError,ValueError)):
                self.command('build')
            f.write_bytes(original)
        self.assertEqual(self.command('check')['id'],self.store.identity)

    def test_no_general_edit_or_other_model_route(self):
        for path in ('preview/scene.blend','preview/../source.json','preview/i0000000000000000/model.glb'):
            self.assertEqual(self.store.get(path,lambda *args:args),(404,))
        for opts in (dict(head='old'),dict(values=NEUTRAL),dict(id='somewhere')):
            with self.assertRaises(ValueError):
                self.command('draft',**opts)

    def test_portable_http_restricts_members_and_detects_drift(self):
        files = {p.relative_to(self.package).as_posix():sha(p.read_bytes()) for p in self.package.rglob('*') if p.is_file()}
        httpd = portable_preview.server(self.package,files)
        self.addCleanup(httpd.server_close)
        threading.Thread(target=httpd.serve_forever,daemon=True).start()
        self.addCleanup(httpd.shutdown)

        def request(ref,method='GET',headers=None):
            with closing(http.client.HTTPConnection(*httpd.server_address,timeout=5)) as conn:
                conn.request(method,ref,headers=headers or {})
                res = conn.getresponse()
                res.read()
                return res.status
        self.assertEqual(request('/'),200)
        self.assertEqual(request('/model.glb','HEAD'),200)
        self.assertEqual(request('/','POST'),405)
        self.assertEqual(request('/',headers=dict(Origin='https://invalid.example')),403)
        for ref in ('/start.py','/open.cmd','/binding.json','/vendor/','/../model.glb','/model.glb?x'):
            self.assertEqual(request(ref),404)
        f = self.package/'manifest.json'
        f.write_text('{}',encoding='utf8')
        self.assertEqual(request('/manifest.json'),409)
        f.unlink()
        self.assertEqual(request('/'),409)
