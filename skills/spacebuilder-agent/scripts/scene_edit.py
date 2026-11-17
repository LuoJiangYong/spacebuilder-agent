"""Finite instance editing: immutable attempts, exact previews and native/Web readback.

No source is overwritten. A store is bound to one explicit project, model, C1,
C2/C3 set and task. A browser can submit only the schema-defined operations.
"""
import argparse
from contextlib import contextmanager
import copy
import hashlib
import json
import math
import os
from pathlib import Path
import re
import secrets
import shutil
import struct
import subprocess
import sys

from jsonschema import Draft202012Validator
from jsonschema.exceptions import ValidationError
from validate_contracts import validate
from workbench import digest, encoded, local, read_json
from route_plan import publish

ASSETS=Path(__file__).resolve().parents[1]/'assets'


class EditConflict(ValueError):
    pass


def require(ok,message):
    if not ok:raise EditConflict(message)


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def process_alive(pid):
    if pid<=0:return True
    if os.name=='nt':
        import ctypes
        kernel=ctypes.WinDLL('kernel32',use_last_error=True)
        kernel.OpenProcess.restype=ctypes.c_void_p
        kernel.GetExitCodeProcess.argtypes=[ctypes.c_void_p,ctypes.POINTER(ctypes.c_ulong)]
        kernel.CloseHandle.argtypes=[ctypes.c_void_p]
        handle=kernel.OpenProcess(0x1000,False,pid)
        if not handle:return ctypes.get_last_error()!=87
        try:
            code=ctypes.c_ulong();return not kernel.GetExitCodeProcess(handle,ctypes.byref(code)) or code.value==259
        finally:kernel.CloseHandle(handle)
    try:os.kill(pid,0);return True
    except ProcessLookupError:return False
    except PermissionError:return True


def write(path,value):
    publish(path,encoded(value))


def schema(name,value):
    try:Draft202012Validator(read_json(ASSETS/'schemas'/name)).validate(value)
    except ValidationError as exc:raise ValueError('Invalid '+name+': '+exc.message) from exc


def glb_info(path):
    data=Path(path).read_bytes()
    require(len(data)>=20 and data[:4]==b'glTF','Invalid GLB header')
    version,total=struct.unpack_from('<II',data,4);size,kind=struct.unpack_from('<II',data,12)
    require(version==2 and total==len(data) and kind==0x4e4f534a,'Invalid GLB structure')
    doc=json.loads(data[20:20+size]);nodes=doc.get('nodes',[])
    ids=[n.get('extras',{}).get('instance_id') for n in nodes if n.get('extras',{}).get('instance_id')]
    require(len(ids)==len(set(ids)),'Duplicate GLB instance ID')
    require(doc.get('meshes'),'Empty GLB is not a runtime model')
    return dict(instances=ids,meshes=len(doc['meshes']),nodes=len(nodes))


