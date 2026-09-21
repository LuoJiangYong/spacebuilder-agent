import copy
import json
from pathlib import Path
import sys
import tempfile
import unittest

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'skills/spacebuilder-agent/scripts'))
from receive_asset import receive, package_file
from inspect_asset import sha


class ReceiveAsset(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup)
        self.root=Path(self.tmp.name)
        self.source=self.root/'asset.glb';self.source.write_bytes(b'synthetic unit-test content')
        example=ROOT/'skills/spacebuilder-agent/assets/examples'
        self.plan=json.loads((example/'space-plan.json').read_text(encoding='utf-8'))
        self.task=json.loads((example/'asset-task.json').read_text(encoding='utf-8'))
        self.task['acceptance'].append(dict(check_id='install',description='安装',method='align_opening',required=True))
        self.report=dict(report_version='1',source_unchanged=True,selected_root=None,sha256=sha(self.source),
            checks=dict(file_read='passed'),objects=[dict(type='MESH',triangles=12,materials=[])],images=[])
        self.write_report()

    def write_report(self):
        (self.root/'report.json').write_text(json.dumps(self.report),encoding='utf-8')

    def call(self,**changes):
        args=dict(root=self.root,file_ref='asset.glb',report_ref='report.json',receipt_id='r1',asset_revision='a1')
        args.update(changes)
        return receive(self.plan,self.task,self.report,**args)

    def test_receipt_does_not_infer_installation_or_dimensions(self):
        before=copy.deepcopy(self.task);r=self.call()
        self.assertEqual(r['checks'][0]['status'],'passed')
        self.assertEqual(r['checks'][1]['status'],'not_checked')
        self.assertIsNone(r['observed']['dimensions']['width'])
        self.assertEqual(r['lifecycle'],'received');self.assertEqual(r['instances'],[])
        self.assertNotIn('normalization',r);self.assertEqual(self.task,before)

    def test_changed_source_and_scoped_report_rejected(self):
        self.source.write_bytes(b'changed')
        with self.assertRaises(ValueError):self.call()
        self.report['sha256']=sha(self.source);self.report['selected_root']='part';self.write_report()
        with self.assertRaises(ValueError):self.call()

    def test_bad_revision_and_package_escape_rejected(self):
        self.task['plan_ref']['scene_revision']='stale'
        with self.assertRaises(ValueError):self.call()
        for ref in ('../secret','/absolute','resource:file','a\\b','a//b'):
            with self.assertRaises(ValueError):package_file(self.root,ref)


if __name__=='__main__':unittest.main()
