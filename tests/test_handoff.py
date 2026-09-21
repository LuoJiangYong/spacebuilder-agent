"""Test production handoff preservation and write boundaries with synthetic inputs."""
import copy
import json
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import unittest

ROOT=Path(__file__).resolve().parents[1]
SKILL=ROOT/'skills'/'spacebuilder-agent'
sys.path.insert(0,str(SKILL/'scripts'))
import build_handoff as handoff

DEMO=SKILL/'assets'/'examples'/'handoff-demo'


def inputs():
    return [json.loads((DEMO/(n+'.json')).read_text(encoding='utf-8')) for n in ('plan','cabinet','lamp')]


class Handoff(unittest.TestCase):
    def test_roundtrip_spec_and_resolved_dimensions(self):
        p,c,l=inputs(); before=copy.deepcopy([p,c,l])
        text=handoff.render(p,[l,c])
        blocks=[json.loads(x) for x in re.findall(r'```json\n(.*?)\n```',text,re.S)]
        self.assertEqual([b['task'] for b in blocks],[c,l])
        self.assertEqual(blocks[0]['spatial_context']['target_anchors'],p['anchors'])
        self.assertIn('door-width',{m['measure_id'] for m in blocks[0]['spatial_context']['measures']})
        self.assertIn('未知，不得填0',text)
        self.assertEqual([p,c,l],before)
        self.assertEqual(text,(DEMO/'handoff.md').read_text(encoding='utf-8'))

    def test_routes_and_versions(self):
        p,c,l=inputs()
        for route in ('direct_blender','external_manual','existing_asset','hybrid'):
            c['production']['route']=route
            if route=='hybrid': c['parts']=[dict(part_id='body',label='柜体',route='direct_blender')]
            with self.subTest(route=route): self.assertIn(route,handoff.render(p,[c]))
        old=handoff.digest(c); c['task_revision']='t2'
        self.assertNotEqual(old,handoff.digest(c))
        self.assertIn('t2',handoff.render(p,[c]))
        c['plan_ref']['scene_revision']='old'
        with self.assertRaises(ValueError): handoff.render(p,[c])

    def test_duplicate_and_empty_rejected(self):
        p,c,l=inputs()
        for tasks in ([],[c,c]):
            with self.assertRaises(ValueError): handoff.render(p,tasks)

    def test_corner_dependency_closure(self):
        p,c,l=inputs()
        plane=dict(owner_id='room-a',kind='plane',frame_id='scene',geometry=dict(type='plane',point=[0,0,0],normal=[1,0,0]),measure_refs=[],source_refs=['design'])
        p['anchors'] += [{**plane,'anchor_id':'wall-a'},{**plane,'anchor_id':'wall-b'},dict(anchor_id='corner',owner_id='room-a',kind='corner',frame_id='scene',geometry=dict(type='corner',point=[0,0,0],plane_refs=['wall-a','wall-b']),measure_refs=[],source_refs=[])]
        c['installation'][0]['target_anchor']='corner'
        context=handoff.context_for(p,c)
        self.assertEqual({a['anchor_id'] for a in context['target_anchors']},{'corner','wall-a','wall-b'})

    def test_generation_pending_is_not_ready(self):
        p,c,l=inputs()
        c['reference_generation'].update(choice='on',effective_choice='on',execution='user_handoff',requested_views=['front'],status='waiting_user')
        self.assertIn('先完成参考资料确认',handoff.render(p,[c]))

    def test_cli_no_overwrite_and_invalid_no_output(self):
        with tempfile.TemporaryDirectory() as tmp:
            out=Path(tmp)/'handoff.md'
            cmd=[sys.executable,'-X','utf8',str(SKILL/'scripts'/'build_handoff.py'),str(DEMO/'plan.json'),'--task',str(DEMO/'cabinet.json'),'--output',str(out)]
            result=subprocess.run(cmd,cwd=tmp,capture_output=True,text=True,encoding="utf-8")
            self.assertEqual(result.returncode,0,result.stderr)
            before=out.read_bytes()
            self.assertEqual(subprocess.run(cmd,cwd=tmp,capture_output=True).returncode,1)
            self.assertEqual(out.read_bytes(),before)
            bad=Path(tmp)/'bad.json'; bad.write_text('{}',encoding='utf-8'); new=Path(tmp)/'new.md'
            cmd[6]=str(bad); cmd[-1]=str(new)
            self.assertEqual(subprocess.run(cmd,cwd=tmp,capture_output=True).returncode,1)
            self.assertFalse(new.exists())


if __name__=='__main__': unittest.main()