def load_project(project,root):
    root=Path(root).resolve();project=Path(project).resolve()
    require(project.is_relative_to(root),'Edit project outside project root')
    config=read_json(project);schema('instance-project.schema.json',config)
    inputs={project.relative_to(root).as_posix():sha(project)}
    def load(ref):
        path=local(root,ref);inputs[ref]=sha(path);return read_json(path)
    plan=load(config['plan']);require(not validate(plan),'Invalid C1')
    require(plan['coordinate_frame']['unit']=='m' and plan['coordinate_frame']['up']=='Z','Editing requires explicit metre/Z frame')
    receipts=[];instances={}
    for pair in config['records']:
        task=load(pair['task']);receipt=load(pair['assembly'])
        require(not validate(plan,task,receipt),'C1/C2/C3 mismatch')
        receipts.append(dict(task=pair['task'],assembly=pair['assembly'],document=receipt))
        for item in receipt['instances']:
            require(item['instance_id'] not in instances,'Duplicate C3 instance ID')
            instances[item['instance_id']]=item
    ids=[b['instance_id'] for b in config['instances']]
    require(len(ids)==len(set(ids)) and len({b['object_name'] for b in config['instances']})==len(ids),'Ambiguous instance mapping')
    for b in config['instances']:
        require(b['instance_id'] in instances,'Binding has no actual C3 instance')
        old=instances[b['instance_id']]
        require(old['asset_ref']=={k:b[k] for k in ('asset_id','asset_revision')} and
                old['instance_revision']==b['instance_revision'] and old['room_ref']==b['room_ref'],'Binding revision differs from C3')
    sids=[s['surface_id'] for s in config['surfaces']]
    require(len(sids)==len(set(sids)),'Duplicate surface ID')
    for s in config['surfaces']:
        require(abs(sum(v*v for v in s['normal'])-1)<1e-6,'Support normal must be unit length')
    for b in config['instances']:require(b.get('support') is None or b['support'] in sids,'Unknown support')
    for members in config['material_groups'].values():require(members and len(members)==len(set(members)) and set(members)<=set(ids),'Invalid material group')
    model=local(root,config['model']);inputs[config['model']]=sha(model)
    require(inputs[config['model']]==config['model_sha256'],'Native model changed before capture')
    require(any(f['sha256']==config['model_sha256'] and f.get('format')=='blend'
                for r in receipts for f in r['document']['source_files']+r['document']['outputs']),
            'Native model has no matching actual C3 file evidence')
    return config,plan,receipts,inputs


def validate_request(request,state):
    schema('instance-edit.schema.json',request)
    require(request['base_revision']==state['revision'],'Old edit baseline; reread actual source')
    rows={i['instance_id']:i for i in state['native']['instances']}
    changes=set();properties=set()
    require(request['operations'],'No selected changes')
    for op in request['operations']:
        key=(op['type'],op.get('instance_id'),op.get('group_id'),op.get('material_key'))
        require(key not in changes,'Repeated target command');changes.add(key)
        ids=[op['instance_id']] if op['type']=='transform' or op['scope']=='instance' else state['config']['material_groups'].get(op['group_id'],[])
        require(ids and set(ids)<=set(rows),'Unknown instance/material group')
        for iid in ids:
            property_key=(iid,op['type'],op.get('material_key'))
            require(property_key not in properties,'Overlapping instance/group property commands')
            properties.add(property_key)
        require(op['expected_revisions']=={iid:rows[iid]['instance_revision'] for iid in ids},'Old target instance revision')
        if op['type']=='transform':
            m=op['matrix'];require(all(math.isfinite(v) for row in m for v in row),'Nonfinite target matrix')
            require(m[3]==[0,0,0,1],'Target matrix must be affine')
            base=rows[op['instance_id']]['matrix'];rotation=multiply(m,inverse(base))
            r=[row[:3] for row in rotation[:3]]
            require(max(abs(sum(r[k][i]*r[k][j] for k in range(3))-(i==j)) for i in range(3) for j in range(3))<.0001 and
                    abs(r[2][2]-1)<.0001 and r[0][0]*r[1][1]-r[0][1]*r[1][0]>.9999,'Only rigid world-Z rotation/translation; native fit is protected')
            require(op.get('support') is None or op['support'] in {s['surface_id'] for s in state['config']['surfaces']},'Unknown support target')
        else:
            require(all(math.isfinite(v) and 0<=v<=1 for v in op['rgba']),'Invalid linear RGBA')
            for iid in ids:require(any(c['key']==op['material_key'] and c['supported'] for c in rows[iid]['colours']),'Unsupported colour control')
    # A child and its moved host cannot be applied as independent absolute intentions.
    transformed={op['instance_id'] for op in request['operations'] if op['type']=='transform'}
    names={b['object_name']:b['instance_id'] for b in state['config']['instances']}
    for iid in transformed:
        parent=rows[iid]['parent']
        require(names.get(parent) not in transformed,'Select host motion with dependent following, or child motion separately')
    return request


