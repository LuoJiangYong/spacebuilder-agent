"""Workbench fixtures for the two generated rooms. No production operation or actual adoption is recorded."""
import json
from collections import Counter

from apartment import digest, matrix_bounds, transform


def measures(data, rows):
    layout = data['layout']
    walls = layout['walls']
    info = dict(id='entry-opening',names=['左墙','右墙','厨房墙'],indices=[0,1,2],
                profiles=[w['points'] for w in walls[:3]],sides=[1.88,2.02],line='D1',
                start=3150,width=1000,seam=5570,guard=4505,low=3000,high=3400,
                cabinet_bounds=rows['door-01']['bounds'],cabinet='门厅柜',gap=[3220,4080],
                affected=[dict(label='挂画',gap=355,bounds=rows['frame-02']['bounds'])])
    contacts={}
    for name,r in rows.items():
        z=r['bounds'][0][2]
        host,plane=('地面',0)
        if name in ('CH-01','CT-01'):
            host,plane='地毯',.028
        if name=='lamp-01':
            host,plane='床头柜',.555
        wall = r['asset'] in ('frame','mirror','AR-01')
        contacts[name]=dict(host='挂装面待核' if wall else host,sign=1 if wall else -1,axis=1 if wall else 2,
                            patches=[],hits=0 if wall else 1,total=1,low=z-plane,high=z-plane,
                            state='missing' if wall else 'gap' if z-plane>.001 else 'touch')
    for code,ident in [('door','door-01'),('bench','bench-01')]:
        contacts[code]=contacts[ident]
    cal = dict(blender='5.3.0',build='合成几何示意',basis=data['revision'],contacts=contacts,
        opening=dict(asset='door',name='门厅柜',bounds=info['cabinet_bounds'],gap=[3.22,4.08],ends=[3.15,4.15],
                     width=1,available=.86,height=2.16,shift=0,overlap=.86,deficit=.14,spill=0,
                     jambs=info['names'][:2],profile=[[z,3.22,4.08] for z in (.2,1.2,2.1)],
                     back=.045,depth=.45,top=2.44,parts=3),
        corner=dict(asset='bench',name='转角卡座',bounds=rows['bench-01']['bounds'],parts=3,
                    wings=[dict(axis=0,angle=0,host='侧边界',z=.3,stations=[-3.54,-3.3,-2.98],plane=-1.93,gaps=[.03]*3),
                           dict(axis=1,angle=0,host='南窗框',z=.3,stations=[-1.9,-1.3,-.58],plane=-3.64,gaps=[.1]*3)]),
        drawing=dict(layer='示意底图',origin=[0,0],units_per_m=1000,snap=.005,line='D1',jambs=info['names'][:2],
                     edges=[[3.15,1.88],[4.15,1.88]],anchors=[dict(xy=p,matched=True,segment=i,error=0)
                        for i,p in enumerate(layout['floor'][::3])]),
        structure=dict(levels=[[-.165,-.005],[-.005,0],[2.58,2.74]],walls=[dict(index=i) for i in range(len(walls))],
                       storey=2.74,clear=2.58,closure=0,surfaces=['楼板','饰面','顶板示意'],floor_error=0,
                       ceiling_error=0,glass=[dict(error=0)]*2,missing=[]))
    return info,cal


