"""Freeze actual references and check the bounded Hi3D MCP receipt protocol without spending."""
import base64
from datetime import timedelta
import json
from pathlib import Path
import struct
import sys
import tempfile
import unittest
from unittest.mock import patch

SKILL = Path(__file__).resolve().parents[1] / 'skills/spacebuilder-agent'
sys.path.insert(0, str(SKILL / 'scripts'))
from create_preparation_demo import picture
from hi3d_fixture import make_fixture
from hi3d_job import Hi3DJob, REQUEST, glb_document, initialise, provider_url
from production_run import seal, utc
from workbench import digest


def diagnostic_glb(**fields):
    document = json.dumps(dict(asset={'version': '2.0'}, meshes=[{'primitives': []}], **fields)).encode()
    document += b' ' * (-len(document) % 4)
    return struct.pack('<4sIII4s', b'glTF', 2, 20 + len(document), len(document), b'JSON') + document


class Hi3DProtocol(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.run = self.root / 'run'
        self.run.mkdir()
        self.start = utc()
        seal(self.run / 'run.json', dict(run_version='1', kind='hi3d_mcp', project_root=str(self.root),
              reference={'sha256': 'a' * 64}, request=dict(REQUEST, prompt='fixture')), 'run_sha256')
        self.job = Hi3DJob(self.run)
        scope = patch.object(Hi3DJob, 'current')
        self.current = scope.start()
        self.addCleanup(scope.stop)

    def upload(self, token='transient-token'):
        return dict(file_token=token, expires_at=(self.start + timedelta(days=1)).isoformat(),
                    request_id='upload-request')

    def quote(self, identifier='quote-first', end=None):
        return dict(quote_id=identifier, can_submit=True, estimated_points=45,
                    expires_at=(end or self.start + timedelta(minutes=5)).isoformat(),
                    parameters=dict(self.job.definition['request'], model_type='standard', generation_type='both',
                                    output_format='GLB', source_image_index=0, file_tokens=['transient-token']))

    def quoted(self):
        self.job.quote_request(self.upload())
        return self.job.record_quote(self.quote())

    def started(self):
        self.quoted()
        return self.job.claim('quote-first', 45, '用户明确确认此报价')

    def test_free_quote_is_bound_to_exact_input_and_wire_parameters(self):
        quote_action = self.job.quote_request(self.upload())
        self.assertEqual('mcp__hi3d__quote_generation', quote_action['tool'])
        self.assertEqual(['transient-token'], quote_action['arguments']['file_tokens'])
        mismatch = self.quote()
        mismatch['parameters']['file_tokens'] = ['different-token']
        with self.assertRaisesRegex(ValueError, '不同的上传素材'):
            self.job.record_quote(mismatch)
        mismatch = self.quote()
        mismatch['parameters']['license'] = 'cc-by-4.0'
        with self.assertRaisesRegex(ValueError, '实际报价参数'):
            self.job.record_quote(mismatch)
        raw = self.quote()
        result = self.job.record_quote(raw)
        self.assertEqual(45, result['points'])
        self.assertEqual(result, self.job.record_quote(raw))
        self.assertNotIn('transient-token', json.dumps(self.job.history()))

    def test_quality_display_name_requires_explicit_standard_backend(self):
        self.job.quote_request(self.upload())
        quote = self.quote()
        quote['parameters']['model_type'] = 'quality'
        with self.assertRaisesRegex(ValueError, '实际报价参数'):
            self.job.record_quote(quote)
        quote['parameters']['backend_model_type'] = 'master'
        with self.assertRaisesRegex(ValueError, '实际报价参数'):
            self.job.record_quote(quote)
        quote['parameters']['backend_model_type'] = 'standard'
        record = self.job.record_quote(quote)
        self.assertEqual('quality', record['provider_parameters']['model_type'])
        self.assertEqual('standard', record['provider_parameters']['backend_model_type'])
        self.assertEqual(['upload', 'quote'], [event['kind'] for event in self.job.history()])

    def test_expired_quote_refreshes_same_source_without_erasing_history(self):
        original = self.quoted()
        with self.assertRaisesRegex(ValueError, '原报价仍有效'):
            self.job.record_quote(self.quote('another-quote'))
        when = self.start + timedelta(minutes=6)
        with patch('hi3d_job.utc', return_value=when), patch('production_run.utc', return_value=when):
            with self.assertRaisesRegex(ValueError, '已到期'):
                self.job.claim('quote-first', 45, '原用户确认')
            self.job.quote_request(self.upload())
            refreshed = self.job.record_quote(self.quote('new-quote', when + timedelta(minutes=5)))
            self.assertEqual('new-quote', refreshed['quote_id'])
            self.assertEqual(original['parameters_sha256'], refreshed['parameters_sha256'])
            self.assertEqual(['quote-first', 'new-quote'],
                             [e['payload']['quote_id'] for e in self.job.history() if e['kind'] == 'quote'])

    def test_only_exact_approved_points_claim_once_even_if_response_lost(self):
        self.quoted()
        with self.assertRaisesRegex(ValueError, '确认的同一报价'):
            self.job.claim('quote-first', 46, '用户仅确认45')
        action = self.job.claim('quote-first', 45, '用户确认45')
        self.assertTrue(action['submit_allowed'])
        self.assertEqual(dict(confirmed=True, quote_id='quote-first'), action['arguments'])
        resumed = Hi3DJob(self.run)
        self.assertFalse(resumed.claim('quote-first', 45, '用户确认45')['submit_allowed'])
        with self.assertRaisesRegex(ValueError, '原提交响应未知'):
            resumed.query_request()
        self.assertEqual(1, sum(e['kind'] == 'claim' for e in resumed.history()))

    def test_stale_source_refuses_new_charge_and_can_recover_original(self):
        self.quoted()
        self.current.side_effect = ValueError('冻结源变化')
        with self.assertRaisesRegex(ValueError, '冻结源变化'):
            self.job.claim('quote-first', 45, '明确确认')
        self.assertIsNone(self.job.state()['claim'])
        self.current.side_effect = None
        self.job.claim('quote-first', 45, '明确确认')
        self.job.submit_receipt(dict(task_id='task-original', status='queued', request_id='submit-request'))
        self.current.side_effect = ValueError('冻结源变化')
        self.assertEqual(dict(task_id='task-original'), self.job.query_request()['arguments'])

    def test_observation_only_follows_original_task_and_keeps_terminal_state(self):
        self.started()
        self.job.submit_receipt(dict(task_id='task-original', status='running'))
        with self.assertRaisesRegex(ValueError, '另一服务任务'):
            self.job.observe(dict(task_id='wrong-task', status='success'))
        with self.assertRaisesRegex(ValueError, '尚无完成产物'):
            self.job.query_request(outputs=True)
        result = self.job.observe(dict(task_id='task-original', status='success', actual_points=45, progress=100))
        self.assertEqual(45, result['actual_points'])
        self.assertEqual(dict(task_id='task-original'), self.job.query_request(outputs=True)['arguments'])
        with self.assertRaisesRegex(ValueError, '已有终态'):
            self.job.observe(dict(task_id='task-original', status='running'))

    def test_download_is_bound_to_original_glb_and_replays_without_refetch(self):
        self.started()
        self.job.submit_receipt(dict(task_id='task-original', status='success'))
        host = 'https://hitem3dstatic.zaohaowu.net'
        artifact = dict(format='GLB', name='GLB0.glb',
                        url=host + '/asset/target/model/original/GLB0.glb?token=temporary')
        preview = dict(artifact, url=host + '/asset/target/preview/model/original/GLB0.glb')
        with self.assertRaisesRegex(ValueError, '同一成功任务'):
            self.job.download(dict(task_id='another-task', status='success', assets=[artifact, preview]))

        def fetch(_url, output):
            output.write_bytes(diagnostic_glb())

        payload = dict(task_id='task-original', status='succeeded', task_type='model3d', assets=[preview, artifact])
        with patch('hi3d_job.fetch_glb', side_effect=fetch) as download:
            receipt = self.job.download(payload)
            self.assertEqual(receipt, self.job.download(payload))
            download.assert_called_once()
            self.assertEqual(artifact['url'], download.call_args.args[0])
        self.assertNotIn('token=temporary', json.dumps(self.job.history()))
        (self.run / receipt['file_ref']).write_bytes(b'changed')
        with self.assertRaisesRegex(ValueError, '文件内容变化'):
            self.job.state()

    def test_glb_validation_checks_container_and_external_dependencies(self):
        glb = self.root / 'asset.glb'
        glb.write_bytes(diagnostic_glb())
        self.assertTrue(glb_document(glb)['meshes'])
        glb.write_bytes(diagnostic_glb(images=[dict(uri='other.png')]))
        with self.assertRaisesRegex(ValueError, '外部文件'):
            glb_document(glb)
        glb.write_bytes(diagnostic_glb()[:-1])
        with self.assertRaisesRegex(ValueError, '文件头或长度'):
            glb_document(glb)

    def test_only_verified_https_provider_hosts_for_model_download(self):
        for link in ('http://hi3d.ai/file', 'https://hi3d.ai.example.com/file',
                     'https://hi3d.ai@localhost/file', 'https://127.0.0.1/file', 'file:///asset.glb'):
            with self.subTest(link=link), self.assertRaises(ValueError):
                provider_url(link, download=True)
        page = provider_url('https://www.hi3d.ai/workspace/model?token=private')
        self.assertEqual('https://www.hi3d.ai/workspace/model', page)


class Hi3DPreparation(unittest.TestCase):
    def test_actual_frozen_preparation_drives_the_mcp_input(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            reference = root / 'fixture.png'
            reference.write_bytes(picture())
            case = make_fixture(SKILL, root / 'case', reference)
            result = initialise(case['view'], case['project'], case['records'], case['workbench_task'],
                                case['package_id'], case['asset_task'], root / 'run', 'fixture')
            job = Hi3DJob(root / 'run')
            self.assertEqual('hi3d_mcp', result['definition']['kind'])
            self.assertEqual('hi3d-side-table', result['definition']['asset_id'])
            self.assertIsNone(result['source_error'])
            actual = job.upload_request()['arguments']
            self.assertEqual('image/png', actual['mime_type'])
            self.assertEqual(reference.read_bytes(), base64.b64decode(actual['image_base64']))
            source = Path(case['project']) / 'plan.json'
            source.write_bytes(source.read_bytes() + b'\n')
            self.assertIsNotNone(job.public()['source_error'])
            with self.assertRaisesRegex(ValueError, '源已变化'):
                job.upload_request()


if __name__ == '__main__':
    unittest.main()
