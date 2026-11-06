"""Finite edit contract and publication failures. Native geometry is verified separately in Blender."""
import copy
import json
from pathlib import Path
import sys
import tempfile
from concurrent.futures import ThreadPoolExecutor
import threading
import unittest
from unittest.mock import patch

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'skills/spacebuilder-agent/scripts'))
import scene_edit as edit


I=[[1.,0,0,0],[0,1.,0,0],[0,0,1.,0],[0,0,0,1.]]


class InstanceEdit(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();self.addCleanup(self.temp.cleanup)
        temporary_root=Path(self.temp.name).resolve()
        self.folder=temporary_root/'store';self.folder.mkdir()
        self.root=temporary_root/'project';self.root.mkdir();(self.root/'source').write_bytes(b'original source')
        rows=[dict(instance_id=i,instance_revision='i1',matrix=copy.deepcopy(I),parent=None,support=None,
            colours=[dict(key='body',label='Body',rgba=[.2,.3,.4,1],supported=True)]) for i in ('a','b')]
        self.state=dict(revision='0'*64,number=0,config=dict(task_id='task',label='test',instances=[],surfaces=[],material_groups={'pair':['a','b']}),
            native=dict(instances=rows),model='initial/model.blend',glb='initial/model.glb',plan_ref={},frame={},files={})
        (self.folder/'initial').mkdir();(self.folder/'initial/model.blend').write_bytes(b'protocol model placeholder')
        self.state['files']={'initial/model.blend':edit.sha(self.folder/'initial/model.blend')}
        edit.write(self.folder/'binding.json',dict(project_root=str(self.root),inputs={'source':edit.sha(self.root/'source')}))
        edit.write(self.folder/'versions/v00000000.json',self.state)
        self.store=edit.EditStore(self.folder,Path(self.temp.name)/'not-a-Blender-runner')
        self.request=dict(edit_version='1',operation_id='op-1',base_revision=self.state['revision'],operations=[self.move()])

    def move(self,iid='a'):
        m=copy.deepcopy(I);m[0][3]=.1
        return dict(type='transform',instance_id=iid,matrix=m,support=None,expected_revisions={iid:'i1'})

    def colour(self,scope='instance'):
        op=dict(type='colour',scope=scope,material_key='body',rgba=[.3,.4,.5,1],expected_revisions={'a':'i1'})
        if scope=='instance':op['instance_id']='a'
        else:op['group_id']='pair';op['expected_revisions']['b']='i1'
        return op

    def refusal(self,request=None):
        with self.assertRaises(ValueError):edit.validate_request(request or self.request,self.state)

    def fake_native(self,blender,model,config,action,output,**extra):
        output=Path(output);output.mkdir(parents=True)
        if action in ('verify','verify_glb'):return dict(ok=True)
        state=copy.deepcopy(self.state['native']);state['instances'][0]['matrix'][0][3]=.1
        if action=='apply':
            (output/'scene.blend').write_bytes(b'new protocol output');(output/'scene.glb').write_bytes(b'new exchange output')
            state['instances'][0]['instance_revision']='i2'
        return dict(state=state,config=config,changed=['a'],contacts=[])

    def fake_build(self,folder,result,number,previous):
        state=copy.deepcopy(self.state);state.update(revision='1'*64,number=number,native=result['state'],model=(folder/'scene.blend').relative_to(self.folder).as_posix())
        state['files']={state['model']:edit.sha(folder/'scene.blend')};return state

    def do_apply(self,recover=False):
        key=edit.digest(self.request)
        preview=self.folder/'previews'/key/'preview.json'
        if not preview.exists():
            probe=self.folder/('probe-'+str(len(list(self.folder.glob('probe-*')))))
            row=self.fake_native(None,None,None,'preview',probe)['state']['instances'][0]
            edit.write(preview,dict(request=self.request,diff=[dict(instance_id='a',after=row)]))
        with patch.object(edit,'native',side_effect=self.fake_native),patch.object(edit,'glb_info',return_value=dict(instances=[])),patch.object(self.store,'build_state',side_effect=self.fake_build):
            # Actual instance-set validation is exercised in native conformance, not this protocol mock.
            return self.store.apply(self.request,key,recover)

    def test_valid_absolute_target_and_material_scope_preserve_input(self):
        old=copy.deepcopy(self.state)
        for op in (self.move(),self.colour(),self.colour('group')):
            edit.validate_request(dict(self.request,operations=[op]),self.state)
        self.assertEqual(old,self.state)

    def test_old_source_revision_refused(self):
        self.request['base_revision']='f'*64;self.refusal()

    def test_old_instance_revision_refused(self):
        self.request['operations'][0]['expected_revisions']['a']='i0';self.refusal()

    def test_command_injection_and_unknown_fields_refused(self):
        for key,value in (('python','print(1)'),('path','../other.blend'),('approved',True)):
            request=copy.deepcopy(self.request);request[key]=value;self.refusal(request)

    def test_path_operation_id_refused_before_filesystem_lookup(self):
        self.request['operation_id']='../../source'
        with self.assertRaises(ValueError):self.store.apply(self.request,edit.digest(self.request))
        self.assertEqual(b'original source',(self.root/'source').read_bytes())

    def test_unknown_instance_and_group_refused(self):
        self.request['operations'][0]['instance_id']='missing';self.refusal()
        op=self.colour('group');op['group_id']='missing';self.refusal(dict(self.request,operations=[op]))

    def test_incomplete_group_revision_set_refused(self):
        op=self.colour('group');op['expected_revisions'].pop('b');self.refusal(dict(self.request,operations=[op]))

    def test_unsupported_material_refused(self):
        self.state['native']['instances'][0]['colours'][0]['supported']=False
        self.refusal(dict(self.request,operations=[self.colour()]))

    def test_invalid_colour_and_nonfinite_matrix_refused(self):
        op=self.colour();op['rgba'][0]=1.1;self.refusal(dict(self.request,operations=[op]))
        self.request['operations'][0]['matrix'][0][3]=float('inf');self.refusal()

    def test_scale_shear_and_nonaffine_targets_refused(self):
        for i,j,value in ((0,0,2),(0,1,.1),(3,0,1),(2,2,-1)):
            request=copy.deepcopy(self.request);request['operations'][0]['matrix'][i][j]=value;self.refusal(request)

    def test_nonuniform_fit_is_preserved_by_world_rigid_target(self):
        import math
        base=copy.deepcopy(I);base[0][0]=1.2;base[1][1]=.8;self.state['native']['instances'][0]['matrix']=base
        c=math.cos(.3);s=math.sin(.3);rotation=[[c,-s,0,0],[s,c,0,0],[0,0,1,0],[0,0,0,1]]
        self.request['operations'][0]['matrix']=edit.multiply(rotation,base)
        edit.validate_request(self.request,self.state)

    def test_duplicate_and_group_overlap_commands_refused(self):
        self.refusal(dict(self.request,operations=[self.move(),self.move()]))
        self.refusal(dict(self.request,operations=[self.colour(),self.colour('group')]))

    def test_parent_and_child_absolute_intentions_refused_together(self):
        self.state['config']['instances']=[dict(instance_id='a',object_name='host'),dict(instance_id='b',object_name='child')]
        self.state['native']['instances'][1]['parent']='host'
        self.refusal(dict(self.request,operations=[self.move('a'),self.move('b')]))

    def test_unknown_support_refused(self):
        self.request['operations'][0]['support']='nearby-guessed-face';self.refusal()

    def test_draft_replay_and_stale_write_keep_saved_version(self):
        first=self.store.save([self.move()],None)
        self.assertEqual(first,self.store.save([self.move()],None))
        with self.assertRaises(ValueError):self.store.save([self.colour()],None)
        self.assertEqual(first,self.store.draft())

    def test_source_manual_change_prevents_draft_or_apply(self):
        (self.root/'source').write_bytes(b'manual changed')
        with self.assertRaises(ValueError):self.store.save([self.move()],None)
        self.assertEqual([],list(self.folder.glob('drafts/*')))

    def test_only_one_store_writer_can_enter(self):
        with self.store.lock():
            with self.assertRaises(ValueError):
                with self.store.lock():pass
        self.assertFalse((self.folder/'writer.lock').exists())

    def test_explicit_recovery_archives_only_a_dead_original_writer(self):
        (self.folder/'writer.lock').write_text('123456789',encoding='utf-8')
        with patch.object(edit,'process_alive',return_value=False):
            with self.store.lock(recover=True):self.assertTrue((self.folder/'writer.lock').exists())
        self.assertEqual(1,len(list((self.folder/'abandoned-locks').glob('*.txt'))))

    def test_recovery_cannot_steal_live_writer(self):
        (self.folder/'writer.lock').write_text('123',encoding='utf-8')
        with patch.object(edit,'process_alive',return_value=True):
            with self.assertRaises(ValueError):
                with self.store.lock(recover=True):pass
        self.assertEqual('123',(self.folder/'writer.lock').read_text(encoding='utf-8'))

    def test_actual_completed_output_hash_checked(self):
        (self.folder/'initial/model.blend').write_bytes(b'manually edited')
        with self.assertRaises(ValueError):self.store.head()

    def test_changed_selection_does_not_use_old_preview(self):
        with self.assertRaises(ValueError):self.store.apply(self.request,'f'*64)
        self.assertFalse((self.folder/'operations').exists())

    def test_apply_receipt_replay_never_creates_another_version(self):
        result=self.do_apply();self.assertFalse(result['replayed'])
        before={p.relative_to(self.folder).as_posix():edit.sha(p) for p in self.folder.rglob('*') if p.is_file()}
        again=self.store.apply(self.request,edit.digest(self.request));self.assertTrue(again['replayed'])
        self.assertEqual(before,{p.relative_to(self.folder).as_posix():edit.sha(p) for p in self.folder.rglob('*') if p.is_file()})

    def test_same_operation_different_content_refused(self):
        self.do_apply();self.request['operations'][0]['matrix'][0][3]=.2
        with self.assertRaises(ValueError):self.store.apply(self.request,edit.digest(self.request))

    def test_failed_attempt_requires_explicit_recovery_and_keeps_old_files(self):
        key=edit.digest(self.request);self.do_preview_record(key)
        def fail(*args,**kwargs):Path(args[4]).mkdir(parents=True);raise OSError('native fault')
        with patch.object(edit,'native',side_effect=fail):
            with self.assertRaises(OSError):self.store.apply(self.request,key)
        self.assertEqual(0,self.store.head()['number'])
        failed={p:edit.sha(p) for p in (self.folder/'operations').rglob('*') if p.is_file()}
        with self.assertRaises(ValueError):self.store.apply(self.request,key)
        self.do_apply(True)
        self.assertTrue(all(edit.sha(p)==h for p,h in failed.items()))

    def do_preview_record(self,key):
        target=copy.deepcopy(self.state['native']['instances'][0]);target['matrix'][0][3]=.1
        edit.write(self.folder/'previews'/key/'preview.json',dict(request=self.request,diff=[dict(instance_id='a',after=target)]))

    def test_missing_current_publication_can_finish_original_receipt(self):
        original=edit.write
        def fail_version(path,value):
            if Path(path).name=='v00000001.json':raise OSError('publication interrupted')
            return original(path,value)
        with patch.object(edit,'write',side_effect=fail_version):
            with self.assertRaises(OSError):self.do_apply()
        self.assertEqual(0,self.store.head()['number'])
        result=self.store.apply(self.request,edit.digest(self.request))
        self.assertTrue(result['replayed']);self.assertEqual(1,self.store.head()['number'])

    def test_readers_keep_previous_complete_version_until_publication(self):
        ready=threading.Event();release=threading.Event();sync=edit.os.fsync
        next_state=copy.deepcopy(self.state);next_state.update(number=1,revision='1'*64)
        def pause(fd):
            sync(fd);ready.set();self.assertTrue(release.wait(5))
        with ThreadPoolExecutor(max_workers=1) as pool:
            with patch.object(edit.os,'fsync',side_effect=pause):
                writer=pool.submit(edit.write,self.folder/'versions/v00000001.json',next_state)
                try:
                    self.assertTrue(ready.wait(5));self.assertEqual(0,self.store.head()['number'])
                    self.assertFalse((self.folder/'versions/v00000001.json').exists())
                finally:release.set()
                writer.result()
        self.assertEqual(1,self.store.head()['number'])
        with self.assertRaises(FileExistsError):edit.write(self.folder/'versions/v00000001.json',self.state)
        self.assertEqual(1,self.store.head()['number'])

    def test_replay_finishes_interrupted_draft_retirement_without_touching_unselected(self):
        other=self.colour();other['instance_id']='b';other['expected_revisions']={'b':'i1'}
        self.store.save([self.move(),other],None);original=edit.write
        def interrupt(path,value):
            if Path(path).name=='d00000002.json':raise OSError('draft retirement interrupted')
            return original(path,value)
        with patch.object(edit,'write',side_effect=interrupt):
            with self.assertRaises(OSError):self.do_apply()
        self.assertEqual(1,self.store.head()['number']);self.assertEqual(2,len(self.store.draft()['operations']))
        result=self.store.apply(self.request,edit.digest(self.request))
        self.assertTrue(result['replayed']);self.assertEqual(1,self.store.head()['number'])
        self.assertEqual([other],self.store.draft()['operations'])

    def test_completed_tamper_cannot_be_recovered_as_fresh_operation(self):
        self.do_apply();receipt=json.loads((self.folder/'operations/op-1/receipt.json').read_text())
        (self.folder/receipt['state']['model']).write_bytes(b'corrupt')
        with self.assertRaises(ValueError):self.store.apply(self.request,edit.digest(self.request),True)

    def test_matrix_inverse_round_trip_with_translation_and_fit(self):
        a=[[1.2,.1,0,3],[0,.8,0,-2],[0,0,1,4],[0,0,0,1]]
        result=edit.multiply(a,edit.inverse(a));self.assertLess(max(abs(result[i][j]-I[i][j]) for i in range(4) for j in range(4)),1e-10)


if __name__=='__main__':unittest.main()
