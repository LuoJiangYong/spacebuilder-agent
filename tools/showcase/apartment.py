"""Two authored synthetic scenes. No project directory, user scene or service is an input."""
from collections import Counter
import hashlib
import json
import struct

ROOMS = dict(living='客厅', dining='餐厅', kitchen='厨房', study='书房', master='主卧',
             guest='次卧', child='儿童房', bath='卫生间', entry='玄关', south='南阳台', laundry='生活阳台')
LABELS = dict(zip(('CH-01','SF-01','RG-01','WN-01','AR-01','LT-01','PL-01','CT-01'),
                  ('休闲椅','沙发','地毯','百叶窗','组合画','落地灯','绿植','茶几')))
ITEMS = {
    'dining':[('table','餐桌',3.68,.12),('chair','餐椅',3.25,.84),('chair','餐椅',4.08,.84),
              ('chair','餐椅',3.25,-.60,180),('chair','餐椅',4.08,-.60,180),('cart','餐车',5.09,-1.28),
              ('low','茶几',2.47,-1.42),('seat','木椅',5.03,.12,-90)],
    'kitchen':[('range','灶台',6.29,1.52),('counter','操作台',7.64,1.52),('cab','储物柜',8.08,.15,-90),
               ('basin','洗涤池',7.97,-1.41,-90)],
    'study':[('desk','书桌',-4,1.42),('seat','书椅',-4,.74,180),('cab','书柜',-4.92,-.42,90),
             ('mat','编织毯',-3.63,-.56),('chest','边柜',-2.55,-1.47)],
    'master':[('bed','双人床',-3.05,4.75),('chest','床头柜',-4.25,5.48),('chest','床头柜',-1.85,5.48),
              ('lamp','床头灯',-4.25,5.48,0,.56),('cab','大衣柜',-4.86,3.23,90),('mat','床尾毯',-2.84,3.17)],
    'guest':[('bed','客床',.73,4.65),('chest','床边柜',-.48,5.3),('cab','客衣柜',1.97,3.32,-90),
             ('frame','小幅画',.76,5.85),('mat','地毯',.32,3.05)],
    'child':[('bed','儿童床',3.83,4.61),('desk','学习桌',5.23,3.59,-90),('seat','学习椅',4.55,3.25,-90),
             ('cab','衣柜',5.21,4.95,-90),('mat','游戏垫',3.73,3.24)],
    'bath':[('basin','台盆',6.58,5.56),('mirror','镜柜',6.59,5.85),('wc','坐便器',7.85,5.45),
            ('chest','收纳柜',7.92,3.34,-90)],
    'entry':[('door','门厅柜',3.65,1.61),('frame','挂画',4.81,2.21)],
    'south':[('bench','转角卡座',-1.24,-3.26,180),('seat','阳台椅',1.12,-3.12,180),
             ('low','矮桌',-.06,-2.74),('chest','阳台柜',1.65,-2.61,-90)],
    'laundry':[('washer','洗衣机',7.97,-3.26,180),('basin','洗衣池',7.14,-3.27,180),
               ('counter','家政台',6.17,-3.27,180),('cab','高柜',4.86,-3.28,180)]
}


def ring(x,y,w,h):
    return [[x,y],[x+w,y],[x+w,y+h],[x,y+h]]


def structure(full):
    walls = [(x,1.88,w,.14) for x,w in ((2.21,.94),(4.15,1.42),(5.57,2.91))]
    walls += [(-5.32,1.88,2.88,.14),(-1.48,1.88,3.69,.14),(-5.32,5.9,13.8,.12),
              (-5.32,-2.1,.12,8.1),(8.38,-3.72,.12,9.7),(-5.32,-2.1,3.4,.12),
              (-2.05,-2,.12,1.1),(-2.05,.11,.12,1.79),(5.52,-2,.12,1.1),(5.52,.2,.12,1.68),
              (-1.04,2,.12,4),(2.28,2,.12,4),(5.57,2,.12,1.13),(5.57,4.03,.12,1.96),
              (-2.05,-3.72,.12,1.72),(1.94,-3.72,.12,1.72),(3.97,-3.72,.12,1.72),
              (2,-2.1,4,.12),(6.9,-2.1,1.5,.12)]
    floor = [[-5.32,-2.1],[-2.05,-2.1],[-2.05,-3.72],[2.06,-3.72],[2.06,-2.1],
             [3.97,-2.1],[3.97,-3.72],[8.5,-3.72],[8.5,6.02],[-5.32,6.02]]
    glass = [[[-2,-3.64],[2,-3.64]],[[4,-3.64],[8.4,-3.64]]]
    if not full:
        walls,floor,glass = [(-2,1.88,4,.12)],ring(-2,-2,4,4),[]
    return dict(height=2.58,floor=floor,glass=glass,walls=[dict(points=ring(*w),holes=[]) for w in walls])


