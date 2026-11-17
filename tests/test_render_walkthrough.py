import copy
import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]/'skills/spacebuilder-agent/scripts'))
import render_walkthrough as run
from scene_edit import write
from workbench import digest


def specification():
    return dict(walkthrough_render_version='1', label='走廊侧机位', room='room-a', clearance_m=.2,
                fps=24, frames=24, subjects=['fixture-1'], stops=[
                    dict(frame=1, eye=[.5,.4,1.5], target=[2,1.6,.8], lens_mm=28),
                    dict(frame=24, eye=[3.5,.4,1.5], target=[2,1.6,.8], lens_mm=23)],
                recipe=dict(width=640, height=480, samples=8, seed=1, world_strength=.3, lights=[
                    dict(eye=[1,0,2], target=[2,1,.8], power_w=120, size_m=1, colour=[1,1,1])]))


class TimelineTest(unittest.TestCase):
    def test_nominal_rate_does_not_hide_timestamp_errors(self):
        plan = specification()
        stream = dict(codec_type='video', codec_name='h264', pix_fmt='yuv420p', width=640, height=480,
                      r_frame_rate='24/1', avg_frame_rate='24/1', time_base='1/12288', duration_ts=12288)
        proof = dict(streams=[stream], frames=[dict(best_effort_timestamp=i*512) for i in range(24)])
        self.assertEqual(run.timeline(proof, plan)['duration_s'], 1.)
        proof['frames'][12]['best_effort_timestamp'] = 11*512
        with self.assertRaisesRegex(ValueError, '时间戳'):
            run.timeline(proof, plan)
        proof['frames'][12]['best_effort_timestamp'] = 12*512
        proof['streams'].append(dict(codec_type='audio'))
        with self.assertRaisesRegex(ValueError, '单视频轨道'):
            run.timeline(proof, plan)


class RunTest(unittest.TestCase):
    def setUp(self):
        private = tempfile.TemporaryDirectory()
        self.addCleanup(private.cleanup)
        self.root = Path(private.name)
        self.project = self.root/'project'
        self.store = self.root/'edit'
        self.snapshot = self.root/'snapshot'
        self.folder = self.root/'walk'
        for folder in (self.project, self.store/'versions', self.snapshot):
            folder.mkdir(parents=True)
        c1 = dict(project_id='test', scene_id='one', scene_revision='1')
        plan = dict(c1, spaces=[dict(space_id='room-a', boundary=[[0,0,0],[4,0,0],[4,2,0],[0,2,0]])])
        write(self.project/'plan.json', plan)
        write(self.project/'brief.json', dict(note='original input'))
        (self.store/'scene.blend').write_bytes(b'explicit ordinary-Python fixture')
        self.state = dict(revision='native-one', model='scene.blend', files={'scene.blend':run.sha(self.store/'scene.blend')},
                          plan_ref=c1, config=dict(task_id='task-a', plan='plan.json'),
                          native=dict(instances=[dict(instance_id='fixture-1', room_ref='room-a')]))
        write(self.store/'versions/v00000001.json', self.state)
        watch = {name: run.sha(self.project/name) for name in ('plan.json','brief.json')}
        write(self.store/'binding.json', dict(project_root=str(self.project), inputs={'plan.json':watch['plan.json']}))
        snapshot = dict(workbench_snapshot_version='1', watch=watch, tasks=[dict(workbench_task_id='task-a',
                        input_refs=list(watch), space_ids=['room-a'], plan=plan, plan_file='plan.json')])
        write(self.snapshot/'snapshot.json', dict(snapshot, snapshot_sha256=digest(snapshot)))
        self.spec = self.root/'spec.json'
        write(self.spec, specification())

    def open(self):
        run.initialise(self.snapshot, self.store, 'blender', self.spec, self.folder)
        return run.Walkthrough(self.folder)

    def test_latest_revision_and_watched_task_inputs_are_checked_before_launch(self):
        walk = self.open()
        with patch.object(run, 'native') as worker:
            brief = self.project/'brief.json'
            original = brief.read_bytes()
            brief.write_bytes(b'changed')
            with self.assertRaisesRegex(ValueError, '任务资料已变化'):
                walk.sample('blender', 30, False)
            brief.write_bytes(original)
            write(self.store/'versions/v00000002.json', dict(self.state, revision='native-new'))
            with self.assertRaisesRegex(ValueError, '原生版本已变化'):
                walk.sample('blender', 30, True)
            worker.assert_not_called()
            self.assertFalse((self.folder/'attempts').exists())

    def test_invalid_room_and_reversing_camera_fail_before_creating_run(self):
        original = specification()
        wrong = copy.deepcopy(original)
        wrong['room'] = 'other-room'
        self.spec.write_text(json.dumps(wrong), encoding='utf-8')
        with self.assertRaisesRegex(ValueError, '矩形房间'):
            self.open()
        wrong = copy.deepcopy(original)
        wrong['stops'][-1]['target'] = [2,.4,1.5]
        wrong['stops'][0]['target'] = [2,.4,1.5]
        self.spec.write_text(json.dumps(wrong), encoding='utf-8')
        with self.assertRaisesRegex(ValueError, '连续'):
            self.open()
        self.assertFalse(self.folder.exists())

    def test_partial_and_changed_frame_cannot_be_reused(self):
        walk = self.open()
        attempt = walk.attempt('sample')
        attempt.mkdir()
        walk.complete('sample', attempt, native={})
        attempt = walk.attempt('chunk-0001')
        attempt.mkdir()
        frame = attempt/'frame-0001.png'
        frame.write_bytes(b'partial')
        walk.failed('chunk-0001', attempt, ValueError('controlled'))
        with patch.object(run, 'native') as worker:
            with self.assertRaisesRegex(ValueError, '--recover'):
                walk.render('blender','ffmpeg','ffprobe',20,False)
            worker.assert_not_called()
            complete = walk.attempt('chunk-0001')
            complete.mkdir()
            completed = complete/'frame-0001.png'
            completed.write_bytes(b'complete')
            walk.complete('chunk-0001', complete, native={})
            completed.write_bytes(b'changed')
            with self.assertRaisesRegex(ValueError, '已完成文件已变化'):
                walk.render('blender','ffmpeg','ffprobe',20,True)
            worker.assert_not_called()
        self.assertEqual(frame.read_bytes(), b'partial')
