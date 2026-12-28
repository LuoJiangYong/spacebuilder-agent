"""Build an original, self-contained lighting study. Run in an empty background Blender."""
import math
from math import pi, sin, cos
from pathlib import Path
import random
import sys

import bpy
from mathutils import Vector

out = Path(sys.argv[sys.argv.index('--') + 1]).resolve()
assert bpy.app.background and bpy.app.version == (5, 3, 0) and bpy.app.build_hash == b'02f0899d78e3'
assert not bpy.data.filepath and not (out/'studio.blend').exists()
random.seed(610)
bpy.ops.wm.read_factory_settings(use_empty=True)
bpy.context.preferences.filepaths.file_preview_type = 'NONE'
scene = bpy.context.scene
scene['spacebuilder_ui_language'] = 'zh-CN'
scene['spacebuilder_auto_panel'] = True
scene.unit_settings.system = 'METRIC'
scene.render.engine = 'CYCLES'
scene.cycles.max_bounces = 5
scene.cycles.diffuse_bounces = 3
scene.cycles.use_denoising = True
scene.cycles.sample_clamp_indirect = 5
scene.render.image_settings.file_format = 'PNG'
scene.render.image_settings.color_mode = 'RGB'
scene.render.resolution_percentage = 100
scene.view_settings.view_transform = 'AgX'
scene.view_settings.look = 'AgX - Medium High Contrast'
scene.world = bpy.data.worlds.new('Softbox')
scene.world.color = (.68, .72, .81)
scene.view_settings.exposure = .18
objects = bpy.context.collection.objects


def color(hex_rgb):
    return [((v/255+.055)/1.055)**2.4 if v > 10 else v/3294.6 for v in bytes.fromhex(hex_rgb)] + [1.0]


def material(name, rgb, pattern='', roughness=.6, glow=0):
    mat = bpy.data.materials.new(name)
    mat.diffuse_color = color(rgb)
    nodes, link = mat.node_tree.nodes, mat.node_tree.links.new
    shader = nodes.get('Principled BSDF')
    shader.inputs['Base Color'].default_value = color(rgb)
    shader.inputs['Roughness'].default_value = roughness
    if glow:
        shader.inputs['Emission Color'].default_value = color(rgb)
        shader.inputs['Emission Strength'].default_value = glow
    if pattern:
        wood = pattern == 'wood'
        noise = nodes.new('ShaderNodeTexNoise')
        noise.inputs['Scale'].default_value = 5 if wood else (87 if pattern=='rug' else 118)
        noise.inputs['Detail'].default_value = 4
        vec = nodes.new('ShaderNodeTexCoord')
        scale = nodes.new('ShaderNodeVectorMath')
        scale.operation = 'MULTIPLY'
        scale.inputs[1].default_value = (1, 15, 9) if wood else (1, 1, 1)
        link(vec.outputs['Object'], scale.inputs[0])
        link(scale.outputs[0], noise.inputs['Vector'])
        bump = nodes.new('ShaderNodeBump')
        bump.inputs['Strength'].default_value = .23 if wood else .68
        bump.inputs['Distance'].default_value = .002 if wood else .017
        link(noise.outputs['Fac'], bump.inputs['Height'])
        link(bump.outputs[0], shader.inputs['Normal'])
        if wood:
            ramp = nodes.new('ShaderNodeValToRGB')
            for stop, value, pos in zip(ramp.color_ramp.elements, (.43, 1.32), (.22, .79)):
                stop.position = pos
                stop.color = [c*value for c in color(rgb)[:3]]+[1]
            link(noise.outputs['Fac'], ramp.inputs[0])
            link(ramp.outputs[0], shader.inputs['Base Color'])
        else:
            shader.inputs['Sheen Weight'].default_value = .09
    return mat


def shape(name, verts, faces, mat, loc=(0, 0, 0), parent=None, smooth=False):
    mesh = bpy.data.meshes.new(name)
    mesh.from_pydata(verts, [], faces)
    mesh.materials.append(mat)
    if smooth:
        for f in mesh.polygons:
            f.use_smooth = True
    obj = bpy.data.objects.new(name, mesh)
    objects.link(obj)
    obj.parent, obj.location = parent, loc
    return obj


