"""Exercise Atlas shot evidence, ordered recovery, and damaged download refusal."""
from copy import deepcopy
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]/'skills/spacebuilder-agent/scripts'))
from atlas_generate_result import media_from_frames, ordered_download, shot_request
from preview_delivery import sha
from workbench import encoded


def camera(index):
    return {'intrinsics': dict(width=1280, height=720, fx=746., fy=746., cx=640., cy=360.),
            'extrinsics': dict(position=[index*.01, 1.5, -.35], quaternion=[0.,0.,0.,1.], coordinateSystem='rub')}


def save(path, value):
    path.write_bytes(encoded(value))


class AtlasSequence(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.cameras = [camera(i) for i in range(48)]
        self.inventory = dict(operation_id='original', files={})
        remote, downloaded = [], []
        for i, pose in enumerate(self.cameras):
            ref = f'frames_{i:02d}_image.jpg'
            (self.root/ref).write_bytes(f'fixture_frame_{i}'.encode())
            self.inventory['files'][ref] = sha(self.root/ref)
            remote.append(dict(imageAsset=dict(assetId=f'asset-{i}'), camera=deepcopy(pose)))
            downloaded.append(dict(imageAsset=dict(assetId=f'asset-{i}', path=ref), camera=deepcopy(pose)))
        operation = dict(id='original', done=True, error=None, metadata=dict(task='atlasGenerate', state='SUCCEEDED'))
        self.operation = dict(operation, response=dict(frames=remote))
        self.download = dict(operation, response=dict(frames=downloaded))

    def frames(self):
        return ordered_download(self.operation, self.download, self.inventory, self.root, self.cameras)

    def test_reads_all_48_assets_in_original_camera_order(self):
        actual = list(self.frames())
        self.assertEqual([row['frame'] for _, row in actual], list(range(1,49)))
        self.assertTrue(actual[-1][0].samefile(self.root/'frames_47_image.jpg'))
        self.assertEqual(actual[-1][1]['asset_id'], 'asset-47')
        self.assertEqual(actual[-1][1]['sha256'], self.inventory['files']['frames_47_image.jpg'])
        self.assertEqual(actual[-1][1]['delta']['status'], 'matched')

    def test_rejects_wrong_operation_missing_frame_reordered_frame_and_pose_drift(self):
        original = deepcopy(self.download)
        self.download['id'] = 'different'
        with self.assertRaisesRegex(ValueError, '成功终态'):
            list(self.frames())
        self.download = deepcopy(original)
        self.download['response']['frames'].pop()
        with self.assertRaisesRegex(ValueError, '完整的 48 张'):
            list(self.frames())
        self.download = deepcopy(original)
        self.download['response']['frames'][3]['imageAsset']['path'] = 'frames_04_image.jpg'
        with self.assertRaisesRegex(ValueError, '响应顺序不一致'):
            list(self.frames())
        self.download = original
        self.operation['response']['frames'][1]['camera'] = camera(80)
        self.download['response']['frames'][1]['camera'] = camera(80)
        with self.assertRaisesRegex(ValueError, '返回机位超出公差'):
            list(self.frames())

    def test_changed_download_is_stopped_before_encoding(self):
        (self.root/'frames_00_image.jpg').write_bytes(b'changed bytes')
        with patch('atlas_generate_result.decode_image', return_value=(dict(sha256='changed'), b'')), \
             patch('atlas_generate_result.process') as encode:
            with self.assertRaisesRegex(ValueError, '下载字节已改变'):
                media_from_frames(self.frames(), self.root, self.root, 'ffmpeg', 'ffprobe')
        encode.assert_not_called()
        self.assertFalse((self.root/'walkthrough.mp4').exists())

    def test_actual_request_may_replace_asset_ids_but_cannot_reorder_camera_targets(self):
        run = self.root/'run'
        run.mkdir()
        source = dict(revision='native-revision', model_sha256='source-sha')
        files = dict(context1_rgb='rgb-1', context1_depth='depth-1', context2_rgb='rgb-2', context2_depth='depth-2')
        record = dict(digest='sealed', binding=dict(task_id='room-task'),
                      source=dict(version=source['revision'], model_sha256=source['model_sha256']),
                      files={'rgb.png':files['context1_rgb'], 'depth.exr':files['context1_depth']})
        public = dict(artifacts=dict(rgb='rgb.png', depth='depth.exr', camera='camera.json'))
        save(self.root/'camera.json', self.cameras[0])
        save(run/'target-cameras.json', self.cameras)
        template = dict(contextFrames=[dict(camera=view, imageAsset=dict(assetId='placeholder'),
                                            depth=dict(depthAsset=dict(assetId='placeholder')))
                                       for view in (self.cameras[0], self.cameras[-1])],
                        targetCameras=self.cameras, prompt='Synthetic neutral room', returnDepth=False, enhancePrompt=False)
        save(run/'request-template.json', template)
        report = dict(source_version=source['revision'], source_model_sha256=source['model_sha256'],
                      frames=48, fps=24, seconds=2, first_preparation='sealed', wall_crossing='blocked',
                      minimum_clearance_m=.35, clearance_required_m=.2,
                      target_cameras_sha256=sha(run/'target-cameras.json'),
                      context2=dict(rgb=dict(sha256=files['context2_rgb']),depth=dict(sha256=files['context2_depth'])))
        save(run/'preflight-report.json', report)
        save(run/'intent.json', dict(task='atlasGenerate', frames=48, fps=24, binding=record['binding'], source=source,
                                     preparation_digest='sealed', approved_inputs=files, idem='same',
                                     cameras_sha256=report['target_cameras_sha256'],
                                     template_sha256=sha(run/'request-template.json'),
                                     preflight_sha256=sha(run/'preflight-report.json')))
        assets = {key:dict(id='asset-'+key, state='READY', sha256=value, reused=key=='context1_depth',
                           mime='image/png' if key.endswith('_rgb') else 'image/x-exr') for key,value in files.items()}
        save(run/'input-assets.json', assets)
        request = deepcopy(template)
        for i, frame in enumerate(request['contextFrames'],1):
            frame['imageAsset']['assetId'] = assets[f'context{i}_rgb']['id']
            frame['depth']['depthAsset']['assetId'] = assets[f'context{i}_depth']['id']

        def bind():
            save(run/'request.json', request)
            save(run/'request-binding.json', dict(idem='same', request_sha256=sha(run/'request.json')))

        with patch('atlas_generate_result.prepared_bundle', return_value=(record, public)):
            bind()
            self.assertEqual(shot_request(self.root, run)[3], self.cameras)
            request['targetCameras'].reverse()
            bind()
            with self.assertRaisesRegex(ValueError, '冻结参数'):
                shot_request(self.root, run)
