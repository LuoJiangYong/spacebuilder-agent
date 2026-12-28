"""Manage one explicitly selected Codex home. Never delete a previous installation."""
import argparse
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import re
import secrets
import shutil
import stat
import sys
import zipfile

NAME = 'spacebuilder-agent'
ABSENT = 'absent'
RELEASE = 'assets/release.json'
PANEL = 'scripts/control_panel.py'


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


def payload(entries):
    return {k:v for k,v in entries.items() if v and not (
        '__pycache__' in Path(k).parts and k.endswith('.pyc'))}


def describe(folder):
    items = inventory(folder)
    return dict(path=str(folder), tree=identity(items), files=sum(v is not None for v in items.values()),
                entry=items['SKILL.md'], workbench=items.get('scripts/workbench.py'))


def package_info(release, entries):
    require(release['package'] == NAME and re.fullmatch(r'\d+\.\d+\.\d+(?:-rc\d+)?', release['version']),
            '包内版本信息异常')
    return dict(release=release, payload_sha256=identity(entries), panel_sha256=entries[PANEL],
                blender_lock_sha256=entries['assets/blender-lock.json'])


def unpack(candidate, expected, target=None):
    """Trust the explicitly approved archive digest, not paths from its manifest."""
    directory(candidate)
    archives = list(candidate.glob('*.zip'))
    require(len(archives) == 1, '候选目录必须包含且仅包含一个 ZIP')
    archive = archives[0]
    require(not plain(candidate/'manifest.json'), '无效清单')
    manifest = json.loads((candidate/'manifest.json').read_text('utf8'))
    require(not plain(archive) and manifest['package'] == NAME and
            manifest['archive_sha256'] == expected == sha(archive), '压缩包摘要或包名变化')
    with zipfile.ZipFile(archive) as z:
        members = z.infolist()
        require(len({m.filename.casefold() for m in members}) == len(members)
                and {m.filename for m in members} == {NAME+'/'+k for k in manifest['files']},
                '压缩包成员与清单不符')
        if target is not None:
            target.mkdir()
            directory(target)
        verified = {}
        for member in members:
            parts = member.filename.split('/')
            require(member.orig_filename == member.filename and parts[0] == NAME
                    and all(p and p not in ('.', '..') and p == p.rstrip('. ')
                    and not re.search(r'[\\:\x00-\x1f]', p) for p in parts[1:])
                    and not stat.S_ISLNK(member.external_attr >> 16), '非法压缩包成员')
            name = '/'.join(parts[1:])
            require(name and not member.is_dir() and all(not re.fullmatch(
                r'(?i)(con|prn|aux|nul|com[1-9]|lpt[1-9])(?:\..*)?', p) for p in parts[1:]),
                '不支持的文件名')
            with z.open(member) as src:
                verified[name] = hashlib.file_digest(src,'sha256').hexdigest()
            if target is None:
                continue
            path = target.joinpath(*parts[1:])
            require(path.resolve().is_relative_to(target), '压缩包成员越界')
            path.parent.mkdir(parents=True, exist_ok=True)
            with z.open(member) as src, path.open('xb') as dst:
                shutil.copyfileobj(src, dst)
        require('SKILL.md' in verified and verified == manifest['files'], '文件摘要与清单不符')
        if RELEASE in verified:
            release = json.loads(z.read(NAME+'/'+RELEASE))
            info = package_info(release,verified)
            require(release['version'] == manifest['version'] and
                    all(manifest.get(k)==v for k,v in info.items()), '版本、面板或包身份不符')
            support = manifest['support']
            require(set(support) == {'local_skill.py','INSTALL.md'} and
                    all(not plain(candidate/k) and sha(candidate/k)==v for k,v in support.items()),
                    '维护工具或安装说明与清单不符')
        else:
            require(manifest.get('version') in (None,'0.1.0-rc1') and 'release' not in manifest,
                    '当前候选缺少版本文件')
    require(sha(archive) == expected, '压缩包在核对期间变化')
    if target is None:
        return manifest
    entries = inventory(target)
    require({k:v for k,v in entries.items() if v} == verified, '解包后校验失败')
    return entries


def move_directory(source, target, allowed):
    require(source in allowed and target in allowed and not target.exists() and not target.is_symlink(),
            '切换路径有变化')
    directory(target.parent)
    directory(source).rename(target)


def location(home):
    return directory(directory(directory(home)/'skills')/NAME)


def target_path(home):
    skills = directory(home)/'skills'
    if skills.exists() or skills.is_symlink():
        directory(skills)
    live = skills/NAME
    if live.exists() or live.is_symlink():
        directory(live)
    return live


def conflicts(workspace, live):
    found = []
    for parent in (workspace, *workspace.parents):
        for key in ('.agents','.codex'):
            # An explicit isolated CODEX_HOME does not inherit the normal user home
            # simply because a project happens to live under the same profile.
            if key == '.codex' and parent == Path.home():
                continue
            other = parent/key/'skills'/NAME
            if other != live and (other/'SKILL.md').is_file():
                found.append(str(other))
    return found


