"""Comparison contract tests. No private geometry, paths or calibrated values."""
import copy
import json
from pathlib import Path
import sys
import tempfile
import threading
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]/'skills/spacebuilder-agent/scripts'))
from project_changes import read_history
from project_comparison import Comparison, check_pose, wall_pair
from project_furniture import linear, target
from project_opening import difference
from project_review import Review
from workbench import digest, encoded


class ComparisonTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.review = Review(dict(data=dict(rows=[dict(id='leg',sha='original')],
            batches=[dict(sha='base')], recheck=dict(base='base',scene='copy',operation='op',
            items=[dict(id='leg',sha='new',mode='repair',limit='inspect',reason='surface',version='r2')])),
            media={'original':'a','new':'b'}, watch={}, snapshot_sha256='review'), self.root)
        self.assertTrue(self.review.wait_ready())
        self.review.snapshot['watch']['original.blend']='copy'
        self.spec = dict(version=1,review='review',base='base',cases=[dict(kind='repair',id='leg')])
        self.config = self.root/'compare.json'

    def bind(self):
        self.config.write_bytes(encoded(self.spec))
        return Comparison(self.review, self.config)

    @staticmethod
    def get(comp, route='comparison/0'):
        return comp.get(route, lambda *args:args)

    def test_repair_excludes_unchanged_evidence_and_missing_media(self):
        comp = self.bind()
        self.assertEqual(json.loads(self.get(comp)[1])['model'],'copy')
        row = comp.data['recheck']['items'][0]
        row['mode']='evidence'
        self.assertEqual(self.get(comp),(409,))
        row['mode']='repair'
        self.review.snapshot['media'].pop('new')
        self.assertEqual(self.get(comp),(409,))

    def test_manifest_drift_and_source_recovery(self):
        comp = self.bind()
        self.config.write_bytes(encoded(dict(self.spec,base='changed')))
        self.assertEqual(self.get(comp),(409,))
        self.config.write_bytes(encoded(self.spec))
        self.review.failed['x']='changed'
        self.assertEqual(self.get(comp),(409,))
        self.review.failed.clear()
        self.assertEqual(self.get(comp)[0],200)

    def test_compare_only_serves_listed_pairs_no_files(self):
        comp = self.bind()
        for path in ['comparison/-1','comparison/1','comparison/0/a','comparison/0/b',
                     'comparison/0/scene.blend','comparison/../binding.json','comparison/0?x']:
            self.assertEqual(self.get(comp,path),(404,))
        self.assertNotIn('original.blend',self.get(comp)[1].decode())

    def test_wrong_review_or_base_and_duplicate_rejected(self):
        for key in ('review','base'):
            original = self.spec[key]
            self.spec[key]='another'
            with self.assertRaises(ValueError):
                self.bind()
            self.spec[key]=original
        self.spec['cases']*=2
        with self.assertRaises(ValueError):
            self.bind()

    def test_refresh_finishes_before_source_decision(self):
        with self.review.lock:
            self.review.pending=True
        self.assertFalse(self.review.wait_ready(timeout=0))
        worker = threading.Thread(target=self.review._scan,args=(True,))
        self.review.snapshot['watch'].clear()
        worker.start()
        self.assertTrue(self.review.wait_ready(timeout=3))
        worker.join()

    def test_pin_is_not_replaced_by_newer_undo_and_checks_ancestry(self):
        head = 'base'
        for i,action in enumerate(('draft','apply','undo'),1):
            event = dict(command=dict(head=head,action=action),result={'id':'v1'} if i==2 else None)
            head = digest(event)
            if i==2:
                pin = head
            (self.root/f'event-{i:07d}.json').write_bytes(encoded(dict(event,digest=head)))
        self.assertEqual(read_history(self.root,'base')[2],[])
        self.assertEqual(read_history(self.root,'base',pin)[2],[{'id':'v1'}])
        with self.assertRaises(ValueError):
            read_history(self.root,'base','missing')
        (self.root/'event-0000001.json').unlink()
        with self.assertRaises(ValueError):
            read_history(self.root,'base',pin)

    def test_material_and_pose_must_match_measured_and_receipt(self):
        matrix = [[int(i==j) for j in range(4)] for i in range(4)]
        row = dict(asset='seat',id='one',placement=matrix,fit=matrix,normalization=matrix)
        values = dict(x=20,y=-30,angle=10,tint='#cceeff')
        measured = dict(tint=linear(values['tint']),triangles=8,placement=target(row,values),bounds=[[0]*3,[1]*3])
        result = dict(**measured,values=values,id='one',revision='v2',model='model',sha='texture')
        receipt = dict(asset_id='seat',normalization=dict(matrix=matrix),outputs=[
            dict(format='blend',sha256='model'),dict(format='glb',sha256='texture')],
            instances=[dict(instance_id='one',instance_revision='v2',
                            placement=dict(matrix=result['placement']),fit=dict(matrix=matrix))])
        check_pose(row,result,measured,receipt)
        for change in (dict(tint='#eeeeee'),dict(angle=1),dict(x=0)):
            with self.assertRaises(ValueError):
                check_pose(row,dict(result,values=values|change),measured,receipt)
        with self.assertRaises(ValueError):
            check_pose(row,result,dict(measured,triangles=9),receipt)
        receipt['instances'][0]['instance_id']='other'
        with self.assertRaises(ValueError):
            check_pose(row,result,measured,receipt)

    def test_wall_switch_rejects_profile_or_measured_seam_changes(self):
        rings = [[[i,0],[i+.5,0],[i+.5,1],[i,1]] for i in range(3)]
        data = dict(layout=dict(walls=[dict(points=r+[r[0]],holes=[]) for r in rings]),
            calibration=dict(opening=dict(jambs=['p','q'],ends=[.5,1],gap=[.5,.9])))
        info = dict(id='q',names=['p','q','r'],indices=[0,1,2],profiles=copy.deepcopy(rings),sides=[0,1],
            affected=[],start=500,low=400,high=700,width=500,guard=1400,gap=[500,900],seam=2000)
        values = dict(x=550)
        delta = difference(info,values)
        measured = dict(ends=[.55,1.05],seam=[2],rays=[[.55,1.05,2,2]])
        result = dict(id='q',values=values,difference=delta,rays=1)
        study = dict(source=info,measured_m=measured,target=delta)
        pair = wall_pair(data,result,measured,study)
        self.assertEqual(pair['proposed']['ends'],[550,1050])
        measured['seam']=[2.1]
        with self.assertRaises(ValueError):
            wall_pair(data,result,measured,study)
        measured['seam']=[2]
        rings[0][1][0]=.3
        with self.assertRaises(ValueError):
            wall_pair(data,result,measured,study)
