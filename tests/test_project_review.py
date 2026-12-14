"""Contract-level checks. The private whole-house acceptance stays outside Git."""
import json
from pathlib import Path
import struct
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]/'skills/spacebuilder-agent/scripts'))
from project_review import registration, verify_derivation, verify_instance, verify_media, world_deviation


class ReviewContracts(unittest.TestCase):
    def test_registration_requires_unused_control_and_correct_vertical_sign(self):
        controls = [(1, 2, 10, 80), (3, 4, 30, 60)]
        self.assertIsNone(registration(controls, []))
        self.assertIsNone(registration(controls, [(2, 3, 20, 90)]))
        self.assertEqual(registration(controls, [(2, 3, 20, 70)])['origin'], [0, 100])
        self.assertIsNone(registration(controls, [controls[0]]))

    def test_placement_is_versioned_and_unique(self):
        row = dict(instance_id='id', plan_ref={'scene_revision':'r'}, placement={'matrix':[]})
        native = dict(instance_id='id', placement=[])
        ids = set()
        verify_instance(row, row['plan_ref'], native, ids)
        with self.assertRaises(ValueError):
            verify_instance(row, row['plan_ref'], native, ids)
        with self.assertRaises(ValueError):
            verify_instance(row, {'scene_revision':'old'}, native, set())
        with self.assertRaises(ValueError):
            verify_instance(row, row['plan_ref'], dict(native, placement=[1]), set())

    def test_preview_digest_and_bounds_are_bound(self):
        box = dict(min=[0, 0, 0], max=[1, 2, 3])
        proof = dict(dig='src', sha='dst', before=box, after=box, dev=0, err=0, count=2, orig=4)
        verify_derivation(proof, 'src', 'dst')
        for field, wrong in [('dig','old'), ('sha','other'), ('dev',1), ('err',.1), ('count',0)]:
            with self.subTest(field=field), self.assertRaises(ValueError):
                verify_derivation({**proof, field:wrong}, 'src', 'dst')

    def test_transform_and_glb_frame_applied_once(self):
        bounds = dict(min=[0,0,0], max=[1,2,3])
        row = dict(id='item', bounds=[[2,-3,0],[4,0,2]],
                   normalization=[[2,0,0,0],[0,1,0,0],[0,0,1,0],[0,0,0,1]],
                   placement=[[1,0,0,2],[0,1,0,0],[0,0,1,0],[0,0,0,1]])
        self.assertEqual(world_deviation(row, bounds), 0)
        row['fit'] = row['normalization']
        with self.assertRaises(ValueError):
            world_deviation(row, bounds)

    def test_external_media_rejected(self):
        payload = json.dumps(dict(buffers=[{}], meshes=[{}], images=[{'uri':'relative.jpg'}])).encode()
        blob = b'glTF'+struct.pack('<4I', 2, 20+len(payload), len(payload), 0x4E4F534A)+payload
        with self.assertRaises(ValueError):
            verify_media(blob, '.glb')
        with self.assertRaises(ValueError):
            verify_media(b'not an image', '.jpg')
        with self.assertRaises(ValueError):
            verify_media(b'html', '.html')
