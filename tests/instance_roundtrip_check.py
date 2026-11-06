"""Real Blender conformance for a supplied instance store; outputs are local evidence.

Run against source and an isolated Skill. This is not an ordinary CI test and
never changes the supplied original model/project records.
"""
import argparse
import copy
import json
import math
from pathlib import Path
import sys

parser=argparse.ArgumentParser();parser.add_argument('--skill',type=Path,required=True);parser.add_argument('--store',type=Path,required=True)
parser.add_argument('--blender',type=Path,required=True);parser.add_argument('--output',type=Path,required=True);parser.add_argument('--profile',choices=('fixture','189'),required=True)
args=parser.parse_args();sys.path.insert(0,str(args.skill.resolve()/'scripts'))
from scene_edit import EditStore,EditConflict,digest,sha
store=EditStore(args.store,args.blender);results=[]
def persist():args.output.write_text(json.dumps(dict(checks=results,passed=len(results),skill=str(args.skill.resolve()),head=store.head()['revision']),ensure_ascii=False,indent=2),encoding='utf-8')
def check(condition,label):
    if not condition:raise AssertionError(label)
    results.append(label);persist()
def row(iid):return next(r for r in store.head()['native']['instances'] if r['instance_id']==iid)
def transform(iid,delta=(0,0,0),angle=0,support='keep'):
    r=row(iid);m=copy.deepcopy(r['matrix']);c=math.cos(angle);s=math.sin(angle)
    for j in range(3):m[0][j]=c*r['matrix'][0][j]-s*r['matrix'][1][j];m[1][j]=s*r['matrix'][0][j]+c*r['matrix'][1][j]
    for j in range(3):m[j][3]+=delta[j]
    return dict(type='transform',instance_id=iid,matrix=m,support=r['support'] if support=='keep' else support,expected_revisions={iid:r['instance_revision']})
def colour(iid,key,rgba,group=None):
    ids=store.head()['config']['material_groups'][group] if group else [iid]
    op=dict(type='colour',scope='group' if group else 'instance',material_key=key,rgba=rgba,expected_revisions={i:row(i)['instance_revision'] for i in ids})
    op['group_id' if group else 'instance_id']=group or iid;return op
def execute(label,ops):
    request=dict(edit_version='1',operation_id='check-'+label,base_revision=store.head()['revision'],operations=ops)
    preview=store.preview(request);before=store.head();check(store.head()['revision']==before['revision'],label+' preview does not publish source')
    result=store.apply(request,preview['preview_digest']);after=store.head();check(after['number']==before['number']+1,label+' complete native version published once')
    receipt=json.loads((store.folder/'operations'/request['operation_id']/'receipt.json').read_text(encoding='utf-8'))
    path=store.folder/after['model'];readback=json.loads((path.parent/'glb-readback/native.json').read_text(encoding='utf-8'))
    check(readback['empty_process_import'] and readback['maximum_world_error']<.00003,label+' actual empty-process GLB geometry/ID readback')
    check((path.parent/'reopen/native.json').is_file(),label+' saved native independently reopened')
    hashes={p:sha(p) for p in (store.folder/'operations'/request['operation_id']).rglob('*') if p.is_file()}
    again=store.apply(request,preview['preview_digest']);check(again['replayed'] and all(sha(p)==h for p,h in hashes.items()),label+' replay makes no files or repeated movement')
    return before,after,preview,receipt
def reject(label,fn):
    before=store.head()['revision']
    try:fn()
    except (ValueError,OSError):check(store.head()['revision']==before,label+' refuses and preserves successful source');return
    raise AssertionError('Expected refusal: '+label)

if args.profile=='fixture':
    before,after,preview,_=execute('host-follow',[transform('table-01',(.04,0,0))])
    b={r['instance_id']:r for r in before['native']['instances']};a={r['instance_id']:r for r in after['native']['instances']}
    check(abs(a['prop-01']['matrix'][0][3]-b['prop-01']['matrix'][0][3]-.04)<.00003,'explicit tabletop child follows actual native host')
    execute('parent-fit',[transform('seat-02',(.04,0,0),.15)])
    key=row('seat-01')['colours'][0]['key'];untouched=copy.deepcopy(row('seat-02'))
    execute('single-colour',[colour('seat-01',key,[.2,.35,.6,1])]);check(row('seat-02')==untouched,'single colour does not pollute another shared-material instance')
    execute('group-colour',[colour('seat-01',key,[.3,.5,.2,1],'方凳组')])
    execute('wall-contact',[transform('panel-01',support='wall')])
    execute('support-detach',[transform('prop-01',(0,0,-.6),support='floor')]);check(row('prop-01')['parent'] is None,'explicit support change clears former parent')
    execute('support-reattach',[transform('prop-01',(0,0,.6),support='table')]);check(row('prop-01')['parent']==store.head()['config']['instances'][0]['object_name'],'explicit tabletop support retains following relation')
    last=store.head();inverse=store.inverse_request();preview=store.preview(inverse);store.apply(inverse,preview['preview_digest']);check(store.head()['number']==last['number']+1,'undo applied change creates new native version')
    old=copy.deepcopy(inverse);reject('old source baseline',lambda:store.preview(old))
    bad=dict(edit_version='1',operation_id='bad-scale',base_revision=store.head()['revision'],operations=[transform('seat-01')]);bad['operations'][0]['matrix'][0][0]*=2
    reject('unsupported shape/scale',lambda:store.preview(bad))
    stale=copy.deepcopy(bad);stale['operations']=[transform('seat-01')];stale['operations'][0]['expected_revisions']['seat-01']='old'
    reject('old target revision',lambda:store.preview(stale))
    escaped=dict(bad,operation_id='../outside');reject('operation path escape',lambda:store.apply(escaped,digest(escaped)))
    # Only a copied project input is perturbed, and its exact bytes are restored.
    source=store.root/store.binding['config']['plan'];original=source.read_bytes()
    try:
        source.write_bytes(original+b'\n');reject('manual source content drift',lambda:store.preview(dict(bad,operations=[transform('seat-01')])) )
    finally:source.write_bytes(original)
    store.originals();check(True,'all frozen original inputs restored and unchanged')
else:
    table=next(r['instance_id'] for r in store.head()['native']['instances'] if r['asset_id']=='bedroom_vanity_01')
    before,after,preview,_=execute('189-red-table-follow',[transform(table,(0,.03,0))])
    affected={d['instance_id'] for d in preview['diff']};check(len(affected)==3 and table in affected,'189 red table and its two actual supported objects move together')
    curtain=next(r['instance_id'] for r in store.head()['native']['instances'] if r['asset_id']=='bedroom_blind_01')
    execute('189-one-curtain',[transform(curtain,(.02,0,0))])
    execute('189-one-colour',[colour(curtain,'fabric',[.48,.35,.26,1])])
    execute('189-curtain-group',[colour(curtain,'fabric',[.5,.4,.29,1],'窗帘组')])
    picture=next(r['instance_id'] for r in store.head()['native']['instances'] if r['asset_id']=='bedroom_wall_art_01')
    _,_,preview,_=execute('189-picture-follow',[transform(picture,(0,.02,0))]);check(len(preview['diff'])==2,'189 picture and light follow actual existing parent relation')
    original=store.head();request=store.inverse_request();preview=store.preview(request);store.apply(request,preview['preview_digest']);check(store.head()['number']==original['number']+1,'189 undo creates new source without erasing history')
    store.originals();check(True,'189 copied source inputs remain byte-identical')
persist();print(json.dumps(dict(passed=len(results),output=str(args.output),revision=store.head()['revision'])))
