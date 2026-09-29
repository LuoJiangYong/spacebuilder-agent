"""Synthetic contract tests; no customer input or Blender dependencies."""
from copy import deepcopy
import importlib.util
import json
from pathlib import Path
import unittest
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[1]
SKILL = ROOT / 'skills' / 'spacebuilder-agent'
spec = importlib.util.spec_from_file_location('validator', SKILL / 'scripts' / 'validate_contracts.py')
validator = importlib.util.module_from_spec(spec)
spec.loader.exec_module(validator)


def bundle():
    return [json.loads((SKILL / 'assets' / 'examples' / (n + '.json')).read_text(encoding='utf-8'))
            for n in ('space-plan', 'asset-task', 'asset-assembly')]


def assembled():
    p,t,a = bundle()
    p['coordinate_frame'].update(unit='m', scale_status='known')
    identity = [[1,0,0,0],[0,1,0,0],[0,0,1,0],[0,0,0,1]]
    a.update(lifecycle='assembled', source_frame={**p['coordinate_frame'],'frame_id':'source'},
             normalized_frame={**p['coordinate_frame'],'frame_id':'asset-local'},
             normalization=dict(from_frame='source',to_frame='asset-local',matrix=identity,
                                applied_by='importer',already_applied=True,target_origin=[0,0,0],evidence_ref='resource:synthetic'),
             observed=dict(dimensions=dict(width=None,depth=None,height=None),parts=[],anchors=[],triangles=None,
                           materials=None,textures=None,native_editability='unknown'))
    a['instances'] = [dict(instance_id='instance-a', asset_ref=dict(asset_id=a['asset_id'],asset_revision='a1'),
                           room_ref='room-a',plan_ref=t['plan_ref'],instance_revision='i1',
                           fit=dict(from_frame='asset-local',to_frame='fitted',matrix=identity),
                           placement=dict(from_frame='fitted',to_frame='scene',matrix=identity))]
    return deepcopy([p,t,a])


