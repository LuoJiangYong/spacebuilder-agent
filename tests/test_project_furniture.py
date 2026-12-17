"""Unit checks for single-instance adjustments; project bytes stay outside the test suite."""
import hashlib
import json
from pathlib import Path
import struct
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]/'skills/spacebuilder-agent/scripts'))
from project_furniture import (Furniture, NEUTRAL, check_space, digest, encoded, exchange, linear,
                               target)
from scene_edit import writer_lock


def matrix():
    return [[1, 0, 0, 1], [0, 1, 0, 1], [0, 0, 1, .2], [0, 0, 0, 1]]


class FurnitureTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        store = self.store = Furniture.__new__(Furniture)
        store.directory = Path(temp.name).resolve()
        config = dict(version=1)
        (store.directory/'binding.json').write_bytes(encoded(config))
        store.base = digest(config)
        store.folder = store.directory/store.base
        store.folder.mkdir()
        store.review = SimpleNamespace(pending=False, failed={}, root=store.directory, snapshot={'watch': {}})
        store.verified = {}
        store.inputs = set()
        store.model = store.directory/'original.blend'
        store.original = 'f'*64
        self.row = dict(id='a', label='A', placement=matrix(), bounds=[[.8, .9, 0], [1.2, 1.1, .8]])
        self.layout = dict(floor=[[0,0], [4,0], [4,4], [0,4]], walls=[], glass=[])
        store.rows = {'a': self.row}
        store.data = dict(rows=[self.row], layout=self.layout)
        self.edit = dict(NEUTRAL, x=120, y=-40, angle=90, tint='#808080')

    def job(self, action, n=1, **kwargs):
        if action == 'draft':
            kwargs = dict({'values': self.edit, 'id': 'a'}, **kwargs)
        return dict(operation=f'{n:032x}', head=self.store.history()[0], action=action, **kwargs)

    def test_world_rotation_and_absolute_offset(self):
        result = target(self.row, self.edit)
        self.assertEqual(result[2:], matrix()[2:])
        self.assertAlmostEqual(result[0][3], 1.12)
        self.assertAlmostEqual(result[1][3], .96)
        self.assertAlmostEqual(result[0][1], -1)
        self.assertAlmostEqual(result[1][0], 1)
        self.assertEqual(target(self.row, self.edit), result)
        self.assertEqual(self.row['placement'], matrix())

    def test_reject_scale_height_fraction_and_invalid_color(self):
        for change in [dict(x=True), dict(x=2.1), dict(y=-1001), dict(angle=181), dict(tint='red'),
                       dict(tint='#ffffff00'), dict(scale=1), dict(z=0)]:
            with self.subTest(change=change), self.assertRaises(ValueError):
                target(self.row, dict(self.edit, **change))

    def test_factor_and_lossless_binary_payload(self):
        self.assertAlmostEqual(linear('#808080')[0], .2158605, places=6)
        doc = json.dumps({'materials':[{'pbrMetallicRoughness':{'baseColorTexture':{'index':0}}}]}).encode()
        doc += b' '*(-len(doc)%4)
        tail = b'opaque binary content'
        raw = bytes(12)+struct.pack('<I', len(doc))+b'JSON'+doc+tail
        binary = exchange(raw, linear('#00ffff'), dict(self.row, fit=matrix(), normalization=matrix()), 'v', matrix())
        length, n = struct.unpack_from('<II', binary, 8)
        self.assertEqual(length, len(binary))
        self.assertEqual(binary[20+n:], tail)
        doc = json.loads(binary[20:20+n])
        pbr = doc['materials'][0]['pbrMetallicRoughness']
        self.assertEqual(pbr['baseColorTexture'], {'index':0})
        self.assertEqual(pbr['baseColorFactor'], [0, 1, 1, 1])
        self.assertEqual(doc['extras']['spacebuilder']['placement'], matrix())

    def check(self, values=NEUTRAL, changes=None):
        return check_space(self.store.data, self.row, values, changes or {})

    def test_concave_void_and_wall_material(self):
        self.layout['walls'] = [dict(points=[[0,0], [2,0], [2,.5], [.5,.5], [.5,2], [0,2]])]
        self.check()
        with self.assertRaises(ValueError):
            self.check(dict(NEUTRAL, x=-400))
        with self.assertRaises(ValueError):
            self.check(dict(NEUTRAL, x=-790))

    def test_rotated_envelope_glass_and_floor(self):
        self.layout['glass'] = [[[.5, 1.15], [1.5, 1.15]]]
        self.check()
        with self.assertRaises(ValueError):
            self.check(dict(NEUTRAL, angle=90))
        with self.assertRaises(ValueError):
            self.check(dict(NEUTRAL, x=-900))
        self.layout['floor'][0:1] = [[0,0],[1,0],[1,1],[1.1,1],[1.1,0]]
        with self.assertRaises(ValueError):
            self.check()

    def test_use_current_neighbor_and_vertical_clearance(self):
        self.store.data['rows'].append(dict(id='b', label='B', bounds=[[.8,.8,1],[2,2,2]]))
        self.check()
        with self.assertRaisesRegex(ValueError, 'B'):
            self.check(changes={'b': self.row})

    def test_draft_replay_stale_head_and_discard(self):
        job = self.job('draft')
        stale = self.job('draft', 2)
        saved = self.store.save(job)
        self.assertEqual(self.store.save(job), saved)
        self.assertEqual(saved['draft'], job)
        with self.assertRaises(ValueError):
            self.store.save(stale)
        with self.assertRaises(ValueError):
            self.store.save(dict(job, values=dict(self.edit, x=10)))
        self.assertIsNone(self.store.save(self.job('discard', 3))['draft'])
        with self.assertRaises(ValueError):
            self.store.save(self.job('apply', 4))

    def test_reject_unsupported_instance_extra_args_and_unchanged(self):
        for job in [self.job('draft', id='b'), self.job('draft', values=NEUTRAL),
                    self.job('apply', path='other'), self.job('undo'), self.job('other')]:
            with self.assertRaises(ValueError):
                self.store.save(job)
        self.assertEqual(self.store.history()[0], self.store.base)

    def test_single_writer_drift_and_failed_save(self):
        job = self.job('draft')
        with writer_lock(self.store.folder), self.assertRaises(ValueError):
            self.store.save(job)
        self.store.review.pending = True
        with self.assertRaises(ValueError):
            self.store.save(job)
        self.store.review.pending = False
        self.store.save(job)
        self.store.review.failed = {'source': 'changed'}
        with self.assertRaises(ValueError):
            self.store.save(self.job('apply', 2))
        self.store.review.failed = {}
        with patch.object(self.store, 'apply', side_effect=ValueError('reopen')), self.assertRaises(ValueError):
            self.store.save(self.job('apply', 2))
        self.assertEqual(self.store.state()['draft'], job)
        self.assertIsNone(self.store.state()['current'])

    def test_manual_edit_blocks_undo_and_success_retains_history(self):
        self.store.save(self.job('draft'))
        result = dict(id='a', revision='v1', values=self.edit)
        folder = self.store.folder/'v1'
        folder.mkdir()
        for name, key in [('scene.blend','model'), ('assembly.json','record'), ('scene.glb','sha')]:
            (folder/name).write_bytes(name.encode())
            result[key] = hashlib.sha256(name.encode()).hexdigest()
        command = self.job('apply', 2)
        with patch.object(self.store, 'apply', return_value=result) as native:
            self.assertEqual(self.store.save(command)['current'], result)
            self.store.save(command)
            native.assert_called_once()
        job = self.job('undo', 3)
        (folder/'scene.blend').write_bytes(b'edited')
        with self.assertRaises(ValueError):
            self.store.state()
        with self.assertRaises(ValueError):
            self.store.save(job)
        (folder/'scene.blend').write_bytes(b'scene.blend')
        state = self.store.save(job)
        self.assertIsNone(state['current'])
        self.assertEqual(len(state['history']), 2)
        self.assertEqual((folder/'scene.blend').read_bytes(), b'scene.blend')

    def test_damaged_record_and_changed_binding(self):
        self.store.save(self.job('draft'))
        (self.store.directory/'binding.json').write_text('{}', encoding='utf8')
        with self.assertRaises(ValueError):
            self.store.save(self.job('discard', 2))
        event = next(self.store.folder.glob('event-*'))
        event.write_bytes(event.read_bytes().replace(b'120', b'130'))
        with self.assertRaises(ValueError):
            self.store.history()
