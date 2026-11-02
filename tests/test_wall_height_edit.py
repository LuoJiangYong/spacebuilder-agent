"""Bounded source derivation and receipt refusal; these fixtures do not attest native geometry."""
import copy
import hashlib
import json
from pathlib import Path
import sys
import tempfile
import unittest
from jsonschema import ValidationError

ROOT=Path(__file__).resolve().parents[1];SKILL=ROOT/'skills/spacebuilder-agent'
sys.path.insert(0,str(SKILL/'scripts'))
from build_space import compile_build
from build_spatial_context import build_context,digest,encoded,plan_ref
from inspect_parameters import bounds_for,state_for,ROLES
from edit_wall_height import derive_edit,check_result,verify_receipt,write_new

def read(path):return json.loads(path.read_text(encoding='utf-8'))
def inputs():
    space=SKILL/'assets/examples/space-base-demo';demo=SKILL/'assets/examples/spatial-context-demo'
    plan,config=read(space/'plan.json'),read(space/'config.json')
    tasks=[read(demo/('consumer-'+k+'.json')) for k in ('a','b')]
    context=build_context(plan,tasks,read(demo/'request.json'),package_root=space)
    manifest=compile_build(plan,config);states={e['element_id']:state_for(e) for e in manifest['elements']};rows=[]
    for e in manifest['elements']:
        rows.append(dict(element_id=e['element_id'],type=e['type'],host_id=e.get('host_id'),profile_status='recognized',
            bounds=bounds_for(e,states),parameters=[dict(parameter=k,value=states[e['element_id']][k],unit='rad' if k=='angle' else 'm',
                support='preview_supported',source={'measure_ref':e['source_binding']['dimensions'][k]} if k in e['source_binding']['dimensions'] else {}) for k in ROLES[e['type']]]))
    cap=dict(capability_version='1',read_only=True,plan_ref=plan_ref(plan),coordinate_frame=plan['coordinate_frame'],context_digest=context['context_digest'],
        base_evidence=dict(model_sha256='0'*64),elements=rows,
        driver_dependencies=[dict(source_element_id=e['host_id'],parameter=k,target_element_id=e['element_id']) for e in manifest['elements'] if e['type']=='opening' for k in ('x','y','z','angle','thickness')],
        boolean_dependencies=[dict(host_id=e['host_id'],cutter_id=e['element_id']) for e in manifest['elements'] if e['type']=='opening'],
        shared_measure_consumers=[dict(measure_id=m['measure_id'],controls=[dict(element_id=e['element_id'],parameter=role) for e in manifest['elements'] for role,mid in e['source_binding']['dimensions'].items() if mid==m['measure_id']]) for m in plan['measures']],
        limits=['Unit metadata only, not native evidence.'])
    cap['capability_digest']=digest(cap)
    proposal=read(SKILL/'assets/examples/parameter-preview-demo/proposal.json')
    request=dict(edit_version='1',operation_id='unit-edit',base_model_sha256='0'*64,proposal_digest=digest(proposal),source_policy='element_specific',
        new_scene_revision='space-r4',new_measure_id='south-height-r4',new_source_id='south-intent-r4',reason='Unit synthetic design; not measured.')
    return [plan,config,tasks,context,cap,proposal,request]

