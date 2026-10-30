"""Behavioral tests for explicit plan registration, provenance, reuse and rejected inputs."""
import copy
import hashlib
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
import xml.etree.ElementTree as ET
from jsonschema.exceptions import ValidationError

ROOT = Path(__file__).resolve().parents[1]
SKILL = ROOT / 'skills/spacebuilder-agent'
sys.path.insert(0, str(SKILL/'scripts'))
from register_plan import register, preview
from validate_contracts import validate
from build_handoff import context_for, render

DEMO = SKILL/'assets/examples/registration-demo'


def inputs():
    return [json.loads((DEMO/(n+'.json')).read_text(encoding='utf-8')) for n in ('plan','registration')]


class Registration(unittest.TestCase):
    def test_metric_projection_provenance_and_unknowns_preserved(self):
        p, r = inputs()
        before = copy.deepcopy([p,r])
        out, report, files = register(p,r,package_root=DEMO)
        self.assertEqual([p,r], before)
        self.assertEqual(out['spaces'][0]['boundary'], [[0,0,0],[4,0,0],[4,2,0],[0,2,0]])
        self.assertEqual(out['elements'][0]['geometry']['origin'], [0,0,0])
        self.assertEqual(out['anchors'][0]['geometry']['origin'], [.5,0,0])
        self.assertIsNone(out['elements'][1]['geometry'])
        self.assertEqual(out['measures'], p['measures'])
        self.assertEqual(out['unresolved'], p['unresolved'])
        self.assertEqual(out['coordinate_frame']['scale_status'], 'known')
        self.assertTrue(all(v['status']=='passed' for v in report['dimension_checks']))
        self.assertFalse(validate(out))
        self.assertEqual(files['inputs/drawing.svg'], (DEMO/'drawing.svg').read_bytes())
        self.assertEqual(out['sources'][0]['sha256'], hashlib.sha256(files['inputs/drawing.svg']).hexdigest())
        self.assertEqual(out['sources'][0]['local_ref'], 'inputs/drawing.svg')

    def test_rotation_handedness_and_inverse(self):
        for y_axis in ('up','down'):
            p,r=inputs(); r['source_y_axis']=y_axis; r['x_axis_point']=[100,100]
            out, report, _=register(p,r,package_root=DEMO)
            inverse=report['inverse_2d']
            for v in report['locations']:
                x,y,_=v['target_point']
                restored=[inverse[i][0]*x+inverse[i][1]*y+inverse[i][2] for i in (0,1)]
                for a,b in zip(restored,v['source_point']): self.assertAlmostEqual(a,b)
            axis=out['elements'][0]['geometry']['direction']
            self.assertAlmostEqual(sum(v*v for v in axis),1)
            self.assertAlmostEqual(report['scale_factor'],.01)

    def test_trace_distinguishes_anchor_and_element_namespaces(self):
        p,r=inputs(); p['anchors'][0]['anchor_id']='south-wall'
        _,report,_=register(p,r,package_root=DEMO)
        rows=[v for v in report['locations'] if v['object_id']=='south-wall']
        self.assertEqual({v['object_kind'] for v in rows},{'element','anchor'})
        self.assertEqual({tuple(v['target_point']) for v in rows},{(0,0,0),(.5,0,0)})

    def test_missing_scale_is_relative_without_fake_meters(self):
        for missing in ('calibration','value'):
            p,r=inputs()
            if missing=='calibration': r['calibration']=None
            else: p['measures'][0].update(value=None,basis='unknown')
            out, report, _=register(p,r,package_root=DEMO)
            self.assertEqual(out['coordinate_frame']['unit'],'relative')
            self.assertEqual(out['coordinate_frame']['scale_status'],'unknown')
            self.assertEqual(report['status'],'relative_only')
            self.assertTrue(all(c['observed_m'] is None and c['status']=='not_checked' for c in report['dimension_checks']))
            self.assertTrue(any(i['blocks']==['metric_placement'] for i in out['unresolved']))
            self.assertFalse(validate(out))

    def test_assumed_calibration_does_not_upgrade_evidence(self):
        p,r=inputs(); p['measures'][0]['basis']='assumed'
        out, report, _=register(p,r,package_root=DEMO)
        self.assertEqual(report['status'],'draft')
        self.assertEqual(out['coordinate_frame']['scale_status'],'assumed')
        self.assertEqual(out['measures'][0]['basis'],'assumed')
        self.assertEqual(out['measures'][0]['confirmation'],'unconfirmed')

    def test_dimension_conflict_preserves_values_and_blocks_dependents(self):
        p,r=inputs(); p['measures'][1]['value']=2300
        out, report, _=register(p,r,package_root=DEMO)
        self.assertEqual(report['status'],'needs_review')
        self.assertEqual(report['dimension_checks'][0]['status'],'failed')
        self.assertAlmostEqual(report['dimension_checks'][0]['error_m'],.3)
        self.assertEqual(out['measures'][1]['value'],2300)
        self.assertIn('height-and-finishes-missing',{i['issue_id'] for i in out['unresolved']})
        self.assertIn('space_building',out['unresolved'][-1]['blocks'])
        self.assertFalse(validate(out))

    def test_partial_room_boundary_and_unknown_check(self):
        p,r=inputs()
        p['spaces'].append(dict(space_id='unknown-room',label='未见房间',boundary=None,frame_id='drawing-plane',source_refs=[]))
        r['dimension_checks'][0]['measure_ref']='wall-height'
        out, report, _=register(p,r,package_root=DEMO)
        self.assertIsNone(out['spaces'][-1]['boundary'])
        self.assertEqual(report['dimension_checks'][0]['status'],'not_checked')
        self.assertFalse(validate(out))

    def test_duplicate_or_invalid_registration_rejected(self):
        mutations = [
            lambda p,r: r.update(registration_version='2'),
            lambda p,r: r['plan_ref'].update(scene_revision='old'),
            lambda p,r: r.update(input_frame_id='other'),
            lambda p,r: r.update(output_revision=p['scene_revision']),
            lambda p,r: r.update(output_frame_id=p['coordinate_frame']['frame_id']),
            lambda p,r: r.update(x_axis_point=r['origin']),
            lambda p,r: r['calibration'].update(to=r['calibration']['from']),
            lambda p,r: r['calibration'].update(measure_ref='missing'),
            lambda p,r: r['dimension_checks'].append(copy.deepcopy(r['dimension_checks'][0])),
            lambda p,r: r.update(origin=[float('nan'),0]),
            lambda p,r: p['spaces'][0]['boundary'][0].__setitem__(2,1),
            lambda p,r: p['coordinate_frame'].update(unit='m',scale_status='known'),
            lambda p,r: p['sources'].append(dict(source_id=r['registration_id']+'-config',kind='user_statement',description='collision')),
            lambda p,r: p['elements'][0]['geometry'].update(direction=[2,0,0]),
        ]
        for i, mutation in enumerate(mutations):
            p,r=inputs(); mutation(p,r)
            with self.subTest(i=i):
                with self.assertRaises((ValueError,ValidationError)):
                    register(p,r,package_root=DEMO)

    def test_invalid_polygon_rejected(self):
        for points in ([[0,0,0],[1,1,0],[2,2,0]], [[0,0,0],[2,2,0],[0,3,0],[2,0,0]], [[0,0,0],[1,0,0],[1,0,0],[0,1,0]]):
            p,r=inputs(); p['spaces'][0]['boundary']=points
            with self.assertRaises(ValueError): register(p,r,package_root=DEMO)

    def test_source_hash_paths_and_generated_source_rejected(self):
        for fault in ('hash','unfrozen','path','missing','generated','resource'):
            p,r=inputs()
            if fault=='hash': p['sources'][0]['sha256']='0'*64
            elif fault=='unfrozen': del p['sources'][0]['sha256']
            elif fault=='path': p['sources'][0]['local_ref']='../escape.svg'
            elif fault=='missing': p['sources'][0]['local_ref']='missing.svg'
            elif fault=='generated':
                p['sources'][0]['kind']='generated_reference'
                for m in p['measures']:
                    if m['basis']=='drawing': m['basis']='design'
            else: p['sources'][0]['local_ref']='resource:missing'
            with self.subTest(fault=fault):
                with self.assertRaises(ValueError): register(p,r,package_root=DEMO)

    def test_unread_dimension_resource_cannot_fix_absolute_scale(self):
        p,r=inputs()
        p['sources'].append(dict(source_id='dimension-resource',kind='dimension_document',local_ref='resource:unresolved'))
        p['measures'][0]['source_refs']=['dimension-resource']
        with self.assertRaises(ValueError): register(p,r,package_root=DEMO)

    def test_mixed_drawing_coordinate_scopes_rejected(self):
        for owner in ('space','element','anchor'):
            p,r=inputs()
            if owner=='space': p['spaces'][0]['source_refs']=[]
            elif owner=='element': p['elements'][0]['space_refs']=[]
            else: p['anchors'][0]['source_refs']=[]
            with self.subTest(owner=owner):
                with self.assertRaises(ValueError): register(p,r,package_root=DEMO)

    def test_unread_secondary_dimension_does_not_claim_checked(self):
        p,r=inputs()
        p['sources'].append(dict(source_id='pending',kind='dimension_document',local_ref='resource:pending'))
        p['measures'][1]['source_refs']=['pending']
        _,report,_=register(p,r,package_root=DEMO)
        self.assertEqual(report['dimension_checks'][0]['status'],'not_checked')
        self.assertFalse(report['dimension_checks'][0]['evidence_available'])

    def test_two_assets_consume_one_registered_c1(self):
        p,r=inputs(); out, _, _=register(p,r,package_root=DEMO)
        template=json.loads((SKILL/'assets/examples/asset-task.json').read_text(encoding='utf-8'))
        tasks=[]
        for aid in ('asset-a','asset-b'):
            t=copy.deepcopy(template)
            t.update(project_id=out['project_id'],asset_id=aid,task_id=aid+'-task',parts=[],asset_anchors=[],installation=[],references=[])
            t['plan_ref']={k:out[k] for k in ('scene_id','scene_revision')}
            t['target_dimensions']={axis:dict(measure_ref=mid) for axis,mid in [('width','room-width'),('depth','room-depth'),('height','wall-height')]}
            self.assertFalse(validate(out,t))
            tasks.append(t)
        render(out,tasks)
        a,b=[context_for(out,t) for t in tasks]
        self.assertEqual(a['coordinate_frame'],b['coordinate_frame'])
        self.assertEqual(a['measures'],b['measures'])
        self.assertEqual(a['measures'][0]['confirmation'],'unconfirmed')

    def test_diagnostic_svg_escapes_labels(self):
        p,r=inputs(); p['spaces'][0]['space_id']='<script>x</script>'
        p['scope']['spaces']=[p['spaces'][0]['space_id']]
        for e in p['elements']: e['space_refs']=p['scope']['spaces'][:]
        _,report,_=register(p,r,package_root=DEMO)
        xml=preview(report)
        ET.fromstring(xml)
        self.assertNotIn(b'<script>',xml)

    def test_diagnostic_overflow_rejected(self):
        report=dict(status='relative_only',output_frame=dict(unit='relative',scale_status='unknown'),source_y_axis='up',
                    locations=[dict(object_id='x',field='point',source_point=[x,0,0],target_point=[x,0,0]) for x in (-1e308,1e308)])
        with self.assertRaises(ValueError): preview(report)

    def test_cli_portable_bundle_replay_and_no_overwrite(self):
        with tempfile.TemporaryDirectory() as tmp:
            out=Path(tmp)/'result'
            cmd=[sys.executable,'-X','utf8',str(SKILL/'scripts/register_plan.py'),str(DEMO/'plan.json'),
                 '--registration',str(DEMO/'registration.json'),'--package-root',str(DEMO),'--output',str(out)]
            first=subprocess.run(cmd,cwd=tmp,capture_output=True,text=True,encoding='utf-8')
            self.assertEqual(first.returncode,0,first.stderr)
            report=json.loads((out/'registration-report.json').read_text(encoding='utf-8'))
            for ref,sha in report['artifacts'].items(): self.assertEqual(hashlib.sha256((out/ref).read_bytes()).hexdigest(),sha)
            before=(out/'plan.json').read_bytes()
            self.assertEqual(subprocess.run(cmd,capture_output=True).returncode,1)
            self.assertEqual(before,(out/'plan.json').read_bytes())
            replay=cmd[:]
            replay[4]=str(out/'input-plan.json'); replay[6]=str(out/'registration.json'); replay[8]=str(out/'inputs'); replay[10]=str(Path(tmp)/'replayed')
            rerun=subprocess.run(replay,cwd=tmp,capture_output=True,text=True,encoding='utf-8')
            self.assertEqual(rerun.returncode,0,rerun.stderr)
            self.assertEqual(json.loads(before),json.loads((Path(tmp)/'replayed/plan.json').read_text(encoding='utf-8')))


if __name__ == '__main__': unittest.main()
