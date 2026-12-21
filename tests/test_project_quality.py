"""Follow-up never changes the source verdict or trusts a user-entered pass."""
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Thread, Timer
import json
import shutil
import sys
import unittest
import urllib.request
from urllib.error import HTTPError

SKILL = Path(__file__).resolve().parents[1]/'skills/spacebuilder-agent'
sys.path.insert(0, str(SKILL/'scripts'))
from project_intake import create, describe, read_archive, verify
from project_quality import Quality
from project_review import Review, load_review, shape_state
from workbench import digest, encoded, file_hash, make_server, read_json


class IntakeTests(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name).resolve()
        shutil.copytree(SKILL/'assets/examples/registration-demo', self.root, dirs_exist_ok=True)

    def test_partial_is_immutable_and_does_not_claim_measurement(self):
        root = self.root
        a = create(root/'a',root,'house',['drawing.svg'])
        self.assertEqual((a['scale'],a['review'],a['field']), ('unknown',None,'unknown'))
        with self.assertRaises(FileExistsError):
            create(root/'a',root,'house',['drawing.svg'])
        with self.assertRaises(ValueError):
            describe(root,'other',['drawing.svg'],previous='a')
        b = create(root/'b',root,'house',['drawing.svg'],previous='a')
        self.assertEqual(b['previous']['digest'],a['digest'])
        verify(b,root)
        (root/'drawing.svg').write_bytes(b'new')
        with self.assertRaises(ValueError):
            verify(b,root)
        self.assertEqual(read_archive(root/'a'),a)

    def test_missing_duplicate_and_traversing_paths(self):
        for files in ([],['../outside'],['drawing.svg','drawing.svg'],['unreadable']):
            with self.subTest(files=files), self.assertRaises(ValueError):
                describe(self.root,'house',files)

    def test_actual_registration_with_no_scale_and_dimension_conflict(self):
        root = self.root
        def bind():
            return describe(root,'synthetic-registration',[],plan='plan.json',registration='registration.json')
        self.assertEqual(bind()['plan_basis']['status'],'registered')
        reg = read_json(root/'registration.json')
        reg['dimension_checks'][0]['to'][1] += 30
        (root/'registration.json').write_bytes(encoded(reg))
        self.assertEqual(bind()['plan_basis']['status'],'needs_review')
        reg['calibration'] = None
        (root/'registration.json').write_bytes(encoded(reg))
        self.assertEqual(bind()['plan_basis']['status'],'relative_only')
        with self.assertRaises(ValueError):
            describe(root,'plan-room',[],plan='plan.json',registration='registration.json')