class WallHeightEdit(unittest.TestCase):
    def test_single_wall_uses_new_measure_and_other_walls_keep_shared_value(self):
        args=inputs();d=derive_edit(*args);old=compile_build(args[0],args[1]);new=d['manifest']
        self.assertEqual(d['selected'],['door','south-wall'])
        before={e['element_id']:e for e in old['elements']};after={e['element_id']:e for e in new['elements']}
        self.assertEqual(after['south-wall']['params']['height'],3)
        for eid in before:
            if eid!='south-wall':self.assertEqual(after[eid],before[eid])
        self.assertEqual(next(m for m in d['plan']['measures'] if m['measure_id']=='wall-height')['value'],2.8)

    def test_derivation_does_not_mutate_inputs_and_keeps_geometry_ids(self):
        args=inputs();before=copy.deepcopy(args);d=derive_edit(*args)
        self.assertEqual(args,before)
        self.assertEqual(d['plan']['coordinate_frame'],args[0]['coordinate_frame'])
        for old,new in zip(args[0]['elements'],d['plan']['elements']):
            self.assertEqual(old['element_id'],new['element_id']);self.assertEqual(old['geometry'],new['geometry'])

    def test_new_design_does_not_inherit_user_confirmation_or_measurement(self):
        args=inputs();m=next(m for m in args[0]['measures'] if m['measure_id']=='wall-height');m.update(basis='measured',confirmation='user_confirmed')
        d=derive_edit(*args);new=next(m for m in d['plan']['measures'] if m['measure_id']=='south-height-r4')
        self.assertEqual((new['basis'],new['confirmation']),('design','unconfirmed'))
        self.assertEqual(m['confirmation'],'user_confirmed')

    def test_c2_plan_ref_stays_closed_and_unknown_targets_remain_unknown(self):
        args=inputs();d=derive_edit(*args)
        for old,new in zip(args[2],d['tasks']):
            self.assertEqual(set(new['plan_ref']),set(old['plan_ref']))
            self.assertEqual(new['plan_ref']['scene_revision'],'space-r4')
            self.assertEqual(new['task_revision'],'t1.space-r4')
            for key in ('asset_id','design_revision','target_dimensions','protected_dimensions','unresolved'):self.assertEqual(old[key],new[key])
        self.assertIsNone(d['tasks'][0]['target_dimensions']['height']['value'])
        self.assertEqual(d['tasks'][1]['target_dimensions']['height']['value'],.45)
        self.assertTrue(all(s['task_ref']['task_revision']=='t1.space-r4' for s in d['context_request']['task_scopes']))

    def test_source_copy_paths_keep_hashes_and_new_intent_hash_is_real(self):
        args=inputs();d=derive_edit(*args)
        for old,new in zip(args[0]['sources'],d['plan']['sources']):
            self.assertEqual(new['source_id'],old['source_id']);self.assertEqual(new['sha256'],old['sha256'])
            self.assertEqual(new['local_ref'],'sources/'+old['local_ref'])
        self.assertEqual(d['plan']['sources'][-1]['sha256'],hashlib.sha256(d['intent']).hexdigest())

    def test_recipe_is_repeatable(self):
        args=inputs();self.assertEqual(derive_edit(*args),derive_edit(*args))

    def test_reusing_revision_or_existing_ids_is_rejected(self):
        for key,value in [('new_scene_revision','space-r3'),('new_measure_id','wall-height'),('new_source_id','drawing'),('new_source_id','south-height-r4')]:
            args=inputs();args[-1][key]=value
            with self.subTest(key=key,value=value):
                with self.assertRaises(ValueError):derive_edit(*args)

    def test_request_requires_actual_base_and_exact_proposal(self):
        for field in ('base_model_sha256','proposal_digest'):
            args=inputs();args[-1][field]='1'*64
            with self.subTest(field=field):
                with self.assertRaises(ValueError):derive_edit(*args)

    def test_guarded_height_does_not_generate_a_recipe(self):
        args=inputs();args[-2]['protected_controls'].append(dict(element_id='south-wall',parameter='height'));args[-1]['proposal_digest']=digest(args[-2])
        with self.assertRaisesRegex(ValueError,'unblocked'):derive_edit(*args)

    def test_noop_and_outside_host_do_not_generate_a_recipe(self):
        for target in (2800,2000):
            args=inputs();args[-2]['changes'][0]['to']=target;args[-1]['proposal_digest']=digest(args[-2])
            with self.subTest(target=target):
                with self.assertRaises(ValueError):derive_edit(*args)

    def test_nonheight_or_multiple_changes_are_not_applied(self):
        for fault in ('position','multiple'):
            args=inputs()
            if fault=='position':args[-2]['changes']=[dict(element_id='south-wall',parameter='x',unit='m',**{'from':-.2,'to':.8})]
            else:args[-2]['changes'].append(dict(element_id='north-wall',parameter='height',unit='m',**{'from':2.8,'to':3}))
            args[-1]['proposal_digest']=digest(args[-2])
            with self.subTest(fault=fault):
                with self.assertRaises(ValueError):derive_edit(*args)

    def test_shared_policy_delta_and_unknown_request_fields_are_rejected(self):
        for key,value in [('source_policy','shared'),('edit_version','2'),('apply_all',True),('new_source_id','../escape')]:
            args=inputs();args[-1][key]=value
            with self.subTest(key=key):
                with self.assertRaises(ValidationError):derive_edit(*args)

    def test_wrong_config_revision_is_rejected_before_production(self):
        args=inputs();args[1]['plan_ref']['scene_revision']='wrong'
        with self.assertRaisesRegex(ValueError,'version mismatch'):derive_edit(*args)

    def test_exclusive_output_keeps_existing_bytes(self):
        with tempfile.TemporaryDirectory() as tmp:
            p=Path(tmp)/'new.json';write_new(p,b'original')
            with self.assertRaises(FileExistsError):write_new(p,b'changed')
            self.assertEqual(p.read_bytes(),b'original')

    def test_missing_or_tampered_artifacts_cannot_replay(self):
        for fault in ('missing','changed','escape'):
            with self.subTest(fault=fault),tempfile.TemporaryDirectory() as tmp:
                root=Path(tmp);write_new(root/'operation.json',encoded(dict(input_digest='unit')))
                ref='../escape' if fault=='escape' else 'artifact.json'
                r=dict(receipt_version='1',input_digest='unit',status='applied',artifacts={ref:'0'*64});r['receipt_digest']=digest(r)
                write_new(root/'receipt.json',encoded(r))
                if fault=='changed':write_new(root/'artifact.json',b'changed')
                with self.assertRaises(ValueError):verify_receipt(root,'unit',Path('unused-blender'))

    def test_changed_operation_digest_cannot_reuse_output(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);write_new(root/'operation.json',encoded(dict(input_digest='first')))
            with self.assertRaisesRegex(ValueError,'conflict'):verify_receipt(root,'second',None)

    def test_unselected_change_and_wall_material_change_fail_before_completion(self):
        old=dict(objects={'id:wall':dict(materials=['red'],user_properties={},signature='wall'),
                          'name:user-object':dict(materials=[],user_properties={},signature='kept')})
        for fault in ('material','unselected'):
            new=copy.deepcopy(old)
            if fault=='material':new['objects']['id:wall']['materials']=['blue']
            else:new['objects']['name:user-object']['signature']='changed'
            with self.subTest(fault=fault):
                with self.assertRaises(ValueError):check_result(old,new,{}, {}, {},'wall')

if __name__=='__main__':unittest.main()
