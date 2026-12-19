"""Switch one existing user installation. Backups stay outside skill discovery."""
import argparse
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import re
import secrets
import shutil
import stat
import zipfile

NAME = 'spacebuilder-agent'


def require(value, reason):
    if not value:
        raise ValueError(reason)


def sha(path):
    with path.open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


def plain(path):
    info = path.lstat()
    require(not (getattr(info, 'st_file_attributes', 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT)
            and not stat.S_ISLNK(info.st_mode), '拒绝链接或重解析点 ' + str(path))
    require(stat.S_ISDIR(info.st_mode) or stat.S_ISREG(info.st_mode), '需要普通文件或目录')
    return stat.S_ISDIR(info.st_mode)


def directory(path):
    require(path.is_absolute() and plain(path) and path.resolve(strict=True) == path, '请指定真实绝对目录')
    return path


def inventory(folder):
    directory(folder)
    entries = {}

    def visit(parent):
        for p in sorted(parent.iterdir()):
            key = p.relative_to(folder).as_posix()
            if plain(p):
                entries[key+'/'] = None
                visit(p)
            else:
                entries[key] = sha(p)
    visit(folder)
    require('SKILL.md' in entries and
            re.search(r'(?m)^name: spacebuilder-agent\s*$', (folder/'SKILL.md').read_text('utf-8-sig')),
            '不是预期的 Skill 目录')
    return entries


def identity(entries):
    return hashlib.sha256(json.dumps(entries, sort_keys=True, ensure_ascii=False).encode('utf8')).hexdigest()


def describe(folder):
    items = inventory(folder)
    return dict(path=str(folder), tree=identity(items), files=sum(v is not None for v in items.values()),
                entry=items['SKILL.md'], workbench=items.get('scripts/workbench.py'))


def unpack(candidate, expected, target):
    """Trust the explicitly approved archive digest, not paths from its manifest."""
    directory(candidate)
    archive, = candidate.glob('*.zip')
    manifest = json.loads((candidate/'manifest.json').read_text('utf8'))
    require(not plain(archive) and manifest['package'] == NAME and
            manifest['archive_sha256'] == expected == sha(archive), '压缩包摘要或包名变化')
    with zipfile.ZipFile(archive) as z:
        members = z.infolist()
        require(len({m.filename.casefold() for m in members}) == len(members)
                and {m.filename for m in members} == {NAME+'/'+k for k in manifest['files']},
                '压缩包成员与清单不符')
        target.mkdir()
        for member in members:
            parts = member.filename.split('/')
            require(member.orig_filename == member.filename and parts[0] == NAME
                    and all(p and p not in ('.', '..') and p == p.rstrip('. ')
                    and not re.search(r'[\\:\x00-\x1f]', p) for p in parts[1:])
                    and not stat.S_ISLNK(member.external_attr >> 16), '非法压缩包成员')
            path = target.joinpath(*parts[1:])
            require(path.resolve().is_relative_to(target), '压缩包成员越界')
            path.parent.mkdir(parents=True, exist_ok=True)
            with z.open(member) as src, path.open('xb') as dst:
                shutil.copyfileobj(src, dst)
    entries = inventory(target)
    require(sha(archive) == expected and {k:v for k,v in entries.items() if v} == manifest['files'],
            '解包后校验失败')
    return entries


def move_directory(source, target, allowed):
    require(source in allowed and target in allowed and not target.exists() and not target.is_symlink(),
            '切换路径有变化')
    directory(target.parent)
    directory(source).rename(target)


def location(home):
    return directory(directory(directory(home)/'skills')/NAME)


def switch(home, current, *, candidate=None, archive=None, restore=None, backup_id=None):
    live = location(home)
    before = inventory(live)
    require(current == identity(before), '当前安装已变化，请重新核对')
    store = home/'skill-backups'
    for parent in (store, store/NAME):
        parent.mkdir(exist_ok=True)
        directory(parent)
    store = store/NAME
    tag = datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ-') + secrets.token_hex(4)
    record = store/tag
    record.mkdir()
    directory(record)
    prepared = record/'prepared'
    backup = record/'backup'
    retired = record/'retired'
    if restore is not None:
        require(re.fullmatch(r'[0-9]{8}T[0-9]{6}Z-[a-f0-9]{8}', restore), '无效备份编号')
        previous = directory(store/restore)/'backup'
        wanted = inventory(previous)
        require(identity(wanted) == backup_id, '所选备份内容变化')
        shutil.copytree(previous, prepared, symlinks=True)
    else:
        wanted = unpack(candidate, archive, prepared)
    require(wanted != before and inventory(prepared) == wanted, '已是此版本或暂存内容变化')
    shutil.copytree(live, backup, symlinks=True)
    require(inventory(backup) == before, '完整备份校验失败')
    receipt = dict(record=tag, location=str(live), backup=str(backup), previous=current,
                   target=identity(wanted), archive=archive, restore=restore)
    (record/'plan.json').write_text(json.dumps(dict(receipt, before=before, after=wanted),
                                             ensure_ascii=False, indent=2), encoding='utf8')
    allowed = {live, prepared, retired}
    require(location(home) == live and inventory(live) == before, '备份期间安装发生变化')
    move_directory(live, retired, allowed)
    try:
        require(inventory(retired) == before, '切换期间安装发生变化')
        move_directory(prepared, live, allowed)
        try:
            require(inventory(live) == wanted, '换入后核对失败')
            (record/'verified.json').write_text(json.dumps(receipt, ensure_ascii=False, indent=2), encoding='utf8')
        except BaseException:
            move_directory(live, prepared, allowed)
            raise
    except BaseException:
        if not live.exists():
            move_directory(retired, live, allowed)
        raise
    return receipt


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--home', type=Path, required=True, help='Absolute path of the existing Codex home')
    actions = parser.add_subparsers(dest='action', required=True)
    actions.add_parser('inspect')
    for name in ('update','restore'):
        mode = actions.add_parser(name)
        mode.add_argument('--current', required=True)
        if name == 'update':
            mode.add_argument('--candidate', type=Path, required=True)
            mode.add_argument('--archive', required=True, help='Previously checked ZIP SHA-256')
        else:
            mode.add_argument('--restore', required=True, help='Backup record ID')
            mode.add_argument('--backup-id', required=True, help='Expected previous tree digest')
    args = vars(parser.parse_args())
    try:
        action = args.pop('action')
        result = describe(location(args['home'])) if action == 'inspect' else switch(**args)
        print(json.dumps(result, ensure_ascii=False, indent=2))
    except (OSError, ValueError, KeyError, TypeError, zipfile.BadZipFile) as exc:
        parser.exit(1, str(exc)+'\n')


if __name__ == '__main__':
    main()
