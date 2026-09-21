"""Bind an existing inspection to C1/C2 and write a conservative C3 receipt.

No Blender mutation, normalization, semantic dimension inference or assembly.
"""
import argparse
import json
from pathlib import Path
import sys

from inspect_asset import sha
from validate_contracts import validate


def package_file(root, ref):
    if not isinstance(ref, str) or not ref or any(c in ref for c in ':\\%?#'):
        raise ValueError('A package-relative file path is required')
    if ref.startswith('/') or any(p in ('', '.', '..') for p in ref.split('/')):
        raise ValueError('Unsafe package path')
    path = (root / ref).resolve()
    if not path.is_relative_to(root.resolve()):
        raise ValueError('Reference escapes package')
    return path


def receive(plan, task, report, *, root, file_ref, report_ref, receipt_id, asset_revision):
    errors = validate(plan, task)
    if errors:
        raise ValueError('; '.join(errors))
    source = package_file(root, file_ref)
    evidence = package_file(root, report_ref)
    if json.loads(evidence.read_text(encoding='utf-8')) != report:
        raise ValueError('Inspection evidence differs from supplied report')
    if report.get('report_version') != '1' or report.get('source_unchanged') is not True:
        raise ValueError('Unsupported or unsuccessful inspection')
    if report.get('selected_root') is not None:
        raise ValueError('Receipt requires whole-file inspection; scoped scene evidence needs explicit mapping')
    if report.get('checks', {}).get('file_read') != 'passed':
        raise ValueError('Source was not read successfully')
    if source.suffix.lower() not in ('.glb', '.blend'):
        raise ValueError('Unsupported source format')
    # Hash identifies content even if the inspected file has since been copied into a package.
    if sha(source) != report.get('sha256'):
        raise ValueError('Source hash differs from inspection; inspect the new version')
    meshes = [o for o in report['objects'] if o['type'] == 'MESH']
    if not meshes:
        raise ValueError('Inspection has no meshes')
    pref = dict(task['plan_ref'])
    checks = []
    for definition in task['acceptance']:
        check = dict(check_id=definition['check_id'], status='not_checked',
                     reason='回收登记不执行此验收项', plan_ref=pref, asset_revision=asset_revision)
        if definition['method'] == 'file_read':
            check.update(status='passed', method='file_read', evidence_ref=report_ref,
                         reason='独立Blender读取报告及当前源文件哈希核对')
        checks.append(check)
    result = dict(contract_version='0.1', project_id=plan['project_id'], receipt_id=receipt_id,
        task_ref={k: task[k] for k in ('task_id','task_revision','design_revision')},
        asset_id=task['asset_id'], asset_revision=asset_revision,
        source_files=[dict(file_ref=file_ref, sha256=report['sha256'], format=source.suffix[1:].lower())],
        observed=dict(dimensions=dict(width=None,depth=None,height=None),parts=[],anchors=[],
            triangles=sum(o['triangles'] for o in meshes),
            materials=len({m['name'] for o in meshes for m in o.get('materials',[])}),
            textures=len(report['images']),native_editability='unknown'),
        instances=[],checks=checks,user_review=dict(status='pending'),outputs=[],issues=[],lifecycle='received')
    errors = validate(plan, task, result)
    if errors:
        raise ValueError('; '.join(errors))
    return result


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('plan',type=Path);parser.add_argument('--task',type=Path,required=True)
    parser.add_argument('--package-root',type=Path,required=True)
    for arg in ('file-ref','report-ref','receipt-id','asset-revision'):
        parser.add_argument('--'+arg,required=True)
    parser.add_argument('--output',type=Path,required=True)
    args=parser.parse_args()
    try:
        if args.output.exists():raise ValueError('Output must be a new file')
        load=lambda p:json.loads(p.read_text(encoding='utf-8-sig'))
        result=receive(load(args.plan),load(args.task),load(package_file(args.package_root,args.report_ref)),
            root=args.package_root,file_ref=args.file_ref,report_ref=args.report_ref,
            receipt_id=args.receipt_id,asset_revision=args.asset_revision)
        with args.output.open('x',encoding='utf-8') as stream:
            json.dump(result,stream,ensure_ascii=False,indent=2,allow_nan=False)
        if load(args.output)!=result:raise ValueError('Receipt read-back mismatch')
    except (OSError,ValueError,KeyError,TypeError) as exc:
        print(str(exc),file=sys.stderr);return 1
    print('C3 received; installation and user acceptance remain unverified')
    return 0


if __name__=='__main__':sys.exit(main())
