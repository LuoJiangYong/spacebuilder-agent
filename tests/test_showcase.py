"""Contracts for the offline demo only. Browser behaviour has a separate real-engine check."""
from pathlib import Path
import re
import shutil
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'tools/showcase'))
import preview


class Showcase(unittest.TestCase):
    def test_complete_portable_inventory(self):
        catalog = preview.validate(preview.SITE)
        self.assertEqual(set(catalog),set(preview.ITEMS))
        self.assertEqual(len(set(v['code'] for v in catalog.values())),len(catalog))
        for data in catalog.values():
            self.assertEqual(data['color'],data['colors'][0])
            self.assertEqual(len(set(data['colors'])),3)
            self.assertEqual(len(data['names']),3)
            self.assertEqual(set(data['pos']),set(preview.VIEWS))
            self.assertTrue(all(0<v<100 for pos in data['pos'].values() for v in pos))
            self.assertTrue(all(d>0 for d in data['size']))

    def test_disallow_extra_files_missing_assets_paths_and_metadata(self):
        with tempfile.TemporaryDirectory() as temp:
            site=Path(temp).resolve()/'example'
            shutil.copytree(preview.SITE,site)
            extra=site/'project.blend'
            extra.write_bytes(b'excluded')
            with self.assertRaises(ValueError):
                preview.validate(site)
            extra.unlink()
            for name,content in [('app.js',b'fetch("http://localhost/")'),('media/iso-base.webp',b'RIFF1234WEBPEXIF')]:
                file = site/name
                old = file.read_bytes()
                file.write_bytes(content)
                with self.assertRaises(ValueError):
                    preview.validate(site)
                file.write_bytes(old)
            (site/'media/panel-rug-0.webp').unlink()
            with self.assertRaises(ValueError):
                preview.validate(site)

    def test_readme_motion_and_direct_destination(self):
        text=(ROOT/'README.md').read_text('utf8')
        target = preview.PAGES
        hero=re.search(r'<a href="([^"]+)">\s*<picture>(.*?)</picture>\s*</a>',text,re.S)
        self.assertEqual(hero[1],target)
        self.assertIn(']('+target+')',text)
        for suffix in ('?case=daylight','studio/','#work/chair/0/iso','#panel/chair/1/iso/0',
                       '#compare/chair/1/room','#results/chair/1/room','#results/chair/1/room/tour'):
            self.assertIn(']('+target+suffix+')',text)
        self.assertRegex(hero[2],r'prefers-reduced-motion: reduce')
        gif=ROOT/re.search(r'<img[^>]+src="([^"]+)"',hero[2])[1]
        poster=ROOT/re.search(r'srcset="([^"]+)"',hero[2])[1]
        self.assertTrue(gif.read_bytes().startswith(b'GIF89a'))
        self.assertIn(b'NETSCAPE2.0',gif.read_bytes())
        self.assertEqual(poster.read_bytes()[8:12],b'WEBP')
        self.assertLess(gif.stat().st_size,2*1024**2)

    def test_landing_and_total_byte_budget(self):
        first=['index.html','app.css','app.js','scene.js','media/iso-base.webp']
        first.extend(f'media/{key}.webp' for key in preview.ITEMS)
        total = lambda names: sum((preview.SITE/name).stat().st_size for name in names)
        self.assertLess(total(first),350*1024)
        self.assertLess(total(preview.paths()),6*1024**2)

    def test_static_policy_and_no_skill_dependency(self):
        source=(preview.SITE/'index.html').read_text('utf8')
        self.assertIn("connect-src 'none'",source)
        self.assertIn("script-src 'self'",source)
        for ref in re.findall(r'(?:href|src)="([^"]+)"',source):
            self.assertTrue(ref.startswith(('#','data:')) or ref in preview.paths(),ref)
        script=(preview.SITE/'app.js').read_text('utf8')
        self.assertNotRegex(script,r'\b(fetch|XMLHttpRequest|WebSocket|sendBeacon|localStorage|sessionStorage)\b')
        self.assertFalse((ROOT/'skills/spacebuilder-agent/showcase').exists())
