"""Read the selected Skill and its interpreter without importing the workbench or Blender."""
import argparse
import hashlib
from importlib import import_module, metadata
import json
from pathlib import Path
import re
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]


def digest(file):
    with file.open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


def public_info():
    # Safe for the browser. Keep interpreter paths and machine diagnostics local.
    assets = ROOT/'assets'
    result = json.loads((assets/'release.json').read_bytes())
    lock = json.loads((assets/'blender-lock.json').read_bytes())
    return dict(**result, panel=digest(ROOT/'scripts/control_panel.py'),
                blender={key:lock[key] for key in ('version','build')})


def number(text):
    parts = tuple(int(v) for v in text.split('.'))
    return parts + (0,)*(4-len(parts))


def dependencies():
    checks = {}
    for row in (ROOT/'scripts/requirements.txt').read_text('utf8').splitlines():
        if not row.strip() or row.startswith('#'):
            continue
        name = re.match(r'[\w-]+',row)[0]
        status = checks[name] = dict(requirement=row, ok=False)
        try:
            installed = status['installed'] = metadata.version(name)
            # Only the exact pins and numeric ranges used by this Skill are supported.
            if not re.fullmatch(r'\d+(\.\d+)*',installed):
                continue
            for clause in row[len(name):].split(','):
                op, version = re.fullmatch(r'(==|>=|<)(\d+(?:\.\d+)*)',clause).groups()
                current, expected = number(installed), number(version)
                if not {'==':current==expected, '>=':current>=expected, '<':current<expected}[op]:
                    break
            else:
                import_module(name)
                status['ok'] = True
        except (ImportError, OSError, metadata.PackageNotFoundError, AttributeError) as exc:
            status['error'] = type(exc).__name__
    return checks


def probe(blender, lock):
    if blender is None:
        return {'state':'not_checked'}
    try:
        path = blender.resolve(strict=True)
        proc = subprocess.run([str(path),'--version'], capture_output=True, timeout=20,
                              text=True, encoding='utf8', errors='replace', check=True)
        build = re.search(r'^\s*build hash:\s*(\S+)',proc.stdout,re.M)
        version = proc.stdout.splitlines()[0].removeprefix('Blender ')
        match = version == lock['version'] and build and build[1] == lock['build']
        return dict(path=str(path), state='match' if match else 'mismatch', version=version,
                    build=build[1] if build else None)
    except (OSError, subprocess.SubprocessError, IndexError) as exc:
        return dict(state='unavailable', error=type(exc).__name__)


def report(blender=None):
    info = public_info()
    native = probe(blender, info['blender'])
    packages = dependencies()
    ok = sys.version_info[:2] >= tuple(map(int,info['python_min'].split('.'))) and all(
        item['ok'] for item in packages.values())
    return dict(**info, root=str(ROOT), entry=digest(ROOT/'SKILL.md'), python=sys.version.split()[0],
                interpreter=sys.executable, dependencies=packages, workbench_ready=ok, native=native)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--blender',type=Path)
    result = report(parser.parse_args().blender)
    print(json.dumps(result, ensure_ascii=not sys.stdout.isatty(), indent=2))
    if not result['workbench_ready'] or result['native']['state'] not in ('match','not_checked'):
        sys.exit(1)