def block(name, loc, dims, mat, edge=.004, parent=None):
    x, y, z = [d*.5 for d in dims]
    verts = [(u, v, w) for w in (-z,z) for u,v in [(-x,-y),(x,-y),(x,y),(-x,y)]]
    faces = [(0,3,2,1),(4,5,6,7)] + [(i,(i+1)%4,4+(i+1)%4,4+i) for i in range(4)]
    obj = shape(name, verts, faces, mat, loc, parent)
    if edge:
        bevel = obj.modifiers.new('倒角', 'BEVEL')
        bevel.width = edge
        bevel.segments = 4
        bevel.harden_normals = True
    return obj


def round_item(name, loc, radius, height, mat, top=None, edge=.008, parent=None):
    n = 48
    verts = [(r*cos(a*2*pi/n),r*sin(a*2*pi/n),z) for r,z in [(radius,-height/2),(radius if top is None else top,height/2)] for a in range(n)]
    faces = [(i,(i+1)%n,n+(i+1)%n,n+i) for i in range(n)]
    faces += [tuple(reversed(range(n))),tuple(range(n,2*n))]
    obj = shape(name, verts, faces, mat, loc, parent)
    for f in obj.data.polygons[:n]:
        f.use_smooth = True
    if edge:
        bev = obj.modifiers.new('弧边','BEVEL')
        bev.width, bev.segments = edge, 4
        bev.harden_normals = True
    return obj


def branch(a, b, radius, mat):
    a,b = Vector(a), Vector(b)
    obj = round_item('杆',(a+b)/2,radius,(b-a).length,mat,edge=0)
    obj.rotation_euler = (b-a).to_track_quat('Z','Y').to_euler()


def cushion(name, loc, size, mat, parent=None, exponent=.42, turn=(0,0,0)):
    # A closed superellipsoid, with broad flat panels and rolled edges.
    def power(v):
        return math.copysign(abs(v)**exponent, v)
    m,n = 48,24
    x,y,z = (v/2 for v in size)
    verts = []
    for i in range(1,n):
        v = i*pi/n - pi/2
        for j in range(m):
            u = j*2*pi/m
            verts.append((x*power(cos(v)*cos(u)),y*power(cos(v)*sin(u)),z*power(sin(v))))
    faces = []
    for i in range(n-2):
        for j in range(m):
            a,b = i*m+j,i*m+(j+1)%m
            faces.append((a,b,b+m,a+m))
    for sign in (-1,1):
        start = 0 if sign<0 else (n-2)*m
        for j in range(m):
            a,b = start+j,start+(j+1)%m
            faces.append((b,a,len(verts)) if sign<0 else (a,b,len(verts)))
        verts.append((0,0,z*sign))
    obj = shape(name,verts,faces,mat,loc,parent,True)
    obj.rotation_euler = turn
    return obj


def instance(name, key, pos, rot=0):
    obj = bpy.data.objects.new(name,None)
    objects.link(obj)
    obj.location = pos
    obj.rotation_euler.z = rot
    obj['asset_id'] = key
    obj['spacebuilder_geometry_route'] = 'imported_asset'
    return obj


def upholstery(root, pieces):
    # Keep exactly one mesh and one material for the editable part of each item.
    bpy.ops.object.select_all(action='DESELECT')
    for obj in pieces:
        obj.select_set(True)
    bpy.context.view_layer.objects.active = pieces[0]
    bpy.ops.object.join()
    pieces[0].name = root['asset_id']+' · 面料'


wall = material('暖白','f2e9dd')
black = material('金属','2a2a27',roughness=.32)
oat = material('亚麻','ded1b7','cloth')
green = material('苔绿','777849','cloth')
rust = material('赭红','ae542e','cloth')
wood = material('胡桃木','956746','wood')
edge = material('榉木','bf9268','wood')
paper = material('陶白','f7f1e1')
soil = material('土','413124')
ceramic = material('砂色釉','dfccb1','cloth')
brass = material('黄铜','ba8643',roughness=.3)
fabric = material('陶土橙 · 绒布','a84b26','cloth',.78)
sofa_mat = material('燕麦白 · 亚麻','e5d7be','cloth',.79)
rug_mat = material('米砂 · 羊毛','ebdcca','rug',.95)
floor_colors = [material('橡木',v,'wood') for v in ('dcb68b','d0a77f','e2bd94','cda87c','d3b08c')]

