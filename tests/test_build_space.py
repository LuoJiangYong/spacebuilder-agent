import copy
import contextlib
import hashlib
import io
import json
from pathlib import Path
import sys
import unittest
import tempfile
from unittest.mock import patch

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'skills/spacebuilder-agent/scripts'))
from build_space import compile_build, main, verify_output


def inputs():
    root=ROOT/'skills/spacebuilder-agent/assets/examples/build-demo'
    return [json.loads((root/(n+'.json')).read_text(encoding='utf-8')) for n in ('plan','config')]


class BuildSpace(unittest.TestCase):
    def test_compiles_without_mutation(self):
        p,c=inputs(); before=copy.deepcopy([p,c]); result=compile_build(p,c)
        self.assertEqual(len(result['elements']),6); self.assertEqual([p,c],before)
        self.assertEqual(result['coordinate_frame'],p['coordinate_frame'])
        self.assertEqual(result['build_manifest_version'],'1')
        self.assertEqual(result['dimension_provenance']['measures'],p['measures'])
        self.assertTrue(all(m['confirmation']=='unconfirmed' for m in result['dimension_provenance']['measures']))

    def test_unknown_scale_and_revision(self):
        for fault in ('scale','revision','unknown','axis','roles','host','overflow'):
            p,c=inputs()
            if fault=='scale': p['coordinate_frame'].update(unit='relative',scale_status='unknown')
            if fault=='revision': c['plan_ref']['scene_revision']='old'
            if fault=='unknown': p['measures'][0].update(value=None,basis='unknown')
            if fault=='axis': p['elements'][0]['geometry']['direction']=[1,0,1]
            if fault=='roles': c['bindings'][0]['dimensions']['height']='missing'
            if fault=='host': c['bindings'][-1]['host_id']='missing'
            if fault=='overflow': p['measures'][-2]['value']=4
            with self.subTest(fault=fault):
                with self.assertRaises(ValueError): compile_build(p,c)

    def test_metric_conversion_and_unbuilt(self):
        p,c=inputs(); p['measures'][0].update(value=4000,unit='mm')
        c['bindings']=c['bindings'][:-1]
        result=compile_build(p,c)
        self.assertEqual(result['elements'][0]['params']['length'],4)
        self.assertEqual(result['unbuilt_elements'],['door'])

    def test_binding_cannot_change_element_kind(self):
        p,c=inputs(); p['elements'][0]['kind']='slab'
        with self.assertRaisesRegex(ValueError,'kind'): compile_build(p,c)

    def test_worker_exit_zero_without_output_is_not_success(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp); p,c=inputs()
            for name,value in [('plan.json',p),('config.json',c)]: (root/name).write_text(json.dumps(value),encoding='utf-8')
            argv=['build_space.py',str(root/'plan.json'),'--config',str(root/'config.json'),
                  '--blender',str(root/'unexecuted-blender'),'--output',str(root/'draft.blend')]
            with patch.object(sys,'argv',argv), patch('build_space.subprocess.run') as run, contextlib.redirect_stdout(io.StringIO()):
                run.return_value.returncode=0
                self.assertEqual(main(),1)
                self.assertIn('--disable-autoexec',run.call_args.args[0])
            self.assertFalse((root/'draft.blend.report.json').exists())

    def test_wrong_output_or_evidence_is_rejected(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp); blend=root/'draft.blend'; report_file=root/'worker-report.json'
            blend.write_bytes(b'fixture-output-not-a-real-blend')
            manifest=compile_build(*inputs()); hashes={'plan':'a','config':'b'}
            report=dict(build_report_version='1',saved_and_reopened=True,manifest=manifest,input_file_sha256=hashes,
                        output_sha256=hashlib.sha256(blend.read_bytes()).hexdigest(),
                        objects=[dict(element_id=e['element_id']) for e in manifest['elements']])
            report_file.write_text(json.dumps(report),encoding='utf-8')
            self.assertEqual(verify_output(blend,report_file,manifest,hashes),report)
            for fault in ('incomplete','inputs','identity','bytes'):
                wrong=copy.deepcopy(report)
                if fault=='incomplete': wrong['saved_and_reopened']=False
                elif fault=='inputs': wrong['input_file_sha256']['plan']='other'
                elif fault=='identity': wrong['objects'].pop()
                else: wrong['output_sha256']='changed'
                report_file.write_text(json.dumps(wrong),encoding='utf-8')
                with self.subTest(fault=fault):
                    with self.assertRaises(ValueError): verify_output(blend,report_file,manifest,hashes)


if __name__=='__main__': unittest.main()
