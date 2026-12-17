"""Constraints for the reversible opening study. All dimensions here are unit-test inputs."""
from copy import deepcopy
from pathlib import Path
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]/'skills/spacebuilder-agent/scripts'))
from project_opening import Opening, difference, dimensions, free_gap, mm
from workbench import digest, encoded


class OpeningTests(unittest.TestCase):
    def setUp(self):
        self.profiles = [
            [[1, 2], [.8, 2], [.8, 2.5], [.9, 2.5], [.9, 2.1], [1, 2.1]],
            [[2, 2.1], [3, 2.1], [3, 2], [2, 2]],
            [[3, 2], [3, 2.1], [3, 3], [3.1, 3], [3.1, 2]],
        ]
        self.info = dict(dimensions(self.profiles, [1, 2], 2.24), gap=[1400, 2200])
        self.data = dict(rows=[], layout=dict(floor=[[0,0],[0,4],[4,4],[4,0]], glass=[],
                         walls=[dict(points=r) for r in self.profiles]))

    def test_preserve_width_and_joint_with_absolute_target(self):
        result = difference(self.info, dict(x=1150))
        self.assertEqual(result['ends'], [1150,2150])
        self.assertEqual(result['length'], 850)
        self.assertEqual(result['clearance'], 90)
        self.assertEqual(result['overlap'], 750)
        self.assertEqual(result['deficit'], 200)
        self.assertEqual(difference(self.info, dict(x=1150)), result)

    def test_protect_return_and_attachment(self):
        self.assertEqual((self.info['low'], self.info['high']), (901,1239))
        for x in (900,1240,1800,False,1001.25,'1200'):
            with self.subTest(x=x), self.assertRaises(ValueError):
                difference(self.info, dict(x=x))
        for x in (901,1239):
            self.assertGreater(difference(self.info, dict(x=x))['clearance'], 0)

    def test_no_width_height_or_root_override(self):
        for change in (dict(width=500), dict(y=2200), dict(source='another.blend'), dict(scale=1)):
            with self.assertRaises(ValueError):
                difference(self.info, dict(x=1100, **change))
        with self.assertRaises(ValueError):
            mm(1.00045)

    def test_reject_broken_joint_or_off_axis_wall(self):
        for i, j in ((0,0), (1,2), (2,1)):
            bad = deepcopy(self.profiles)
            bad[i][j][0] += .05
            with self.assertRaises(ValueError):
                dimensions(bad, [1,2], 2.24)
        with self.assertRaises(ValueError):
            dimensions(self.profiles, [1,2], 1.9)

    def gap(self):
        free_gap(self.data, [0,1], [1,2], [2,2.1])

    def test_intervening_wall_or_window(self):
        self.gap()
        self.data['layout']['glass'] = [[[1.75, 1.7], [1.75, 2.5]]]
        with self.assertRaises(ValueError):
            self.gap()
        self.data['layout']['glass'] = []
        self.data['layout']['walls'].append(dict(points=[[1.3,2],[1.4,2],[1.4,3],[1.3,3]]))
        with self.assertRaises(ValueError):
            self.gap()

    def test_floor_and_other_instances(self):
        self.data['rows'].append(dict(bounds=[[1.5,1,0],[2.1,2.05,2]]))
        with self.assertRaises(ValueError):
            self.gap()
        self.data['rows'].clear()
        self.data['layout']['floor'] = [[0,0],[0,4],[1.9,4],[1.9,0]]
        with self.assertRaises(ValueError):
            self.gap()

    def store(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        obj = Opening.__new__(Opening)
        obj.directory = Path(temporary.name).resolve()
        obj.review = SimpleNamespace(pending=False, failed={})
        obj.base = digest({'mode':'study'})
        (obj.directory/'binding.json').write_bytes(encoded({'mode':'study'}))
        obj.folder = obj.directory/obj.base
        obj.folder.mkdir()
        obj.model = obj.directory/'original.blend'
        obj.original = 'a'*64
        obj.info = self.info
        obj.rows = {'right': self.info}
        return obj

    def test_draft_replay_and_reopen_failure(self):
        store = self.store()
        job = dict(action='draft', operation='a'*32, id='right', head=store.base, values=dict(x=1100))
        saved = store.save(job)
        self.assertEqual(saved['preview']['ends'], [1100,2100])
        self.assertEqual(store.save(job), saved)
        with self.assertRaises(ValueError):
            store.save(dict(job, operation='b'*32))
        with patch.object(store, 'apply', side_effect=ValueError('reopen')), self.assertRaises(ValueError):
            store.save(dict(action='apply', operation='c'*32, head=saved['head']))
        self.assertEqual(store.state(), saved)
        self.assertIsNone(store.save(dict(action='discard', operation='d'*32, head=saved['head']))['draft'])

    def test_no_unbound_id_or_layering(self):
        store = self.store()
        with self.assertRaises(ValueError):
            store.check_draft('right', {'x': 1000}, {})
        with self.assertRaises(ValueError):
            store.check_draft('right', {'x': 1100}, {'right': {}})
        with self.assertRaises(ValueError):
            store.save(dict(action='draft', operation='a'*32, id='neighbor', head=store.base, values=dict(x=1120)))
