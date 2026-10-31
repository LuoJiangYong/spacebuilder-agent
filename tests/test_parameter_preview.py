"""Read-only proposal behavior; synthetic metadata here is not native-model evidence."""
import copy
import json
import math
from pathlib import Path
import sys
import unittest

ROOT=Path(__file__).resolve().parents[1];SKILL=ROOT/'skills/spacebuilder-agent'
sys.path.insert(0,str(SKILL/'scripts'))
from build_spatial_context import digest
from inspect_parameters import bounds_for,canonical_value,preview_changes,summary

def seal(packet):
    packet['capability_digest']=digest({k:v for k,v in packet.items() if k!='capability_digest'})
    return packet

def inputs():
    # An independent, minimal metadata fixture exercises arithmetic and refusals only.
    rows=[]
    for eid,kind,values,lo,hi in [
        ('wall','wall',dict(length=4,thickness=.2,height=2.8,x=0,y=0,z=.3,angle=0),[0,-.1,.3],[4,.1,3.1]),
        ('door','opening',dict(width=.9,height=2.1,offset=.7,sill=0),[.7,-.11,.3],[1.6,.11,2.4]),
        ('floor','slab',dict(length=4,width=2,thickness=.15,x=0,y=0,z=.3,angle=0),[0,0,.15],[4,2,.3])]:
        rows.append(dict(element_id=eid,type=kind,host_id='wall' if eid=='door' else None,profile_status='recognized',
            parameters=[dict(parameter=k,label=k,value=v,unit='rad' if k=='angle' else 'm',support='preview_supported',
                             source={'measure_ref':'shared-height'} if eid=='wall' and k=='height' else {}) for k,v in values.items()],
            bounds=dict(bounds_min=lo,bounds_max=hi)))
    cap=dict(capability_version='1',read_only=True,plan_ref=dict(project_id='p',scene_id='s',scene_revision='r1'),
        coordinate_frame=dict(frame_id='scene',unit='m'),context_digest='unit-test-context',elements=rows,
        driver_dependencies=[dict(source_element_id='wall',parameter=k,target_element_id='door') for k in ('x','y','z','angle','thickness')],
        boolean_dependencies=[dict(host_id='wall',cutter_id='door')],
        shared_measure_consumers=[dict(measure_id='shared-height',controls=[dict(element_id=e,parameter='height') for e in ('wall','other-wall')])],
        limits=['Unit fixture only; no file or geometry verification.'])
    proposal=dict(proposal_version='1',proposal_id='test',operation='set_absolute',plan_ref=copy.deepcopy(cap['plan_ref']),frame_id='scene',
        changes=[dict(element_id='wall',parameter='height',**{'from':2800,'to':3000},unit='mm')],
        protected_controls=[dict(element_id='floor',parameter='z'),dict(element_id='door',parameter='width')])
    return seal(cap),proposal