# The two open sides face the studio camera. All distances are in metres.
block('底板',(0,0,-.084),(4,4,.13),edge)
for row in range(25):
    cuts = [-2]+[v+row%3*.47 for v in (-1.67,-.22,1.23) if v+row%3*.47<1.94]+[2]
    for a,b in zip(cuts,cuts[1:]):
        block('地板',((a+b)/2,-1.92+row*.16,-.01),(b-a-.0007,.1595,.02),random.choice(floor_colors),.0007)
block('北墙',(0,1.94,1.29),(4,.12,2.58),wall)
block('窗下',(-1.94,-.06,.105),(.12,3.88,.21),wall)
block('过梁',(-1.94,-.06,2.445),(.12,3.88,.27),wall)
for y in (-1.78,1.66):
    block('窗侧',(-1.94,y,1.26),(.12,.44,2.1),wall)
for z in (.24,2.28,1.01):
    block('横框',(-1.942,-.06,z),(.072,3,.054),black)
for y in (-1.53,-.55,.43,1.41):
    block('窗梃',(-1.942,y,1.26),(.072,.046,2.09),black)
block('石材窗台',(-1.92,-.06,.21),(.224,3.02,.045),paper)
for z in range(16):
    blind = block('百叶',(-1.838,-.06,2.31-z*.044),(.068,3.01,.006),wood,.001)
    blind.rotation_euler.y = -.34
for y in (-1.24,-.06,1.12):
    branch((-1.83,y,1.64),(-1.83,y,2.33),.004,black)
# Translucent view beyond the window, fully procedural. Let sunlight through.
sky = material('窗景','c2ceac',glow=1.0)
n = sky.node_tree.nodes
noise = n.new('ShaderNodeTexNoise')
noise.inputs['Scale'].default_value = 14
noise.inputs['Detail'].default_value = 7
ramp = n.new('ShaderNodeValToRGB')
ramp.color_ramp.elements[0].color = color('9aa25e')
ramp.color_ramp.elements[0].position = .382
ramp.color_ramp.elements[1].color = color('fff9e4')
ramp.color_ramp.elements[1].position = .568
sky.node_tree.links.new(noise.outputs['Fac'],ramp.inputs[0])
sky.node_tree.links.new(ramp.outputs[0],n.get('Principled BSDF').inputs['Emission Color'])
sky.node_tree.links.new(ramp.outputs[0],n.get('Principled BSDF').inputs['Base Color'])
glass = block('柔光',(-1.985,-.06,1.26),(.002,3,2.1),sky,0)
glass.visible_shadow = False
glass.visible_diffuse = False

rug = instance('地毯','RG-01',(.21,-.35,0))
block('RG-01 · 面料',(0,0,.014),(2.92,2.33,.028),rug_mat,.013,rug)
for side in (-1,1):
    for offset in (.053,.066,.115):
        block('织边',(side*(1.46-offset),0,.028),(.006,2.294,.001),oat,0,rug)
    for i in range(174):
        tuft = block('流苏',(side*1.471,-1.14+i*.0131,.006),(.046,.008,.011),oat,0,rug)
        tuft.rotation_euler.z = .14*sin(i*.37)
sofa = instance('沙发','SF-01',(.22,1.27,0))
sofa_parts = [cushion('底座',(0,0,.195),(2.5,.96,.25),sofa_mat,sofa,.28)]
for side in (-1,1):
    sofa_parts.extend([cushion('扶手',(side*1.14,0,.405),(.225,.978,.59),sofa_mat,sofa,.32),
                       cushion('靠垫',(side*.515,.292,.586),(1.038,.28,.62),sofa_mat,sofa,.35,(-.16,0,0)),
                       cushion('座包',(side*.515,-.122,.366),(1.044,.776,.201),sofa_mat,sofa,.35)])
    for side_y in (-1,1):
        round_item('沙发脚',(side*1.05,side_y*.33,.06),.045,.12,wood,parent=sofa)
    cushion('抱枕',(side*.746,-.09,.656),(.46,.23,.48),green if side>0 else rust,sofa,.49,(-.28,side*.17,-side*.29))
    cushion('大抱枕',(side*.841,.081,.679),(.48,.238,.52),oat,sofa,.47,(-.18,side*.146,-side*.42))
upholstery(sofa,sofa_parts)

