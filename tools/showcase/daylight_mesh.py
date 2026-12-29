"""Create display meshes from the same self-authored study as the stills, in a fresh background process."""
import hashlib
import json
from pathlib import Path
import runpy
import sys

import bpy
from mathutils import Matrix, Vector

out = Path(sys.argv[sys.argv.index('--')+1]).resolve()
out.mkdir(parents=True, exist_ok=False)
# Only the scene constructed here is eligible. Never export an open file.
study = runpy.run_path(str(Path(__file__).with_name('studio.py')))
assert bpy.app.background and Path(bpy.data.filepath) == out/'studio.blend'
bpy.context.view_layer.update()
objects = list(bpy.context.scene.objects)
roots = {o['asset_id']:o for o in objects if 'asset_id' in o}
assert set(roots) == {'CH-01','RG-01','SF-01'}
parts = {k:list(root.children_recursive) for k,root in roots.items()}
for ob in objects:
    if ob.type!='MESH' or ob.parent or ob.name.startswith(('地板','底板','北墙','室内顶面','影棚','柔光')):
        continue
    x,y,z = ob.location
    if ob.name.startswith(('窗','横框','石材窗台','过梁','百叶')) or x < -1.8:
        key = 'WN-01'
    elif ob.name.startswith('沙发毯') or ob.name.startswith('杆') and x>1.4 and z<.22:
        key = 'SF-01'
    elif ob.name.startswith(('画','墨','图','太阳','线','色','印','圆形')) or y>1.78:
        key = 'AR-01'
    elif ob.name.startswith('茶几') or y<0 and x>0 and x<1:
        key = 'CT-01'
    elif x>1.01:
        key = 'LT-01'
    else:
        key = 'PL-01'
    if ob.name.startswith('拼色'):
        key = 'AR-01'
    if ob.name.startswith(('树叶','枝','杆')) and ob.location.length < .001:
        key = 'CT-01' if ob.data.vertices[0].co.x>0 else 'PL-01'
    parts.setdefault(key,[]).append(ob)

# A second, fully synthetic apartment uses the same furniture plus these modular pieces.
wood, pale, white, black, green, rust, linen, edge = (
    study[k] for k in ('wood','oat','paper','black','green','rust','sofa_mat','edge'))
def kit(key, pieces):
    group = parts[key] = []
    for loc, dims, mat in pieces:
        if len(dims)==2:
            group.append(study['round_item'](key,loc,*dims,mat,edge=.004))
        else:
            group.append(study['block'](key,loc,dims,mat,min(.024,min(dims)*.14)))

def legs(dx,dy,height,mat=wood):
    return [((a*dx,b*dy,height/2),(.045,.045,height),mat) for a in (-1,1) for b in (-1,1)]

def table(key,x,y,h,mat):
    kit(key,legs(x/2-.07,y/2-.07,h-.05)+[((0,0,h-.025),(x,y,.05),mat)])
table('desk',1.45,.64,.75,edge)
table('table',1.6,.86,.76,wood)
table('low',.94,.62,.40,edge)
for name,tone in [('chair',green),('seat',rust)]:
    kit(name,legs(.18,.18,.42)+[((0,0,.45),(.49,.49,.085),tone),((0,.205,.62),(.49,.085,.43),tone)])
for name,h,x in [('chest',.55,.5),('cab',2.25,1.46),('counter',.89,1.48)]:
    kit(name,[((0,0,h/2),(x,.53,h),edge if name!='cab' else pale),
              ((0,0,h-.02),(x+.025,.55,.05),white),
              *[((s*x/4,-.265,h/2),(x/2-.015,.02,h-.07),white) for s in (-1,1)],
              *[((s*.075,-.29,h*.62),(.015,.025,.125),wood) for s in (-1,1)]])
kit('bed',[((0,0,.15),(1.76,2.06,.30),wood),((0,.98,.54),(1.8,.1,1.08),pale),
           ((0,0,.42),(1.72,1.92,.26),white),((0,-.28,.56),(1.74,1.39,.14),linen),
           ((0,-.62,.65),(1.75,.46,.05),green),
           *[((s*.415,.66,.625),(.74,.37,.16),white) for s in (-1,1)]])
kit('bench',[((0,0,.21),(1.32,.56,.42),green),((0,.23,.57),(1.32,.1,.40),green),
             ((-.6,0,.57),(.12,.56,.40),green)])
kit('basin',[((0,0,.39),(.87,.54,.78),edge),((0,0,.80),(.92,.58,.06),white),
             ((0,0,.84),(.22,.08),white),((0,.20,.94),(.017,.25),black)])