def native(blender,model,config,action,output,*,worker='blender_instances.py',timeout=180,**extra):
    output=Path(output);output.mkdir(parents=True,exist_ok=False)
    payload=dict(config=copy.deepcopy(config),action=action,output=str(output),**extra)
    write(output/'request.json',payload)
    command=[str(blender),'--background','--factory-startup','--disable-autoexec',str(model),'--python-exit-code','1',
             '--python',str(Path(__file__).with_name(worker)),'--',str(output/'request.json')]
    try:result=subprocess.run(command,capture_output=True,encoding='utf-8',errors='replace',timeout=timeout)
    except subprocess.TimeoutExpired as exc:
        (output/'blender.log').write_text(f'Native process exceeded {timeout} seconds; incomplete, no source publication.',encoding='utf-8')
        raise EditConflict('Native time budget exceeded; attempt retained, use explicit recovery after diagnosis') from exc
    (output/'blender.log').write_text(result.stdout+result.stderr,encoding='utf-8')
    require(result.returncode==0 and (output/'native.json').is_file(),'Native operation failed; retained attempt: '+(result.stdout+result.stderr)[-1600:])
    return read_json(output/'native.json')


def make_preview(folder,state):
    folder=Path(folder);destination=folder/'preview';destination.mkdir()
    shutil.copyfile(folder/'scene.glb',destination/'scene.glb')
    public=dict(preview_version='1',revision=state['revision'],task_id=state['config']['task_id'],
        label=state['config']['label'],plan_ref=state['plan_ref'],frame=state['frame'],
        instances=state['native']['instances'],model='scene.glb',model_sha256=sha(destination/'scene.glb'),
        limits=['Realtime material appearance is independently checked; not a photo render.',
                'Numeric draft support is not site installation, access or structural approval.'])
    # Public package has no commands, source paths, project records or credentials.
    schema('preview-manifest.schema.json',public)
    write(destination/'manifest.json',public)
    for name in ('index.html','viewer.js','view-common.js','viewer.css','mode.js'):
        shutil.copyfile(ASSETS/'instance-editor'/name,destination/name)
    shutil.copytree(ASSETS/'instance-editor/vendor',destination/'vendor')


@contextmanager
def writer_lock(folder,recover=False):
    path=folder/'writer.lock'
    try:stream=path.open('x',encoding='utf-8')
    except FileExistsError:
        require(recover,'An edit is running; query its original operation before retrying')
        guard=folder/'recovery.lock'
        try:recovery=guard.open('x',encoding='utf-8')
        except FileExistsError:raise EditConflict('Another explicit recovery is already checking the original writer')
        try:
            require(not process_alive(int(path.read_text(encoding='utf-8'))),'Original writer is still alive; do not start another edit')
            archive=folder/'abandoned-locks';archive.mkdir(exist_ok=True)
            path.rename(archive/(secrets.token_hex(8)+'.txt'));stream=path.open('x',encoding='utf-8')
        finally:recovery.close();guard.unlink()
    try:
        stream.write(str(os.getpid()));stream.close();yield
    finally:path.unlink()


