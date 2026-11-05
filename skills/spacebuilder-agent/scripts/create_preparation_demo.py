"""Create a separate synthetic preparation demo, never modifying an existing directory."""
import argparse
import json
from pathlib import Path
import shutil
import struct
import sys
import zlib

from workbench import build
from route_plan import RouteStore


def picture(side=False):
    """A diagnostic pixel drawing for UI tests; no asset geometry/visual acceptance."""
    width,height=320,240;pixels=bytearray(bytes([245,246,248])*width*height)
    def rect(x0,y0,x1,y1,color):
        for y in range(y0,y1):
            for x in range(x0,x1):pixels[(y*width+x)*3:(y*width+x)*3+3]=bytes(color)
    ink=(44,54,67);fill=(190,212,235)
    rect(40,198,280,200,(140,150,160));rect(95,70,225,156,ink);rect(99,74,221,152,fill)
    rect(95,156,108,198,ink);rect(212,156,225,198,ink)
    if side:rect(95,70,188,152,(245,246,248));rect(181,70,188,156,ink)
    def chunk(kind,data):return struct.pack('>I',len(data))+kind+data+struct.pack('>I',zlib.crc32(kind+data)&0xffffffff)
    scan=b''.join(b'\x00'+pixels[y*width*3:(y+1)*width*3] for y in range(height))
    return b'\x89PNG\r\n\x1a\n'+chunk(b'IHDR',struct.pack('>IIBBBBB',width,height,8,2,0,0,0))+chunk(b'IDAT',zlib.compress(scan))+chunk(b'IEND',b'')


def create(output):
    output=Path(output).absolute()
    if output.exists():raise ValueError('演示输出目录已存在，拒绝覆盖')
    skill=Path(__file__).resolve().parents[1]
    root=output/'project';shutil.copytree(skill/'assets/examples',root)
    for name,side in (('front.png',False),('side.png',True)):(root/name).write_bytes(picture(side))
    # Valid empty glTF container, solely a file-binding fixture. It has no geometry.
    payload=json.dumps(dict(asset=dict(version='2.0'),scenes=[dict(nodes=[])],scene=0),separators=(',',':')).encode('utf-8')
    payload+=b' '*((-len(payload))%4)
    (root/'file-only.glb').write_bytes(struct.pack('<4sII',b'glTF',2,20+len(payload))+struct.pack('<I4s',len(payload),b'JSON')+payload)
    (root/'SYNTHETIC-NOT-ACCEPTANCE.txt').write_text('合成流程图与空场景GLB仅验证文件/记录/界面；不是资产几何或用户视觉验收，不得用作真实生产参考。\n',encoding='utf-8')
    snapshot=build(root/'preparation-demo/project.json',root,output/'view')
    store=RouteStore(snapshot,root,output/'records');draft=store.state('preparation-main')['draft']
    draft['project_defaults']=dict(reference_modes=['reuse_only'],image_generation='off')
    draft['batches']['preparation-main']['asset_overrides']={
        'context-b-task':dict(production_route='external_manual'),
        'next-sample-task':dict(production_route='existing_asset')}
    store.save('preparation-main',draft,None)
    return dict(project_root=str(root),view=str(output/'view'),route_store=str(output/'records'),task='preparation-main',synthetic=True,geometry='not_checked',visual_acceptance='not_checked')


def main():
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('--output',type=Path,required=True);args=parser.parse_args()
    try:print(json.dumps(create(args.output),ensure_ascii=False));return 0
    except (ValueError,OSError) as exc:print(str(exc),file=sys.stderr);return 1


if __name__=='__main__':sys.exit(main())