# Draped blanket with folds and a separate stitched hem. It stays fixed between variants.
knit = material('针织','c1a884','cloth')
fold = [(1.103,.456),(1.154,.47),(1.2,.54),(1.231,.65),(1.254,.7),(1.296,.718),
        (1.413,.721),(1.452,.713),(1.475,.692),(1.487,.652),(1.506,.219),(1.509,.203),(1.511,.168)]
verts,faces = [],[]
for i in range(91):
    for j,(x,z) in enumerate(fold):
        wave = .014*cos(i*.32)+.005*sin(i*.93)
        verts.append((x+(wave if j>=8 else 0),.857+.0058*i+.015*cos(j*.31),z+(wave if j<8 else .015*sin(i*.087))))
        ix = len(verts)-1
        if i and j:
            faces.append((ix-14,ix-13,ix,ix-1))
throw = shape('沙发毯',verts,faces,knit,smooth=True)
for poly in throw.data.polygons:
    if poly.index%12==10:
        poly.material_index=1
throw.data.materials.append(paper)
for i in range(0,91,2):
    x,y,z = verts[13*i+12]
    branch((x,y,z),(x+.012,y+.008*sin(i),z-.054),.004,oat)

chair = instance('休闲椅','CH-01',(-.69,-.965,.028),1.721)
chair_parts = [cushion('座墩',(0,0,.215),(.89,.88,.37),fabric,chair,.45),
               cushion('椅背',(0,.305,.49),(.86,.34,.78),fabric,chair,.62,(-.19,0,0)),
               cushion('椅面',(0,-.115,.376),(.64,.666,.226),fabric,chair,.52)]
for side in (-1,1):
    chair_parts.append(cushion('包边',(side*.374,-.047,.323),(.226,.797,.598),fabric,chair,.55,(-.085,0,0)))
upholstery(chair,chair_parts)
round_item('椅脚',(0,0,.032),.31,.064,wood,parent=chair)
round_item('茶几底座',(.48,-.28,.213),.298,.37,wood,.256)
round_item('茶几桌面',(.48,-.28,.431),.49,.076,wood,edge=.018)
for i,mat in enumerate((green, paper)):
    book=block('书',(.61,-.475,.488+i*.037),(.27,.182,.036),mat)
    book.rotation_euler.z = .14-i*.35
round_item('小碟',(.735,-.15,.491),.082,.044,ceramic,.116)
round_item('内釉',(.735,-.15,.515),.1,.004,soil,edge=.001)
# Framed artwork. The arcs are actual geometry, with no image dependencies.
block('画框',(.176,1.839,1.676),(1.486,.051,.99),edge)
block('画布',(.176,1.809,1.676),(1.441,.015,.945),paper)
for x,z,r,start,mat in [(-.46,2.08,.69,-pi/2,rust),(.81,1.28,.77,pi/2,green)]:
    pts = [(x,1.79,z)]+[(x+r*cos(start+i*pi/96),1.79,z+r*sin(start+i*pi/96)) for i in range(49)]
    shape('拼色',pts,[(0,i,i+1) for i in range(1,49)],mat)
block('墨色',(-.232,1.794,1.46),(.45,.004,.359),black,0)
round_item('灯座',(1.693,1.342,.032),.161,.064,black)
branch((1.693,1.342,.03),(1.693,1.342,1.94),.014,black)
branch((1.693,1.342,1.94),(1.21,1.04,2.106),.014,black)
branch((1.21,1.04,2.106),(1.21,1.04,1.97),.012,brass)
round_item('灯罩',(1.21,1.04,1.892),.177,.193,black,.047)
round_item('灯芯',(1.21,1.04,1.793),.149,.009,material('灯光','ffdfad',glow=4),edge=.002)
leaves = [material('橄榄叶',h) for h in ('556230','636a36','828544','404822','a5a467')]


