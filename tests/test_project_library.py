"""Inventory and history contracts only. Project models stay in the local acceptance run."""
from pathlib import Path
import sys
import tempfile
import threading
from types import SimpleNamespace
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]/'skills/spacebuilder-agent/scripts'))
from project_library import Choices, classify, dimensions, external, inspect_record
from workbench import digest, encoded, file_hash


class InventoryContracts(unittest.TestCase):
    def test_all_instances_need_support_and_shape(self):
        touch = dict(state='touch')
        for contacts in ([], [touch, dict(state='gap')], [dict(state='unknown')]):
            self.assertEqual(classify('passed', contacts, False, True, True)[0], 'check')
        self.assertEqual(classify('passed', [touch, touch], False, True, True)[0], 'reuse')
        self.assertEqual(classify('not_checked', [touch], False, True, True)[0], 'check')

    def test_editability_does_not_excuse_failure_or_missing_rights(self):
        self.assertEqual(classify('passed', [], True, True, True)[0], 'modify')
        self.assertEqual(classify('failed', [], True, True, True)[0], 'repair')
        for inspected, allowed in [(False, True), (True, False)]:
            self.assertEqual(classify('passed', [dict(state='touch')], True, inspected, allowed)[0], 'blocked')

    def test_inspection_must_match_and_preserve_the_file(self):
        for sha, unchanged in [('a', False), ('b', True)]:
            with self.assertRaises(ValueError):
                inspect_record(dict(sha256=sha, source_unchanged=unchanged), 'a')
        for n in [False, -1, float('inf'), float('nan')]:
            with self.assertRaises(ValueError):
                dimensions(dict(bounds=dict(extent_xyz=[1, n, 2])))

    def test_unpacked_texture_cannot_qualify_a_model(self):
        report = dict(sha256='a', source_unchanged=True, bounds=dict(extent_xyz=[1, 1, 1]),
                      checks=dict(file_read='passed', geometry_measurement='passed', texture_files='passed'),
                      objects=[dict(type='MESH', triangles=1, modifiers=[], materials=[])],
                      images=[dict(available=True, packed=False)])
        self.assertFalse(inspect_record(report, 'a')['packed'])

    def test_no_automatic_use_or_active_content_from_a_catalog(self):
        record = dict.fromkeys('catalog_id label category kind provider format terms upstream date style price version'.split(), 'id')
        record.update(url='https://example.org/a', terms_url='https://example.org/b')
        self.assertFalse(external(record)['allowed'])
        for url in ['javascript:alert(1)', 'file:///x', 'https://name:pass@example.org/']:
            with self.assertRaises(ValueError):
                external(dict(record, url=url))


class ChoiceContracts(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        root = Path(directory.name).resolve()
        (root/'evidence').write_bytes(b'proof')
        watch = {'evidence': file_hash(root/'evidence')}
        item = dict(key='asset', state='check', reasons=['unknown'], version='v1')
        lib = dict(config='evidence', scope='evidence', items=[item])
        snapshot = dict(watch=watch, project_ref='evidence', data=dict(library=lib))
        snapshot['snapshot_sha256'] = digest(snapshot)
        st = (root/'evidence').stat()
        review = SimpleNamespace(root=root, snapshot=snapshot, lock=threading.Lock(), pending=False,
                                 failed={}, stamps={'evidence': (st.st_size, st.st_mtime_ns, st.st_ino)})
        self.log = Choices(review, root/'notes')
        self.body = dict(key='asset', action='hold', head=self.log.version, version=self.log.version, note='test')

    def test_competing_writers_and_clear(self):
        state = self.log.save(self.body)
        with self.assertRaises(ValueError):
            self.log.save(self.body)
        result = self.log.save(dict(self.body, head=state['head'], action='clear'))
        self.assertEqual([e['action'] for e in result['history']], ['hold', 'clear'])
        self.assertEqual(Choices(self.log.review, self.log.folder.parent).state(), result)

    def test_modified_or_missing_history_is_rejected(self):
        self.log.save(self.body)
        file = self.log.folder/'00000001.json'
        file.write_bytes(encoded(dict(self.log.state()['history'][0], digest='0')))
        with self.assertRaises(ValueError):
            self.log.state()
        file.rename(self.log.folder/'00000002.json')
        with self.assertRaises(ValueError):
            self.log.state()

    def test_ineligible_actions_and_outdated_source_cannot_write(self):
        for change in [dict(version='old'), dict(action='reuse'), dict(note='x'*401), dict(path='x')]:
            with self.assertRaises(ValueError):
                self.log.save(dict(self.body, **change))
        self.log.review.pending = True
        with self.assertRaises(ValueError):
            self.log.save(self.body)
        self.log.review.pending = False
        (self.log.review.root/'evidence').write_bytes(b'changed')
        with self.assertRaises(ValueError):
            self.log.save(self.body)
        self.assertFalse(self.log.folder.exists())
