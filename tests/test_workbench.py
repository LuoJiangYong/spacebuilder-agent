"""Read-only workbench behavior: provenance, explicit scope, drift, restart and HTTP bounds."""
import copy
import hashlib
from http.client import HTTPConnection
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import threading
import unittest

ROOT = Path(__file__).resolve().parents[1]
SKILL = ROOT / 'skills/spacebuilder-agent'
sys.path.insert(0, str(SKILL / 'scripts'))
from workbench import build, build_snapshot, changed, digest, encoded, health, html, load_snapshot, make_server
from validate_contracts import validate


class Workbench(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name) / 'project'
        shutil.copytree(SKILL / 'assets/examples', self.root)
        self.project = self.root / 'workbench-demo/project.json'
        self.output = Path(self.temp.name) / 'snapshot'

    def write(self, ref, value):
        (self.root / ref).write_bytes(encoded(value))

    def json(self, ref):
        return json.loads((self.root / ref).read_text(encoding='utf-8'))

    def create(self):
        return build(self.project, self.root, self.output)

    def edit_project(self, fn):
        project = self.json('workbench-demo/project.json')
        fn(project)
        self.write('workbench-demo/project.json', project)

    def test_two_tasks_reopen_without_cache_or_source_mutation(self):
        before = {p.relative_to(self.root):p.read_bytes() for p in self.root.rglob('*') if p.is_file()}
        snapshot = self.create()
        reopened = load_snapshot(self.output)
        self.assertEqual(snapshot, reopened)
        self.assertEqual(2, len(reopened['tasks']))
        self.assertTrue(all(t['state'] == 'readable' for t in reopened['tasks']))
        self.assertEqual(before, {p.relative_to(self.root):p.read_bytes() for p in self.root.rglob('*') if p.is_file()})
        self.assertEqual({'snapshot.json', 'index.html'}, {p.name for p in self.output.iterdir()})

    def test_reopen_summary_uses_the_actual_install_and_preserves_exit_codes(self):
        snap = self.create()
        script = SKILL/'scripts/workbench.py'
        def check():
            result = subprocess.run([sys.executable,'-B','-X','utf8',str(script),'check',str(self.output),
                                     '--summary','--project-root',str(self.root)],capture_output=True,cwd=self.root)
            return result.returncode, json.loads(result.stdout)
        code, ok = check()
        self.assertEqual((code, ok['kind'], ok['differences']), (0, 'tasks', 0))
        self.assertEqual(ok['snapshot_sha256'], snap['snapshot_sha256'])
        self.assertEqual(ok['script_sha256'], hashlib.sha256(script.read_bytes()).hexdigest())
        self.assertEqual(ok['entry_sha256'], hashlib.sha256((SKILL/'SKILL.md').read_bytes()).hexdigest())
        self.assertEqual(Path(ok['script']), script)
        self.assertEqual(len(ok['tasks']), 2)
        self.project.write_bytes(b'changed')
        code, changed_source = check()
        self.assertEqual((code, changed_source['differences']), (1, 1))
        self.assertEqual(changed_source['first_differences'][0]['status'], 'changed')
        self.assertEqual(load_snapshot(self.output), snap)

    def test_whole_summary_limits_examples_but_counts_all_changes(self):
        from workbench import check_summary
        files = {str(i):dict(status='missing') for i in range(8)}
        snapshot = dict(review_version=1, snapshot_sha256='f'*64, watch=dict.fromkeys(files,'a'*64),
                        data=dict(rows=[{},{}],calibration={},library={}))
        result = check_summary(snapshot,dict(files=files,checked_at='time'))
        self.assertEqual(result['sections'], ['calibration','library'])
        self.assertEqual((result['instances'],result['differences'],len(result['first_differences'])),(2,8,5))

    def test_repeated_instances_preserve_distinct_ids_and_transforms(self):
        task = self.create()['tasks'][0]
        a,b = [i['instance'] for i in task['instances']]
        self.assertEqual(a['asset_ref'], b['asset_ref'])
        self.assertNotEqual(a['instance_id'], b['instance_id'])
        self.assertNotEqual(a['placement'], b['placement'])
        self.assertEqual('not_read', task['assets'][0]['files'][0]['status'])
        self.assertEqual('pending', task['assets'][0]['assembly']['user_review']['status'])

    def test_unknown_dimensions_and_provenance_unchanged(self):
        snapshot = self.create()
        photo = snapshot['tasks'][1]
        self.assertIsNone(photo['plan']['spaces'][0]['boundary'])
        self.assertIsNone(photo['plan']['measures'][0]['value'])
        self.assertEqual('unknown', photo['plan']['measures'][0]['basis'])
        self.assertEqual(self.json('space-base-demo/plan.json')['measures'], snapshot['tasks'][0]['plan']['measures'])
        self.assertIsNone(photo['base'])

    def test_missing_and_corrupt_plan_block_only_affected_task(self):
        for corruption in (None, b'{broken JSON'):
            target = self.root / 'workbench-demo/photo-plan.json'
            if corruption is None:
                target.unlink()
            else:
                target.write_bytes(corruption)
            snapshot = build_snapshot(self.project, self.root)
            self.assertEqual('readable', snapshot['tasks'][0]['state'])
            self.assertEqual('blocked', snapshot['tasks'][1]['state'])
            self.assertIsNone(snapshot['tasks'][1]['plan'])

    def test_stale_c2_and_receipt_do_not_publish_instances(self):
        for ref, change in (
            ('spatial-context-demo/consumer-a.json', lambda t:t['plan_ref'].update(scene_revision='old')),
            ('workbench-demo/assembly.json', lambda a:a['task_ref'].update(task_revision='old'))
        ):
            with self.subTest(ref=ref):
                original = (self.root/ref).read_bytes()
                value = self.json(ref); change(value); self.write(ref, value)
                task = build_snapshot(self.project,self.root)['tasks'][0]
                self.assertEqual('needs_review', task['state'])
                self.assertEqual([], task['instances'])
                self.assertTrue(task['errors'])
                (self.root/ref).write_bytes(original)

    def test_duplicate_instance_ids_across_receipts_rejected(self):
        task=self.json('spatial-context-demo/consumer-a.json');task['task_id']='second-task'
        assembly=self.json('workbench-demo/assembly.json');assembly['task_ref']['task_id']='second-task';assembly['receipt_id']='second-receipt'
        self.write('workbench-demo/second-task.json',task);self.write('workbench-demo/second-assembly.json',assembly)
        self.edit_project(lambda p:p['tasks'][0]['assets'].append(dict(task='workbench-demo/second-task.json',assembly='workbench-demo/second-assembly.json')))
        task=build_snapshot(self.project,self.root)['tasks'][0]
        self.assertEqual('needs_review',task['state'])
        self.assertEqual(2,len(task['instances']))
        self.assertTrue(any('Duplicate instance_id' in e for e in task['errors']))

    def test_duplicate_task_ids_not_silently_collapsed(self):
        self.edit_project(lambda p:p['tasks'].append(copy.deepcopy(p['tasks'][0])))
        with self.assertRaises(ValueError):self.create()
        self.assertFalse(self.output.exists())

    def test_duplicate_receipt_ids_do_not_select_wrong_asset(self):
        task=self.json('spatial-context-demo/consumer-a.json');task['task_id']='second-task'
        assembly=self.json('workbench-demo/assembly.json');assembly['task_ref']['task_id']='second-task'
        for instance in assembly['instances']:instance['instance_id'] += '-second'
        self.write('workbench-demo/second-task.json',task);self.write('workbench-demo/second-assembly.json',assembly)
        self.edit_project(lambda p:p['tasks'][0]['assets'].append(dict(task='workbench-demo/second-task.json',assembly='workbench-demo/second-assembly.json')))
        task=build_snapshot(self.project,self.root)['tasks'][0]
        self.assertEqual(2,len(task['instances']))
        self.assertTrue(any('Duplicate receipt_id' in e for e in task['errors']))

    def test_duplicate_json_keys_and_nonfinite_geometry_refused(self):
        path=self.root/'workbench-demo/photo-plan.json'
        original=path.read_bytes()
        path.write_text('{"scene_id":"a","scene_id":"b"}',encoding='utf-8')
        self.assertEqual('blocked',build_snapshot(self.project,self.root)['tasks'][1]['state'])
        path.write_bytes(original.replace(b'"value": null',b'"value": NaN'))
        self.assertEqual('blocked',build_snapshot(self.project,self.root)['tasks'][1]['state'])

    def test_raster_preview_only_for_recognized_local_bytes(self):
        import base64
        png=base64.b64decode('iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mP8/x8AAwMCAO+aA0cAAAAASUVORK5CYII=')
        (self.root/'pixel.png').write_bytes(png)
        (self.root/'fake.png').write_text('<script>attack()</script>',encoding='utf-8')
        plan=self.json('workbench-demo/photo-plan.json')
        plan['sources'] += [dict(source_id='pixel',kind='image',local_ref='pixel.png'),dict(source_id='fake',kind='image',local_ref='fake.png')]
        self.write('workbench-demo/photo-plan.json',plan)
        task=build_snapshot(self.project,self.root)['tasks'][1]
        previews={s['source_id']:s['file'].get('preview') for s in task['sources']}
        self.assertTrue(previews['pixel'].startswith('data:image/png;base64,'))
        self.assertIsNone(previews['fake'])

    def test_explicit_room_scope_never_adds_other_rooms(self):
        self.edit_project(lambda p:p['tasks'][0].update(space_ids=[]))
        task=build_snapshot(self.project,self.root)['tasks'][0]
        self.assertEqual([],task['instances'])
        self.assertEqual([],task['space_ids'])
        self.edit_project(lambda p:p['tasks'][0].update(space_ids=['missing-room']))
        self.assertEqual('blocked',build_snapshot(self.project,self.root)['tasks'][0]['state'])

    def test_hash_conflict_missing_and_resource_not_upgraded(self):
        plan=self.json('workbench-demo/photo-plan.json')
        plan['sources'] += [dict(source_id='absent',kind='image',local_ref='absent.png'),
                            dict(source_id='opaque',kind='image',local_ref='resource:photo'),
                            dict(source_id='different',kind='dimension_document',local_ref='space-base-demo/design-spec.md',sha256='0'*64)]
        self.write('workbench-demo/photo-plan.json',plan)
        task=build_snapshot(self.project,self.root)['tasks'][1]
        statuses={s['source_id']:s['file']['status'] for s in task['sources']}
        self.assertEqual({'photo-note':'statement','absent':'missing','opaque':'not_read','different':'hash_mismatch'},statuses)
        self.assertEqual('needs_review',task['state'])
        self.assertNotIn('resource:photo',task['input_refs'])

    def test_path_escape_cannot_read_source_or_plan(self):
        secret=Path(self.temp.name)/'secret.txt'; secret.write_text('PRIVATE',encoding='utf-8')
        for ref in ('../secret.txt','/secret.txt','C:/secret.txt','a\\secret.txt','secret.txt?query'):
            with self.subTest(ref=ref):
                self.edit_project(lambda p:p['tasks'][1].update(plan=ref))
                snapshot=build_snapshot(self.project,self.root)
                self.assertEqual('blocked',snapshot['tasks'][1]['state'])
                self.assertNotIn('PRIVATE',html(snapshot))

    def test_symlink_outside_root_not_read(self):
        secret=Path(self.temp.name)/'secret.txt'; secret.write_text('PRIVATE',encoding='utf-8')
        link=self.root/'secret.json'
        try: link.symlink_to(secret)
        except OSError: self.skipTest('Symlink creation unavailable on this host')
        self.edit_project(lambda p:p['tasks'][1].update(plan='secret.json'))
        snapshot=build_snapshot(self.project,self.root)
        self.assertEqual('blocked',snapshot['tasks'][1]['state'])
        self.assertNotIn('PRIVATE',html(snapshot))

    def test_drift_detects_changed_missing_and_late_file(self):
        plan=self.json('workbench-demo/photo-plan.json')
        plan['sources'].append(dict(source_id='late',kind='image',local_ref='late.png'))
        self.write('workbench-demo/photo-plan.json',plan)
        snapshot=self.create()
        self.assertEqual([],changed(snapshot,health(snapshot,self.root)))
        (self.root/'late.png').write_bytes(b'later file')
        (self.root/'spatial-context-demo/consumer-a.json').unlink()
        (self.root/'space-base-demo/design-spec.md').write_text('changed',encoding='utf-8')
        result=health(snapshot,self.root)['files']
        self.assertEqual('appeared',result['late.png']['status'])
        self.assertEqual('missing',result['spatial-context-demo/consumer-a.json']['status'])
        self.assertEqual('changed',result['space-base-demo/design-spec.md']['status'])
        self.assertEqual(snapshot,load_snapshot(self.output))

    def test_invalid_manifest_does_not_write_output(self):
        self.edit_project(lambda p:p.update(workbench_version='2'))
        with self.assertRaises(ValueError):self.create()
        self.assertFalse(self.output.exists())
        self.edit_project(lambda p:p.update(workbench_version='1',default_task='not-a-task'))
        with self.assertRaises(ValueError):self.create()

    def test_overwrite_and_snapshot_tamper_refused(self):
        self.create(); original=(self.output/'snapshot.json').read_bytes()
        with self.assertRaises(ValueError):self.create()
        self.assertEqual(original,(self.output/'snapshot.json').read_bytes())
        snapshot=json.loads(original);snapshot['tasks'][0]['label']='tampered'
        (self.output/'snapshot.json').write_bytes(encoded(snapshot))
        with self.assertRaises(ValueError):load_snapshot(self.output)

    def test_html_escapes_data_instead_of_executing_labels(self):
        attack='</script><script>window.injected=true</script><!-- WORKBENCH_POLICY -->'
        self.edit_project(lambda p:p.update(label=attack))
        snapshot=self.create(); page=(self.output/'index.html').read_text(encoding='utf-8')
        self.assertNotIn(attack,page)
        self.assertIn('\\u003c/script\\u003e',page)
        self.assertIn("default-src 'none'",page)
        self.assertIn("script-src 'sha256-",page)
        self.assertEqual(attack,snapshot['label'])

    def test_base_requires_matching_report_plan_and_actual_bytes(self):
        plan=self.root/'space-base-demo/plan.json'
        model=self.root/'room.blend';model.write_bytes(b'synthetic byte binding only; not a valid blend')
        c1=self.json('space-base-demo/plan.json')
        report=dict(build_report_version='1',saved_and_reopened=True,manifest=dict(build_manifest_version='1',coordinate_frame=c1['coordinate_frame'],plan_ref={k:c1[k] for k in ('project_id','scene_id','scene_revision')},unbuilt_elements=['ceiling']),embedded_snapshot_sha256={'Spacebuilder_Plan.json':digest(c1)},input_file_sha256=dict(plan=hashlib.sha256(plan.read_bytes()).hexdigest()),output_sha256=hashlib.sha256(model.read_bytes()).hexdigest())
        self.write('base-report.json',report)
        self.edit_project(lambda p:p['tasks'][0].update(base=dict(model='room.blend',report='base-report.json')))
        snapshot=build_snapshot(self.project,self.root)
        self.assertEqual('file_report_linked',snapshot['tasks'][0]['base']['status'])
        self.assertNotIn('passed',snapshot['tasks'][0]['base'].values())
        report['manifest']['plan_ref']['scene_revision']='old';self.write('base-report.json',report)
        task=build_snapshot(self.project,self.root)['tasks'][0]
        self.assertIsNone(task['base']);self.assertEqual('needs_review',task['state'])

    def test_malformed_base_report_is_local_failure(self):
        self.write('base-report.json',[]);(self.root/'room.blend').write_bytes(b'not-a-model')
        self.edit_project(lambda p:p['tasks'][0].update(base=dict(model='room.blend',report='base-report.json')))
        snapshot=build_snapshot(self.project,self.root)
        self.assertEqual('needs_review',snapshot['tasks'][0]['state'])
        self.assertIn('Malformed base report',';'.join(snapshot['tasks'][0]['errors']))
        self.assertEqual('readable',snapshot['tasks'][1]['state'])

    def test_http_read_only_host_origin_token_and_restart(self):
        self.create()
        for _ in range(2):
            server=make_server(self.output,self.root)
            thread=threading.Thread(target=server.serve_forever,daemon=True);thread.start()
            try:
                path='/' + server.workbench_url.split('/')[-2] + '/'
                client=HTTPConnection('127.0.0.1',server.server_port)
                for method,url,headers,expected in (
                    ('GET',path,{},200),('GET',path+'health',{},200),
                    ('GET','/snapshot.json',{},404),('GET',path+'../../secret.txt',{},404),
                    ('POST',path,{},405),('PUT',path,{},405),
                    ('GET',path,{'Host':'evil.example'},403),
                    ('GET',path+'health',{'Origin':'https://evil.example'},403),
                    ('GET',path,{'Sec-Fetch-Site':'cross-site'},403)
                ):
                    client.request(method,url,headers=headers);response=client.getresponse();body=response.read()
                    self.assertEqual(expected,response.status)
                    if expected==200:self.assertEqual('no-store',response.getheader('Cache-Control'))
                    if url.endswith('health') and expected==200:self.assertTrue(all(v['status']=='unchanged' for v in json.loads(body)['files'].values()))
                client.close()
            finally:
                server.shutdown();server.server_close();thread.join()

    def test_cli_build_check_and_refusal_are_reviewable(self):
        cmd=[sys.executable,'-B',str(SKILL/'scripts/workbench.py')]
        create=subprocess.run(cmd+['build',str(self.project),'--project-root',str(self.root),'--output',str(self.output)],capture_output=True,text=True)
        self.assertEqual(0,create.returncode,create.stderr)
        check=cmd+['check',str(self.output),'--project-root',str(self.root)]
        self.assertEqual(0,subprocess.run(check,capture_output=True).returncode)
        (self.root/'space-base-demo/design-spec.md').write_text('changed',encoding='utf-8')
        self.assertEqual(1,subprocess.run(check,capture_output=True).returncode)
        self.assertEqual(1,subprocess.run(cmd+['build',str(self.project),'--project-root',str(self.root),'--output',str(self.output)],capture_output=True).returncode)


if __name__ == '__main__':
    unittest.main()
