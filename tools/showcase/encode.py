"""Encode the synthetic shots to a fresh review directory. Never publish or copy source files."""
import argparse
import hashlib
import json
from pathlib import Path
import subprocess

from preview import ITEMS, SITE, paths, validate


def sha(path):
    with path.open('rb') as f:
        return hashlib.file_digest(f,'sha256').hexdigest()


def encode(source, output):
    audit = json.loads((source/'audit.json').read_bytes())
    items = json.loads((source/'measured.json').read_bytes())
    if sha(source/'studio.blend') != audit['base'] or set(items)!=set(ITEMS):
        raise ValueError('Unverified scene')
    if sha(SITE.parent/'skills/spacebuilder-agent/scripts/control_panel.py')!=audit['panel']:
        raise ValueError('Panel changed')
    for key in ITEMS:
        for variant in (1,2):
            stem = f'{key}-{variant}'
            receipt = audit['copies'][stem]
            if sha(source/(stem+'.blend'))!=receipt['sha']:
                raise ValueError(stem)
            for k in ITEMS:
                if receipt['readback'][k]['color']!=items[k]['colors'][variant if key==k else 0]:
                    raise ValueError(stem)
    output.mkdir(parents=True,exist_ok=False)
    (output/'media').mkdir()
    base = ['ffmpeg','-v','error','-n']
    for entry in sorted(paths()):
        dest = output/entry
        if entry.endswith('.webp'):
            name = dest.stem.replace('panel-','full-')
            quality = '89' if name.startswith('full-') else '88'
            subprocess.run(base+['-i',source/(name+'.png'),'-an','-map_metadata','-1',
                           '-c:v','libwebp','-quality',quality,'-compression_level','5',dest],check=True)
        elif entry.endswith('.mp4'):
            if len(list(source.glob('tour-???.png')))!=96:
                raise ValueError('Expected exactly 96 frames')
            subprocess.run(base+['-framerate','24','-i',source/'tour-%03d.png','-map_metadata','-1','-an',
                           '-vf','scale=out_color_matrix=bt709,format=yuv420p','-colorspace','bt709',
                           '-color_primaries','bt709','-color_trc','bt709','-c:v','libx264','-crf','19',
                           '-preset','medium','-movflags','+faststart','-fflags','+bitexact',
                           '-flags:v','+bitexact',dest],check=True)
            subprocess.run(['ffmpeg','-v','error','-xerror','-i',dest,'-f','null','-'],check=True)
        elif entry=='scene.js':
            dest.write_text('// Verified in Blender 5.3.0. Units: millimetres, metres, degrees.\nconst catalog = '+
                            json.dumps(items,ensure_ascii=False,indent=2)+';\n',encoding='utf8',newline='\n')
        else:
            dest.write_bytes((SITE/entry).read_bytes())
    validate(output)


if __name__=='__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('source',type=Path)
    parser.add_argument('output',type=Path)
    args = parser.parse_args()
    encode(args.source.resolve(),args.output.resolve())
