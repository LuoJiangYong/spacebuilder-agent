"""Build a local README preview and a separate, allowlisted project-site folder."""
import argparse
import json
import os
from pathlib import Path
import re
import shutil

ROOT = Path(__file__).resolve().parents[2]
SITE = ROOT/'showcase'
PROJECT = 'spacebuilder-agent'
PAGES = f'https://luojiangyong.com/{PROJECT}/'
ITEMS = ('chair','sofa','rug')
VIEWS = ('iso','plan','room')
PREVIEW_MEDIA = ('daylight.webp','daylight.gif','home-chair.webp','home-chair.gif','chair-change.webp',
                 'home-compare.webp','home-opening.webp','home-merge.webp','home-tour.webp')


def paths():
    files = {'index.html','app.css','app.js','scene.js','media/daylight.mp4'}
    variants = ['base']+[f'{key}-{i}' for key in ITEMS for i in (1,2)]
    for view in VIEWS:
        files.update(f'media/{view}-{var}.webp' for var in variants)
    for key in ITEMS:
        files.add(f'media/{key}.webp')
        files.update(f'media/panel-{key}-{i}.webp' for i in range(3))
    return files


def validate(site):
    if site.is_symlink() or site.resolve()!=site.absolute():
        raise ValueError('Select a regular directory')
    found = set()
    for file in site.rglob('*'):
        if file.is_symlink() or file.resolve()!=file.absolute():
            raise ValueError('Linked file in site')
        if file.is_file():
            found.add(file.relative_to(site).as_posix())
    expected = paths()
    if found != expected:
        raise ValueError(f'Unexpected or missing site files: {sorted(found ^ expected)}')
    for name in expected:
        data = (site/name).read_bytes()
        if not data:
            raise ValueError(name)
        if name.endswith('.webp'):
            if data[:4]!=b'RIFF' or data[8:12]!=b'WEBP' or any(t in data for t in (b'EXIF',b'XMP ')):
                raise ValueError(name)
        elif name.endswith('.mp4'):
            if data[4:8]!=b'ftyp' or b'vide' not in data or b'soun' in data:
                raise ValueError(name)
        else:
            source = data.decode('utf8')
            if re.search(r'(?:https?:|file:|[a-z]:[\\/]|189-|localhost|127\.0\.0\.1|test/outputs|\.blend\b)',source,re.I):
                raise ValueError(f'Non-portable reference in {name}')
    return json.loads((site/'scene.js').read_text('utf8').split('const catalog = ',1)[1].strip().removesuffix(';'))


def build(output, *, workbench=False):
    # Only this developer preview needs a Markdown renderer. The static site has no dependencies.
    from markdown_it import MarkdownIt
    validate(SITE)
    output.mkdir(parents=True,exist_ok=False)
    public = output/PROJECT
    if workbench:
        public = public/'studio'
    files = paths()
    for name in sorted(files):
        target = public/name
        target.parent.mkdir(exist_ok=True,parents=True)
        shutil.copyfile(SITE/name,target)
    md = MarkdownIt('commonmark', {'html':True}).enable('table')
    documents = {'README.md':'index.html', 'README.en.md':'README.en.html'}
    for name in ('GALLERY','INSTALL'):
        for lang in ('','.en'):
            stem = f'docs/{name}{lang}'
            documents[stem+'.md'] = stem+'.html'

    # These belong to the README preview, outside the publishable site.
    for name in PREVIEW_MEDIA:
        target = output/'docs/media'/name
        target.parent.mkdir(exist_ok=True,parents=True)
        shutil.copyfile(ROOT/'docs/media'/name,target)

    def local(match):
        attr,ref = match.groups()
        if ref == PAGES+'studio/':
            destination, tail = public/'index.html', ''
        elif ref.startswith(PAGES):
            destination, tail = output/PROJECT/'index.html', ref[len(PAGES):]
        elif '://' in ref or ref.startswith('#'):
            return match[0]
        else:
            name, mark, fragment = ref.partition('#')
            tail = mark+fragment
            destination = (source.parent/name).resolve()
            relative = destination.relative_to(ROOT).as_posix()
            if relative in documents:
                destination = output/documents[relative]
            elif relative.startswith('docs/media/') and destination.name in PREVIEW_MEDIA:
                destination = output/relative
            elif relative.startswith('showcase/') and relative[9:] in files:
                destination = public/relative[9:]
            elif attr != 'href':
                raise ValueError(f'Unknown preview asset: {ref}')
        path = Path(os.path.relpath(destination,page.parent)).as_posix()
        return f'{attr}="{path}{tail}"'

    for name,target in documents.items():
        source, page = ROOT/name, output/target
        lang = 'en' if name.endswith('.en.md') else 'zh-CN'
        html = md.render(source.read_text('utf8'))
        html = re.sub(r'(href|src|srcset)="([^"]+)"',local,html)
        page.write_text(f'<!doctype html><html lang="{lang}"><meta charset="utf-8">'+"""
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta name="referrer" content="no-referrer">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; img-src 'self' data:; style-src 'unsafe-inline'; base-uri 'none'">
<title>SpaceBuilder Agent · Preview</title><link rel="icon" href="data:,">
<style>body{font:16px/1.65 system-ui,sans-serif;color:#1f2328;max-width:838px;padding:2vw 4vw;margin:auto;overflow-wrap:anywhere}
a{color:#0969da}h1,h2{padding-bottom:.25em;border-bottom:1px solid #d1d9e0}h2{margin-top:2em}
table{border-collapse:collapse}td,th{padding:.5em .9em;border:1px solid #d1d9e0}code,pre{background:#f6f8fa;overflow:auto}
blockquote{color:#59636e;border-left:4px solid #d1d9e0;margin-left:0;padding-left:1em}img{max-width:100%}
@media(prefers-color-scheme:dark){body{background:#0d1117;color:#e6edf3}a{color:#58a6ff}code,pre{background:#161b22}blockquote{color:#a4afbb}}
</style><body>"""+html+'</body></html>',encoding='utf8')
    print(output/'index.html')


if __name__=='__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output',type=Path,required=True)
    build(parser.parse_args().output.resolve())
