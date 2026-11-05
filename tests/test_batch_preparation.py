"""End-to-end preparation behavior; synthetic records are never model/visual acceptance."""
import base64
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
from batch_preparation import CHECKS, PreparationStore, validate_bundle
from build_handoff import render
from route_plan import RouteConflict, RouteStore, digest, encoded
from workbench import build, build_snapshot, make_server

PNG=base64.b64decode('iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mNk+A8AAQUBAScY42YAAAAASUVORK5CYII=')


class Preparation(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();self.addCleanup(self.temp.cleanup)
        self.root=Path(self.temp.name)/'project';shutil.copytree(SKILL/'assets/examples',self.root)
        (self.root/'front.png').write_bytes(PNG);(self.root/'side.png').write_bytes(PNG)
        # File-only synthetic GLB header, never asserted as geometry or installation evidence.
        (self.root/'file-only.glb').write_bytes(b'glTF\x02\0\0\0\x0c\0\0\0')
        self.task='routes-main';self.project=self.root/'routes-demo/project.json';self.directory=Path(self.temp.name)/'records'
        self.reset()

    def reset(self):
        self.snapshot=build_snapshot(self.project,self.root)
        self.routes=RouteStore(self.snapshot,self.root,self.directory)
        route=self.routes.state(self.task)['draft']
        route['project_defaults']=dict(reference_modes=['reuse_only'],image_generation='off',production_route='direct_blender')
        route['batches'][self.task]['included_tasks']=['context-a-task','context-b-task']
        self.saved_route=self.routes.save(self.task,route,None)
        self.prep=PreparationStore(self.routes)

    def document(self):return copy.deepcopy(self.prep.state(self.task)['document'])
    def save(self,doc,previous=None):return self.prep.save(self.task,doc,previous,self.routes.state(self.task)['revision_sha256'])
    def freeze(self,saved):return self.prep.freeze(self.task,saved['revision_sha256'],saved['route_revision'])
    def change_route(self,**values):
        old=self.routes.state(self.task);d=old['draft'];d['batches'][self.task]['asset_overrides']['context-a-task']=values
        return self.routes.save(self.task,d,old['revision_sha256'])
    def candidate(self,doc,view='front',origin='original',tid='context-a-task'):
        c=self.prep.inspect(self.task,tid,view+'.png',view,origin,'d1')
        c.update(reviewer='synthetic observer',notes='Synthetic record-flow fixture only; not asset visual acceptance.',checks={k:'passed' for k in CHECKS})
        doc['assets'][tid]['candidates'].append(c);doc['assets'][tid]['adopted_ids'].append(c['candidate_id'])
        return c
    def adopt(self,doc,tid='context-a-task'):return self.prep.adopt(self.task,doc,tid)['document']

    def test_initial_preparation_does_not_write_or_claim_adoption(self):
        before={p:p.read_bytes() for p in self.directory.rglob('*') if p.is_file()}
        state=self.prep.state(self.task)
        self.assertEqual(0,state['revision']);self.assertFalse(state['rows'][0]['adoption_valid'])
        self.assertEqual(before,{p:p.read_bytes() for p in self.directory.rglob('*') if p.is_file()})

    def test_two_new_tasks_pass_real_handoff_and_shared_context_without_source_writes(self):
        before={p:p.read_bytes() for p in self.root.rglob('*') if p.is_file()}
        saved=self.save(self.document());result=self.freeze(saved)
        folder=Path(result['folder']);m,plan,tasks=validate_bundle(folder)
        self.assertEqual(2,len(tasks));self.assertTrue(result['current']);self.assertFalse(result['production_executed'])
        self.assertIn('核心建模资产分批交接包',result['text'])
        self.assertTrue(all(t['task_revision']!='t1' and t['design_revision']=='d1' and t['production']['status']=='planned' for t in tasks))
        self.assertEqual(before,{p:p.read_bytes() for p in self.root.rglob('*') if p.is_file()})
        self.assertIn('参考采用',render(plan,tasks,preparation=m))

    def test_same_freeze_and_preparation_save_replay_make_no_new_files(self):
        doc=self.document();saved=self.save(doc);first=self.freeze(saved)
        before={p:p.read_bytes() for p in self.directory.rglob('*') if p.is_file()}
        self.assertEqual(saved['revision_sha256'],self.save(doc)['revision_sha256'])
        self.assertEqual(first,self.freeze(saved));self.assertEqual(before,{p:p.read_bytes() for p in self.directory.rglob('*') if p.is_file()})

    def test_actual_candidate_adoption_new_c1_and_old_facts_preserved(self):
        self.change_route(reference_modes=['blueprint'],image_generation='off')
        doc=self.document();s=doc['assets']['context-a-task'];s['requested_views']=['front'];self.candidate(doc);doc=self.adopt(doc)
        saved=self.save(doc);result=self.freeze(saved);m,plan,tasks=validate_bundle(Path(result['folder']))
        old=next(t['plan'] for t in self.snapshot['tasks'] if t['workbench_task_id']==self.task)
        self.assertNotEqual(old['scene_revision'],plan['scene_revision'])
        for key in ('measures','anchors','elements','spaces','coordinate_frame'):self.assertEqual(old[key],plan[key])
        selected=next(t for t in tasks if t['asset_id']=='context-a');self.assertEqual('checked',selected['references'][-1]['status'])
        self.assertEqual('not_requested',selected['reference_generation']['status'])
        self.assertEqual('image',plan['sources'][-1]['kind'])

    def test_on_requires_returned_generated_views_and_does_not_call_tools(self):
        self.change_route(reference_modes=['multiview'],image_generation='on')
        doc=self.document();doc['assets']['context-a-task']['requested_views']=['front','side']
        self.candidate(doc,'front','generated');self.candidate(doc,'side','generated');doc=self.adopt(doc)
        result=self.freeze(self.save(doc));_,_,tasks=validate_bundle(Path(result['folder']))
        task=next(t for t in tasks if t['asset_id']=='context-a')
        self.assertEqual('checked',task['reference_generation']['status'])
        self.assertEqual({'front','side'},{r['view'] for r in task['references']})
        self.assertFalse(result['production_executed'])

    def test_missing_generation_produces_instructions_but_cannot_freeze(self):
        self.change_route(reference_modes=['blueprint'],image_generation='on')
        doc=self.document();doc['assets']['context-a-task']['requested_views']=['front']
        saved=self.save(doc);out=self.prep.instructions(self.task,saved['revision_sha256'],saved['route_revision'])
        self.assertIn('蓝图',out['text']);self.assertIn('## front',out['text']);self.assertFalse(out['generated_images'])
        self.assertEqual(out['text'],Path(out['file']).read_text(encoding='utf-8'))
        with self.assertRaises(ValueError):self.freeze(saved)

    def test_off_instructions_never_request_generation(self):
        saved=self.save(self.document());out=self.prep.instructions(self.task,saved['revision_sha256'],saved['route_revision'])
        self.assertIn('生图关闭',out['text']);self.assertNotIn('## front',out['text'])

    def test_unchecked_failed_or_unattributed_observations_cannot_be_adopted(self):
        for change in ('check','reviewer','notes'):
            doc=self.document();c=self.candidate(doc)
            if change=='check':c['checks']['materials']='failed'
            else:c[change]=''
            with self.subTest(change=change),self.assertRaises(ValueError):self.adopt(doc)

    def test_design_and_spec_mismatch_not_silently_replaced(self):
        with self.assertRaises(ValueError):self.prep.inspect(self.task,'context-a-task','front.png','front','original','different-design')
        doc=self.document();c=self.candidate(doc);c['spec_sha256']='0'*64
        with self.assertRaises(ValueError):self.prep.state(self.task,doc)

    def test_candidate_content_change_invalidates_adoption_and_current_readback(self):
        doc=self.document();self.candidate(doc);doc=self.adopt(doc);result=self.freeze(self.save(doc))
        (self.root/'front.png').write_bytes(PNG+b'changed')
        row=self.prep.state(self.task)['rows'][0];self.assertFalse(row['adoption_valid']);self.assertTrue(row['blockers'])
        self.assertFalse(self.prep.readback(self.task,result['operation_id'])['current'])

    def test_reference_choice_change_invalidates_only_relevant_asset_adoption(self):
        doc=self.document();self.candidate(doc);self.candidate(doc,tid='context-b-task');doc=self.adopt(self.adopt(doc),'context-b-task');self.save(doc)
        self.change_route(reference_modes=['restore'])
        rows={r['asset_id']:r for r in self.prep.state(self.task)['rows']}
        self.assertFalse(rows['context-a']['adoption_valid']);self.assertTrue(rows['context-b']['adoption_valid'])

    def test_production_route_change_preserves_reference_adoption_but_requires_tool_decision(self):
        doc=self.document();self.candidate(doc);doc=self.adopt(doc);self.save(doc)
        self.change_route(production_route='external_manual')
        row=self.prep.state(self.task)['rows'][0]
        self.assertTrue(row['adoption_valid']);self.assertTrue(any('工具' in x for x in row['blockers']))
        doc=self.document();doc['assets']['context-a-task']['tool_choice']='clear';saved=self.save(doc,self.prep.state(self.task)['revision_sha256'])
        _,_,tasks=validate_bundle(Path(self.freeze(saved)['folder']))
        self.assertNotIn('tool_preference',tasks[0]['production'])

    def test_existing_asset_requires_actual_bound_file_and_copies_it(self):
        self.change_route(production_route='existing_asset');doc=self.document();s=doc['assets']['context-a-task'];s['tool_choice']='clear'
        self.assertTrue(self.prep.state(self.task,doc)['rows'][0]['blockers'])
        info=self.prep.reuse('file-only.glb');s.update(reuse_file=info['file_ref'],reuse_sha256=info['sha256'])
        result=self.freeze(self.save(doc));m,_,_=validate_bundle(Path(result['folder']))
        self.assertEqual('not_checked',m['tasks'][0]['reuse']['geometry'])
        self.assertEqual((self.root/'file-only.glb').read_bytes(),(Path(result['folder'])/'project'/m['tasks'][0]['reuse']['file_ref']).read_bytes())

    def test_hybrid_needs_complete_part_assignments(self):
        p=self.root/'spatial-context-demo/consumer-a.json';task=json.loads(p.read_text(encoding='utf-8'));task['parts']=[dict(part_id='frame',label='架体'),dict(part_id='cover',label='外覆')];p.write_bytes(encoded(task))
        self.directory=Path(self.temp.name)/'hybrid-records';self.reset();self.change_route(production_route='hybrid')
        doc=self.document();s=doc['assets']['context-a-task'];s['tool_choice']='set';s['tool_preference']='Blender + manual'
        with self.assertRaises(ValueError):self.freeze(self.save(doc))
        s['part_routes']=dict(frame='direct_blender',cover='external_manual');saved=self.save(doc,self.prep.state(self.task)['revision_sha256'])
        _,_,tasks=validate_bundle(Path(self.freeze(saved)['folder']))
        self.assertEqual({'direct_blender','external_manual'},{p['route'] for p in tasks[0]['parts']})

    def test_future_route_undecided_and_conflicting_reference_intents_block_freeze(self):
        for values in (dict(production_route='auto_service'),dict(image_generation='undecided'),dict(image_generation='on',reference_modes=['reuse_only'])):
            self.change_route(**values);doc=self.document();saved=self.save(doc,self.prep.state(self.task)['revision_sha256'])
            with self.subTest(values=values),self.assertRaises(ValueError):self.freeze(saved)

    def test_completed_record_retained_and_never_reset_to_planned(self):
        r=self.routes.state(self.task);d=r['draft'];d['batches'][self.task]['included_tasks'].append('protected-sample-task');self.routes.save(self.task,d,r['revision_sha256'])
        out=self.freeze(self.save(self.document()));m,_,tasks=validate_bundle(Path(out['folder']))
        self.assertEqual(1,len(m['retained']));self.assertEqual('checked',m['retained'][0]['status']);self.assertEqual(2,len(tasks))

    def test_empty_selection_does_not_publish_frozen_completion(self):
        r=self.routes.state(self.task);d=r['draft'];d['batches'][self.task]['included_tasks']=[];self.routes.save(self.task,d,r['revision_sha256'])
        saved=self.save(self.document())
        with self.assertRaises(ValueError):self.freeze(saved)
        self.assertEqual([],list(self.directory.rglob('frozen-*.json')))

    def test_source_drift_blocks_save_freeze_and_instructions_without_deleting_success(self):
        saved=self.save(self.document());done=self.freeze(saved);old=Path(done['folder'])/'handoff.md';before=old.read_bytes()
        p=self.root/'spatial-context-demo/consumer-a.json';p.write_bytes(p.read_bytes()+b' ')
        for action in (lambda:self.save(self.document(),saved['revision_sha256']),lambda:self.freeze(saved),lambda:self.prep.instructions(self.task,saved['revision_sha256'],saved['route_revision'])):
            with self.assertRaises(ValueError):action()
        self.assertEqual(before,old.read_bytes())

    def test_stale_preparation_or_route_revision_cannot_overwrite(self):
        doc=self.document();first=self.save(doc);doc['assets']['context-a-task']['tool_choice']='clear';second=self.save(doc,first['revision_sha256'])
        doc['assets']['context-a-task']['tool_choice']='inherit'
        with self.assertRaises(RouteConflict):self.save(doc,first['revision_sha256'])
        self.change_route(production_route='external_manual')
        with self.assertRaises(RouteConflict):self.prep.freeze(self.task,second['revision_sha256'],second['route_revision'])

    def test_save_race_one_writer_and_freeze_race_returns_one_completion(self):
        doc=self.document();docs=[copy.deepcopy(doc),copy.deepcopy(doc)];docs[1]['assets']['context-a-task']['tool_choice']='clear'
        def save(d):
            try:return self.save(d)
            except RouteConflict:return None
        with ThreadPoolExecutor(max_workers=2) as pool:results=list(pool.map(save,docs))
        self.assertEqual(1,sum(r is not None for r in results));saved=self.prep.state(self.task)
        with ThreadPoolExecutor(max_workers=2) as pool:results=list(pool.map(lambda _:self.freeze(saved),range(2)))
        self.assertEqual(results[0],results[1]);self.assertEqual(1,len(list(self.directory.rglob('frozen-*.json'))))

    def test_failure_leaves_no_completion_and_retry_preserves_attempt(self):
        saved=self.save(self.document())
        with patch('batch_preparation.build_context',side_effect=OSError('injected context failure')):
            with self.assertRaises(OSError):self.freeze(saved)
        before={p:p.read_bytes() for p in self.directory.rglob('*') if p.is_file()}
        self.assertEqual([],list(self.directory.rglob('frozen-*.json')))
        self.freeze(saved);self.assertTrue(all(p.read_bytes()==data for p,data in before.items()))

    def test_tampered_bundle_refuses_readback_and_same_operation_replay(self):
        saved=self.save(self.document());result=self.freeze(saved)
        p=Path(result['folder'])/'handoff.md';p.write_text('manual change',encoding='utf-8')
        with self.assertRaises(ValueError):self.prep.readback(self.task,result['operation_id'])
        with self.assertRaises(ValueError):self.freeze(saved)
        self.assertEqual('manual change',p.read_text(encoding='utf-8'))

    def test_unsafe_paths_and_active_document_formats_rejected(self):
        (self.root/'bad.svg').write_text('<svg/>',encoding='utf-8')
        for ref in ('../front.png','C:/secret.png','bad.svg'):
            with self.subTest(ref=ref),self.assertRaises(ValueError):self.prep.inspect(self.task,'context-a-task',ref,'front','original','d1')
        with self.assertRaises(ValueError):self.prep.readback(self.task,'../manifest')

    def test_new_unselected_candidate_does_not_invalidate_existing_adoption(self):
        doc=self.document();self.candidate(doc);doc=self.adopt(doc)
        other=self.prep.inspect(self.task,'context-a-task','side.png','side','original','d1')
        doc['assets']['context-a-task']['candidates'].append(other)
        self.assertTrue(self.prep.state(self.task,doc)['rows'][0]['adoption_valid'])

    def test_other_working_batch_preparation_is_independent(self):
        self.save(self.document());other=self.prep.state('routes-next')
        self.assertEqual(0,other['revision']);self.assertEqual({'next-sample-task'},set(other['document']['assets']))

    def test_route_change_during_consumption_does_not_publish_completion(self):
        saved=self.save(self.document());original=render
        def change_then_render(*args,**kwargs):
            value=original(*args,**kwargs);self.change_route(production_route='external_manual');return value
        with patch('build_handoff.render',side_effect=change_then_render):
            with self.assertRaises(RouteConflict):self.freeze(saved)
        self.assertEqual([],list(self.directory.rglob('frozen-*.json')))
        self.assertTrue(list(self.directory.rglob('manifest.json')))

    def test_unsupported_manifest_shape_refused_before_consumption(self):
        result=self.freeze(self.save(self.document()));folder=Path(result['folder']);p=folder/'manifest.json'
        manifest=json.loads(p.read_text(encoding='utf-8'));manifest['batch_package_version']='2';p.write_bytes(encoded(manifest))
        with self.assertRaises(ValueError):validate_bundle(folder)

    def test_unknown_document_versions_fields_and_assets_rejected(self):
        for key,value in (('preparation_version','2'),('execute',True)):
            doc=self.document();doc[key]=value
            with self.subTest(key=key),self.assertRaises(ValueError):self.save(doc)
        doc=self.document();doc['assets']['unknown']=copy.deepcopy(next(iter(doc['assets'].values())))
        with self.assertRaises(ValueError):self.save(doc)

    def test_preview_reports_only_changed_asset_fields_and_real_batch_readiness(self):
        doc=self.document();doc['assets']['context-a-task']['tool_choice']='clear'
        state=self.prep.state(self.task,doc)
        self.assertEqual([dict(task_id='context-a-task',label='合成上下文消费者A（勿生产）',fields=['tool_choice'])],state['differences'])
        self.assertEqual(3,len(state['rows']))
        self.assertIsNone(state['rows'][0]['tool_preference'])

    def test_cli_frozen_bundle_consumed_by_existing_handoff_command(self):
        output=Path(self.temp.name)/'view';build(self.project,self.root,output);result=self.freeze(self.save(self.document()));folder=Path(result['folder']);m,_,_=validate_bundle(folder)
        command=[sys.executable,'-B','-X','utf8',str(SKILL/'scripts/build_handoff.py'),str(folder/'plan.json')]
        for item in m['tasks']:command+=['--task',str(folder/item['file'])]
        command+=['--context',str(folder/'spatial-context.json'),'--context-root',str(folder/'project'),'--preparation',str(folder/'manifest.json'),'--output',str(Path(self.temp.name)/'actual-handoff.md')]
        p=subprocess.run(command,capture_output=True,text=True,encoding='utf-8');self.assertEqual(0,p.returncode,p.stdout+p.stderr)
        p=subprocess.run([sys.executable,'-B','-X','utf8',str(SKILL/'scripts/batch_preparation.py'),'readback',str(output),'--project-root',str(self.root),'--route-store',str(self.directory),'--task',self.task,'--operation-id',result['operation_id']],capture_output=True,text=True,encoding='utf-8')
        self.assertEqual(0,p.returncode,p.stderr);self.assertEqual(result['operation_id'],json.loads(p.stdout)['operation_id'])

    def test_http_explicit_mode_bounded_operations_and_real_round_trip(self):
        output=Path(self.temp.name)/'view';build(self.project,self.root,output);server=make_server(output,self.root,route_store=self.directory)
        thread=threading.Thread(target=server.serve_forever,daemon=True);thread.start()
        try:
            base='/'+server.workbench_url.split('/')[-2]+'/';client=HTTPConnection('127.0.0.1',server.server_port)
            def send(path,payload=None,headers=None):
                client.request('GET' if payload is None else 'POST',base+path,json.dumps(payload) if payload is not None else None,{'Content-Type':'application/json',**(headers or {})})
                r=client.getresponse();data=r.read();return r.status,json.loads(data) if data else None
            code,state=send('preparation?task='+self.task);self.assertEqual(200,code)
            payload=dict(task_id=self.task,document=state['document'],expected_revision=None,route_revision=state['route_revision'])
            self.assertEqual(403,send('preparation/save',payload,{'Origin':'https://foreign.example'})[0])
            self.assertEqual(400,send('preparation/save',{**payload,'output':'../source'})[0])
            code,saved=send('preparation/save',payload);self.assertEqual(200,code)
            code,result=send('preparation/freeze',dict(task_id=self.task,expected_revision=saved['revision_sha256'],route_revision=saved['route_revision']));self.assertEqual(200,code)
            self.assertFalse(result['production_executed']);client.close()
        finally:server.shutdown();server.server_close();thread.join()


if __name__=='__main__':unittest.main()