def scenarios(data,mesh,full):
    revision = data['revision']
    rows = {r['id']:r for r in data['rows']}
    models = json.loads((mesh/'items.json').read_text('utf8'))
    signature=digest(['demo',revision])
    default=dict(x=0,y=0,angle=0,tint='#ffffff')
    chair=rows['CH-01']
    subject=rows['chair-02'] if full else chair
    initial=dict(head='initial',base=revision,changes={},history=[])
    ids=[subject['id']]+[k for k,r in rows.items() if r!=subject and r['asset'] not in
                         ('WN-01','door','mirror','AR-01','frame','PL-01','LT-01','RG-01')]
    book=dict(data=data,furniture=dict(initial,ids=ids),stills=True,walkthrough=True,
              preview=dict(id=subject['id'],readonly=True,pinned='color',versions=[
                  dict(revision='base',exists=True,tint='#ffffff',model=subject['sha']),
                  dict(revision='color',exists=True,current=True,tint='#3a8d81',model=subject['sha'],
                       previous=dict(revision='base',tint='#ffffff'),view=dict(eye=[1.3,.85,1.3]))]))
    cases=[]
    def trial(ident,name,x,y,tint='#ffffff',a='底版',left=None):
        row=rows[ident]
        placement=[line[:] for line in row['placement']]
        placement[0][3]+=x/1000
        placement[1][3]+=y/1000
        case=dict(id=ident,kind='furniture',a=a,b=name,placement=placement,sha=row['sha'],
                  bounds=matrix_bounds(row['bounds'],transform(x/1000,y/1000)),
                  values=dict(default,x=x,y=y,tint=tint))
        if left:
            case.update(left=left,previous=left['values'])
        cases.append(case)
    trial(subject['id'],'试摆',120,-95)
    trial(subject['id'],'试色',120,-95,'#3a8d81')
    trial(subject['id'],'试色',120,-95,'#3a8d81','试摆',cases[0])
    fixes={}
    if full:
        info,cal=measures(data,rows)
        data['calibration']=cal
        book['opening']=dict(initial,info=info)
        options={k:{rows[k]['asset']:k} for k in ids}
        for k in ids:
            if rows[k]['asset'] in ('chair','seat'):
                options[k].update(chair='chair-01',seat='seat-01')
            if rows[k]['asset'] in ('CT-01','low'):
                options[k].update({'CT-01':'CT-01','low':'low-01'})
            options[k][rows[k]['asset']]=k
        book['furniture']['trials']=options
        for ident,code,mode,label,detail in [('cart-01','cart2','repair','餐车','补足推杆和滚轮，保留两层托盘。'),
                                             ('basin-02','basin','evidence','洗衣池','从正面和俯面回看池体和龙头。')]:
            views=[dict(label=name,original=rows[ident]['asset']+str(i)+'.webp',candidate=code+str(i)+'.webp')
                   for i,name in enumerate(('正面','上方'))]
            fixes[ident]=dict(id=ident,mode=mode,views=views,reason=detail,limit='示范记录 · 现场待核',
                              parts=[dict(label=label,changed=mode=='repair',note=detail,material='展示材质')],
                              samples=0,total='—',scores=dict(reference='—',surface='—',readability='—'),meets=False,
                              sha=models[code]['sha'],version='局部修改' if mode=='repair' else '原件补证',
                              triangles=models[code].get('triangles','—'))
        data['recheck']=dict(items=list(fixes.values()),rubric=dict(floor_each=7,floor_weighted=8),scene='演练分支')
        cases.append(dict(id='cart-01',kind='repair',a='底版',b='餐车修复',**{
            k:fixes['cart-01'][k] for k in ('version','sha','reason','limit')}))
        def opening(start):
            return dict(ends=[start,start+1000],length=4570-start,overlap=max(0,min(start+1000,4080)-max(start,3220)),
                        clearance=3505-start)
        cases.append(dict(id=info['id'],kind='opening',a='底版',b='开口试改',indices=[0,1],
                          profiles=info['profiles'],sides=info['sides'],affected=['frame-02'],
                          original=opening(3150),proposed=opening(3290)))
        book['library/choices']=dict(head='start',history=[])
        def change(key,source,tag,x):
            r=rows[source]
            pose=transform(x/1000,0)
            pose[0][3]+=rows[key]['placement'][0][3]
            pose[1][3]=rows[key]['placement'][1][3]
            pose[2][3]=rows[key]['placement'][2][3]
            bounds=matrix_bounds(r['bounds'],transform(*[pose[i][3]-r['placement'][i][3] for i in range(3)]))
            return dict(id=key,source=source,revision=tag,sha=r['sha'],values=dict(default,x=x),placement=pose,bounds=bounds)
        changes=[change('CT-01','low-01','茶几换型',420),change('chair-02','chair-02','餐椅单件',100),
                 change('chair-01','chair-01','手动平移',-70)]
        manual=dict(changes[2],x=-70,y=0)
        current=dict(objects=changes,measured={i['id']:i for i in changes},revision='演示合版',manual=True,model=digest(changes))
        book['merge']=dict(initial,current=current,choices=changes[:2],manual=manual,mode='rehearsal',issues=[])
    sources=['合成平面底图','展示模型清单','家具摆放记录']
    items=[dict(key='scale',target='示意平面',group='basis',label='现场尺度待确认',stage='waiting',result='assumed',
                detail='合成场景使用设计值。',next='演练补证并查看校准。')]
    for r in sorted(rows.values(),key=lambda r:r['id'] not in fixes):
        fix=fixes.get(r['id'])
        item=dict(key=r['id'],instance=r['id'],group='shape',target=r['label'],room=r['room'],asset=r['asset'],
                  result=r['checks'][0]['status'],stage='open',detail=r['checks'][0]['reason'],next='查看物件并登记核对意见。')
        if fix:
            item.update(stage='ready',proof=dict(fix,views=len(fix['views'])))
        items.append(item)
    if full:
        items[0]['tab']='base'
        for name,contact in cal['contacts'].items():
            if name in rows and contact['state']=='missing':
                items.append(dict(key='support-'+name,instance=name,group='support',room=rows[name]['room'],
                                  result='missing',stage='open',tab='contacts',detail='挂装依据待补。',next='回看支撑面。'))
    report=dict(state='current',head='demo',version=revision,items=items,events=[],sources=sources,
                missing=['需要独立现场实测'],summary=dict(
                    definitions=Counter({r['asset']:r['checks'][0]['status'] for r in rows.values()}.values()),
                    instances=Counter(r['checks'][0]['status'] for r in rows.values()),
                    contacts=Counter(cal['contacts'][k]['state'] for k in rows) if full else {}))
    book['quality']=report
    for i,c in enumerate(cases):
        c.update(signature=signature,revision=f'demo-{i+1}',model=digest(c),state='current',synthetic=True)
        book['comparison/'+str(i)]=c
    book['comparison']=dict(review=revision,signature=signature,cases=cases,base=revision,resume=True,handoff=True,merge=full)
    objects={k:dict(shape=r['checks'][0]['status'],support=cal['contacts'][k]['state'] if full else 'missing',
                    recheck=fixes.get(k)) for k,r in rows.items()}
    stills=[dict(id=view,label=title,state='current',subjects=list(rows)[:8]) for view,title in
            [('iso','日光客厅 · 轴测'),('plan','日光客厅 · 俯视'),('room','日光客厅 · 室内')]]
    book['versions']=dict(state='current',base=revision,signature=signature,objects=objects,cases=cases,captures=[],
                          stills=dict(views=stills,state='current'),walkthrough=dict(view='room',state='current'),
                          selection=dict(kind='demo',revision='底版',model=revision))
    book['handoff']=dict(state='current',facts=dict(intake=dict(project=data['label'],count=len(sources),scale='assumed',
         missing=report['missing']),quality=dict(batches=len(data['batches']),rooms=len(data['rooms']),instances=len(rows),
         files=data['files'],events=0,findings=len(items),verified=0),versions=dict(cases=len(cases),galleries=1,original_movie=True)))
    return book
