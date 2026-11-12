"""Behavior of the local production ledger, independent review gates and workbench."""
import copy
from datetime import datetime, timedelta
from http.client import HTTPConnection
from pathlib import Path
import shutil
import sys
import tempfile
import threading
import unittest
from unittest.mock import patch
from urllib.parse import urlsplit

SKILL = Path(__file__).resolve().parents[1] / 'skills/spacebuilder-agent'
sys.path.insert(0, str(SKILL / 'scripts'))
from create_preparation_demo import picture
from production_run import CHECKS, Run, seal, utc, write
from workbench import build, digest, make_server


class ProductionRun(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.directory = Path(temp.name)
        self.run_path = self.directory / 'run'
        self.project = self.directory / 'project'
        self.project.mkdir()
        self.tasks = ['console', 'lamp']
        self.make_run()
        mock = patch.object(Run, 'sources')
        self.sources = mock.start()
        self.addCleanup(mock.stop)

    def make_run(self, task_id='batch', snapshot_sha256='a' * 64):
        self.standard = dict(wall_seconds=7200, reserve_seconds=600, attempts_per_asset=2, total_min=7,
                             assembly_view=[[1, 0, 1], [2, 2, .8]], samples=3,
                             assets=[dict(task_id=task) for task in self.tasks],
                             scoring=dict(intent=dict(weight=.6, minimum=7),
                                          proportions=dict(weight=.4, minimum=7)))
        seal(self.run_path / 'run.json', dict(run_version='1', standard=self.standard, operator='actual-producer',
             project_root=str(self.project.resolve()), started_at=utc().isoformat(), task_id=task_id,
             snapshot_sha256=snapshot_sha256, plan_ref=dict(scene_revision='v1'),
             tasks=[dict(task_id=task, label=task, design_revision='d1', task_revision='t1')
                    for task in self.tasks]), 'run_sha256')
        self.run = Run(self.run_path)

    def start(self, op, task):
        self.run.begin(self.run.state(), op, dict(action='produce', task_id=task, producer='actual-producer'))

    def candidate(self, op, task='lamp', revision='a1', bad_check=None):
        self.start(op, task)
        job = self.run.job(op)
        (job / 'front.png').write_bytes(picture())
        checks = {key: 'failed' if key == bad_check else 'passed' for key in CHECKS}
        return self.run.finish(op, 'candidate', dict(checks=checks, asset_revision=revision))

    def review(self, outcome, *, value=8, issues=()):
        return dict(review_version='1', operation_id=outcome['operation_id'], standard_sha256=digest(self.standard),
                    outcome_sha256=outcome['outcome_sha256'], reviewer='actual-reviewer', scope='full',
                    scores={key: dict(value=value, evidence='front.png', observation='观察')
                            for key in self.standard['scoring']}, issues=list(issues), notes='独立审稿')

    def issue(self, state='open'):
        return dict(issue_id='shade', state=state, blocking=True, observation='材质偏差',
                    evidence='front.png', close_when='原机位确认暖白')

    def test_stale_report_and_producer_identity_are_rejected(self):
        current = self.candidate('lamp-a1')
        report = self.review(current)
        for change in (dict(reviewer='actual-producer'), dict(outcome_sha256='b' * 64),
                       dict(standard_sha256='c' * 64), dict(operation_id='missing')):
            with self.subTest(change=change), self.assertRaises(ValueError):
                self.run.add_review(dict(report, **change))
        self.assertEqual({}, self.run.state()['reviews'])

    def test_high_score_cannot_replace_a_failed_technical_check(self):
        current = self.candidate('lamp-a1', bad_check='dimensions')
        review = self.run.add_review(self.review(current, value=10))
        self.assertFalse(review['technical_passed'])
        self.assertFalse(review['accepted'])
        self.assertEqual('10.0', review['total'])

    def test_repair_carries_issues_forward_and_partial_review_has_no_total(self):
        original = self.candidate('lamp-a1')
        first_review = self.run.add_review(self.review(original, issues=[self.issue()]))
        self.assertFalse(first_review['accepted'])
        repaired = self.candidate('lamp-a2', revision='a2')
        with self.assertRaisesRegex(ValueError, '候选已更新'):
            self.run.add_review(dict(self.review(original), notes='过期复测'))
        closed = dict(self.issue('closed'), observation='原机位复测通过')
        edited = dict(closed, close_when='更宽松条件')
        with self.assertRaisesRegex(ValueError, '沿用'):
            self.run.add_review(self.review(repaired, issues=[edited]))
        partial = dict(self.review(repaired, issues=[closed]), scope='issues', scores={})
        recorded = self.run.add_review(partial)
        self.assertIsNone(recorded['total'])
        self.assertFalse(recorded['accepted'])
        self.assertEqual([], recorded['open_issues'])
        self.assertTrue(self.run.add_review(self.review(repaired))['accepted'])

    def test_missing_score_and_open_blocker_cannot_adopt_candidate(self):
        outcome = self.candidate('lamp-a1')
        missing = self.run.add_review(self.review(outcome, value=None, issues=[self.issue()]))
        self.assertIsNone(missing['total'])
        self.assertFalse(missing['accepted'])
        still_open = self.run.add_review(self.review(outcome, value=10))
        self.assertFalse(still_open['accepted'])
        self.assertEqual(['shade'], [issue['issue_id'] for issue in still_open['open_issues']])

    def test_exact_report_replay_keeps_history_and_time(self):
        outcome = self.candidate('lamp-a1')
        report = self.review(outcome)
        expected = self.run.add_review(report)
        self.assertTrue(expected['accepted'])
        events = self.run.history()
        self.assertEqual(expected, Run(self.run_path).add_review(copy.deepcopy(report)))
        self.assertEqual(events, self.run.history())

    def test_unknown_pending_operation_blocks_restart_and_preserves_success(self):
        console = self.candidate('console-a1', task='console')
        self.start('lamp-a1', 'lamp')
        reopened = Run(self.run_path)
        self.assertEqual(console, reopened.state()['candidates']['console'])
        self.assertEqual('lamp-a1', reopened.public()['pending'])
        with self.assertRaisesRegex(ValueError, '完整回执'):
            reopened.recover('lamp-a1')
        with self.assertRaisesRegex(ValueError, '待核'):
            reopened.begin(reopened.state(), 'duplicate', dict(action='produce', task_id='lamp'))
        self.assertFalse(reopened.job('duplicate').exists())

    def test_sealed_operation_recovers_after_lost_completion_event(self):
        self.start('interrupted', 'lamp')
        with patch.object(Run, 'recover', side_effect=ValueError('lost response')):
            with self.assertRaisesRegex(ValueError, 'lost response'):
                self.run.finish('interrupted', 'failed', dict(reason='producer exited'))
        restarted = Run(self.run_path)
        self.assertEqual('interrupted', restarted.state()['pending'])
        receipt = restarted.recover('interrupted')
        self.assertEqual('failed', receipt['status'])
        self.assertIsNone(restarted.state()['pending'])
        events = restarted.history()
        self.assertEqual(receipt, restarted.recover('interrupted'))
        self.assertEqual(events, restarted.history())

    def test_concurrent_stale_claim_cannot_create_a_second_job(self):
        old = self.run.state()
        self.start('lamp-a1', 'lamp')
        with self.assertRaisesRegex(ValueError, '并发变化'):
            self.run.begin(old, 'competing', dict(action='produce', task_id='lamp'))
        self.assertFalse(self.run.job('competing').exists())

    def test_integration_requires_two_current_full_reviews(self):
        console = self.candidate('console-a1', task='console')
        self.run.add_review(self.review(console))
        self.candidate('lamp-a1')
        with self.assertRaisesRegex(ValueError, '完整独立审稿'):
            self.run.integrate('assembly', 'unneeded-blender')
        self.assertFalse(self.run.job('assembly').exists())

    def test_reframe_retakes_evidence_without_second_model_or_changed_recipe(self):
        source = 'original-assembly'
        self.run.begin(self.run.state(), source, dict(action='integrate', integrator='actual-producer'))
        job = self.run.job(source)
        (job / 'assembly.png').write_bytes(picture())
        original_bytes = b'immutable model test fixture'
        (job / 'assembly.blend').write_bytes(original_bytes)
        view = dict(lens_mm=45, camera=[1, 0, 1], sha256='before')
        checks = dict(native_reopen='passed', support='passed', exchange='passed')
        outcome = self.run.finish(source, 'assembled', dict(view=view, checks=checks))
        with self.assertRaisesRegex(ValueError, '完整独立审稿'):
            self.run.reframe('retake', 'framing', 28, 'unneeded-blender')
        blocker = dict(self.issue(), issue_id='framing', evidence='assembly.png')
        report = self.review(outcome, issues=[blocker])
        for score in report['scores'].values():
            score['evidence'] = 'assembly.png'
        self.assertFalse(self.run.add_review(report)['accepted'])

        def render(_blender, output, _stage, _script, _args, *, reserve, window):
            self.assertEqual(self.standard['reserve_seconds'], reserve)
            self.assertIsNone(window)
            (output / 'assembly.png').write_bytes(picture(True))
            write(output / 'reframe-native.json', dict(view=dict(view, lens_mm=28, sha256='after'),
                  model_sha256=outcome['files']['assembly.blend']))

        with patch.object(self.run, 'native', side_effect=render) as renderer:
            new = self.run.reframe('retake', 'framing', 28, 'unneeded-blender')
            self.assertEqual(new, self.run.reframe('retake', 'framing', 28, 'unneeded-blender'))
            renderer.assert_called_once()
        self.assertEqual(new, self.run.state()['assembly'])
        self.assertEqual(original_bytes, (job / 'assembly.blend').read_bytes())
        self.assertNotIn('assembly.blend', new['files'])
        self.assertEqual(source, new['data']['source_assembly'])
        self.assertEqual(checks, new['data']['checks'])
        self.assertFalse(self.run.public()['accepted'])
        report.update(operation_id='retake', outcome_sha256=new['outcome_sha256'],
                      issues=[dict(blocker, state='closed')])
        self.assertTrue(self.run.add_review(report)['accepted'])
        self.assertTrue(self.run.public()['accepted'])
        with self.assertRaisesRegex(ValueError, '最多完成一次补拍'):
            self.run.reframe('second-retake', 'framing', 26, 'unneeded-blender')

    def test_expired_user_continuation_preserves_original_budget_and_asset_gate(self):
        asset = self.candidate('lamp-a1')
        self.run.begin(self.run.state(), 'assembly', dict(action='integrate', integrator='actual-producer'))
        (self.run.job('assembly') / 'assembly.png').write_bytes(picture())
        assembly = self.run.finish('assembly', 'assembled',
                                   dict(checks=dict(native_reopen='passed', support='passed', exchange='passed')))
        report = self.review(assembly)
        for score in report['scores'].values():
            score['evidence'] = 'assembly.png'
        with self.assertRaisesRegex(ValueError, '原预算已到期'):
            self.run.continue_evidence(1800, '继续原集成复评')
        expired_at = datetime.fromisoformat(self.run.definition['started_at']) + timedelta(days=1)
        with patch('production_run.utc', return_value=expired_at):
            with self.assertRaisesRegex(ValueError, '审稿预算'):
                self.run.add_review(report)
            window = self.run.continue_evidence(1800, '继续原集成复评')
            reopened = Run(self.run_path)
            self.assertEqual(window, reopened.continue_evidence(1800, '继续原集成复评'))
            self.assertEqual(0, reopened.remaining())
            self.assertEqual(1800, reopened.remaining(window))
            with self.assertRaisesRegex(ValueError, '审稿预算'):
                reopened.add_review(self.review(asset))
            self.assertTrue(reopened.add_review(report)['accepted'])

    def test_source_drift_and_budget_keep_candidate_without_new_review(self):
        current = self.candidate('lamp-a1')
        self.sources.side_effect = ValueError('冻结任务包已失效')
        self.assertEqual('冻结任务包已失效', self.run.public()['source_error'])
        with self.assertRaisesRegex(ValueError, '已失效'):
            self.run.add_review(self.review(current))
        self.sources.side_effect = None
        with patch.object(Run, 'remaining', return_value=0):
            with self.assertRaisesRegex(ValueError, '预算'):
                self.run.add_review(self.review(current))
        self.assertEqual(current, self.run.state()['candidates']['lamp'])

    def test_tampered_evidence_stops_readback(self):
        self.candidate('lamp-a1')
        (self.run.job('lamp-a1') / 'front.png').write_bytes(picture(True))
        with self.assertRaisesRegex(ValueError, '产物内容变化'):
            Run(self.run_path).public()

    def test_workbench_serves_only_bound_readback(self):
        shutil.copytree(SKILL / 'assets/examples', self.project, dirs_exist_ok=True)
        view = self.directory / 'view'
        snapshot = build(self.project / 'workbench-demo/project.json', self.project, view)
        with self.assertRaisesRegex(ValueError, '另一工程任务'):
            make_server(view, self.project, production_run=self.run_path)
        self.run_path = self.directory / 'bound'
        self.make_run(snapshot['tasks'][0]['workbench_task_id'], snapshot['snapshot_sha256'])
        current = self.candidate('lamp-a1')
        self.run.add_review(dict(self.review(current), notes='<script>bad()</script>'))
        server = make_server(view, self.project, production_run=self.run_path)
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            endpoint = urlsplit(server.workbench_url)
            conn = HTTPConnection(endpoint.hostname, endpoint.port, timeout=5)
            self.addCleanup(conn.close)
            path = endpoint.path + 'run/'
            conn.request('GET', endpoint.path)
            response = conn.getresponse()
            self.assertIn('执行与回收', response.read().decode())
            conn.request('GET', path)
            response = conn.getresponse()
            body = response.read().decode()
            self.assertEqual(200, response.status)
            self.assertIn('data:image/png;base64,', body)
            self.assertIn('独立审稿通过', body)
            self.assertIn('&lt;script&gt;bad()&lt;/script&gt;', body)
            self.assertNotIn('<script>', body)
            conn.request('POST', path, body=b'{}')
            response = conn.getresponse()
            self.assertEqual(405, response.status)
            response.read()
            conn.request('GET', path, headers={'Host': 'external.test'})
            response = conn.getresponse()
            self.assertEqual(403, response.status)
            response.read()
            self.sources.side_effect = ValueError('源变化')
            conn.request('GET', path)
            response = conn.getresponse()
            self.assertIn('历史证据', response.read().decode())
        finally:
            server.shutdown()
            server.server_close()
            thread.join(timeout=5)


if __name__ == '__main__':
    unittest.main()
