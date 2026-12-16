"""Contract checks for immutable part reviews. No case data in the package."""
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]/'skills/spacebuilder-agent/scripts'))
from part_review import check_instance, check_parts, check_views, indexed, score


class PartReviewTests(unittest.TestCase):
    def setUp(self):
        self.rule = dict(reference=.4, surface=.35, readability=.25, floor_each=7, floor_weighted=7.5)
        self.asset = dict(version='v1', sha='a', parts=[
            dict(id='a', material='m', action='verify_surface', label='surface'),
            dict(id='b', material='m', action='protect', label='support')])
        self.entry = dict(mode='repair', version='v2', parent='a', sha='b', modified=['a'],
                          findings=dict(a='fixed', b='preserved'), limit='draft', reason='localized',
                          scores=dict(reference=9, surface=8, readability=8))
        self.front = dict(view='front', pose=[1, 0, 0], aim=[0, 0, 0], scale=1, sha='1')
        self.side = dict(self.front, view='side', pose=[0, 1, 0], sha='2')
        self.original = dict(asset='item', source='a', engine='cycles', samples=8, views=[self.front, self.side])

    def test_single_score_veto_and_invalid_scale(self):
        self.assertEqual(score(self.entry['scores'], self.rule), (8.4, True))
        self.assertEqual(score(dict(reference=8, surface=7.5, readability=9), self.rule), (8.08, True))
        self.assertEqual(score(dict(reference=7.49, surface=7.5, readability=7.5), self.rule), (7.5, False))
        self.assertFalse(score(dict(reference=10, surface=6, readability=10), self.rule)[1])
        with self.assertRaises(ValueError):
            score(dict(reference=10, surface=True, readability=10), self.rule)

    def test_revision_cannot_relabel_original(self):
        for change in (dict(parent='b'), dict(sha='a'), dict(version='v1'), dict(mode='evidence')):
            with self.assertRaises(ValueError):
                check_parts(self.asset, dict(self.entry, **change), {}, {}, self.rule)

    def test_protected_and_missing_parts(self):
        result = check_parts(self.asset, self.entry, {}, {}, self.rule)
        self.assertEqual([p['changed'] for p in result['parts']], [True, False])
        for change in (dict(modified=['b']), dict(modified=[]), dict(findings={'a': 'ok'})):
            with self.assertRaises(ValueError):
                check_parts(self.asset, dict(self.entry, **change), {}, {}, self.rule)
        with self.assertRaises(ValueError):
            indexed(self.asset['parts']*2, 'id')

    def test_adding_views_does_not_grant_mesh_edits(self):
        record = dict(self.entry, mode='evidence', version='v1', sha='a', modified=[])
        self.assertEqual(check_parts(self.asset, record, {}, {}, self.rule)['sha'], 'a')
        with self.assertRaises(ValueError):
            check_parts(self.asset, record, {}, {'triangles': 5}, self.rule)

    def test_angles_bound_to_correct_file_and_camera(self):
        check_views(self.original, 'item', 'a')
        for change in (dict(asset='other'), dict(samples=2), dict(views=[self.front]),
                       dict(views=[self.front, dict(self.side, sha='1')]),
                       dict(views=[self.front, dict(self.side, scale=.9)])):
            with self.assertRaises(ValueError):
                check_views(dict(self.original, **change), 'item', 'a', self.original)
        with self.assertRaises(ValueError):
            check_views(self.original, 'item', 'b')

    def test_old_instance_transform_contacts_and_bounds(self):
        mount = dict(host='h', mode='floor', sign=-1, axis=2)
        contact = dict(mount, state='touch', total=1, hits=1)
        row = dict(asset='key', id='id', task='t', sha='a', version='v1', file='src', references=[],
                   placement=[[1]], fit=[[1]], normalization=[[1]], bounds=[[0, 0, 0], [1, 1, 1]])
        item = dict(key='key', instances=['id'], historic=False, allowed=True, task='t',
                    sha='a', file='src', job='job', frame='f')
        asset = dict(row, instance='id', key='key', source='src', source_job='job', source_frame='f',
                     reference=[], mount=dict(mount, root='root'))
        native = dict(key='key', instance='id', host='h', bounds=row['bounds'], contacts=[[[0, 0, 0], 0]],
                      root=dict(name='root', instance='id', asset='key', matrix=[[1]]))
        def verify(after=native, original=row, source=item):
            check_instance(asset, original, source, contact, native, after)

        verify()
        for change in (dict(host='other'), dict(instance='other'), dict(contacts=[]),
                       dict(bounds=[[0, 0, 0], [1.001, 1, 1]])):
            with self.assertRaises(ValueError):
                verify(dict(native, **change))
        with self.assertRaises(ValueError):
            verify(original=dict(row, fit=[[2]]))
        with self.assertRaises(ValueError):
            verify(source=dict(item, instances=['id', 'other']))