class EditStore:
    request_schema = 'instance-edit.schema.json'

    def __init__(self,folder,blender):
        self.folder=Path(folder).resolve();self.blender=Path(blender).resolve()
        require((self.folder/'binding.json').is_file(),'Not an instance edit store')
        self.binding=read_json(self.folder/'binding.json')
        self.root=Path(self.binding['project_root'])

    def lock(self,recover=False):
        return writer_lock(self.folder,recover)

    def originals(self):
        for ref,expected in self.binding['inputs'].items():
            require(sha(local(self.root,ref))==expected,'Source/manual edit conflict: '+ref)

    def head(self):
        versions=sorted((self.folder/'versions').glob('v*.json'))
        require(versions,'No complete native snapshot')
        state=read_json(versions[-1]);self.verify(state)
        return state

    def verify(self,state):
        for ref,expected in state['files'].items():
            require(sha(local(self.folder,ref))==expected,'Completed output missing or changed: '+ref)

    def public(self):
        state=self.head();errors=[]
        try:self.originals()
        except (OSError,ValueError) as exc:errors.append(str(exc))
        return dict(revision=state['revision'],number=state['number'],task_id=state['config']['task_id'],label=state['config']['label'],
            instances=state['native']['instances'],surfaces=[{k:s[k] for k in ('surface_id','label','kind','normal')} for s in state['config']['surfaces']],
            material_groups=state['config']['material_groups'],source_errors=errors,
            draft=self.draft(),operations=[dict(request=read_json(p)['request'],preview_digest=digest(read_json(p)['request']),complete=(p.parent/'receipt.json').is_file())
                for p in sorted((self.folder/'operations').glob('*/operation.json'),key=lambda p:p.stat().st_mtime)],
            history=[dict(revision=read_json(p)['revision'],number=read_json(p)['number']) for p in sorted((self.folder/'versions').glob('v*.json'))])

    def draft(self):
        files=sorted((self.folder/'drafts').glob('d*.json')) if (self.folder/'drafts').exists() else []
        return read_json(files[-1]) if files else dict(number=0,digest=None,operations=[])

    def draft_digest(self,operations,revision):
        return digest(operations)

    def save(self,operations,expected,*,expected_base=None):
        with self.lock():
            current=self.draft()
            self.originals()
            state=self.head();d=self.draft_digest(operations,state['revision'])
            if expected_base is not None:
                require(expected_base==state['revision'],'Source changed; reread before saving the draft')
            if current['digest']==d:return current
            require(expected==current['digest'],'Draft conflict; unsaved inputs retained')
            request=dict(edit_version='1',base_revision=state['revision'],operation_id='draft',operations=operations)
            self.validate_draft(request,state)
            record=dict(number=current['number']+1,digest=d,operations=operations,base_revision=state['revision'])
            write(self.folder/'drafts'/('d%08d.json'%record['number']),record);return record

    def validate_draft(self,request,state):
        if request['operations']:
            validate_request(request,state)
        else:
            schema(self.request_schema,request)

    def validate_selection(self,request,state):
        validate_request(request,state)

    def compute_preview(self,request,state,key,base):
        result=native(self.blender,local(self.folder,state['model']),state['config'],'preview',base/secrets.token_hex(5),operations=request['operations'])
        require(result['changed'],'No effective native changes')
        diff=[];old={i['instance_id']:i for i in state['native']['instances']}
        for row in result['state']['instances']:
            if row!=old[row['instance_id']]:diff.append(dict(instance_id=row['instance_id'],label=row['label'],before=old[row['instance_id']],after=row))
        return dict(preview_digest=key,request=request,diff=diff,contacts=result['contacts'])

    def preview(self,request):
        with self.lock():
            state=self.head();self.validate_selection(request,state);self.originals()
            key=digest(request);base=self.folder/'previews'/key
            if (base/'preview.json').is_file():
                cached=read_json(base/'preview.json');require(cached['request']==request,'Preview digest conflict');return cached
            base.mkdir(parents=True,exist_ok=True)
            record=self.compute_preview(request,state,key,base)
            self.originals();self.verify(state)
            if record.get('preview_digest') == key:
                write(base/'preview.json',record)
            return record

    def apply_preview(self,request,preview,state,attempt):
        result=native(self.blender,local(self.folder,state['model']),state['config'],'apply',attempt,operations=request['operations'],revision=request['operation_id'])
        actual_diff=[(i['instance_id'],i['matrix'],i['colours'],i['parent']) for i in result['state']['instances']]
        preview_rows={i['instance_id']:i for i in state['native']['instances']}
        preview_rows.update({d['instance_id']:d['after'] for d in preview['diff']})
        require(all(row[1:]==(preview_rows[row[0]]['matrix'],preview_rows[row[0]]['colours'],preview_rows[row[0]]['parent']) for row in actual_diff),'Applied result differs from selected native preview')
        native(self.blender,attempt/'scene.blend',result['config'],'verify',attempt/'reopen',expected=result['state'])
        native(self.blender,attempt/'scene.blend',result['config'],'verify_glb',attempt/'glb-readback',expected=result['state'],glb=str((attempt/'scene.glb').resolve()))
        info=glb_info(attempt/'scene.glb')
        require(set(info['instances'])=={b['instance_id'] for b in result['config']['instances']},'Export instance mapping mismatch')
        return self.build_state(attempt,result,state['number']+1,state), result['contacts']

    def apply(self,request,preview_digest,recover=False):
        schema(self.request_schema,request)
        key=digest(request);require(key==preview_digest,'Changed selection/content requires a new preview')
        op=local(self.folder,'operations/'+request['operation_id'])
        with self.lock(recover=recover):
            self.originals();state=self.head()
            if (op/'receipt.json').exists():
                receipt=read_json(op/'receipt.json');require(receipt['request']==request,'Operation ID/content conflict')
                self.verify(receipt['state'])
                destination=self.folder/'versions'/('v%08d.json'%receipt['state']['number'])
                if not destination.exists():
                    require(state['revision']==receipt['previous'],'Completed operation publication has a newer conflicting source')
                    write(destination,receipt['state'])
                else:
                    require(read_json(destination)==receipt['state'],'Completed operation does not match published version')
                if self.head()['revision']==receipt['state']['revision']:
                    self.retire_applied_draft(request,receipt['state'])
                return dict(replayed=True,revision=receipt['state']['revision'],operation_id=request['operation_id'])
            for receipt_file in (self.folder/'operations').glob('*/receipt.json'):
                require(read_json(receipt_file)['previous']!=state['revision'],
                        'A completed operation awaits publication; replay its original request')
            self.validate_selection(request,state)
            preview_file=self.folder/'previews'/key/'preview.json'
            require(preview_file.is_file(),'Selected preview not found')
            preview=read_json(preview_file)
            require(preview['request']==request,'Selected preview not found')
            if op.exists():
                require(read_json(op/'operation.json')['request']==request,'Operation ID/content conflict')
                require(recover,'Incomplete operation; explicit recover required, failed files retained')
            else:
                require(not recover,'No failed operation to recover');op.mkdir(parents=True)
                write(op/'operation.json',dict(request=request))
            attempt=op/('attempt-'+secrets.token_hex(5))
            try:
                next_state,contacts=self.apply_preview(request,preview,state,attempt)
                self.originals();self.verify(state)
                # Complete attempt first; the exclusive version file is the sole current-source publication.
                receipt=dict(request=request,previous=state['revision'],preview_digest=key,state=next_state,before=state['native'],contacts=contacts)
                write(op/'receipt.json',receipt)
                write(self.folder/'versions'/('v%08d.json'%next_state['number']),next_state)
                self.retire_applied_draft(request,next_state)
                return dict(replayed=False,revision=next_state['revision'],operation_id=request['operation_id'])
            except Exception as exc:
                if attempt.exists():write(attempt/('failure-'+secrets.token_hex(3)+'.json'),dict(error=str(exc),status='incomplete_not_current'))
                raise

    def retire_applied_draft(self,request,state):
        draft=self.draft();applied={digest(o) for o in request['operations']}
        remaining=[o for o in draft['operations'] if digest(o) not in applied]
        if remaining!=draft['operations']:
            base=self.remaining_draft_base(draft,state,remaining)
            write(self.folder/'drafts'/('d%08d.json'%(draft['number']+1)),dict(number=draft['number']+1,
                digest=self.draft_digest(remaining,base),operations=remaining,base_revision=base))

    def remaining_draft_base(self,draft,state,remaining):
        return state['revision']

    def build_state(self,folder,result,number,previous=None):
        relative=lambda p:Path(p).relative_to(self.folder).as_posix()
        revision=digest(dict(model=sha(folder/'scene.blend') if (folder/'scene.blend').exists() else sha(local(self.root,self.binding['config']['model'])),native=result['state'],number=number))
        state=dict(revision=revision,number=number,config=result['config'],native=result['state'],
            model=relative(folder/'scene.blend'),glb=relative(folder/'scene.glb'),plan_ref=self.binding['plan_ref'],frame=self.binding['frame'],files={})
        if not (folder/'scene.blend').exists():
            shutil.copyfile(local(self.root,self.binding['config']['model']),folder/'scene.blend')
        rows={r['instance_id']:r for r in result['state']['instances']}
        # Preserve old 0.1 contracts, IDs, unknowns and checks. Only actual instance/output records change.
        for i,source in enumerate(self.binding['receipts']):
            document=copy.deepcopy(source['document'])
            for item in document['instances']:
                if item['instance_id'] not in rows:continue
                row=rows[item['instance_id']]
                # Fit is retained; placement is solved from the evaluated world matrix.
                item['instance_revision']=row['instance_revision']
                item['placement']['matrix']=row['matrix']
            affected=any(item['instance_id'] in result.get('changed',[]) for item in document['instances'])
            if previous and affected:
                for check in document['checks']:
                    if check['status'] in ('passed','failed'):
                        check.update(status='not_checked',reason='New native instance/material source; previous evidence retained in history')
                        for k in ('evidence_ref','method','measured','threshold','unit'):check.pop(k,None)
                document['user_review']={'status':'pending'}
            document['receipt_id']=source['document']['receipt_id']+'.edit-'+revision[:12]
            for output in document['outputs']:
                if output['format'] in ('blend','glb'):
                    output['file_ref']='scene.'+output['format'];output['sha256']=sha(folder/('scene.'+output['format']))
            document['source_files']=[dict(file_ref='scene.blend',sha256=sha(folder/'scene.blend'),format='blend')]
            for format_name,purpose in (('blend','editable_scene'),('glb','runtime_exchange')):
                if not any(o['format']==format_name for o in document['outputs']):
                    document['outputs'].append(dict(artifact_id='instance-edit-'+format_name,format=format_name,file_ref='scene.'+format_name,
                        sha256=sha(folder/('scene.'+format_name)),purpose=purpose,
                        derivation=dict(asset_revision=document['asset_revision'],plan_ref=document['instances'][0]['plan_ref'])))
            require(not validate(read_json(local(self.root,self.binding['config']['plan'])),
                read_json(local(self.root,source['task'])),document),'Derived C3 invalid')
            write(folder/'records'/('%03d.json'%i),document)
        make_preview(folder,state)
        state['files']={relative(p):sha(p) for p in folder.rglob('*') if p.is_file() and p.name not in ('failure.json',)}
        return state

    def inverse_request(self):
        state=self.head();require(state['number']>0,'No applied version to undo')
        receipts=[read_json(p) for p in (self.folder/'operations').glob('*/receipt.json')]
        receipt=next(r for r in receipts if r['state']['revision']==state['revision'])
        old={r['instance_id']:r for r in receipt['before']['instances']};now={r['instance_id']:r for r in state['native']['instances']};ops=[]
        for original in receipt['request']['operations']:
            if original['type']=='transform':
                iid=original['instance_id'];ops.append(dict(type='transform',instance_id=iid,matrix=old[iid]['matrix'],support=old[iid]['support'],expected_revisions={iid:now[iid]['instance_revision']}))
            else:
                ids=[original['instance_id']] if original['scope']=='instance' else state['config']['material_groups'][original['group_id']]
                for iid in ids:
                    c=next(c for c in old[iid]['colours'] if c['key']==original['material_key'])
                    ops.append(dict(type='colour',scope='instance',instance_id=iid,material_key=c['key'],rgba=c['rgba'],expected_revisions={iid:now[iid]['instance_revision']}))
        return dict(edit_version='1',operation_id='undo-'+secrets.token_hex(8),base_revision=state['revision'],operations=ops)


