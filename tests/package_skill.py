"""Build a reviewed, deterministic candidate ZIP using the explicit source list."""
import argparse
import hashlib
import json
from pathlib import Path
import re
import sys
import zipfile

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT/'tools'))
from local_skill import package_info, RELEASE, sha, unpack


def package(output):
    config=json.loads((ROOT/'docs/package-files.json').read_text(encoding='utf-8'))
    source=ROOT/'skills'/config['package']
    members={}
    for name in config['files']:
        p=source/name
        if p.is_symlink() or not p.resolve().is_relative_to(source.resolve()):
            raise ValueError('Unsafe package member: '+name)
        if any((source/Path(*Path(name).parts[:i])).is_symlink() for i in range(1,len(Path(name).parts))):
            raise ValueError('Symlink directory')
        content=p.read_bytes(); text=content.decode('utf-8-sig')
        if re.search(r'[CD]:[/\\]',text):raise ValueError('Local drive path: '+name)
        if name.endswith('.md'):
            for link in re.findall(r'\]\(([^)]+)\)',text):
                if '://' in link or link.startswith('#'):continue
                target=(p.parent/link.split('#')[0]).resolve()
                if not target.is_relative_to(source.resolve()) or target.relative_to(source.resolve()).as_posix() not in config['files']:
                    raise ValueError('Missing package link: '+name+' -> '+link)
        members[name]=content
    actual={p.relative_to(source).as_posix() for p in source.rglob('*') if p.is_file() and '__pycache__' not in p.parts}
    if actual!=set(members):raise ValueError('Review and update explicit package list for changed source files')
    release=json.loads(members[RELEASE])
    if any(config[k]!=release[k] for k in ('package','version')):
        raise ValueError('Package list and installed version disagree')
    output=Path(output);output.mkdir(parents=True,exist_ok=False)
    archive=output/(config['package']+'-'+config['version']+'.zip')
    with zipfile.ZipFile(archive,'x',compression=zipfile.ZIP_DEFLATED) as z:
        for name,content in sorted(members.items()):
            info=zipfile.ZipInfo(config['package']+'/'+name,date_time=(2026,1,1,0,0,0))
            info.compress_type=zipfile.ZIP_DEFLATED
            z.writestr(info,content)
    manifest=dict(package=config['package'],version=config['version'],
        archive_sha256=hashlib.sha256(archive.read_bytes()).hexdigest(),
        files={name:hashlib.sha256(content).hexdigest() for name,content in members.items()})
    manifest.update(package_info(release,manifest['files']))
    # Keep maintenance tools outside the directory that will be replaced.
    manifest['support']={}
    for origin in (ROOT/'tools/local_skill.py', ROOT/'docs/INSTALL.md'):
        dest=output/origin.name
        dest.write_bytes(origin.read_bytes())
        manifest['support'][dest.name]=sha(dest)
    with zipfile.ZipFile(archive) as z:
        assert z.testzip() is None
        assert all(z.read(config['package']+'/'+name)==content for name,content in members.items())
    (output/'manifest.json').write_text(json.dumps(manifest,indent=2),encoding='utf-8')
    assert unpack(output.resolve(),manifest['archive_sha256']) == manifest
    return archive,manifest


if __name__=='__main__':
    parser=argparse.ArgumentParser();parser.add_argument('--output',type=Path,required=True)
    args=parser.parse_args();archive,manifest=package(args.output)
    print(json.dumps(dict(archive=str(archive),files=len(manifest['files']),sha256=manifest['archive_sha256'],
                          version=manifest['version'],payload=manifest['payload_sha256'],
                          panel=manifest['panel_sha256'],support=manifest['support'])))
