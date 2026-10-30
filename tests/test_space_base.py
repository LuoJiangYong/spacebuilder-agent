"""One bounded synthetic room extends a registered C1 without upgrading evidence."""
import hashlib
import json
from pathlib import Path
import sys
import unittest

ROOT=Path(__file__).resolve().parents[1]
SKILL=ROOT/'skills/spacebuilder-agent'
sys.path.insert(0,str(SKILL/'scripts'))
from build_space import compile_build
from register_plan import register, encoded
from validate_contracts import validate

DEMO=SKILL/'assets/examples/space-base-demo'
def read(name): return json.loads((DEMO/name).read_text(encoding='utf-8'))

class SpaceBase(unittest.TestCase):
    def test_replay_parent_and_trace_design_supplement(self):
        parent,_,_=register(read('input-plan.json'),read('registration.json'),package_root=DEMO/'inputs')
        self.assertEqual(encoded(parent),(DEMO/'registered-plan.json').read_bytes())
        plan=read('plan.json'); config=read('config.json')
        self.assertFalse(validate(plan))
        self.assertEqual(plan['coordinate_frame'],parent['coordinate_frame'])
        for key in ('project_id','scene_id'): self.assertEqual(plan[key],parent[key])
        self.assertNotEqual(plan['scene_revision'],parent['scene_revision'])
        before={m['measure_id']:m for m in parent['measures']}
        after={m['measure_id']:m for m in plan['measures']}
        for mid in ('room-width','room-depth','door-width'): self.assertEqual(before[mid],after[mid])
        for mid in ('wall-height','wall-thickness','door-height'):
            self.assertIsNone(before[mid]['value'])
            self.assertEqual(after[mid]['basis'],'design')
            self.assertEqual(after[mid]['source_refs'],['space-base-spec'])
            self.assertEqual(after[mid]['confirmation'],'unconfirmed')
        self.assertTrue(parent['unresolved'])
        for s in plan['sources']:
            self.assertEqual(hashlib.sha256((DEMO/s['local_ref']).read_bytes()).hexdigest(),s['sha256'])
        compiled=compile_build(plan,config)
        self.assertEqual(len(compiled['elements']),7)
        self.assertEqual(compiled['unbuilt_elements'],['ceiling'])
        self.assertTrue(all(e['space_refs']==['room-a'] for e in compiled['elements']))

    def test_incomplete_parent_and_missing_height_cannot_build(self):
        parent=read('registered-plan.json'); config=read('config.json')
        config['plan_ref']['scene_revision']=parent['scene_revision']
        with self.assertRaisesRegex(ValueError,'unresolved'): compile_build(parent,config)
        plan=read('plan.json'); config=read('config.json')
        m=next(m for m in plan['measures'] if m['measure_id']=='wall-height')
        m.update(value=None,basis='unknown')
        with self.assertRaisesRegex(ValueError,'unknown'): compile_build(plan,config)

    def test_opening_outside_host_and_unknown_scale_rejected(self):
        for fault in ('window','scale'):
            plan=read('plan.json'); config=read('config.json')
            if fault=='window': next(m for m in plan['measures'] if m['measure_id']=='window-sill')['value']=2.5
            else: plan['coordinate_frame']['scale_status']='unknown'
            with self.subTest(fault=fault):
                with self.assertRaises(ValueError): compile_build(plan,config)

if __name__=='__main__': unittest.main()