def multiply(a,b):
    return [[sum(a[i][k]*b[k][j] for k in range(4)) for j in range(4)] for i in range(4)]


def inverse(a):
    rows=[list(row)+[float(i==j) for j in range(4)] for i,row in enumerate(a)]
    for i in range(4):
        pivot=max(range(i,4),key=lambda n:abs(rows[n][i]));require(abs(rows[pivot][i])>1e-12,'Singular fit matrix')
        rows[i],rows[pivot]=rows[pivot],rows[i];divisor=rows[i][i];rows[i]=[v/divisor for v in rows[i]]
        for j in range(4):
            if j!=i:
                coefficient=rows[j][i];rows[j]=[x-coefficient*y for x,y in zip(rows[j],rows[i])]
    return [row[4:] for row in rows]


def initialise(project,root,folder,blender):
    config,plan,receipts,inputs=load_project(project,root)
    folder=Path(folder).resolve();require(not folder.exists(),'Use a new edit-store directory')
    folder.mkdir(parents=True)
    binding=dict(project_root=str(Path(root).resolve()),inputs=inputs,config=config,receipts=receipts,
        plan_ref={k:plan[k] for k in ('project_id','scene_id','scene_revision')},frame=plan['coordinate_frame'])
    write(folder/'binding.json',binding);store=EditStore(folder,blender)
    result=native(blender,local(Path(root).resolve(),config['model']),config,'capture',folder/'initial')
    for b,row in zip(config['instances'],result['state']['instances']):
        old=next(i for source in receipts for i in source['document']['instances'] if i['instance_id']==b['instance_id'])
        expected=old['placement']['matrix']
        require(max(abs(expected[i][j]-row['matrix'][i][j]) for i in range(4) for j in range(4))<.0001,'C3/native placement conflict: '+b['instance_id'])
    native(blender,folder/'initial/scene.blend',result['config'],'verify',folder/'initial/reopen',expected=result['state'])
    native(blender,folder/'initial/scene.blend',result['config'],'verify_glb',folder/'initial/glb-readback',expected=result['state'],glb=str(folder/'initial/scene.glb'))
    info=glb_info(folder/'initial/scene.glb');require(set(info['instances'])=={b['instance_id'] for b in config['instances']},'Initial export mapping mismatch')
    state=store.build_state(folder/'initial',result,0);store.originals()
    write(folder/'versions/v00000000.json',state);return store.public()


