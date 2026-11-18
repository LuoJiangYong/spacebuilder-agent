"""Verify camera tolerances and that local readback uses the original request and operation."""
from copy import deepcopy
from pathlib import Path
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]/'skills/spacebuilder-agent/scripts'))
from atlas_chisel_input import request_template
from atlas_chisel_result import camera_delta, operation_evidence
from preview_delivery import sha
from workbench import encoded


def camera():
    return {'intrinsics': dict(width=1280,height=720,cx=640,cy=360,fx=750,fy=750),
            'extrinsics': dict(coordinateSystem='rub',position=[1,2,3],quaternion=[0,0,0,1])}


def put(path, data):
    path.write_bytes(encoded(data))


class ChiselResultTest(unittest.TestCase):
    def setUp(self):
        suite = tempfile.TemporaryDirectory()
        self.addCleanup(suite.cleanup)
        root = Path(suite.name)
        self.prep, self.run, self.download = (root/key for key in ('prep','run','download'))
        for folder in (self.prep,self.run,self.download):
            folder.mkdir()
        self.template = request_template(camera(),'Fixture')
        put(self.prep/'request-template.json',self.template)
        (self.prep/'depth.exr').write_bytes(b'fixture EXR')
        self.record = dict(digest='preparation',files={name:sha(self.prep/name)
                           for name in ('depth.exr','request-template.json')})
        self.public = dict(artifacts=dict(depth='depth.exr',request='request-template.json'))
        self.request = deepcopy(self.template)
        self.request['targetFrames'][0]['depth']['depthAsset']['assetId'] = 'depth-asset'
        put(self.run/'request.json',self.request)
        self.binding = dict(depth_asset='depth-asset', exr_sha256=self.record['files']['depth.exr'],
                            request_sha256=sha(self.run/'request.json'),idem='same-key')
        put(self.run/'request-binding.json',self.binding)
        put(self.run/'intent.json',dict(task='atlasChisel',output_images=1,preparation_digest='preparation',
                                      template_sha256=self.record['files']['request-template.json'],
                                      exr_sha256=self.binding['exr_sha256'],idem='same-key'))
        put(self.run/'upload.stdout.json',dict(id='depth-asset'))
        put(self.run/'submit.stdout.json',dict(id='op-one'))
        put(self.run/'operation-id.json',dict(id='op-one'))
        self.op = dict(id='op-one',metadata=dict(task='atlasChisel'),done=True,error=None,
                       response=dict(frames=[dict(camera=camera(),depth=None,maskAsset=None,
                                                  imageAsset=dict(assetId='image-asset'))]))
        put(self.run/'operation-final.json',self.op)
        self.op['response']['frames'][0]['imageAsset']['path'] = 'original.jpg'
        put(self.download/'operation.json',self.op)
        (self.download/'original.jpg').write_bytes(b'fixture JPEG')

    def verify(self):
        return operation_evidence(self.prep,self.run,self.download,self.record,self.public)

    def test_camera_handles_roundoff_and_quaternion_sign(self):
        sent, returned = camera(), camera()
        returned['extrinsics']['quaternion'][-1] = -1
        returned['intrinsics']['fx'] += .00003
        self.assertEqual(camera_delta(sent,returned)['status'],'matched')
        returned['extrinsics']['position'][0] += .1
        self.assertEqual(camera_delta(sent,returned)['status'],'different')

    def test_download_must_match_terminal_image_and_original_operation(self):
        image, receipt = self.verify()
        self.assertTrue(image.samefile(self.download/'original.jpg'))
        self.assertEqual(receipt['operation_id'],'op-one')
        self.op['response']['frames'][0]['imageAsset']['assetId'] = 'substituted'
        put(self.download/'operation.json',self.op)
        with self.assertRaisesRegex(ValueError,'下载记录与终态'):
            self.verify()

    def test_changed_request_is_rejected_even_with_a_new_local_hash(self):
        self.request['targetFrames'][0]['camera']['intrinsics']['cx'] = 500
        put(self.run/'request.json',self.request)
        self.binding['request_sha256'] = sha(self.run/'request.json')
        put(self.run/'request-binding.json',self.binding)
        with self.assertRaisesRegex(ValueError,'与准备包不同'):
            self.verify()
