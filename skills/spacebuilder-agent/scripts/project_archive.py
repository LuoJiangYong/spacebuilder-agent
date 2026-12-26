"""Verify a cold native revision without materialising it or modifying a project."""
from hashlib import sha256
from pathlib import Path

from project_review import require
from workbench import read_json


def locate(root, path):
    root = Path(root).resolve()
    path = Path(path)
    require(path.suffix == '.blend' and path == path.resolve() and path.is_relative_to(root),
            '历史工程必须位于项目内')
    ref = path.relative_to(root).as_posix()
    directory = root/'.spacebuilder-history'
    index = directory/(sha256(ref.encode('utf8')).hexdigest()+'.json')
    payload = directory/'data.bin'
    require(all(p.resolve() == p and p.is_file() for p in (index, payload)), '缺少历史工程或归档')
    return ref, index, payload


def stamp(index, payload):
    def identity(path):
        stat = path.stat()
        return stat.st_size, stat.st_mtime_ns, stat.st_ino
    return identity(index), identity(payload)


def replay(root, path, expected, *, output=None, cache=None):
    """Require the revision's own digest, not just the archive's table of offsets."""
    ref, index, payload = locate(root, path)
    before = stamp(index, payload)
    key = (ref, expected, before)
    if cache is not None and output is None and cache.get(path) == key:
        return True
    require(before[0][0] <= 8*1024**2, '归档目录过大')
    info = read_json(index)
    require(isinstance(info, dict) and type(info.get('version')) is int
            and info['version'] == 1 and info.get('ref') == ref
            and info.get('sha256') == expected and type(info.get('bytes')) is int
            and 0 < info['bytes'] <= 64*1024**3 and isinstance(info.get('ranges'), list)
            and 0 < len(info['ranges']) <= 200000, '历史工程归档索引无效')
    size = 0
    check = sha256()
    with payload.open('rb') as stream:
        for row in info['ranges']:
            require(isinstance(row, list) and len(row) == 2 and all(type(n) is int for n in row),
                    '历史工程分块无效')
            offset, remaining = row
            size += remaining
            require(0 <= offset and 0 < remaining and offset+remaining <= before[1][0]
                    and size <= info['bytes'], '历史工程分块越界')
            stream.seek(offset)
            while remaining:
                block = stream.read(min(remaining, 4*1024**2))
                require(block, '历史工程归档被截断')
                check.update(block)
                if output is not None:
                    require(output.write(block) == len(block), '恢复空间不足')
                remaining -= len(block)
    require(size == info['bytes'] and check.hexdigest() == expected and before == stamp(index, payload),
            '历史工程还原摘要或归档状态变化')
    if cache is not None:
        cache[path] = key
    return True