class Contracts(unittest.TestCase):
    def test_partial_inputs_and_routes(self):
        p,t,a = bundle()
        self.assertEqual(validator.validate(p,t,a), [])
        p.update(sources=[],measures=[],spaces=[],elements=[],anchors=[],scope={'spaces':[],'result':'requirements'})
        self.assertEqual(validator.validate(p), [])
        for route in ('direct_blender','external_manual','existing_asset'):
            p,t,a=bundle(); t['production']['route']=route
            with self.subTest(route=route): self.assertEqual(validator.validate(p,t,a), [])

    def test_unknown_and_offset(self):
        p,t,a=bundle()
        p['measures'][0].update(value=0,quantity='offset',basis='design',reason='合成标高')
        self.assertEqual(validator.validate(p), [])

    def test_dimension_only(self):
        p,t,a=bundle()
        p['sources'][0].update(kind='dimension_document',local_ref='references/dimensions.txt')
        p['coordinate_frame'].update(unit='m',scale_status='known')
        p['measures'][0].update(value=3,basis='drawing',source_refs=['photo-a'])
        self.assertEqual(validator.validate(p,t,a), [])

    def test_cli_from_another_directory(self):
        script=SKILL/'scripts'/'validate_contracts.py'
        example=SKILL/'assets'/'examples'/'space-plan.json'
        with tempfile.TemporaryDirectory() as tmp:
            good=subprocess.run([sys.executable,'-X','utf8',str(script),str(example)],cwd=tmp,capture_output=True,text=True,encoding="utf-8")
            self.assertEqual(good.returncode,0,good.stderr)
            self.assertTrue(json.loads(good.stdout)['valid'])
            bad=Path(tmp)/'bad.json'; bad.write_text('{invalid',encoding='utf-8')
            result=subprocess.run([sys.executable,'-X','utf8',str(script),str(bad)],cwd=tmp,capture_output=True,text=True,encoding="utf-8")
            self.assertEqual(result.returncode,1)
            self.assertFalse(json.loads(result.stdout)['valid'])

    def test_assembled_draft_with_unchecked_item(self):
        self.assertEqual(validator.validate(*assembled()), [])

    def test_metric_dimension_pass_rejects_draft_and_missing_observation(self):
        for method in ('dimension_measurement', 'protected_dimension_measurement'):
            p,t,a=assembled()
            for axis in ('width','depth','height'):
                p['measures'].append(dict(measure_id='target-'+axis,value=1,unit='m',quantity='length',basis='design',source_refs=[],confirmation='unconfirmed',reason='synthetic design'))
                t['target_dimensions'][axis] = dict(measure_ref='target-'+axis)
            t['protected_dimensions']=['height']
            t['acceptance'][0]['method']=method
            a['checks'][0].update(status='passed',method=method,evidence_ref='resource:synthetic')
            a['observed']['dimensions']=dict(width=1,depth=1,height=1)
            self.assertEqual(validator.validate(p,t,a), [])
            for basis in ('assumed','inferred','unknown'):
                b=deepcopy([p,t,a]);b[0]['measures'][-1].update(basis=basis,value=None if basis=='unknown' else 1,reason='draft')
                self.assertTrue(any('evidenced targets' in e for e in validator.validate(*b)),basis)
            b=deepcopy([p,t,a]);b[0]['measures'][-1]['unit']='relative'
            self.assertTrue(any('evidenced targets' in e for e in validator.validate(*b)))
            b=deepcopy([p,t,a]);b[0]['coordinate_frame']['scale_status']='assumed'
            self.assertTrue(validator.validate(*b))
            b=deepcopy([p,t,a]);b[2]['observed']['dimensions']['height']=None
            self.assertTrue(validator.validate(*b))
            b[2]['checks'][0]['status']='not_checked'
            self.assertEqual(validator.validate(*b), [])

    def test_generation_handoff(self):
        p,t,a=bundle()
        t['reference_generation'].update(choice='on',effective_choice='on',requested_views=['front'],execution='user_handoff',status='waiting_user')
        self.assertEqual(validator.validate(p,t,a), [])

    def test_rejections(self):
        cases = [
            ('unknown version',0,['contract_version'],'2'),
            ('missing identity',0,['project_id'],None),
            ('unknown zero',0,['measures',0,'value'],0),
            ('negative length',0,['measures',0,'value'],-1),
            ('invalid unit',0,['coordinate_frame','unit'],'feet'),
            ('parallel axes',0,['coordinate_frame','up'],'-Y'),
            ('fake metric scale',0,['coordinate_frame','unit'],'m'),
            ('absolute path',0,['sources',0,'local_ref'],'C:/secret/photo.jpg'),
            ('traversal',0,['sources',0,'local_ref'],'../photo.jpg'),
            ('encoded traversal',0,['sources',0,'local_ref'],'%2e%2e/photo.jpg'),
            ('unix absolute',0,['sources',0,'local_ref'],'/tmp/photo.jpg'),
            ('URL',0,['sources',0,'local_ref'],'https://example.com/a'),
            ('missing source',0,['spaces',0,'source_refs'],['missing']),
            ('missing frame',0,['spaces',0,'frame_id'],'missing'),
            ('duplicate IDs',0,['spaces'],bundle()[0]['spaces']*2),
            ('missing dimension',1,['target_dimensions','width','measure_ref'],'missing'),
            ('old plan',1,['plan_ref','scene_revision'],'old'),
            ('wrong project',1,['project_id'],'other'),
            ('generation off but generated',1,['reference_generation','status'],'generated'),
            ('choice conflict',1,['reference_generation','effective_choice'],'on'),
            ('empty hybrid',1,['production','route'],'hybrid'),
            ('old task',2,['task_ref','task_revision'],'old'),
            ('different asset',2,['asset_id'],'other'),
            ('bad hash',2,['source_files',0,'sha256'],'invalid'),
            ('missing received file',2,['source_files'],[]),
            ('passed without evidence',2,['checks',0,'status'],'passed'),
            ('old check',2,['checks',0,'asset_revision'],'old'),
            ('unknown check',2,['checks',0,'check_id'],'unknown'),
            ('accepted without evidence',2,['user_review','status'],'accepted'),
            ('assembled without observations',2,['lifecycle'],'assembled'),
            ('unknown field',0,['typo'],True),
        ]
        for name,idx,path,value in cases:
            b=bundle(); target=b[idx]
            for key in path[:-1]: target=target[key]
            target[path[-1]]=value
            with self.subTest(case=name): self.assertTrue(validator.validate(*b),name)

    def test_transform_and_instance_rejections(self):
        for label, mutate in [
            ('duplicate instance',lambda a:a['instances'].append(deepcopy(a['instances'][0]))),
            ('old instance asset',lambda a:a['instances'][0]['asset_ref'].update(asset_revision='old')),
            ('broken chain',lambda a:a['instances'][0]['placement'].update(from_frame='source')),
            ('double conversion risk',lambda a:a['normalization'].update(already_applied=False)),
            ('non affine',lambda a:a['instances'][0]['fit']['matrix'][3].__setitem__(0,1)),
            ('collapsed transform',lambda a:a['instances'][0]['fit']['matrix'][0].__setitem__(0,0)),
            ('nonfinite',lambda a:a['instances'][0]['fit']['matrix'][0].__setitem__(0,float('nan'))),
            ('missing required check',lambda a:a.update(checks=[])),
        ]:
            p,t,a=assembled(); mutate(a)
            with self.subTest(case=label): self.assertTrue(validator.validate(p,t,a),label)

    def test_generated_evidence_cannot_be_measured(self):
        p,t,a=bundle()
        p['sources'][0]['kind']='generated_reference'
        p['measures'][0].update(value=2,basis='measured',source_refs=['photo-a'])
        self.assertTrue(validator.validate(p,t,a))

    def test_incomplete_installation_is_plannable_but_cannot_pass(self):
        p,t,a=assembled()
        anchor=dict(anchor_id='opening',owner_id='room-a',kind='opening',frame_id='scene',geometry=None,measure_refs=[],source_refs=[])
        p['anchors']=[anchor]
        t['asset_anchors']=[{**anchor,'owner_id':t['asset_id'],'frame_id':'asset-local'}]
        t['installation']=[dict(relation='align_opening',source_anchor='opening',target_anchor='opening',method='anchor_distance',tolerance=None)]
        t['acceptance'][0]['method']='anchor_distance'
        self.assertEqual(validator.validate(p,t,a), [])
        a['checks'][0].update(status='passed',method='anchor_distance',evidence_ref='resource:synthetic')
        self.assertTrue(validator.validate(p,t,a))


if __name__ == '__main__':
    unittest.main()
