"""Reference preparation and declared consistency gates, using synthetic data only."""
import copy
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

ROOT=Path(__file__).resolve().parents[1]
SKILL=ROOT/'skills'/'spacebuilder-agent'
sys.path.insert(0,str(SKILL/'scripts'))
import prepare_references as prep
from validate_contracts import validate


def inputs():
    root=SKILL/'assets'/'examples'/'handoff-demo'
    return [json.loads((root/(n+'.json')).read_text(encoding='utf-8')) for n in ('plan','cabinet')]


def enabled():
    p,t=inputs()
    t['reference_generation'].update(choice='on',effective_choice='on',requested_views=['front','side','top'],execution='user_handoff',status='planned')
    return p,t


def returned():
    p,t=enabled()
    for view in t['reference_generation']['requested_views']:
        p['sources'].append(dict(source_id=view,kind='generated_reference',local_ref=f'references/{view}.png'))
        t['references'].append(dict(reference_id=view,source_ref=view,view=view,design_revision='d1',origin='generated',status='checked'))
    t['reference_generation']['status']='checked'
    return p,t


class References(unittest.TestCase):
    def test_off_and_undecided_no_generation_instructions(self):
        for choice in ('off','undecided'):
            p,t=inputs(); t['reference_generation'].update(choice=choice,effective_choice=choice)
            before=copy.deepcopy([p,t]); result=prep.render(p,t)
            self.assertNotIn('## front',result)
            self.assertEqual([p,t],before)

    def test_enabled_views_share_exact_context(self):
        p,t=enabled(); text=prep.render(p,t)
        payload=json.loads(text.split('```json\n')[1].split('\n```')[0])
        self.assertEqual(payload['task'],t)
        self.assertEqual(payload['spatial_context']['target_anchors'],p['anchors'])
        for view in ('front','side','top'): self.assertIn('## '+view,text)
        self.assertNotIn('## back',text)

    def test_checked_complete_and_missing_view(self):
        p,t=returned(); self.assertEqual(validate(p,t),[])
        t['references'].pop()
        self.assertTrue(validate(p,t))

    def test_conflict_file_and_version_rejections(self):
        for mutation in ('conflict','file','version','duplicate'):
            p,t=returned()
            if mutation=='conflict': t['references'][-1]['status']='needs_revision'
            if mutation=='file': p['sources'][-1].pop('local_ref'); p['sources'][-1]['description']='no image'
            if mutation=='version': t['references'][-1]['design_revision']='old'
            if mutation=='duplicate': t['reference_generation']['requested_views'].append('front')
            with self.subTest(case=mutation): self.assertTrue(validate(p,t))

    def test_failure_and_partial_return_do_not_mean_checked(self):
        p,t=enabled()
        t['unresolved'].append(dict(issue_id='generation-error',object_id='cabinet',reason='synthetic tool failure',blocks=['reference_generation'],resolution='user handoff'))
        t['reference_generation']['status']='waiting_user'
        self.assertEqual(validate(p,t),[])
        p,t=returned(); t['references'].pop(); t['reference_generation']['status']='generated'
        self.assertEqual(validate(p,t),[])

    def test_cli_writes_without_overwriting(self):
        p,t=enabled()
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp); pp=root/'plan.json'; tp=root/'task.json'; out=root/'request.md'
            pp.write_text(json.dumps(p),encoding='utf-8'); tp.write_text(json.dumps(t),encoding='utf-8')
            cmd=[sys.executable,'-X','utf8',str(SKILL/'scripts'/'prepare_references.py'),str(pp),'--task',str(tp),'--output',str(out)]
            result=subprocess.run(cmd,cwd=tmp,capture_output=True,text=True,encoding="utf-8")
            self.assertEqual(result.returncode,0,result.stderr)
            self.assertFalse(json.loads(result.stdout)['generated_images'])
            before=out.read_bytes()
            self.assertEqual(subprocess.run(cmd,cwd=tmp,capture_output=True).returncode,1)
            self.assertEqual(out.read_bytes(),before)


if __name__=='__main__': unittest.main()