class ParameterPreview(unittest.TestCase):
    def test_absolute_preview_keeps_inputs_and_protected_values(self):
        c,p=inputs();before=copy.deepcopy([c,p]);r=preview_changes(c,p)
        self.assertEqual([c,p],before);self.assertFalse(r['applied']);self.assertFalse(r['apply_available'])
        self.assertEqual(r['assessment'],'review_required');self.assertEqual(r['recheck_elements'],['door','wall'])
        wall=next(x for x in r['predicted'] if x['element_id']=='wall')
        self.assertAlmostEqual(wall['predicted_after']['bounds_max'][2],3.3)
        self.assertTrue(all(x['baseline']==x['proposed'] for x in r['protected_controls']))

    def test_shared_measure_reports_all_consumers_without_propagating(self):
        c,p=inputs();r=preview_changes(c,p)
        self.assertEqual([x['element_id'] for x in r['source_impacts'][0]['consumers']],['wall','other-wall'])
        self.assertNotIn('other-wall',r['recheck_elements'])
        self.assertEqual(next(x for x in c['elements'] if x['element_id']=='wall')['parameters'][2]['value'],2.8)

    def test_noop_and_replay_are_deterministic(self):
        c,p=inputs();self.assertEqual(preview_changes(c,p),preview_changes(c,p))
        p['changes'][0]['to']=2800;r=preview_changes(c,p)
        self.assertEqual(r['assessment'],'no_change');self.assertEqual(r['predicted'],[]);self.assertEqual(r['source_impacts'],[])

    def test_protected_change_is_blocked(self):
        c,p=inputs();p['protected_controls'].append(dict(element_id='wall',parameter='height'))
        r=preview_changes(c,p);self.assertEqual(r['assessment'],'blocked');self.assertFalse(r['predicted'])
        self.assertTrue(any('Protected' in x['reason'] for x in r['blocked']))

    def test_wall_shrink_rejects_opening_outside_host(self):
        c,p=inputs();p['changes'][0]['to']=2000;r=preview_changes(c,p)
        self.assertTrue(any('exceed host' in x['reason'] for x in r['blocked']));self.assertFalse(r['predicted'])

    def test_host_move_predicts_dependent_door(self):
        c,p=inputs();p['changes']=[dict(element_id='wall',parameter='x',**{'from':0,'to':100},unit='cm')]
        r=preview_changes(c,p);door=next(x for x in r['predicted'] if x['element_id']=='door')
        self.assertAlmostEqual(door['predicted_after']['bounds_min'][0],1.7)
        self.assertEqual(r['source_impacts'],[])

    def test_rotated_wall_and_hosted_opening_envelopes(self):
        states=dict(wall=dict(length=4,thickness=.2,height=3,x=1,y=2,z=.3,angle=math.pi/2),
                    door=dict(width=1,height=2,offset=.5,sill=.2))
        w=bounds_for(dict(element_id='wall',type='wall'),states)
        d=bounds_for(dict(element_id='door',type='opening',host_id='wall'),states)
        for value,target in zip(w['bounds_min'],[.9,2,.3]):self.assertAlmostEqual(value,target)
        for value,target in zip(d['bounds_max'],[1.11,3.5,2.5]):self.assertAlmostEqual(value,target)

    def test_slab_thickness_grows_downward_from_top(self):
        c,p=inputs();p['changes']=[dict(element_id='floor',parameter='thickness',**{'from':15,'to':20},unit='cm')]
        r=preview_changes(c,p);a=r['predicted'][0]['predicted_after']
        self.assertAlmostEqual(a['bounds_min'][2],.1);self.assertEqual(a['bounds_max'][2],.3)

    def test_units_are_role_specific_and_finite(self):
        self.assertAlmostEqual(canonical_value(180,'deg','angle'),math.pi)
        self.assertEqual(canonical_value(10,'cm','width'),.1)
        for value,unit,role in [(1,'m','angle'),(1,'deg','width'),(float('nan'),'m','width'),(float('inf'),'m','width'),(True,'m','width')]:
            with self.subTest(value=value,unit=unit):
                with self.assertRaises(ValueError):canonical_value(value,unit,role)

    def test_stale_from_and_frame_or_revision_are_rejected(self):
        for fault in ('from','frame','revision'):
            c,p=inputs()
            if fault=='from':p['changes'][0]['from']=2700
            elif fault=='frame':p['frame_id']='other'
            else:p['plan_ref']['scene_revision']='r2'
            with self.subTest(fault=fault):
                with self.assertRaises(ValueError):preview_changes(c,p)

    def test_cache_digest_and_version_are_checked(self):
        for fault in ('digest','version'):
            c,p=inputs()
            if fault=='digest':c['elements'][0]['parameters'][0]['value']=99
            else:c['capability_version']='2';seal(c)
            with self.subTest(fault=fault):
                with self.assertRaises(ValueError):preview_changes(c,p)

    def test_unbuilt_out_of_scope_and_unsupported_controls_block(self):
        for fault in ('unbuilt','unsupported'):
            c,p=inputs()
            if fault=='unbuilt':p['changes'][0]['element_id']='ceiling'
            else:c['elements'][0]['parameters'][2]['support']='unsupported';seal(c)
            r=preview_changes(c,p);self.assertEqual(r['assessment'],'blocked');self.assertFalse(r['predicted'])

    def test_outside_scope_dependency_blocks_current_change(self):
        c,p=inputs();c['elements']=[x for x in c['elements'] if x['element_id']!='door'];seal(c)
        p['protected_controls']=p['protected_controls'][:1];r=preview_changes(c,p)
        self.assertEqual(r['assessment'],'blocked');self.assertTrue(any('scope' in x['reason'] for x in r['blocked']))

    def test_unrelated_unsupported_room_does_not_block_slab_preview(self):
        c,p=inputs();door=next(x for x in c['elements'] if x['element_id']=='door')
        door['profile_status']='unsupported';door['parameters'][0]['value']=None;seal(c)
        p['changes']=[dict(element_id='floor',parameter='width',**{'from':2,'to':2.2},unit='m')]
        self.assertEqual(preview_changes(c,p)['assessment'],'review_required')

    def test_nonpositive_and_negative_opening_controls_block(self):
        for eid,role,old,target in [('wall','height',2.8,0),('door','offset',.7,-.1),('door','sill',0,-.1)]:
            c,p=inputs();p['changes']=[dict(element_id=eid,parameter=role,**{'from':old,'to':target},unit='m')]
            self.assertEqual(preview_changes(c,p)['assessment'],'blocked')

    def test_outer_envelope_cut_is_not_claimed_supported(self):
        c,p=inputs();p['changes']=[dict(element_id='door',parameter='width',**{'from':.9,'to':4},unit='m'),
                                   dict(element_id='door',parameter='offset',**{'from':.7,'to':0},unit='m')]
        p['protected_controls']=[];r=preview_changes(c,p)
        self.assertTrue(any('outer envelope' in x['reason'] for x in r['blocked']))

    def test_duplicate_changes_and_invalid_protections_are_rejected(self):
        for fault in ('change','guard','unknown-guard'):
            c,p=inputs()
            if fault=='change':p['changes']*=2
            elif fault=='guard':p['protected_controls']*=2
            else:p['protected_controls'].append(dict(element_id='missing',parameter='height'))
            with self.subTest(fault=fault):
                with self.assertRaises(ValueError):preview_changes(c,p)

    def test_proposal_is_closed_and_absolute_only(self):
        for fault in ('extra','relative','role','empty'):
            c,p=inputs()
            if fault=='extra':p['apply']=True
            elif fault=='relative':p['operation']='add'
            elif fault=='role':p['changes'][0]['parameter']='roughness'
            else:p['changes']=[]
            with self.subTest(fault=fault):
                with self.assertRaises(ValueError):preview_changes(c,p)

    def test_overflow_cannot_serialize_a_finite_geometry_claim(self):
        states=dict(wall=dict(length=1.7e308,thickness=.2,height=3,x=1.7e308,y=0,z=0,angle=0))
        with self.assertRaisesRegex(ValueError,'overflow'):bounds_for(dict(element_id='wall',type='wall'),states)

    def test_summary_preserves_full_packet_with_safe_fence(self):
        c,p=inputs();p['proposal_id']='test|```\n';r=preview_changes(c,p);text=summary(r)
        self.assertIn('未应用',text);self.assertIn('````json',text)
        body=text.split('````json\n',1)[1].split('\n````',1)[0]
        self.assertEqual(json.loads(body),r)

if __name__=='__main__':unittest.main()