kit('mirror',[((0,0,1.54),(.79,.04,.98),wood),((0,-.024,1.54),(.73,.02,.92),study['sky'])])
kit('wc',[((0,.18,.37),(.43,.19,.74),white),((0,-.065,.21),(.21,.42),white),
          ((0,-.085,.43),(.225,.054),pale)])
kit('washer',[((0,0,.45),(.62,.64,.90),white),((0,-.324,.42),(.45,.021,.45),black),
              ((0,-.342,.42),(.34,.025,.34),study['sky']),((0,-.332,.81),(.44,.02,.075),wood)])
kit('range',[((0,0,.445),(1.15,.60,.89),white),((0,0,.90),(1.16,.61,.05),black),
             *[((s*.28,0,.933),(.16,.02),wood) for s in (-1,1)]])
kit('lamp',[((0,0,.03),(.125,.06),wood),((0,0,.205),(.018,.34),black),((0,0,.38),(.16,.19),white)])
kit('mat',[((0,0,.01),(2.3,1.7,.02),pale)])
kit('frame',[((0,0,1.54),(.61,.04,.90),wood),((0,-.026,1.54),(.55,.02,.84),white),
             ((0,-.044,1.6),(.36,.02,.5),rust)])
kit('door',[((0,0,2.30),(2.6,.45,.28),edge),
                              *[((x,0,1.08),(.87,.45,2.16),pale) for x in (-.865,.865)]])
cart = legs(.32,.18,.82,black)+[((0,0,h),(.73,.45,.035),wood) for h in (.11,.69)]
kit('cart',cart)
kit('cart2',cart+[((0,.20,.79),(.68,.025,.056),edge),*(( (s*.32,0,.036),(.06,.12,.072),black) for s in (-1,1))])
# Convert evaluated meshes once. Use the scene's diffuse colours without baking node graphs.
for mat in bpy.data.materials:
    mat.use_nodes = False
    mat.metallic = 0
    mat.roughness = .82
mesh_dir = out/'meshes'
mesh_dir.mkdir()
result = {}
for key, group in parts.items():
    root = roots.get(key)
    center = root.matrix_world.translation.copy() if root else Vector((0,0,0))
    verts = []
    bpy.ops.object.select_all(action='DESELECT')
    bpy.context.view_layer.objects.active = group[0]
    for ob in group:
        world = ob.matrix_world.copy()
        ob.parent = None
        ob.matrix_world = Matrix.Translation(-center) @ world
        ob.select_set(True)
    bpy.context.view_layer.update()
    bpy.ops.object.convert(target='MESH')
    for ob in group:
        verts.extend(ob.matrix_world @ v.co + center for v in ob.data.vertices)
    bounds = [[fn(v[i] for v in verts) for i in range(3)] for fn in (min,max)]
    file = mesh_dir/(key+'.glb')
    bpy.ops.export_scene.gltf(filepath=str(file),use_selection=True,export_format='GLB',
                              export_texcoords=False,export_tangents=False,export_animations=False,
                              export_cameras=False,export_lights=False,export_extras=False)
    result[key] = dict(bounds=bounds,center=list(center),sha=hashlib.sha256(file.read_bytes()).hexdigest(),
                       triangles=sum(len(ob.data.loop_triangles) for ob in group))

# Use the exact component orientations above for the inventory and repair views.
scene = bpy.context.scene
scene.cycles.samples=4
scene.cycles.max_bounces=2
scene.render.film_transparent=True
scene.render.image_settings.file_format='WEBP'
scene.render.image_settings.color_mode='RGBA'
scene.render.image_settings.quality=84
scene.camera=bpy.data.objects['iso']
for ob in scene.objects:
    if ob.type=='MESH':
        ob.hide_render=True
for key,group in parts.items():
    for ob in group:
        ob.hide_render=False
    a,b = map(Vector,result[key]['bounds'])
    target=(a+b)/2-Vector(result[key]['center'])
    proof=key in ('basin','cart','cart2')
    scene.render.resolution_x=scene.render.resolution_y=496 if proof else 160
    scene.camera.data.ortho_scale = (b-a).length*1.08
    for i,direction in enumerate([(3,-6,2.6),(-1,-2,8)][:2 if proof else 1]):
        scene.camera.location=target+Vector(direction)
        scene.camera.rotation_euler=(-Vector(direction)).to_track_quat('-Z','Y').to_euler()
        scene.render.filepath=str(mesh_dir/(key+str(i)+'.webp'))
        bpy.ops.render.render(write_still=True)
    for ob in group:
        ob.hide_render=True
(mesh_dir/'items.json').write_text(json.dumps(result,indent=2),encoding='utf8')
