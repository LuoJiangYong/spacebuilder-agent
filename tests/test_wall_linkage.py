"""Deterministic wall geometry, source provenance and shared W4 publication behavior."""
import copy
import hashlib
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

from wall_linkage_fixture import DEFAULT_SKILL, declarations

sys.path.insert(0, str(DEFAULT_SKILL / 'scripts'))
from build_space import compile_build
from scene_edit import write
from validate_contracts import validate
from wall_edit import WallStore, derive
from wall_geometry import capability, control_rows, solve
from workbench import digest, encoded, file_hash


class Inputs:
    def setUp(self):
        plan, config, layout, tasks, _ = declarations()
        self.plan, self.config, self.layout, self.tasks = plan, config, layout, tasks
        self.readable = {s['source_id']: s['sha256'] for s in plan['sources']}
        self.native = dict(manifest=compile_build(plan, config), profile_issues=[], parented_assets=[])
        self.ability = capability(plan, layout, self.readable, self.native)
        self.state = dict(plan=plan, config=config, layout=layout, native=self.native, ability=self.ability,
                          revision='0' * 64, model_sha256='1' * 64, carried={}, readable=self.readable,
                          records=[dict(task=t, assembly=None) for t in tasks])
        self.assertIsNone(self.ability['global_lock'])

    def op(self, eid='south-wall', control='end', to=4.6):
        rows = control_rows(self.layout, self.ability, self.native['manifest'])
        row = next(r for r in rows if r['element_id'] == eid)
        return {'element_id': eid, 'control': control, 'from': row['controls'][control]['value'], 'to': to, 'unit': 'm'}

    def request(self, *ops, operation_id='test-group'):
        return dict(edit_version='1', base_revision=self.state['revision'], operation_id=operation_id, operations=list(ops))

    def derive(self, *ops):
        return derive(self.state, self.request(*ops))


