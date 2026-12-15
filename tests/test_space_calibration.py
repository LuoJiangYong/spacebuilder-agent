"""Geometry and rejection contracts, independent of any private case."""
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]/'skills/spacebuilder-agent/scripts'))
from space_calibration import corner, opening, plane_area, profile_error, support


class InstallationChecks(unittest.TestCase):
    def test_upper_cap_cannot_stand_in_for_missing_underside(self):
        item = dict(host='ceiling', mode='ceiling', axis=2, sign=1)
        record = dict(bounds=[[0, 0, 0], [1, 1, 1]], samples=[[[1, 1, 1], 1.2]])
        meshes = dict(ceiling=dict(vertices=[[0, 0, 1], [0, 0, 1.2]]))
        self.assertEqual(support(item, record, meshes)['state'], 'missing')
        record['samples'][0][1] = 1
        self.assertEqual(support(item, record, meshes)['state'], 'touch')

    def test_lip_binds_multiple_counter_parts_and_sampling_coordinates(self):
        item = dict(host='a', mode='sink', axis=2, sign=-1, patches=[['a', 0, 0], ['b', 1, 1]])
        record = dict(bounds=[[0, 0, 0], [1, 1, 1]], samples=[[[0, 0, .4], .3], [[1, 1, .42], .3]])
        meshes = dict(a={}, b={})
        self.assertAlmostEqual(support(item, record, meshes)['high'], .12)
        record['samples'][1][0][1] = .5
        with self.assertRaises(ValueError):
            support(item, record, meshes)

    def test_signed_contacts_on_either_side_of_a_host(self):
        record = dict(bounds=[[0, 0, 0], [1, 1, 1]], samples=[[[1, 0, 0], 1.2]])
        item = dict(axis=0, sign=1, host='host', mode='wall')
        self.assertAlmostEqual(support(item, record)['low'], .2)
        record['samples'] = [[[0, 0, 0], .01]]
        item['sign'] = -1
        self.assertEqual(support(item, record)['state'], 'overlap')
        record['samples'].append([[0, 1, 0], None])
        self.assertEqual(support(item, record)['state'], 'missing')

    def test_outside_or_nonfinite_is_not_a_clearance(self):
        for point, value in (([0, 0, -1], 0), ([0, 0, 0], float('inf')), ([0, 0, .1], 0)):
            with self.assertRaises(ValueError):
                support(dict(axis=2, sign=-1, host='base', mode='floor'),
                        dict(bounds=[[0]*3, [1]*3], samples=[[point, value]]))

    def test_area_uses_faces_instead_of_bounds(self):
        mesh = dict(vertices=[[0, 0, 1], [0, 2, 1], [2, 0, 1]], faces=[[0, 1, 2]])
        self.assertEqual(plane_area(mesh), 2)
        self.assertEqual(profile_error(mesh, [[0, 0], [0, 2], [2, 0], [2, 2]]), 2)
        mesh['faces'] = [[-1, 0, 1]]
        with self.assertRaises(ValueError):
            plane_area(mesh)

    def test_rigid_shift_preserves_shortfall_and_blocked_slice_stops(self):
        meshes = {x: dict(vertices=[[x, 1, 0], [x, 1, 2], [x, 1.2, 0]], faces=[[0, 1, 2]]) for x in (1, 2)}
        op = dict(walls=[1, 2], seed=1.6, levels=[.1, 1.5], stations=[1.4, 1.6])
        record = dict(name='cabinet', parts=1, bounds=[[0, 0, 0], [3, .6, 2]],
                      sections=[[[0, 1.2], [2, 3]], [[0, 1.3], [1.9, 3]]], lintels=[[[1.7, 2]], [[1.8, 2]]])
        cad = dict(edges=[[1, 1], [2, 1]], snap=.001)
        result = opening(op, record, cad, meshes, 0)
        self.assertAlmostEqual(result['deficit'], .4)
        self.assertAlmostEqual(result['shift'], -.1)
        self.assertAlmostEqual(result['height'], 1.7)
        record['sections'][0].append([1.5, 1.8])
        with self.assertRaises(ValueError):
            opening(op, record, cad, meshes, 0)

    def test_perpendicular_wings_need_actual_intersections(self):
        spec = dict(sides=[dict(axis=i, stations=[0, 1], host='surface') for i in (0, 1)])
        record = dict(name='seat', parts=2, bounds=[], wings=[[[1, 1], [1, 1]], [[2, 1], [3, 1]]])
        meshes = dict(surface=dict(vertices=[[1, 1, 1]]))
        self.assertEqual(corner(spec, record, meshes)['wings'][1]['angle'], 45)
        record['wings'][0][0][1] = None
        with self.assertRaises(ValueError):
            corner(spec, record, meshes)
