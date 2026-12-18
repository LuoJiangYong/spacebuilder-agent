"""Validate preparation failures without a cloud connection."""
from pathlib import Path
import struct
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]/'skills/spacebuilder-agent/scripts'))
import atlas_chisel_input as chisel


class ChiselPreparationTest(unittest.TestCase):
    def test_old_source_never_starts_blender(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            with patch.object(chisel,'Stills') as stills, patch.object(chisel,'native') as native:
                stills.return_value.project = False
                stills.return_value.receipt.return_value = {'selected': ['overview']}
                stills.return_value.active.side_effect = ValueError('原生版本已变化')
                with self.assertRaisesRegex(ValueError,'原生版本已变化'):
                    chisel.prepare(root,'overview',root/'attempt',root/'delivery','blender','ffmpeg','same room')
            native.assert_not_called()
            self.assertEqual(list(root.iterdir()), [])

    def test_whole_project_cannot_enter_single_task_depth_worker(self):
        with patch.object(chisel,'Stills') as stills, patch.object(chisel,'native') as native:
            stills.return_value.project = True
            with self.assertRaisesRegex(ValueError, '单任务静帧'):
                chisel.prepare('shots','wide','attempt','delivery','blender','ffmpeg','same room')
            stills.return_value.active.assert_not_called()
            native.assert_not_called()

    def test_flipped_exr_rows_do_not_get_a_preparation_receipt(self):
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp)
            (path/'depth.f32le').write_bytes(struct.pack('<ffff',1.,2.,0.,4.))
            (path/'depth.exr').write_bytes(b'fixture')
            with patch.multiple(chisel,WIDTH=2,HEIGHT=2), patch.object(
                    chisel,'ffmpeg_bytes',side_effect=[b'',struct.pack('<ffff',0.,4.,1.,2.)]):
                with self.assertRaisesRegex(ValueError,'像素不一致'):
                    chisel.depth_assets(path,'ffmpeg')
            self.assertFalse((path/'depth-preview.png').exists())
