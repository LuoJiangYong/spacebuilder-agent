"""Exercise the local installation transaction in a disposable Codex home."""
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch
import zipfile

sys.path.insert(0, str(Path(__file__).resolve().parents[1]/'tools'))
import local_skill as local


class DailyInstall(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.home = Path(temp.name).resolve()/'local home'
        self.live = self.home/'skills'/local.NAME
        self.live.mkdir(parents=True)
        self.entry = '---\nname: spacebuilder-agent\n---\n'
        (self.live/'SKILL.md').write_text(self.entry+'old',encoding='utf8')
        (self.live/'local').write_bytes(b'preserve')
        (self.live/'__pycache__').mkdir()
        (self.live/'__pycache__/old.pyc').write_bytes(b'cache')
        (self.live/'empty').mkdir()
        self.old = local.inventory(self.live)
        self.key = local.identity(self.old)
        self.candidate = self.home.parent/'candidate'
        self.candidate.mkdir()
        self.archive = self.candidate/'skill.zip'
        self.make_zip()

    def make_zip(self,extra='scripts/workbench.py'):
        with zipfile.ZipFile(self.archive,'w') as z:
            z.writestr(local.NAME+'/SKILL.md',self.entry+'new')
            z.writestr(local.NAME+'/'+extra,b'workbench')
        if '\\' in extra:
            # Windows ZipInfo normalises separators on creation. Exercise an actual backslash.
            self.archive.write_bytes(self.archive.read_bytes().replace(extra.replace('\\','/').encode(),extra.encode()))
        import hashlib
        self.hash = local.sha(self.archive)
        with zipfile.ZipFile(self.archive) as z:
            manifest = dict(package=local.NAME,archive_sha256=self.hash,
                            files={k.split('/',1)[1]:hashlib.sha256(z.read(k)).hexdigest() for k in z.namelist()})
        (self.candidate/'manifest.json').write_text(json.dumps(manifest),encoding='utf8')

    def update(self):
        return local.switch(self.home, self.key, candidate=self.candidate, archive=self.hash)

    def restore(self,record):
        return local.switch(self.home, record['target'],restore=record['record'],backup_id=self.key)

    def test_verified_backup_before_switch_and_restore(self):
        result = self.update()
        self.assertEqual(self.old,local.inventory(Path(result['backup'])))
        self.assertFalse(Path(result['backup']).is_relative_to(self.live.parent))
        self.assertEqual([self.live],list(self.live.parent.iterdir()))
        self.assertFalse((self.live/'local').exists())
        self.assertEqual(local.describe(self.live)['workbench'], local.sha(self.live/'scripts/workbench.py'))
        again = self.restore(result)
        self.assertEqual(self.key,again['target'])
        self.assertEqual(self.old,local.inventory(self.live))
        self.assertEqual(self.update()['target'],result['target'])

    def test_manual_change_never_overwritten(self):
        (self.live/'local').write_bytes(b'changed')
        with self.assertRaises(ValueError):
            self.update()
        self.assertEqual((self.live/'local').read_bytes(),b'changed')

    def test_invalid_zip_and_escape_leave_old_tree(self):
        self.archive.write_bytes(b'incomplete')
        with self.assertRaises(ValueError):
            self.update()
        for name in ['../outside','/outside',r'folder\file','SKill.md','c:/outside']:
            with self.subTest(member=name):
                self.make_zip(name)
                with self.assertRaises(ValueError):
                    self.update()
        self.assertEqual(self.old,local.inventory(self.live))
        self.assertFalse(list(self.home.rglob('outside')))

    def test_damaged_backup_keeps_current(self):
        result = self.update()
        (Path(result['backup'])/'local').write_bytes(b'broken')
        with self.assertRaises(ValueError):
            self.restore(result)
        self.assertEqual(local.describe(self.live)['tree'], result['target'])

    def test_interrupted_swap_restores_original(self):
        move = local.move_directory
        def fail(source, target, allowed):
            if source.name == 'prepared':
                raise OSError('interrupted')
            return move(source, target, allowed)
        with patch.object(local,'move_directory',side_effect=fail), self.assertRaises(OSError):
            self.update()
        self.assertEqual(self.old,local.inventory(self.live))

    def test_verification_failure_keeps_both_versions(self):
        inventory = local.inventory
        def fault(folder):
            current = inventory(folder)
            if folder == self.live and 'scripts/workbench.py' in current:
                raise ValueError('read back failed')
            return current
        with patch.object(local,'inventory',side_effect=fault), self.assertRaises(ValueError):
            self.update()
        self.assertEqual(self.old,inventory(self.live))
        self.assertEqual(len(list(self.home.glob('skill-backups/*/*/prepared/scripts/workbench.py'))),1)

    def test_blind_restore_and_wrong_home_fail(self):
        with self.assertRaises(ValueError):
            local.switch(self.home,self.key,restore='../elsewhere',backup_id=self.key)
        with self.assertRaises(ValueError):
            local.location(Path('relative'))
        self.assertEqual(self.old,local.inventory(self.live))