class WallLinkage(Inputs, unittest.TestCase):
    def test_endpoint_reconnects_wall_pair_and_changes_room_chain(self):
        out = self.derive(self.op())
        self.assertEqual(set(out['selected']), {'east-wall', 'south-wall', 'north-wall', 'floor', 'door', 'window'})
        self.assertAlmostEqual(out['target']['geometry']['clear']['x'], 4.5)
        self.assertAlmostEqual(out['target']['geometry']['walls']['south-wall']['length'], 4.9)
        self.assertAlmostEqual(out['target']['openings']['window']['center'][0], 4.6)
        self.assertAlmostEqual(out['target']['openings']['window']['along'], .5)

    def test_start_endpoint_keeps_hosted_opening_distance_from_directed_joint(self):
        out = self.derive(self.op(control='start', to=-.4))
        door = out['target']['openings']['door']
        self.assertAlmostEqual(door['along'], .6)
        self.assertAlmostEqual(door['start'][0], .2)
        self.assertAlmostEqual(door['offset'], .7)
        self.assertAlmostEqual(out['target']['geometry']['clear']['x'], 4.3)

    def test_normal_translation_adjusts_neighbor_and_void_but_not_door_width(self):
        out = self.derive(self.op(control='line', to=.05))
        geo, openings = out['target']['geometry'], out['target']['openings']
        self.assertAlmostEqual(geo['clear']['y'], 1.85)
        self.assertAlmostEqual(geo['walls']['east-wall']['length'], 1.85)
        self.assertAlmostEqual(openings['window']['center'][1], 1.15)
        self.assertAlmostEqual(openings['door']['center'][1], .05)
        self.assertEqual(openings['door']['width'], .9)

    def test_thickness_preserves_centerline_and_recomputes_room_slab_and_cutter(self):
        out = self.derive(self.op('east-wall', 'thickness', .24))
        geo, window = out['target']['geometry'], out['target']['openings']['window']
        self.assertAlmostEqual(geo['walls']['east-wall']['origin'][0], 4.1)
        self.assertAlmostEqual(geo['clear']['x'], 3.98)
        self.assertAlmostEqual(geo['slab']['length'], 4.42)
        self.assertAlmostEqual(window['cutter_depth'], .26)

    def test_height_updates_its_own_measure_and_keeps_neighbor_height_and_slab(self):
        out = self.derive(self.op(control='height', to=3.05))
        geo = out['target']['geometry']
        self.assertEqual(out['selected'], ['door', 'south-wall'])
        self.assertEqual(geo['walls']['east-wall']['height'], 2.8)
        self.assertEqual(geo['slab'], self.ability['base']['geometry']['slab'])
        self.assertEqual([m['role'] for m in out['diff']['measures']], ['height'])

    def test_group_is_order_independent_and_uses_single_new_scene_version(self):
        ops = [self.op(), self.op(control='line', to=.05), self.op('east-wall', 'thickness', .24)]
        first, second = self.derive(*ops), self.derive(*reversed(ops))
        self.assertEqual(first['target'], second['target'])
        self.assertAlmostEqual(first['target']['geometry']['clear']['x'], 4.48)
        self.assertEqual(first['config']['plan_ref']['scene_revision'], first['plan']['scene_revision'])
        self.assertNotEqual(first['plan']['scene_revision'], self.plan['scene_revision'])
        self.assertEqual(first['plan']['sources'][-1]['sha256'], hashlib.sha256(encoded(first['intent'])).hexdigest())

    def test_new_design_values_keep_parent_confirmation_and_c2_protection(self):
        out = self.derive(self.op())
        original_width = next(m for m in self.plan['measures'] if m['measure_id'] == 'room-width')
        self.assertEqual(next(m for m in out['plan']['measures'] if m['measure_id'] == 'room-width'), original_width)
        new = next(m for m in out['plan']['measures'] if m['measure_id'] == out['layout']['clear_measures']['x'])
        self.assertEqual((new['basis'], new['confirmation']), ('design', 'unconfirmed'))
        task = out['records'][0]['task']
        self.assertEqual(task['target_dimensions']['width'], {'measure_ref': 'room-width'})
        self.assertIsNone(task['target_dimensions']['height']['value'])
        self.assertEqual(task['unresolved'][0]['blocks'], ['installation_acceptance'])
        self.assertEqual(out['diff']['impacts'][0]['dimensions'][0]['protected'], True)
        self.assertFalse(validate(out['plan'], task))

    def test_wall_floor_and_opening_support_has_traceable_review_status(self):
        out = self.derive(self.op(control='line', to=.05))
        anchors = {a['anchor_id']: a for a in out['diff']['anchors']}
        self.assertAlmostEqual(anchors['south-support']['after']['point'][1], .15)
        self.assertEqual(anchors['floor-top']['before'], anchors['floor-top']['after'])
        self.assertAlmostEqual(anchors['window-opening']['after']['center'][1], 1.15)
        self.assertEqual(out['diff']['impacts'][0]['supports'][0]['status'], 'recheck')

    def test_affected_unknown_anchor_is_cleared_without_invented_geometry(self):
        unknown = dict(anchor_id='unmapped', kind='point', owner_id='east-wall', frame_id='scene',
                       geometry=dict(type='point', point=[4, 1, 1]), source_refs=[], measure_refs=[])
        self.plan['anchors'].append(unknown)
        out = self.derive(self.op())
        anchor = next(a for a in out['diff']['anchors'] if a['anchor_id'] == 'unmapped')
        self.assertEqual(anchor['status'], 'unresolved')
        self.assertIsNone(anchor['after'])
        self.assertIsNotNone(unknown['geometry'])

    def test_unknown_or_load_bearing_neighbor_locks_linked_command(self):
        for status in ('unknown', 'load_bearing', 'exterior'):
            with self.subTest(status=status):
                self.layout['walls'][1]['structure'] = status
                ability = capability(self.plan, self.layout, self.readable, self.native)
                with self.assertRaisesRegex(ValueError, 'east-wall'):
                    solve(self.layout, self.native, ability, [self.op()])

    def test_missing_structure_file_locks_partition(self):
        self.readable.pop('synthetic-structure')
        ability = capability(self.plan, self.layout, self.readable, self.native)
        self.assertIsNone(ability['global_lock'])
        self.assertEqual(len(ability['locks']), 4)
        with self.assertRaisesRegex(ValueError, '结构依据'):
            solve(self.layout, self.native, ability, [self.op(control='height', to=3)])

    def test_slab_without_geometry_change_authority_still_allows_height(self):
        del self.layout['slab_source_ref']
        ability = capability(self.plan, self.layout, self.readable, self.native)
        with self.assertRaisesRegex(ValueError, '楼板'):
            solve(self.layout, self.native, ability, [self.op()])
        solve(self.layout, self.native, ability, [self.op(control='height', to=3)])

    def test_bad_topology_and_assumed_metric_lock_explicitly(self):
        self.layout['walls'][0], self.layout['walls'][1] = self.layout['walls'][1], self.layout['walls'][0]
        self.assertIn('顺序', capability(self.plan, self.layout, self.readable, self.native)['global_lock'])
        self.plan['coordinate_frame']['scale_status'] = 'assumed'
        self.assertIn('尺度', capability(self.plan, self.layout, self.readable, self.native)['global_lock'])

    def test_unsupported_native_profile_locks_even_with_valid_c1(self):
        self.native['profile_issues'] = ['Unsupported modifiers']
        self.assertIn('Unsupported modifiers', capability(self.plan, self.layout, self.readable, self.native)['global_lock'])

    def test_shortening_and_height_cannot_truncate_an_opening(self):
        for op in (self.op(to=1.), self.op(control='height', to=2.05)):
            with self.subTest(op=op), self.assertRaisesRegex(ValueError, '洞口'):
                self.derive(op)

    def test_reversed_or_collapsed_room_is_rejected(self):
        with self.assertRaisesRegex(ValueError, '内墙面'):
            self.derive(self.op(to=-.2))

    def test_stale_baseline_nonfinite_and_noop_are_refused(self):
        for op in ({**self.op(), 'from': 4.2}, self.op(to=float('inf')), self.op(to=4.1)):
            with self.subTest(op=op), self.assertRaises(ValueError):
                self.derive(op)

    def test_two_commands_on_same_joint_are_refused(self):
        with self.assertRaisesRegex(ValueError, '同一连接'):
            self.derive(self.op(), self.op('east-wall', 'line', 4.8))

    def test_native_parent_dependency_refused_before_application(self):
        self.native['parented_assets'] = [dict(object_name='panel', element_id='south-wall')]
        with self.assertRaisesRegex(ValueError, 'panel'):
            self.derive(self.op(control='height', to=3))

    def test_files_with_output_names_keep_old_content_under_parent_reference(self):
        self.state['carried'] = {'room.blend': '1' * 64, 'inputs/structure.txt': '2' * 64}
        out = self.derive(self.op())
        self.assertTrue(out['remapped']['room.blend'].startswith('parent-files/'))
        self.assertEqual(out['carried'][out['remapped']['room.blend']], '1' * 64)


