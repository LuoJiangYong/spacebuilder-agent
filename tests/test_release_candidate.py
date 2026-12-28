"""The installed Skill, external maintenance kit and browser must identify the same payload."""
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'skills/spacebuilder-agent/scripts'))
from package_skill import package
import local_skill as local
import skill_info


class ReleaseCandidate(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        tmp = tempfile.TemporaryDirectory()
        cls.addClassCleanup(tmp.cleanup)
        cls.root = Path(tmp.name).resolve()
        cls.kit = cls.root/'kit'
        cls.archive,cls.manifest = package(cls.kit)
        cls.pin = local.sha(cls.archive)

    def test_install_and_read_identity_without_global_dependencies(self):
        home = self.root/'empty home'
        home.mkdir()
        local.switch(home,local.ABSENT,candidate=self.kit,archive=self.pin)
        check = local.inspect_home(home,home,self.kit,self.pin)
        self.assertTrue(check['matches'])
        self.assertEqual(check['payload_sha256'],self.manifest['payload_sha256'])
        script = Path(check['path'])/'scripts/skill_info.py'
        proc = subprocess.run([sys.executable,'-I','-S','-B',str(script)],capture_output=True)
        self.assertEqual(proc.returncode,1)
        info = json.loads(proc.stdout)
        self.assertFalse(info['workbench_ready'])
        self.assertEqual(info['native']['state'],'not_checked')
        self.assertEqual(info['version'],self.manifest['version'])
        self.assertEqual(info['panel'],check['panel_sha256'])
        self.assertEqual(Path(info['root']),script.parents[1])
        self.assertFalse((script.parents[1]/'local_skill.py').exists())

    def test_inconsistent_identity_or_sidecar_stops_install(self):
        path = self.kit/'manifest.json'
        original = path.read_bytes()
        try:
            for key in ['version','panel_sha256','payload_sha256','blender_lock_sha256']:
                with self.subTest(key=key):
                    path.write_text(json.dumps(dict(self.manifest,**{key:'modified'})),encoding='utf8')
                    with self.assertRaises(ValueError):
                        local.unpack(self.kit,self.pin)
        finally:
            path.write_bytes(original)
        tool = self.kit/'local_skill.py'
        content = tool.read_bytes()
        try:
            tool.write_bytes(content+b'# edit')
            with self.assertRaises(ValueError):
                local.unpack(self.kit,self.pin)
        finally:
            tool.write_bytes(content)

    def test_version_check_binds_build_and_runtime_separately(self):
        lock = skill_info.public_info()['blender']
        self.assertEqual(skill_info.probe(self.root/'missing',lock)['state'],'unavailable')
        def probe(build):
            output = "Blender "+lock['version']+"\n  build hash: "+build+"\n"
            with patch.object(skill_info.subprocess,'run',return_value=subprocess.CompletedProcess([],0,output)):
                return skill_info.probe(Path(sys.executable),lock)['state']
        self.assertEqual(probe(lock['build']),'match')
        self.assertEqual(probe('different'),'mismatch')
        with patch.object(skill_info.metadata,'version',return_value='0.1'):
            self.assertFalse(skill_info.report()['workbench_ready'])
        self.assertTrue(skill_info.report()['workbench_ready'])
