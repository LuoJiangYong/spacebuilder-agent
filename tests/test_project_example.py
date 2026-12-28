"""No project data, Blender installation or browser needed for these boundaries."""
from contextlib import closing
from http.client import HTTPConnection
import json
from pathlib import Path
import sys
import tempfile
from threading import Thread
import unittest
from unittest.mock import patch
from urllib.parse import urlsplit

sys.path.insert(0, str(Path(__file__).resolve().parents[1]/'skills/spacebuilder-agent/scripts'))
from project_example import Example, SCENE, differences, seal, sha, write
from workbench import encoded, file_hash, make_server, read_json


class LocalExample(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name).resolve()/'sample'
        self.origin = sha(b'origin')
        self.state = dict(geometry='mesh', controls={'object/table': {'height': 3}})
        self.model = sha(b'example')
        targets = {'show/index.html':b'picture','show/walkthrough.mp4':b'frame',
                   'models/'+self.model+'.glb':b'example'}
        for name, data in targets.items():
            write(self.root/name, data)
        view = dict(selection=dict(model=self.origin), objects=[dict(sha=self.model)],
                    models={self.model:'models/'+self.model+'.glb'}, quality=dict(readonly=False))
        record = dict(version=1, media={}, watch={k:sha(v) for k,v in targets.items()}, data={}, example=view)
        write(self.root/SCENE, b'preserved')
        write(self.root/'source.json', encoded(record))
        self.pin = seal(self.root,record,self.state,self.state)
        self.example = Example(self.root,self.pin)
        self.example.ready()

    def test_independent_root_and_damaged_inputs(self):
        new = self.root.parent/'独立 路径'
        self.root.rename(new)
        sample = Example(new, self.pin)
        sample.ready()
        (new/'show/index.html').write_bytes(b'altered')
        with self.assertRaises(ValueError):
            sample.branch()
        (new/'show/index.html').write_bytes(b'picture')
        sample.ready()
        (new/SCENE).unlink()
        with self.assertRaises(ValueError):
            sample.branch()
        with self.assertRaises(ValueError):
            Example(new, '0'*64)
        (new/'project/controls.json').write_bytes(b'{}')
        with self.assertRaises(ValueError):
            Example(new, self.pin)

    def test_copy_continue_and_revert(self):
        sample = self.example
        name = sample.branch()
        path, _ = sample.scene(name)
        self.assertEqual(sample.edits(), [dict(name=name,state='draft')])
        path.write_bytes(b'new')
        changed = dict(self.state, controls={'object/table': {'height': 4}})
        with patch('project_example.native',return_value=changed):
            receipt = sample.record(name, 'blender')
            self.assertEqual(receipt['changes'],[dict(target='object/table',field='height',before=3,after=4)])
            with self.assertRaises(ValueError):
                sample.record(name,'blender')
        self.assertEqual(sample.edits()[0]['state'],'checked')
        current = sample.branch(name)
        self.assertEqual(sample.scene(current)[0].read_bytes(),b'new')
        history = sample.folder(current)/'draft.json'
        correct = history.read_bytes()
        history.write_bytes(encoded(dict(read_json(history),parent=sha(b'wrong'))))
        with self.assertRaises(ValueError):
            sample.scene(current)
        history.write_bytes(correct)
        self.assertEqual(sample.scene(sample.branch())[0].read_bytes(),b'preserved')
        path.write_bytes(b'changed')
        with self.assertRaises(ValueError):
            sample.branch(name)
        self.assertIn('changed',[i['state'] for i in sample.edits()])
        self.assertEqual((self.root/SCENE).read_bytes(),b'preserved')

    def test_guarded_changes_and_concurrent_save(self):
        for state in [dict(self.state,geometry='altered'),dict(self.state,controls={}),
                      dict(self.state,controls={'object/table': {'width':3}})]:
            with self.assertRaises(ValueError):
                differences(self.state,state)
        name = self.example.branch()
        path,_ = self.example.scene(name)
        def concurrent(*args):
            path.write_bytes(b'changed')
            return self.state
        with patch('project_example.native', side_effect=concurrent), self.assertRaises(ValueError):
            self.example.record(name,'blender')
        self.assertFalse((path.parent/'receipt.json').exists())

    def test_missing_member_before_seal_does_not_create_a_pin(self):
        folder = self.root.parent/'new'
        write(folder/'source.json', (self.root/'source.json').read_bytes())
        write(folder/SCENE, b'copy')
        with self.assertRaises(ValueError):
            seal(folder, read_json(folder/'source.json'), self.state, self.state)
        self.assertFalse((folder/'manifest.json').exists())

    def test_path_and_mixed_modes(self):
        for bad in ('../sample', 'project', './123456789abc','ab/cde',''):
            with self.assertRaises(ValueError):
                self.example.folder(bad)
        with self.assertRaises(ValueError):
            make_server(self.root,self.root,example=self.example,quality_store=self.root)
        with self.assertRaises(ValueError):
            make_server(self.root,self.root.parent,example=self.example)
        source = read_json(self.root/'source.json')
        source['watch']['show/../manifest.json'] = self.pin
        (self.root/'source.json').write_bytes(encoded(source))
        manifest = read_json(self.root/'manifest.json')
        manifest['files']['source.json'] = file_hash(self.root/'source.json')
        (self.root/'manifest.json').write_bytes(encoded(manifest))
        with self.assertRaises(ValueError):
            Example(self.root,file_hash(self.root/'manifest.json'))

    def test_only_verified_members_and_no_native_access(self):
        with make_server(self.root,self.root,example=self.example) as server:
            worker = Thread(target=server.serve_forever,daemon=True)
            worker.start()
            def request(route, code, method='GET', **headers):
                url = urlsplit(server.workbench_url)
                with closing(HTTPConnection(url.hostname, url.port, timeout=15)) as conn:
                    conn.request(method, url.path+route, headers=headers)
                    response = conn.getresponse()
                    self.assertEqual(response.status,code,route)
                    return response.read()
            try:
                for target in ('','data','example.js','status','show/','example-edits'):
                    request(target,200)
                runtime = json.loads(request('runtime',200))
                self.assertEqual(runtime['panel'], self.example.manifest['panel'])
                self.assertNotIn('root',runtime)
                self.assertNotIn('interpreter',runtime)
                self.assertEqual(json.loads(request('status',200))['completed'],len(self.example.watch))
                self.assertIn(b'"readonly": true',request('quality',200))
                for target in (SCENE,'show/../source.json','manifest.json','edits','models/%2e%2e','show/other'):
                    request(target,404)
                request('quality',405,'POST')
                request('data',403,Origin='https://example.org')
                self.assertEqual(request('show/walkthrough.mp4',206,Range='bytes=1-2'),b'ra')
                request('show/walkthrough.mp4',200,'HEAD')
                model = 'models/'+self.model+'.glb'
                self.assertEqual(request(model,200),b'example')
                (self.root/model).write_bytes(b'corrupt')
                request(model,409)
            finally:
                server.shutdown()
                worker.join()
