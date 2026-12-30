"""Contracts for both README languages, the galleries and offline demo. Browser behaviour has a separate real-engine check."""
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
        target = preview.PAGES
        for lang,other in (('', '.en'),('.en', '')):
            text=(ROOT/f'README{lang}.md').read_text('utf8')
            hero=re.search(r'<a href="([^"]+)">\s*<picture>(.*?)</picture>\s*</a>',text,re.S)
            self.assertEqual(hero[1],target)
            for doc in (f'README{other}.md',f'docs/GALLERY{lang}.md',f'docs/INSTALL{lang}.md'):
                self.assertIn(']('+doc+')',text)
            for suffix in ('','?case=daylight','studio/','#still-subject=chair-02','#compare',
                           '#versions=open','#preview','#work/chair/0/iso','#panel/chair/1/iso/0',
                           '#compare/chair/1/room','#results/chair/1/room','#results/chair/1/room/tour'):
                self.assertIn(']('+target+suffix+')',text)
            self.assertRegex(hero[2],r'prefers-reduced-motion: reduce')
            self.assertRegex(hero[2],r'<img[^>]+alt="[^"]+"')
            gif=ROOT/re.search(r'<img[^>]+src="([^"]+)"',hero[2])[1]
            poster=ROOT/re.search(r'srcset="([^"]+)"',hero[2])[1]
            self.assertEqual((gif.name,poster.name),('home-chair.gif','home-chair.webp'))
            data=gif.read_bytes()
            self.assertTrue(data.startswith(b'GIF89a'))
            self.assertEqual(data[6:10],b'\x80\x04\xd0\x02')  # 1152 x 720
            self.assertIn(b'NETSCAPE2.0',data)
            self.assertEqual(poster.read_bytes()[8:12],b'WEBP')
            self.assertLess(len(data),2*1024**2)
            extras=sum((ROOT/name).stat().st_size for name in re.findall(r'!\[[^]]+\]\(([^)]+)\)',text))
            self.assertLess(len(data)+extras,2.3*1024**2)
            self.assertLess(poster.stat().st_size+extras,650*1024)

    def test_gallery_sources_and_document_links(self):
        media=set()
        for folder,stem in ((ROOT,'README'),(ROOT/'docs','GALLERY'),(ROOT/'docs','INSTALL')):
            seen=[]
            for lang in ('','.en'):
                doc=(folder/f'{stem}{lang}.md').read_text('utf8')
                refs=re.findall(r'\]\(([^)]+)\)',doc)
                for ref in refs+re.findall(r'(?:src|srcset)="([^"]+)"',doc):
                    if ref.startswith(('https://','#')):
                        continue
                    file=(folder/ref.split('#')[0]).resolve()
                    self.assertTrue(file.is_relative_to(ROOT) and file.is_file(),ref)
                    if file.suffix in ('.webp','.gif') and file.parent==ROOT/'docs/media':
                        media.add(file.name)
                if stem=='INSTALL':
                    continue
                links=[ref for ref in refs if ref.startswith(preview.PAGES)]
                images=re.findall(r'!\[[^]]+\]\(([^)]+)\)',doc)
                seen.append((links,images))
                if stem=='GALLERY':
                    self.assertEqual(len(re.findall(r'^### \d\d\s',doc,re.M)),12)
                    self.assertEqual(len(set(images)),11)
                    self.assertTrue(all(name.endswith('.webp') for name in images))
                    self.assertLess(sum((folder/name).stat().st_size for name in images),1.6*1024**2)
                    for i in (1,2):
                        self.assertIn(preview.PAGES+f'#panel/chair/1/iso/{i}',links)
                    self.assertIn(preview.PAGES+'#results/chair/1/room/tour',links)
            if seen:
                self.assertEqual(*seen)
        self.assertEqual(media,set(preview.PREVIEW_MEDIA))
        for name in media:
            data=(ROOT/'docs/media'/name).read_bytes()
            if name.endswith('.webp'):
                self.assertEqual(data[8:12],b'WEBP')
                self.assertNotIn(b'EXIF',data)
                self.assertNotIn(b'XMP ',data)
        card=(ROOT/'docs/media/social-preview.jpg').read_bytes()
        self.assertTrue(card.startswith(b'\xff\xd8'))
        self.assertLess(len(card),1_000_000)
        self.assertNotIn(b'Exif\x00\x00',card)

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
