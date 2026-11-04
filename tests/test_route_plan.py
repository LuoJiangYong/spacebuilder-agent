"""Route preparation behavior, source/version guards and bounded persistence; no model execution."""
import copy
from concurrent.futures import ThreadPoolExecutor
from http.client import HTTPConnection
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import threading
import unittest
from unittest.mock import patch

ROOT=Path(__file__).resolve().parents[1]
SKILL=ROOT/'skills/spacebuilder-agent'
sys.path.insert(0,str(SKILL/'scripts'))
from route_plan import RouteConflict, RouteStore, context, digest, encoded, initial, locks, publish, resolve
from workbench import build, build_snapshot, load_snapshot, make_server


class Routes(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();self.addCleanup(self.temp.cleanup)
        self.root=Path(self.temp.name)/'project';shutil.copytree(SKILL/'assets/examples',self.root)
        self.project=self.root/'routes-demo/project.json'
        self.snapshot=build_snapshot(self.project,self.root)
        self.store_dir=Path(self.temp.name)/'route-records'
        self.store=RouteStore(self.snapshot,self.root,self.store_dir)
        self.task='routes-main'
        self.ctx=context(self.snapshot,self.task)

    def start(self):return copy.deepcopy(self.store.state(self.task)['draft'])
    def by(self,state):return {(r['batch_id'],r['asset_id']):r for r in state['rows']}

    def test_initial_view_does_not_create_store_or_fabricate_reference_route(self):
        s=self.store.state(self.task)
        self.assertFalse(self.store_dir.exists());self.assertEqual(0,s['revision'])
        self.assertEqual([],self.by(s)[('routes-main','context-a')]['effective']['reference_modes'])
        self.assertEqual('仅准备交接，未执行生产',s['rows'][0]['capability'])

    def test_project_batch_asset_priority_and_original_values_unchanged(self):
        before=copy.deepcopy(self.snapshot);d=self.start()
        d['project_defaults']=dict(production_route='external_manual',image_generation='on',reference_modes=['blueprint'])
        d['batches'][self.task]['batch_defaults']=dict(production_route='existing_asset')
        d['batches'][self.task]['asset_overrides']['context-a-task']=dict(production_route='direct_blender',image_generation='undecided')
        result=self.by(self.store.preview(self.task,d))
        self.assertEqual('direct_blender',result[('routes-main','context-a')]['effective']['production_route'])
        self.assertEqual('asset',result[('routes-main','context-a')]['origins']['production_route'])
        self.assertEqual('existing_asset',result[('routes-main','context-b')]['effective']['production_route'])
        self.assertEqual('external_manual',result[('routes-next','next-sample')]['effective']['production_route'])
        self.assertEqual('undecided',result[('routes-main','context-a')]['effective']['image_generation'])
        self.assertEqual(before,self.snapshot)

    def test_change_defaults_preserves_overrides_and_completed_all_fields(self):
        d=self.start();d['batches'][self.task]['asset_overrides']['context-a-task']=dict(production_route='external_manual')
        d['batches'][self.task]['batch_defaults']=dict(production_route='direct_blender',reference_modes=['blueprint','multiview'],image_generation='on')
        rows=self.by(self.store.preview(self.task,d))
        self.assertEqual('external_manual',rows[('routes-main','context-a')]['effective']['production_route'])
        protected=rows[('routes-main','protected-sample')]
        self.assertEqual(protected['original'],protected['effective'])
        self.assertEqual({'reference_modes','image_generation','production_route'},set(protected['locked']))

    def test_protected_asset_explicit_override_rejected_without_files(self):
        d=self.start();d['batches'][self.task]['asset_overrides']['protected-sample-task']=dict(production_route='external_manual')
        with self.assertRaises(ValueError):self.store.save(self.task,d,None)
        self.assertFalse(self.store_dir.exists())

    def test_restore_inheritance_clears_override_without_adding_group_layer(self):
        d=self.start();d['project_defaults']=dict(production_route='external_manual')
        d['batches'][self.task]['batch_defaults']=dict(production_route='direct_blender')
        d['batches'][self.task]['asset_overrides']['context-a-task']=dict(production_route='existing_asset')
        old=self.store.save(self.task,d,None)
        del d['batches'][self.task]['asset_overrides']['context-a-task']
        preview=self.store.preview(self.task,d);row=self.by(preview)[('routes-main','context-a')]
        self.assertEqual('batch',row['origins']['production_route']);self.assertEqual('direct_blender',row['effective']['production_route'])
        self.assertTrue(preview['differences'])

    def test_unknown_service_and_mixed_route_remain_preparation_only(self):
        d=self.start();d['project_defaults']=dict(production_route='auto_service',reference_modes=['reuse_only'],image_generation='on')
        preview=self.store.preview(self.task,d);row=self.by(preview)[('routes-main','context-a')]
        self.assertEqual('auto_service',row['effective']['production_route'])
        self.assertIn('待接入',row['capability']);self.assertTrue(any('冲突' in x for x in row['issues']))
        d['project_defaults']['production_route']='hybrid';row=self.by(self.store.preview(self.task,d))[('routes-main','context-a')]
        self.assertTrue(any('部件分工' in x for x in row['issues']))
        self.assertFalse(self.store_dir.exists())

    def test_saved_draft_reopens_without_browser_cache_and_no_source_writes(self):
        before={p.relative_to(self.root):p.read_bytes() for p in self.root.rglob('*') if p.is_file()}
        d=self.start();d['batches'][self.task]['batch_defaults']=dict(reference_modes=['blueprint'],image_generation='off')
        result=self.store.save(self.task,d,None)
        reopened=RouteStore(self.snapshot,self.root,self.store_dir).state(self.task)
        self.assertEqual(result['draft'],reopened['draft']);self.assertEqual(1,reopened['revision'])
        self.assertEqual(before,{p.relative_to(self.root):p.read_bytes() for p in self.root.rglob('*') if p.is_file()})
        self.assertEqual(1,len(list(self.store_dir.rglob('r*.json'))))

    def test_unchanged_source_rebuild_keeps_source_key_and_saved_draft(self):
        d=self.start();saved=self.store.save(self.task,d,None)
        rebuilt=build_snapshot(self.project,self.root)
        self.assertNotEqual(self.snapshot['snapshot_sha256'],rebuilt['snapshot_sha256'])
        self.assertEqual(self.ctx['source_key'],context(rebuilt,self.task)['source_key'])
        self.assertEqual(saved['draft'],RouteStore(rebuilt,self.root,self.store_dir).state(self.task)['draft'])

    def test_project_default_shared_and_independent_projects_isolated(self):
        d=self.start();d['project_defaults']=dict(production_route='existing_asset')
        saved=self.store.save(self.task,d,None)
        other=self.store.state('routes-next')
        self.assertEqual(saved['revision_sha256'],other['revision_sha256'])
        self.assertEqual('existing_asset',self.by(other)[('routes-next','next-sample')]['effective']['production_route'])
        photo=self.store.state('routes-photo')
        self.assertEqual(0,photo['revision']);self.assertEqual({},photo['draft']['project_defaults'])

    def test_replay_same_content_has_no_new_revision_and_stale_changed_save_refused(self):
        d=self.start();d['project_defaults']=dict(image_generation='off')
        first=self.store.save(self.task,d,None)
        contents={p:p.read_bytes() for p in self.store_dir.rglob('*') if p.is_file()}
        replay=self.store.save(self.task,d,None);self.assertTrue(replay['already_saved']);self.assertEqual(first['revision_sha256'],replay['revision_sha256'])
        d['project_defaults']['image_generation']='undecided'
        with self.assertRaises(RouteConflict):self.store.save(self.task,d,None)
        self.assertEqual(contents,{p:p.read_bytes() for p in self.store_dir.rglob('*') if p.is_file()})

    def test_concurrent_saves_do_not_overwrite_or_return_partial_json(self):
        drafts=[self.start(),self.start()]
        drafts[0]['project_defaults']=dict(image_generation='on');drafts[1]['project_defaults']=dict(image_generation='off')
        def save(d):
            try:return self.store.save(self.task,d,None)
            except RouteConflict:return None
        with ThreadPoolExecutor(max_workers=2) as pool:results=list(pool.map(save,drafts))
        self.assertEqual(1,sum(r is not None for r in results));self.assertEqual(1,self.store.state(self.task)['revision'])

    def test_replay_receipt_matches_request_when_another_client_saves_during_response(self):
        draft=self.start();first=self.store.save(self.task,draft,None)
        newer=copy.deepcopy(draft);newer['project_defaults']=dict(image_generation='on')
        other=RouteStore(self.snapshot,self.root,self.store_dir)
        original_check=self.store.check_sources
        def concurrent_save(ctx,task_ids):
            original_check(ctx,task_ids)
            other.save(self.task,newer,first['revision_sha256'])
        with patch.object(self.store,'check_sources',side_effect=concurrent_save):
            receipt=self.store.save(self.task,draft,None)
        self.assertTrue(receipt['already_saved'])
        self.assertEqual(first['revision_sha256'],receipt['revision_sha256'])
        self.assertEqual(draft,receipt['draft'])
        self.assertEqual(newer,other.state(self.task)['draft'])
        self.assertEqual(2,other.state(self.task)['revision'])

    def test_source_drift_blocks_affected_save_and_export_preserves_previous(self):
        d=self.start();saved=self.store.save(self.task,d,None);receipt=self.store.export(self.task,saved['revision_sha256'])
        old=Path(receipt['file']).read_bytes()
        changed=self.root/'spatial-context-demo/consumer-a.json';changed.write_bytes(changed.read_bytes()+b' ')
        d['batches'][self.task]['batch_defaults']=dict(image_generation='on')
        with self.assertRaises(RouteConflict):self.store.save(self.task,d,saved['revision_sha256'])
        with self.assertRaises(RouteConflict):self.store.export(self.task,saved['revision_sha256'])
        self.assertEqual(old,Path(receipt['file']).read_bytes());self.assertEqual(1,self.store.state(self.task)['revision'])

    def test_other_batch_drift_does_not_block_independent_batch_only_change(self):
        d=self.start();saved=self.store.save(self.task,d,None)
        changed=self.root/'spatial-context-demo/consumer-a.json';changed.write_bytes(changed.read_bytes()+b' ')
        d['batches']['routes-next']['batch_defaults']=dict(image_generation='off')
        saved=self.store.save('routes-next',d,saved['revision_sha256']);self.assertEqual(2,saved['revision'])
        d['project_defaults']=dict(production_route='existing_asset')
        with self.assertRaises(RouteConflict):self.store.save('routes-next',d,saved['revision_sha256'])

    def test_new_source_binding_never_silently_adopts_old_draft(self):
        saved=self.store.save(self.task,self.start(),None)
        p=self.root/'spatial-context-demo/consumer-a.json';p.write_bytes(p.read_bytes()+b' ')
        rebuilt=build_snapshot(self.project,self.root)
        with self.assertRaises(RouteConflict):RouteStore(rebuilt,self.root,self.store_dir).state(self.task)

    def test_schema_unknown_versions_fields_ids_and_combo_rejected(self):
        changes=[lambda d:d.update(route_plan_version='2'),lambda d:d.update(execute=True),
                 lambda d:d['batches'][self.task]['asset_overrides'].update(unknown=dict(image_generation='on')),
                 lambda d:d['project_defaults'].update(reference_modes=['reuse_only','blueprint'])]
        for change in changes:
            d=self.start();change(d)
            with self.assertRaises(ValueError):self.store.save(self.task,d,None)
        self.assertFalse(self.store_dir.exists())

    def test_export_contains_only_selected_preparation_and_preserves_unknowns(self):
        d=self.start();d['batches'][self.task]['included_tasks']=['context-a-task']
        d['batches'][self.task]['batch_defaults']=dict(reference_modes=['blueprint','multiview'],production_route='auto_service')
        saved=self.store.save(self.task,d,None);r=self.store.export(self.task,saved['revision_sha256'])
        self.assertIn('仅准备交接',r['text']);self.assertIn('待接入',r['text']);self.assertIn('未调用生图',r['text'])
        self.assertNotIn('context-b-task',r['text']);self.assertIn('target_dimensions',r['text'])
        self.assertEqual(r['text'],Path(r['file']).read_text(encoding='utf-8'))
        self.assertEqual(r['sha256'],self.store.export(self.task,saved['revision_sha256'])['sha256'])
        Path(r['file']).write_text('manual edit',encoding='utf-8')
        with self.assertRaises(ValueError):self.store.export(self.task,saved['revision_sha256'])
        self.assertEqual('manual edit',Path(r['file']).read_text(encoding='utf-8'))

    def test_export_empty_selection_unsaved_and_stale_revision_refused(self):
        with self.assertRaises(ValueError):self.store.export(self.task,None)
        d=self.start();d['batches'][self.task]['included_tasks']=[];saved=self.store.save(self.task,d,None)
        with self.assertRaises(ValueError):self.store.export(self.task,saved['revision_sha256'])
        with self.assertRaises(RouteConflict):self.store.export(self.task,'0'*64)

    def test_tamper_and_write_inside_evidence_directory_refused(self):
        self.store.save(self.task,self.start(),None)
        file=next(self.store_dir.rglob('r*.json'));record=json.loads(file.read_text(encoding='utf-8'));record['draft']['project_defaults']=dict(image_generation='on');file.write_bytes(encoded(record))
        with self.assertRaises(ValueError):self.store.state(self.task)
        with self.assertRaises(ValueError):RouteStore(self.snapshot,self.root,self.root/'space-base-demo')

    def test_publish_complete_bytes_never_overwrites_existing_or_leaves_temp(self):
        path=Path(self.temp.name)/'records/one.json';publish(path,b'original')
        with self.assertRaises(FileExistsError):publish(path,b'changed')
        self.assertEqual(b'original',path.read_bytes());self.assertEqual([],list(path.parent.glob('.tmp-*')))

    def test_publication_failure_preserves_previous_version_and_can_retry(self):
        d=self.start();saved=self.store.save(self.task,d,None)
        d['project_defaults']=dict(image_generation='off')
        with patch('route_plan.os.link',side_effect=OSError('injected publication failure')):
            with self.assertRaises(OSError):self.store.save(self.task,d,saved['revision_sha256'])
        self.assertEqual(1,self.store.state(self.task)['revision']);self.assertEqual([],list(self.store_dir.rglob('.tmp-*')))
        self.assertEqual(2,self.store.save(self.task,d,saved['revision_sha256'])['revision'])

    def test_same_c2_conflicting_working_scopes_mark_unresolved(self):
        data=json.loads(self.project.read_text(encoding='utf-8'));other=copy.deepcopy(data['tasks'][0]);other['workbench_task_id']='same-c2-scope';other['assets']=other['assets'][:1];data['tasks'].append(other);self.project.write_bytes(encoded(data))
        snapshot=build_snapshot(self.project,self.root);store=RouteStore(snapshot,self.root,self.store_dir);draft=store.state(self.task)['draft']
        draft['batches'][self.task]['asset_overrides']['context-a-task']=dict(production_route='external_manual')
        rows=store.preview(self.task,draft)['rows'];same=[r for r in rows if r['task_id']=='context-a-task']
        self.assertEqual(2,len(same));self.assertTrue(all(any('不同准备意向' in i for i in r['issues']) for r in same))

    def test_duplicate_json_keys_refused(self):
        from route_plan import parse
        with self.assertRaises(ValueError):parse('{"project_defaults":{},"project_defaults":{"image_generation":"on"}}')

    def test_http_requires_explicit_store_origin_and_fixed_operations(self):
        output=Path(self.temp.name)/'snapshot';build(self.project,self.root,output)
        server=make_server(output,self.root,route_store=self.store_dir)
        thread=threading.Thread(target=server.serve_forever,daemon=True);thread.start()
        try:
            base='/' + server.workbench_url.split('/')[-2] + '/'
            client=HTTPConnection('127.0.0.1',server.server_port)
            def send(method,path,payload=None,headers=None):
                body=json.dumps(payload) if payload is not None else None
                client.request(method,path,body,{'Content-Type':'application/json',**(headers or {})});r=client.getresponse();data=r.read();return r.status,json.loads(data) if data and r.getheader('Content-Type').startswith('application/json') else data
            status,state=send('GET',base+'routes?task=routes-main');self.assertEqual(200,status)
            self.assertFalse(self.store_dir.exists())
            payload=dict(task_id=self.task,draft=state['draft'],expected_revision=None)
            status,saved=send('POST',base+'routes/save',payload);self.assertEqual(200,status)
            self.assertEqual(405,send('PUT',base+'routes/save',payload)[0])
            self.assertEqual(404,send('POST',base+'routes/execute',payload)[0])
            self.assertEqual(403,send('POST',base+'routes/save',payload,{'Origin':'https://evil.example'})[0])
            self.assertEqual(400,send('POST',base+'routes/save',{**payload,'output':'../source.json'})[0])
            self.assertEqual(400,send('POST',base+'routes/preview',dict(task_id='missing',draft=state['draft']))[0])
            status,brief=send('POST',base+'routes/export',dict(task_id=self.task,expected_revision=saved['revision_sha256']));self.assertEqual(200,status);self.assertIn('仅准备',brief['text'])
            client.close()
        finally:server.shutdown();server.server_close();thread.join()

    def test_cli_persists_project_side_draft_and_rejects_stale_expected_revision(self):
        output=Path(self.temp.name)/'snapshot';build(self.project,self.root,output)
        draft=Path(self.temp.name)/'draft.json';draft.write_bytes(encoded(self.start()))
        command=[sys.executable,'-B','-X','utf8',str(SKILL/'scripts/route_plan.py')]
        args=[str(output),'--project-root',str(self.root),'--route-store',str(self.store_dir),'--task',self.task]
        result=subprocess.run(command+['save',*args,'--draft',str(draft)],capture_output=True,text=True,encoding='utf-8')
        self.assertEqual(0,result.returncode,result.stderr);saved=json.loads(result.stdout)
        result=subprocess.run(command+['export',*args,'--expected-revision',saved['revision_sha256']],capture_output=True,text=True,encoding='utf-8')
        self.assertEqual(0,result.returncode,result.stderr);self.assertTrue(Path(json.loads(result.stdout)['file']).is_file())
        changed=self.start();changed['project_defaults']=dict(image_generation='on');draft.write_bytes(encoded(changed))
        result=subprocess.run(command+['save',*args,'--draft',str(draft),'--expected-revision','0'*64],capture_output=True,text=True,encoding='utf-8')
        self.assertEqual(1,result.returncode);self.assertEqual(1,self.store.state(self.task)['revision'])


if __name__=='__main__':unittest.main()
