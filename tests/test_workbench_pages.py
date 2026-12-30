"""Static workbench binding and scene isolation. No browser, Blender or user files required."""
import hashlib
import json
from pathlib import Path
import re
import struct
import sys
import tempfile
import unittest
from unittest.mock import patch

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'tools/showcase'))
import apartment
import pages
import scenarios


class Pages(unittest.TestCase):
    def setUp(self):
        folder=tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.out=Path(folder.name).resolve()

    def test_bind_current_product_shell(self):
        pages.shell(self.out)
        html=(self.out/'index.html').read_text('utf8')
        original=(pages.UI/'review.html').read_text('utf8')
        ids=lambda text:set(re.findall(r'\bid="([^"]+)"',text))
        self.assertTrue(ids(original)<=ids(html))
        self.assertTrue({'case','guide','native','exampleLink','travel'}<=ids(html))
        self.assertEqual(html.split('<main>')[1].split('</main>')[0].replace('示意底图','CAD 底图'),
                         original.split('<main>')[1].split('</main>')[0])
        for name in re.findall(r'(?:src|href)="([^"]+)"',html):
            self.assertTrue(name.startswith('data:') or (self.out/name).is_file())
        for name in pages.VENDOR:
            self.assertEqual((self.out/'vendor'/name).read_bytes(),(pages.ASSETS/'instance-editor/vendor'/name).read_bytes())
        with self.assertRaises(ValueError):
            pages.replace('drift','expected','changed')

    def test_no_production_transport_or_project_dependency(self):
        pages.shell(self.out)
        for script in self.out.glob('*.js'):
            text=script.read_text('utf8')
            if 'fetch(' in text and script.name!='offline.js':
                self.assertIn('requestPage as fetch',text)
            self.assertNotRegex(text,r'(?i)https?://(?!www\.w3\.org/)[\w.-]|test/outputs|\.blend\b|XMLHttpRequest|sendBeacon|WebSocket')
        adapter=(self.out/'offline.js').read_text('utf8')
        self.assertIn("if(options.method==='POST') return Response.json(change(",adapter)
        self.assertNotIn('window.fetch',adapter)

    def generate(self):
        models=self.out/'meshes'
        models.mkdir()
        names={*apartment.LABELS,'cart2'}|{item[0] for group in apartment.ITEMS.values() for item in group}
        manifest={}
        for key in names:
            sample=json.dumps({'meshes':[key]}).encode()
            raw=struct.pack('<4sIII4s',b'glTF',2,20+len(sample),len(sample),b'JSON')+sample
            (models/(key+'.glb')).write_bytes(raw)
            for i in range(2 if key in ('cart','cart2','basin') else 1):
                (models/(key+str(i)+'.webp')).write_bytes(b'RIFF1234WEBP')
            manifest[key]=dict(sha=hashlib.sha256(raw).hexdigest(),bounds=[[0,0,0],[1,1,1]],center=[0,0,0])
        (models/'items.json').write_text(json.dumps(manifest),'utf8')
        return models

    def test_reject_unlisted_files_and_changed_meshes(self):
        meshes=self.generate()
        self.assertEqual(len(pages.check_meshes(meshes)),29)
        extra=meshes/'private.blend'
        extra.write_bytes(b'excluded')
        with self.assertRaises(ValueError):
            pages.check_meshes(meshes)
        extra.unlink()
        (meshes/'cart.glb').write_bytes((meshes/'cart2.glb').read_bytes())
        with self.assertRaises(ValueError):
            pages.check_meshes(meshes)

    @patch.object(apartment,'drawing')
    def test_case_and_instance_separation(self,_drawing):
        models=self.generate()
        media=self.out/'media'
        media.mkdir()
        revisions=set()
        for full in (True,False):
            data=apartment.assemble(models,media,full)
            book=scenarios.scenarios(data,models,full)
            self.assertNotIn('recording',book)
            self.assertNotIn('example',data)
            rows={r['id']:r for r in data['rows']}
            self.assertEqual(len(rows),55 if full else 8)
            self.assertEqual(len(set(r['room'] for r in rows.values())),11 if full else 1)
            self.assertEqual(len(data['batches']),5 if full else 1)
            revisions.add(data['revision'])
            self.assertTrue(all((media/r['model']).exists() and r['synthetic'] for r in rows.values()))
            for key,options in book['furniture'].get('trials',{}).items():
                self.assertEqual(options[rows[key]['asset']],key)
                self.assertTrue(all(value in rows for value in options.values()))
            for i,case in enumerate(book['comparison']['cases']):
                self.assertEqual(case,book['comparison/'+str(i)])
                self.assertEqual(case['signature'],book['versions']['signature'])
            if full:
                chairs={key for key,row in rows.items() if row['asset']=='chair'}
                self.assertEqual(chairs,{'chair-01','chair-02','chair-03','chair-04'})
                self.assertEqual(len({rows[key]['model'] for key in chairs}),1)
                self.assertEqual(len({str(rows[key]['placement']) for key in chairs}),4)
                self.assertIn('chair-02',book['furniture']['ids'])
                self.assertEqual(len(book['furniture']['ids']),46)
                self.assertEqual(len(book['comparison']['cases']),5)
                self.assertEqual(len(book['merge']['current']['objects']),3)
                self.assertEqual(len(book['furniture']['trials']['CT-01']),2)
        self.assertEqual(len(revisions),2)