def drawing(layout, media, rows):
    from PIL import Image, ImageDraw
    scale=125
    x0,y0 = [min(p[n] for p in layout['floor']) for n in (0,1)]
    x1,y1 = [max(p[n] for p in layout['floor']) for n in (0,1)]
    origin = [40-x0*scale,40+y1*scale]
    image = Image.new('RGB',(int((x1-x0)*scale+80),int((y1-y0)*scale+80)),'white')
    draw = ImageDraw.Draw(image)
    def coords(points):
        return [(origin[0]+x*scale,origin[1]-y*scale) for x,y,*_ in points]
    for wall in layout['walls']:
        draw.polygon(coords(wall['points']), fill='#506574')
    for pair in layout['glass']:
        draw.line(coords(pair),fill='#178e93',width=4)
    for row in rows:
        (x,y),(u,v)=coords(row['bounds'])
        draw.rectangle((x,v,u,y),outline='#6d9799',width=2)
        draw.text((x+2,v+2),row['id'],'#3f515f')
    image.save(media/'plan.png')
    layout.update(cad='plan.png',registration=dict(origin=origin,scale=scale,probes=4,error=0))


def transform(x=0,y=0,z=0,angle=0):
    c,s={0:(1,0),90:(0,1),-90:(0,-1),180:(-1,0)}[angle]
    return [[c,-s,0,x],[s,c,0,y],[0,0,1,z],[0,0,0,1]]


def matrix_bounds(bounds, mat):
    points = [tuple(sum(a*b for a,b in zip(r,(*p,1))) for r in mat[:3]) for p in bounds]
    return [[f(x) for x in zip(*points)] for f in (min,max)]


def digest(value):
    return hashlib.sha256(json.dumps(value,sort_keys=True).encode()).hexdigest()


def metadata(blob):
    length = struct.unpack_from('<I',blob,12)[0]
    info=json.loads(blob[20:20+length])
    if blob[:4]!=b'glTF' or any('uri' in obj for k in ('images','buffers') for obj in info.get(k,[])):
        raise ValueError('Expected self-contained display mesh')
    return dict(meshes=len(info['meshes']),materials=len(info.get('materials',[])),images=len(info.get('images',[])))


def assemble(meshes, media, full):
    specs = json.loads((meshes/'items.json').read_text('utf8'))
    rows,library,counts=[],{},Counter()
    rooms = ROOMS if full else dict(living='客厅')
    layout = structure(full)
    def add(room,code,label,x=None,y=None,angle=0,z=0):
        meta=specs[code]
        if x is None:
            x,y,z=meta['center']
        mat=transform(x,y,z,angle)
        counts[code]+=1
        ident=code if code in LABELS else f'{code}-{counts[code]:02d}'
        key = meta['sha']
        raw = (meshes/(code+'.glb')).read_bytes()
        if hashlib.sha256(raw).hexdigest()!=key:
            raise ValueError('Display mesh changed')
        if not (media/key).exists():
            (media/key).write_bytes(raw)
        fit=transform()
        bounds=matrix_bounds([[v-c for v,c in zip(p,meta['center'])] for p in meta['bounds']],mat)
        state = 'failed' if code=='cart' else 'not_checked'
        reason = '餐车缺少推杆与滚轮，需要局部复验。' if code=='cart' else '合成展示件，未作实物外形验收。'
        batch=min(4,list(rooms).index(room)//2) if full else 0
        row = dict(id=ident,label=label,asset=code,room=room,batch=batch,placement=mat,synthetic=True,
                   fit=fit,normalization=fit,bounds=bounds,model=key,sha=key,task=code,
                   file=code+'.glb',display_error_m=0,version='演示 1',adoption='pending',
                   checks=[dict(id='shape',status=state,reason=reason)],references=[])
        rows.append(row)
        extent=[b-a for a,b in zip(*meta['bounds'])]
        kind = '茶几' if code in ('CT-01','low') else '座椅' if code in ('chair','seat') else label
        category = '桌椅' if kind in ('茶几','座椅','书桌','餐桌') else '柜体' if '柜' in label else '家具与陈设'
        library.setdefault(code,dict(key=code,label=label,category=category,kind=kind,room=room,frame={},
                                     instances=[],extent=extent,placement=extent,provider='自建合成场景',format='GLB',reasons=[reason],
                                     style='原木',allowed=True,sha=key,shape=state,modifiers=[],version=row['version'],
                                     state='repair' if code=='cart' else 'reuse',**metadata(raw)))['instances'].append(ident)
    for code,label in LABELS.items():
        add('living',code,label)
    if full:
        for room,group in ITEMS.items():
            for args in group:
                add(room,*args)
        (media/specs['cart2']['sha']).write_bytes((meshes/'cart2.glb').read_bytes())
    drawing(layout,media,rows)
    batches=[]
    for i in range(1+max(r['batch'] for r in rows)):
        names=[v for j,v in enumerate(rooms.values()) if min(4,j//2)==i]
        batches.append(dict(label='、'.join(names),model='合成展示件',scene_id=f'DEMO-{i+1}',
                            scene_revision='v1',report='仅作操作示范',sha=digest([r for r in rows if r['batch']==i])))
    revision=digest([batches,layout])
    data = dict(label='合成整屋' if full else '日光客厅',rooms=rooms,layout=layout,
                rows=rows,revision=revision,files=len(library)+1,batches=batches,assumed=True)
    if full:
        data['library']=dict(items=list(library.values()),rooms=rooms,basis='合成示范')
    return data