def shrub(origin, height, count):
    base = Vector(origin)
    leaf_groups = [[] for _ in leaves]
    for i in range(count):
        angle = i*2.4
        direction = Vector((cos(angle),sin(angle),0))
        fork = base + Vector((0,0,height*random.uniform(.13,.38)))
        mid = fork+height*(direction*.116+Vector((0,0,.16)))
        tip = mid+height*(direction*random.uniform(-.07,.139)+Vector((0,0,random.uniform(.17,.435))))
        for a,b,r in [(base,fork,.009),(fork,mid,.004),(mid,tip,.0023)]:
            branch(a,b,r*height,wood)
        for j in range(5):
            t = mid.lerp(tip,j/5)
            d = angle + j*2.4
            end = t+height*Vector((.114*cos(d),.114*sin(d),.112))
            branch(t,end,.0014*height,wood)
            for k in range(9):
                root = t.lerp(end,k/9)
                ang = d+k*2.4
                axis = height*Vector((cos(ang),sin(ang),random.uniform(-.21,1.09)))*random.uniform(.056,.098)
                v = height*Vector((-sin(ang),cos(ang),random.uniform(-.8,.8)))*.011
                center = root+axis*.48+Vector((0,0,.007*height))
                random.choice(leaf_groups).extend([root,center-v,root+axis,center+v,center+Vector((0,0,.002*height))])
    for verts,mat in zip(leaf_groups,leaves):
        faces = [(i+4,i+j,i+(j+1)%4) for i in range(0,len(verts),5) for j in range(4)]
        shape('树叶',verts,faces,mat,smooth=True)


round_item('花器',(-1.412,1.225,.193),.19,.386,ceramic,.234)
round_item('表土',(-1.412,1.225,.388),.211,.009,soil)
shrub((-1.412,1.225,.386),1.65,19)
round_item('花瓶',(.266,-.252,.565),.091,.194,paper,.076)
round_item('瓶颈',(.266,-.252,.687),.041,.058,paper)
shrub((.266,-.252,.71),.365,9)

# The neutral base receives a contact shadow, without adding a horizon.
bg = material('影棚','ece9e6')
nodes, link = bg.node_tree.nodes,bg.node_tree.links.new
ambient = nodes.new('ShaderNodeAmbientOcclusion')
ambient.inputs['Distance'].default_value = .68
ambient.inputs['Color'].default_value = (1.38,1.314,1.265,1)
ambient.samples = 4
emission = nodes.new('ShaderNodeEmission')
link(ambient.outputs[0],emission.inputs[0])
link(emission.outputs[0],nodes.get('Material Output').inputs[0])
stage = block('影棚',(0,0,-.19),(70,70,.08),bg,0)
stage.visible_diffuse=False
stage.visible_glossy=False
stage.visible_shadow=False


def light(kind, loc, to, power, size, tint):
    data = bpy.data.lights.new(kind,kind)
    data.energy = power
    data.color = tint
    if kind=='SUN':
        data.angle = size
    elif kind=='AREA':
        data.shape, data.size = 'DISK',size
    elif kind=='POINT':
        data.shadow_soft_size = size
    ob = bpy.data.objects.new(kind,data)
    objects.link(ob)
    ob.location=loc
    ob.rotation_euler = (Vector(to)-Vector(loc)).to_track_quat('-Z','Y').to_euler()


light('SUN',(-4,-2.2,3.35),(0,0,0),4.2,.033,(1,.9,.74))
light('AREA',(4,-2,2.5),(0,0,.71),104,3,(.92,.965,1))
light('AREA',(-2.5,-.64,2.38),(.29,.17,.32),205,2.7,(1,.935,.81))
light('AREA',(1,-1,5.6),(0,0,0),176,4.2,(1,.956,.91))
light('POINT',(1.21,1.04,1.733),(0,0,0),9,.108,(1,.671,.365))
for name,loc,target,span in [('iso',(7.1,-7.9,5.93),(0,0,.914),6.59),
                             ('plan',(0,0,10),(0,0,0),5.48),
                             ('room',(2.62,-3.56,1.465),(-.16,.28,.835),0)]:
    data=bpy.data.cameras.new(name)
    cam=bpy.data.objects.new(name,data)
    objects.link(cam)
    cam.location=loc
    cam.rotation_euler=(Vector(target)-Vector(loc)).to_track_quat('-Z','Y').to_euler()
    if span:
        data.type, data.ortho_scale = 'ORTHO',span
    else:
        data.lens=40
ceiling = block('室内顶面',(0,0,2.58),(12,12,.04),wall,0)
ceiling.hide_render = True
ceiling.visible_diffuse = ceiling.visible_glossy = ceiling.visible_shadow = False
scene.camera=objects['iso']
bpy.ops.object.select_all(action='DESELECT')
bpy.context.view_layer.objects.active = chair.children[0]
chair.children[0].select_set(True)
bpy.ops.wm.save_as_mainfile(filepath=str(out/'studio.blend'),compress=True)