def inspect_home(home, workspace, candidate=None, archive=None):
    live = target_path(home)
    current = inventory(live) if live.exists() else {}
    files = payload(current)
    result = dict(path=str(live), tree=identity(current) if current else ABSENT, files=len(current),
                  payload_sha256=identity(files) if files else None, panel_sha256=files.get(PANEL),
                  version=json.loads((live/RELEASE).read_bytes())['version'] if RELEASE in files else None,
                  conflicts=conflicts(workspace, live))
    if current:
        result.update(entry=current['SKILL.md'], workbench=current.get('scripts/workbench.py'),
                      files=sum(v is not None for v in current.values()))
    if candidate is not None:
        doc = unpack(candidate,archive)
        wanted = doc['files']
        differences = sorted(key for key in files.keys() | wanted.keys() if files.get(key)!=wanted.get(key))
        result.update(candidate=doc.get('version'), expected_payload=identity(wanted), matches=not differences,
                      differences=len(differences), examples=differences[:8])
    return result


def new_record(home):
    store = home/'skill-backups'
    for parent in (store, store/NAME):
        parent.mkdir(exist_ok=True)
        directory(parent)
    store = store/NAME
    # Deep staging and backup paths can exceed MAX_PATH even for a short live
    # install. Only extend an already validated local drive, never an archive path.
    if os.name == 'nt' and re.fullmatch('[a-zA-Z]:',store.drive):
        store = directory(Path('\\\\?\\'+str(store)))
    tag = datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ-') + secrets.token_hex(4)
    record = store/tag
    record.mkdir()
    return directory(record)


def switch(home, current, *, candidate=None, archive=None, restore=None, backup_id=None, uninstall=False):
    live = target_path(home)
    before = inventory(live) if live.exists() else None
    require(current == (identity(before) if before else ABSENT), '当前安装已变化，请重新核对')
    require(sum((candidate is not None, restore is not None, uninstall)) == 1, '请选择一种维护操作')
    require(not uninstall or before is not None, '没有可卸载的安装')
    record = new_record(home)
    prepared = record/'prepared'
    backup = record/'backup'
    retired = record/'retired'
    if uninstall:
        wanted = None
    elif restore is not None:
        require(re.fullmatch(r'[0-9]{8}T[0-9]{6}Z-[a-f0-9]{8}', restore), '无效备份编号')
        previous = directory(record.parent/restore)/'backup'
        wanted = inventory(previous)
        require(identity(wanted) == backup_id, '所选备份内容变化')
        shutil.copytree(previous, prepared, symlinks=True)
    else:
        wanted = unpack(candidate, archive, prepared)
    if wanted:
        require(inventory(prepared) == wanted, '暂存内容变化')
        require(not before or (wanted != before and (restore is not None or payload(wanted) != payload(before))),
                '已是此版本')
    if before:
        shutil.copytree(live, backup, symlinks=True)
        require(inventory(backup) == before, '完整备份校验失败')
    receipt = dict(record=record.name, location=str(live), backup=str(backup) if before else None,
                   previous=current, target=identity(wanted) if wanted else ABSENT, archive=archive, restore=restore)
    (record/'plan.json').write_text(json.dumps(dict(receipt, before=before, after=wanted),
                                             ensure_ascii=False, indent=2), encoding='utf8')
    allowed = {live, prepared, retired}
    live.parent.mkdir(exist_ok=True)
    require(target_path(home) == live and (inventory(live) if live.exists() else None) == before,
            '备份期间安装发生变化')
    if before:
        move_directory(live, retired, allowed)
    try:
        if before:
            require(inventory(retired) == before, '切换期间安装发生变化')
        if wanted:
            move_directory(prepared, live, allowed)
        try:
            require((inventory(live) if wanted else None) == wanted and live.exists() == bool(wanted),
                    '换入后核对失败')
            (record/'verified.json').write_text(json.dumps(receipt, ensure_ascii=False, indent=2), encoding='utf8')
        except BaseException:
            if wanted:
                move_directory(live, prepared, allowed)
            raise
    except BaseException:
        if before and not live.exists():
            move_directory(retired, live, allowed)
        raise
    return receipt


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--home', type=Path, required=True, help='Absolute path of the existing Codex home')
    actions = parser.add_subparsers(dest='action', required=True)
    parser.add_argument('--workspace', type=Path, default=Path.cwd(), help='Project directory to check for duplicate entries')
    for name in ('inspect','install','update','restore','uninstall'):
        mode = actions.add_parser(name)
        if name in ('update','restore','uninstall'):
            mode.add_argument('--current', required=True)
        if name in ('inspect','install','update'):
            mode.add_argument('--candidate', type=Path, required=name!='inspect')
            mode.add_argument('--archive', required=name!='inspect', help='Previously checked ZIP SHA-256')
        if name == 'restore':
            mode.add_argument('--restore', required=True, help='Backup record ID')
            mode.add_argument('--backup-id', required=True, help='Expected previous tree digest')
    args = vars(parser.parse_args())
    try:
        action = args.pop('action')
        workspace = directory(args.pop('workspace'))
        if action == 'inspect':
            require(bool(args['candidate']) == bool(args['archive']), '请同时指定候选目录和压缩包摘要')
            result = inspect_home(workspace=workspace, **args)
        else:
            duplicates = conflicts(workspace,target_path(args['home']))
            require(not duplicates, '项目内发现同名入口，请先确定使用路径或切换到干净工作目录 '+str(duplicates))
            if action == 'install':
                args['current'] = ABSENT
            elif action in ('update','uninstall'):
                require(args['current'] != ABSENT, '此操作需要已有安装')
            result = switch(**args,uninstall=action=='uninstall')
        print(json.dumps(result, ensure_ascii=not sys.stdout.isatty(), indent=2))
    except (OSError, ValueError, KeyError, TypeError, zipfile.BadZipFile) as exc:
        parser.exit(1, str(exc)+'\n')


if __name__ == '__main__':
    main()