class FollowUpTests(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = root = Path(temp.name).resolve()
        watch = {}
        for name in ('base.blend','new.blend','x.glb','y.glb','a.png','b.png','c.png','d.png'):
            (root/name).write_bytes(name.encode())
            watch[name]=file_hash(root/name)
        rows = [dict(id='chair-'+str(i), label='椅', asset='chair', batch=0, sha=watch['x.glb'],
                     checks=[dict(id='shape',status='failed')]) for i in range(4)]
        rows.append(dict(id='wall',label='原生墙',checks=[]))
        rule = dict(reference=.4,surface=.35,readability=.25,floor_each=7,floor_weighted=7.5)
        views = [dict(original=watch[a+'.png'],candidate=watch[b+'.png']) for a,b in [('a','c'),('b','d')]]
        item = dict(id='chair-2',version='new',mode='repair',reason='r',limit='l',sha=watch['y.glb'],
                    meets=True,total=8,samples=5,scores=dict(reference=8,surface=8,readability=8),views=views)
        data = dict(project='room',rows=rows,assumed=True,batches=[dict(sha=watch['base.blend'])],
                    recheck=dict(operation='repair-1',base=watch['base.blend'],scene=watch['new.blend'],
                                 items=[item],rubric=rule))
        snap = dict(review_version=1,watch=watch,data=data)
        snap['snapshot_sha256']=digest(snap)
        self.snap = snap
        self.whole = root/'whole'
        self.whole.mkdir()
        (self.whole/'review.json').write_bytes(encoded(snap))
        self.folder = root/'notes'
        (root/'note.txt').write_bytes(b'not a formal inspection')
        create(self.folder,root,'room',['note.txt'],review='whole')
        self.review = Review(load_review(self.whole),root)
        self.assertTrue(self.review.wait_ready())
        self.quality = Quality(self.review,self.folder)
        self.key = next(i['key'] for i in self.quality.report()['items'] if i['proof'])

    def payload(self,action,**changes):
        state=self.quality.report()
        body=dict(head=state['head'],version=state['version'],key=self.key,action=action,note='检查',source='')
        return dict(body,**changes)

    def test_distinct_identity_and_native_scope(self):
        report=self.quality.report()
        self.assertEqual(report['summary']['definitions'],dict(failed=1))
        self.assertEqual(report['summary']['instances'],dict(failed=4,native=1))
        self.assertEqual(shape_state(self.snap['data']['rows'][-1]),'native')
        self.assertEqual(len({r['key'] for r in report['items'] if r['group']=='shape'}),4)
        self.assertEqual(sum(bool(i['proof']) for i in report['items']),1)

    def test_request_reference_retest_reopen_and_stale_writer(self):
        send=self.quality.save
        first=self.payload('request')
        send(first)
        with self.assertRaises(ValueError):
            send(first)
        send(self.payload('attach',source='note.txt'))
        with self.assertRaises(ValueError):
            send(self.payload('retest'))
        send(self.payload('link'))
        report=send(self.payload('retest'))
        self.assertEqual(report['events'][-1]['stage'],'verified')
        self.assertEqual(Quality(self.review,self.folder).report(),report)
        self.assertEqual(load_review(self.whole),self.snap)
        reopened=send(self.payload('reopen'))
        self.assertEqual(reopened['events'][-1]['stage'],'reopened')
        self.assertEqual(reopened['summary']['instances']['failed'],4)

    def test_wrong_item_foreign_head_and_claimed_outcome_declined(self):
        key=next(i['key'] for i in self.quality.report()['items'] if i['instance']=='chair-1')
        for data in [self.payload('link',key=key),self.payload('link',version='wrong'),
                     self.payload('request',stage='verified'),self.payload('attach',source='base.blend'),
                     self.payload('verified'),self.payload('request',note=' ')]:
            with self.assertRaises(ValueError):
                self.quality.save(data)
        self.assertFalse(self.quality.report()['events'])

    def test_save_during_stamp_refresh_waits_for_the_source_verdict(self):
        request=self.payload('request')
        with self.review.lock:
            self.review.pending=True
        worker=Timer(.1,self.review._scan,args=(False,))
        worker.start()
        try:
            result=self.quality.save(request)
            self.assertEqual(result['events'][0]['stage'],'waiting')
        finally:
            worker.join()

    def test_artifact_and_entry_drift_and_recovery(self):
        self.quality.save(self.payload('link'))
        request=self.payload('retest')
        (self.root/'a.png').write_bytes(b'changed')
        self.review.scan(True)
        self.assertFalse(self.review.wait_ready())
        report=self.quality.report()
        self.assertEqual(report['state'],'history')
        self.assertEqual([item['instance'] for item in report['items'] if item['affected']],['chair-2'])
        with self.assertRaises(ValueError):
            self.quality.save(request)
        (self.root/'a.png').write_bytes(b'a.png')
        self.review.scan(True)
        self.assertTrue(self.review.wait_ready())
        (self.root/'note.txt').write_bytes(b'new')
        self.assertEqual(self.quality.report()['state'],'history')
        with self.assertRaises(ValueError):
            self.quality.save(request)
        (self.root/'note.txt').write_bytes(b'not a formal inspection')
        self.quality.save(request)
        path=self.folder/'events/00000001.json'
        path.write_bytes(encoded(dict(read_json(path),note='modified')))
        with self.assertRaises(ValueError):
            self.quality.report()

    def test_bad_snapshot_or_mismatched_record_rejected(self):
        other=dict(self.snap,snapshot_sha256='another')
        review=Review(other,self.root)
        self.assertTrue(review.wait_ready())
        with self.assertRaises(ValueError):
            Quality(review,self.folder)
        with self.assertRaises(ValueError):
            describe(self.root,'other',[],review='whole')

    def test_opt_in_http_with_same_origin_and_read_only_default(self):
        for active in (True,False):
            with make_server(self.whole,self.root,quality_store=self.folder if active else None) as server:
                thread=Thread(target=server.serve_forever,daemon=True)
                thread.start()
                try:
                    url=server.workbench_url+'quality'
                    with urllib.request.urlopen(url) as r:
                        doc=json.load(r)
                    self.assertEqual(bool(doc),active)
                    # These gates reject headers before reading a body. An unread body can
                    # reset the Windows socket before the client sees the HTTP status.
                    headers={'Content-Type':'application/json'}
                    req=urllib.request.Request(url,b'',headers)
                    with self.assertRaises(HTTPError) as error:
                        urllib.request.urlopen(req)
                    self.assertEqual(error.exception.code,403 if active else 405)
                    error.exception.close()
                    if active:
                        headers['Origin']='http://127.0.0.1:'+str(server.server_port)
                        req=urllib.request.Request(url,encoded(self.payload('request')),headers)
                        with urllib.request.urlopen(req) as response:
                            saved=json.load(response)
                        self.assertEqual(len(saved['events']),1)
                        self.assertEqual(self.quality.report()['head'],saved['head'])
                finally:
                    server.shutdown()
                    thread.join()