def main():
    parser=argparse.ArgumentParser(description=__doc__);sub=parser.add_subparsers(dest='command',required=True)
    init=sub.add_parser('init');init.add_argument('project',type=Path);init.add_argument('--project-root',type=Path,required=True)
    for name in ('state','preview','apply','undo'):
        cmd=sub.add_parser(name)
        if name in ('preview','apply'):cmd.add_argument('request',type=Path)
        if name=='apply':cmd.add_argument('--preview-digest',required=True);cmd.add_argument('--recover',action='store_true')
    for cmd in sub.choices.values():cmd.add_argument('--store',type=Path,required=True);cmd.add_argument('--blender',type=Path,required=True)
    args=parser.parse_args()
    try:
        if args.command=='init':result=initialise(args.project,args.project_root,args.store,args.blender)
        else:
            store=EditStore(args.store,args.blender)
            if args.command=='state':result=store.public()
            elif args.command=='undo':result=store.inverse_request()
            elif args.command=='preview':result=store.preview(read_json(args.request))
            else:result=store.apply(read_json(args.request),args.preview_digest,args.recover)
        print(json.dumps(result,ensure_ascii=False));return 0
    except (ValueError,OSError) as exc:print(str(exc),file=sys.stderr);return 1


if __name__=='__main__':sys.exit(main())
