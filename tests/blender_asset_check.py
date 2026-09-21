"""Integration tests for read-only inspection in an isolated temporary directory."""
import argparse
import hashlib
import json
from pathlib import Path
import subprocess
import tempfile

p=argparse.ArgumentParser();p.add_argument('--blender',required=True);args=p.parse_args()
inspector=Path(__file__).resolve().parents[1]/'skills/spacebuilder-agent/scripts/inspect_asset.py'
def run(script,extra=(),ok=True):
    r=subprocess.run([args.blender,'--background','--factory-startup','--disable-autoexec','--python-exit-code','1','--python',str(script),*map(str,extra)],capture_output=True)
    if (r.returncode==0)!=ok:raise AssertionError(r.stdout.decode('utf-8',errors='replace')+r.stderr.decode('utf-8',errors='replace'))

with tempfile.TemporaryDirectory() as tmp:
    tmp=Path(tmp);source=tmp/'fixture.blend';setup=tmp/'setup.py';out=tmp/'report.json'
    setup.write_text('''import bpy
bpy.ops.wm.read_factory_settings(use_empty=True)
root=bpy.data.objects.new('root',None);bpy.context.collection.objects.link(root)
root.location=(5,0,0)
bpy.ops.mesh.primitive_cube_add(size=2)
o=bpy.context.object;o.parent=root;o.scale=(2,1,0.5)
mat=bpy.data.materials.new('missing texture');mat.use_nodes=True;o.data.materials.append(mat)
n=mat.node_tree.nodes.new('ShaderNodeTexImage')
im=bpy.data.images.new('absent',width=2,height=2);im.source='FILE';im.filepath='/nonexistent/asset-check-missing.png';n.image=im
bpy.ops.wm.save_as_mainfile(filepath='''+repr(str(source))+''')
''',encoding='utf-8')
    run(setup);before=hashlib.sha256(source.read_bytes()).hexdigest()
    run(inspector,['--',source,out,'--root','root'])
    d=json.loads(out.read_text(encoding='utf-8'))
    assert d['bounds']['extent_xyz']==[4,2,1] and d['bounds']['min']==[3,-1,-0.5]
    assert d['checks']['texture_files']=='failed' and d['checks']['installation']=='not_checked'
    assert d['source_unchanged'] and hashlib.sha256(source.read_bytes()).hexdigest()==before
    original=out.read_bytes();run(inspector,['--',source,out],ok=False);assert out.read_bytes()==original
    run(inspector,['--',source,tmp/'missing.json','--root','absent'],ok=False);assert not (tmp/'missing.json').exists()
    bad=tmp/'bad.glb';bad.write_bytes(b'bad')
    run(inspector,['--',bad,tmp/'bad.json'],ok=False);assert not (tmp/'bad.json').exists()
    print('PASS: transformed bounds, missing texture, original hash, no overwrite, missing root, corrupt GLB')