class WallPublication(Inputs, unittest.TestCase):
    """Exercise wall selection and store publication with deterministic fake output bytes."""

    def setUp(self):
        super().setUp()
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        base = Path(temporary.name).resolve()
        root, folder = base / 'project', base / 'store'
        root.mkdir()
        (root / 'input').write_bytes(b'parent')
        write(folder / 'binding.json', dict(wall_project_version='1', project_root=str(root), inputs={'input': file_hash(root / 'input')}))
        self.root = root
        self.store = WallStore(folder, base / 'blender-placeholder')
        self.state.update(number=0, plan_ref=self.config['plan_ref'], model='initial/room.blend', bundle='initial')
        model = folder / self.state['model']
        model.parent.mkdir()
        model.write_bytes(b'original model bytes')
        self.state['files'] = {self.state['model']: file_hash(model)}
        self.state['native']['installation'] = {'tested_separately': True}
        write(folder / 'versions/v00000000.json', self.state)

    def preview(self, request):
        return self.store.preview(request)['preview_digest']

    def fake_apply(self, request, preview, state, attempt):
        attempt.mkdir(parents=True)
        (attempt / 'room.blend').write_bytes(b'new model bytes')
        new = copy.deepcopy(state)
        new.update(number=state['number'] + 1, revision='2' * 64, model=(attempt / 'room.blend').relative_to(self.store.folder).as_posix())
        new['files'] = {new['model']: file_hash(attempt / 'room.blend')}
        return new, {}

    def test_apply_is_atomic_and_replays_without_new_attempt(self):
        request = self.request(self.op())
        other = self.op(control='height', to=3)
        self.store.save(request['operations'] + [other], None)
        key = self.preview(request)
        with patch.object(self.store, 'apply_preview', side_effect=self.fake_apply) as build:
            self.assertFalse(self.store.apply(request, key)['replayed'])
            self.assertTrue(self.store.apply(request, key)['replayed'])
            self.assertEqual(build.call_count, 1)
        self.assertEqual(self.store.draft()['operations'], [other])
        self.assertEqual(self.store.draft()['base_revision'], request['base_revision'])
        with self.assertRaisesRegex(ValueError, '源版本'):
            self.store.preview(self.request(other, operation_id='old-source'))

    def test_failed_group_keeps_success_and_draft_then_recovers_original_request(self):
        request = self.request(self.op(), self.op(control='height', to=3))
        draft = self.store.save(request['operations'], None)
        key = self.preview(request)

        def fail_after_output(*args):
            self.fake_apply(*args)
            raise ValueError('independent reopen failed')

        with patch.object(self.store, 'apply_preview', side_effect=fail_after_output):
            with self.assertRaisesRegex(ValueError, 'reopen'):
                self.store.apply(request, key)
        self.assertEqual(self.store.head()['revision'], self.state['revision'])
        self.assertEqual(self.store.draft(), draft)
        folder = self.store.folder / 'operations/test-group'
        failed = next(folder.glob('attempt-*/room.blend'))
        with self.assertRaisesRegex(ValueError, 'explicit recover'):
            self.store.apply(request, key)
        with patch.object(self.store, 'apply_preview', side_effect=self.fake_apply):
            self.store.apply(request, key, recover=True)
        self.assertEqual(len(list(folder.glob('attempt-*'))), 2)
        self.assertEqual(failed.read_bytes(), b'new model bytes')
        self.assertEqual(self.store.draft()['operations'], [])

    def test_blocked_preview_has_no_apply_token_or_operation(self):
        request = self.request(self.op(control='height', to=2.05))
        result = self.store.preview(request)
        self.assertIn('洞口', result['blocked'])
        self.assertIsNone(result['preview_digest'])
        with self.assertRaisesRegex(ValueError, 'Selected preview'):
            self.store.apply(request, digest(request))
        self.assertFalse((self.store.folder / 'operations').exists())

    def test_original_drift_and_changed_selection_are_refused(self):
        request = self.request(self.op())
        key = self.preview(request)
        with self.assertRaisesRegex(ValueError, 'Changed selection'):
            self.store.apply(self.request(self.op(to=4.7)), key)
        (self.root / 'input').write_bytes(b'manual edit')
        with self.assertRaisesRegex(ValueError, '人工修改'):
            self.store.apply(request, key)

    def test_draft_from_other_view_version_cannot_rebase_implicitly(self):
        with self.assertRaisesRegex(ValueError, 'Source changed'):
            self.store.save([self.op()], None, expected_base='3' * 64)
        self.assertEqual(self.store.draft()['number'], 0)

    def test_empty_draft_and_nonarray_cannot_bypass_schema(self):
        self.assertEqual(self.store.save([], None)['operations'], [])
        with self.assertRaisesRegex(ValueError, 'wall-edit'):
            self.store.save(None, self.store.draft()['digest'])


if __name__ == '__main__':
    unittest.main()
