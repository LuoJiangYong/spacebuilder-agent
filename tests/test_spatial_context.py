"""Scoped context behavior, unknown preservation, exact binding and backward compatibility."""
import copy
import json
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import unittest

ROOT=Path(__file__).resolve().parents[1]; SKILL=ROOT/'skills/spacebuilder-agent'
sys.path.insert(0,str(SKILL/'scripts'))
from build_spatial_context import build_context,validate_context,task_context,task_ref,digest,local_file
from build_handoff import render

DEMO=SKILL/'assets/examples/spatial-context-demo'; SPACE=SKILL/'assets/examples/space-base-demo'
def inputs():
    p=json.loads((SPACE/'plan.json').read_text(encoding='utf-8'))
    ts=[json.loads((DEMO/('consumer-'+k+'.json')).read_text(encoding='utf-8')) for k in ('a','b')]
    r=json.loads((DEMO/'request.json').read_text(encoding='utf-8'))
    return p,ts,r
def build(p,ts,r,root=SPACE):return build_context(p,ts,r,package_root=root)

class SpatialContext(unittest.TestCase):
    def test_two_consumers_share_room_plane_and_plan_without_mutation(self):
        p,ts,r=inputs(); before=copy.deepcopy([p,ts,r]); context=build(p,ts,r)
        a,b=[task_context(context,t) for t in ts]
        self.assertEqual(a['context_digest'],b['context_digest'])
        self.assertEqual(a['spaces'],b['spaces'])
        self.assertEqual(a['coordinate_frame'],p['coordinate_frame'])
        self.assertEqual(next(x for x in a['anchors'] if x['anchor_id']=='floor-top')['geometry']['point'],[0,0,.3])
        self.assertIsNone(a['task_dimensions']['height']['value'])
        self.assertNotIn('context-a-height',a['binding']['measure_refs'])
        self.assertEqual(context['base_evidence']['status'],'not_provided')
        self.assertTrue(all(m['confirmation']=='unconfirmed' for m in context['shared']['measures']))
        self.assertEqual([p,ts,r],before)
        a['spaces'][0]['boundary'][0][0]=99
        self.assertNotEqual(a['spaces'],context['shared']['spaces'])
        validate_context(p,ts,context,package_root=SPACE)

    def test_handoff_consumes_context_and_keeps_complete_c2(self):
        p,ts,r=inputs(); context=build(p,ts,r)
        text=render(p,ts,spatial_context=context,package_root=SPACE)
        blocks=[json.loads(x) for x in re.findall(r'```json\n(.*?)\n```',text,re.S)]
        self.assertEqual([b['task'] for b in blocks],ts)
        excerpts=[b['spatial_context']['shared_space'] for b in blocks]
        self.assertEqual({e['context_digest'] for e in excerpts},{context['context_digest']})
        self.assertEqual(excerpts[0]['spaces'],excerpts[1]['spaces'])
        self.assertIn('未知，不得填0',text)
        with self.assertRaises(ValueError): render(p,ts,spatial_context=context)

    def test_optional_handoff_uses_scoped_summary_instead_of_whole_plan(self):
        p,ts,r=inputs()
        p['spaces'].append(dict(space_id='other-room',label='范围外房间',boundary=None,frame_id='scene',source_refs=[]))
        p['scope']['spaces'].append('other-room')
        p['unresolved']=[dict(issue_id='other-gap',object_id='other-room',reason='范围外问题',blocks=['space_building'],resolution='另批补资料'),
                         dict(issue_id='unlocated',object_id='unknown-object',reason='未定位问题',blocks=['installation'],resolution='先定位')]
        before=copy.deepcopy(p);packet=build(p,ts,r)
        text=render(p,ts,spatial_context=packet,package_root=SPACE)
        blocks=[json.loads(x) for x in re.findall(r'```json\n(.*?)\n```',text,re.S)]
        for block in blocks:
            context=block['spatial_context']
            self.assertEqual(context['scope']['spaces'],['room-a'])
            self.assertEqual(context['planning_issues'],[])
            self.assertEqual(context['outside_scope_issue_count'],1)
            self.assertEqual(context['unscoped_planning_issues'],p['unresolved'][1:])
        self.assertEqual(p,before)

    def test_same_version_mutated_plan_or_frame_is_stale(self):
        p,ts,r=inputs(); context=build(p,ts,r)
        for fault in ('geometry','frame','revision'):
            wrong=copy.deepcopy(p)
            if fault=='geometry': wrong['spaces'][0]['boundary'][0][0]+=.1
            elif fault=='frame': wrong['coordinate_frame']['frame_id']='other-frame'
            else: wrong['scene_revision']='other-revision'
            with self.subTest(fault=fault):
                with self.assertRaises(ValueError): validate_context(wrong,ts,context,package_root=SPACE)

    def test_task_revision_content_set_and_asset_identity_are_pinned(self):
        p,ts,r=inputs(); context=build(p,ts,r)
        for fault in ('revision','content','identity','missing','duplicate'):
            wrong=copy.deepcopy(ts)
            if fault=='revision': wrong[0]['task_revision']='t2'
            elif fault=='content': wrong[0]['label']='changed without revision'
            elif fault=='identity': wrong[0]['asset_id']='other'
            elif fault=='missing': wrong.pop()
            else: wrong.append(copy.deepcopy(wrong[0]))
            with self.subTest(fault=fault):
                with self.assertRaises(ValueError): validate_context(p,wrong,context,package_root=SPACE)

    def test_tampered_package_even_rehashed_is_not_accepted(self):
        p,ts,r=inputs(); context=build(p,ts,r)
        wrong=copy.deepcopy(context); wrong['shared']['spaces'][0]['boundary'][0][0]=88
        wrong['context_digest']=digest({k:v for k,v in wrong.items() if k!='context_digest'})
        with self.assertRaises(ValueError): validate_context(p,ts,wrong,package_root=SPACE)
        context['context_version']='2'
        with self.assertRaises(ValueError): validate_context(p,ts,context,package_root=SPACE)

    def test_partial_geometry_unknown_scale_and_missing_sources_remain_unknown(self):
        p,ts,r=inputs(); p['coordinate_frame'].update(unit='relative',scale_status='unknown')
        p['spaces'][0]['boundary']=None; p['anchors'][1]['geometry']=None
        with tempfile.TemporaryDirectory() as tmp:
            context=build(p,ts,r,Path(tmp))
        self.assertIsNone(context['shared']['spaces'][0]['boundary'])
        self.assertIsNone(next(a for a in context['shared']['anchors'] if a['anchor_id']=='floor-top')['geometry'])
        self.assertEqual(context['coordinate_frame']['unit'],'relative')
        self.assertTrue(all(x['status']=='not_read' for x in context['source_receipts']))
        self.assertEqual(context['base_evidence']['status'],'not_provided')

    def test_local_scope_excludes_other_room_but_preserves_shared_element_links_and_issues(self):
        p,ts,r=inputs()
        p['spaces'].append(dict(space_id='other-room',label='另一房间',boundary=None,frame_id='scene',source_refs=[]))
        p['scope']['spaces'].append('other-room')
        p['elements'][1]['space_refs'].append('other-room')
        p['unresolved']=[dict(issue_id='other-gap',object_id='other-room',reason='其他房间缺图',blocks=['space_building'],resolution='补该房间资料'),
                         dict(issue_id='unlocated',object_id='unlocated-item',reason='未定位问题',blocks=['installation'],resolution='先定位对象')]
        context=build(p,ts,r)
        a=task_context(context,ts[0])
        self.assertEqual([s['space_id'] for s in a['spaces']],['room-a'])
        self.assertEqual([n['space_id'] for n in a['neighbors']],['other-room'])
        self.assertEqual(a['outside_scope_issue_count'],1)
        self.assertEqual(a['unscoped_planning_issues'],p['unresolved'][1:])
        r['spaces'].append(dict(space_id='other-room',measure_refs=[]));r['task_scopes'][1]['space_refs']=['other-room'];ts[1]['installation']=[]
        context=build(p,ts,r)
        a,b=[task_context(context,t) for t in ts]
        self.assertEqual([n['space_id'] for n in a['neighbors']],['other-room'])
        self.assertEqual([n['space_id'] for n in b['neighbors']],['room-a'])
        self.assertIsNone(b['spaces'][0]['boundary'])
        self.assertEqual(b['planning_issues'],p['unresolved'][:1])

    def test_anchor_cannot_silently_expand_explicit_room_scope(self):
        p,ts,r=inputs()
        p['spaces'].append(dict(space_id='outside',label='范围外',boundary=None,frame_id='scene',source_refs=[]))
        p['anchors'][1]['owner_id']='outside'
        with self.assertRaisesRegex(ValueError,'outside explicit'): build(p,ts,r)

    def test_request_versions_duplicates_unused_spaces_and_measures_rejected(self):
        p,ts,r=inputs()
        changes=[lambda x:x.update(request_version='2'),lambda x:x['plan_ref'].update(scene_revision='old'),
                 lambda x:x['spaces'].append(copy.deepcopy(x['spaces'][0])),
                 lambda x:x['spaces'][0]['measure_refs'].append('missing'),
                 lambda x:x['task_scopes'].append(copy.deepcopy(x['task_scopes'][0])),
                 lambda x:x['task_scopes'][0].update(space_refs=['outside']),lambda x:x.update(extra='not supported')]
        for i,change in enumerate(changes):
            wrong=copy.deepcopy(r); change(wrong)
            with self.subTest(i=i):
                with self.assertRaises(ValueError): build(p,ts,wrong)

    def test_source_hash_and_unsafe_resource_paths_rejected(self):
        p,ts,r=inputs(); p['sources'][0]['sha256']='0'*64
        with self.assertRaisesRegex(ValueError,'source hash'): build(p,ts,r)
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp).resolve()
            for ref in ('../outside','C:/private','/private','nested\\file','a%20b','file?query','resource:opaque'):
                with self.subTest(ref=ref):
                    with self.assertRaises(ValueError): local_file(root,ref)

    def test_cli_exclusive_write_null_context_and_unused_flags_rejected(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp); out=root/'context.json'
            cmd=[sys.executable,'-X','utf8',str(SKILL/'scripts/build_spatial_context.py'),str(SPACE/'plan.json'),
                 '--task',str(DEMO/'consumer-a.json'),'--task',str(DEMO/'consumer-b.json'),
                 '--request',str(DEMO/'request.json'),'--package-root',str(SPACE),'--output',str(out)]
            first=subprocess.run(cmd,cwd=tmp,capture_output=True,text=True,encoding='utf-8')
            self.assertEqual(first.returncode,0,first.stderr+first.stdout)
            before=out.read_bytes()
            self.assertEqual(subprocess.run(cmd,cwd=tmp,capture_output=True).returncode,1)
            self.assertEqual(out.read_bytes(),before)
            null=root/'null.json'; null.write_text('null',encoding='utf-8')
            handoff=[sys.executable,'-X','utf8',str(SKILL/'scripts/build_handoff.py'),str(SPACE/'plan.json'),
                     '--task',str(DEMO/'consumer-a.json'),'--output',str(root/'bad.md')]
            for extra in (['--context',str(null),'--context-root',str(SPACE)],['--context-root',str(SPACE)]):
                self.assertEqual(subprocess.run(handoff+extra,cwd=tmp,capture_output=True).returncode,1)
                self.assertFalse((root/'bad.md').exists())

if __name__=='__main__': unittest.main()
