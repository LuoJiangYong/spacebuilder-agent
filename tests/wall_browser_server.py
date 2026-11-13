"""Start the actual local wall workbench for browser checks, optionally fail one native reopen."""
import argparse
from pathlib import Path
import sys

from wall_linkage_fixture import DEFAULT_SKILL, raw


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('root', type=Path)
    parser.add_argument('snapshot', type=Path)
    parser.add_argument('store', type=Path)
    parser.add_argument('address_file', type=Path)
    parser.add_argument('--skill', type=Path, default=DEFAULT_SKILL)
    parser.add_argument('--blender', type=Path, required=True)
    parser.add_argument('--fail-first-reopen', action='store_true')
    args = parser.parse_args()
    sys.path.insert(0, str(args.skill.resolve() / 'scripts'))
    import wall_edit
    from workbench import make_server
    if args.fail_first_reopen:
        inspect = wall_edit.inspect_native
        failed = False

        def first_reopen(blender, model, folder, layout, design=None):
            nonlocal failed
            if folder.name == 'reopen' and not failed:
                failed = True
                model = folder.parent / 'deliberately-absent-reopen.blend'
            return inspect(blender, model, folder, layout, design)

        wall_edit.inspect_native = first_reopen
    with make_server(args.snapshot, args.root, wall_store=args.store, blender=args.blender) as server:
        with args.address_file.open('xb') as stream:
            stream.write(raw({'url': server.workbench_url}))
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass


if __name__ == '__main__':
    main()
