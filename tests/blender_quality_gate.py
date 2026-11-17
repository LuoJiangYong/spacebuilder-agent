"""Run Blender integration checks after verifying the exact official archive and build."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile

TESTS = Path(__file__).resolve().parent
LOCK = TESTS.parent/'skills/spacebuilder-agent/assets/blender-lock.json'


def download(root, pin):
    platform = {'win32': 'windows', 'linux': 'linux'}[sys.platform]
    entry = pin['archives'][platform]
    archive = root/entry['name']
    series = '.'.join(pin['version'].split('.')[:2])
    base = f'https://download.blender.org/release/Blender{series}/'
    subprocess.run(['curl', '--fail', '--location', '--proto', '=https',
                    '--retry', '3', '--max-time', '600', '--output', str(archive),
                    base+entry['name']], check=True)
    with archive.open('rb') as stream:
        checksum = hashlib.file_digest(stream, 'sha256').hexdigest()
    if checksum != entry['sha256']:
        raise ValueError(f'Unexpected official Blender archive SHA-256: {checksum}')
    print(f'BLENDER_ARCHIVE_VERIFIED {entry["name"]} {checksum}', flush=True)
    target = root/'binary'
    target.mkdir()
    shutil.unpack_archive(archive, target)
    stem = entry['name'].removesuffix('.zip').removesuffix('.tar.xz')
    return target/stem/('blender.exe' if platform == 'windows' else 'blender')


def check(blender, pin, report):
    version = subprocess.check_output([str(blender), '--version'], text=True, encoding='utf-8')
    if (version.splitlines()[0] != f'Blender {pin["version"]}'
            or not re.search(r'^\s*build hash:\s*'+re.escape(pin['build'])+r'\s*$', version, flags=re.M)):
        raise ValueError('Unexpected Blender version/build:\n'+version)
    print(f'BLENDER_RUNTIME_VERIFIED {pin["version"]} {pin["build"]}', flush=True)
    report.parent.mkdir(parents=True, exist_ok=True)
    subprocess.run([sys.executable, str(TESTS/'blender_pipeline_check.py'),
                    '--blender', str(blender), '--report', str(report), '--walkthrough'], check=True)
    print(report.read_text(encoding='utf-8'), flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--blender', type=Path, help='Use an already verified local executable of the pinned build')
    parser.add_argument('--report', type=Path, required=True)
    args = parser.parse_args()
    pin = json.loads(LOCK.read_text(encoding='utf-8'))
    if args.blender:
        check(args.blender.resolve(), pin, args.report)
    else:
        with tempfile.TemporaryDirectory(dir=os.environ.get('RUNNER_TEMP')) as root:
            check(download(Path(root), pin), pin, args.report)


if __name__ == '__main__':
    main()
