import copy
import json
from pathlib import Path
import sys
import unittest

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'skills/spacebuilder-agent/scripts'))
from build_space import compile_build


def inputs():
    root=ROOT/'skills/spacebuilder-agent/assets/examples/build-demo'
    return [json.loads((root/(n+'.json')).read_text(encoding='utf-8')) for n in ('plan','config')]


class BuildSpace(unittest.TestCase):
    def test_compiles_without_mutation(self):
        p,c=inputs(); before=copy.deepcopy([p,c]); result=compile_build(p,c)
        self.assertEqual(len(result['elements']),6); self.assertEqual([p,c],before)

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


if __name__=='__main__': unittest.main()
