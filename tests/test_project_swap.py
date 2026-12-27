"""Behavioral tests for a single independently bound replacement, without project files or Blender."""
from copy import deepcopy
from pathlib import Path
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]/'skills/spacebuilder-agent/scripts'))
from project_furniture import NEUTRAL
from project_swap import SwapTrials, compatible, floor_record, footprint, selected_task
from workbench import digest, encoded


def matrix(x=0, y=0):
    return [[1,0,0,x],[0,1,0,y],[0,0,1,0],[0,0,0,1]]


class TrialTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        directory = Path(temp.name).resolve()
        self.slot = dict(id='chair2', label='Seat', asset='original', sha='a'*64, file='a.glb', fit=matrix(),
                         normalization=matrix(), placement=matrix(2,2), bounds=[[1.8,1.8,0],[2.2,2.2,.6]], task='a')
        self.source = dict(self.slot, id='donor', asset='blue', sha='b'*64, file='b.glb',
                           placement=matrix(7,8), bounds=[[6.5,7.75,0],[7.5,8.25,.85]])
        self.item = dict(key='original', instances=['chair1','chair2'], allowed=True, state='check',
                         historic=False, format='GLB', category='chairs', kind='dining', shape='not_checked',
                         sha='a'*64, file='a.glb', meshes=1, materials=1, images=2, packed=True, frame={'up':'Z'})
        self.contact = dict(mode='floor', state='touch', hits=5, total=5, sign=-1, axis=2, host='floor')
        self.offer = dict(self.item, key='blue', sha='b'*64, state='reuse', shape='passed')
        f = self.f = SwapTrials.__new__(SwapTrials)
        f.blender = directory/'simulated-blender'
        f.rows = {'chair2':self.slot}
        f.options = {'chair2':{'original':self.slot,'blue':self.source}}
        f.data = dict(rows=[self.slot,self.source], layout=dict(floor=[[0,0],[10,0],[10,10],[0,10]],walls=[],glass=[]))
        f.directory = directory
        cfg = dict(version=2, instances=[{'id':'chair2','alternatives':['blue']}])
        (directory/'binding.json').write_bytes(encoded(cfg))
        f.base = digest(cfg)
        f.folder = directory/f.base
        f.folder.mkdir()
        f.model = directory/'base.blend'
        f.model.write_bytes(b'base')
        f.inputs, f.verified = set(), {}
        f.original = 'e'*64
        f.review = SimpleNamespace(root=directory, pending=False, failed={}, snapshot={'watch':{}},
                                   scan=lambda:None, wait_ready=lambda _timeout:True)
        self.values = dict(NEUTRAL, asset='blue')

    def draft(self, n=1):
        return dict(action='draft',operation=f'{n:032x}',head=self.f.history()[0],id='chair2',values=self.values)

    def test_repeated_instance_allowed_only_with_verified_floor(self):
        def bind(row, item, contact):
            return floor_record(row,item,contact,{'a.glb':'a'*64})
        self.assertEqual(bind(self.slot,self.item,self.contact)['host'],'floor')
        for change in (dict(mode='counter'),dict(sign=1),dict(hits=4),dict(state='gap'),dict(host='')):
            with self.assertRaises(ValueError):
                bind(self.slot,self.item,dict(self.contact,**change))
        with self.assertRaises(ValueError):
            bind(dict(self.slot,id='chair3'),self.item,self.contact)

    def test_catalog_history_and_failed_assets_cannot_supply_geometry(self):
        for change in (dict(historic=True),dict(allowed=False),dict(shape='failed'),dict(format='BLEND'),
                       dict(packed=False),dict(meshes=2),dict(images=0),dict(sha='x'*64)):
            with self.assertRaises(ValueError):
                floor_record(self.slot,dict(self.item,**change),self.contact,{'a.glb':'a'*64})

    def test_kind_scale_source_and_identity_cannot_be_forged(self):
        compatible(self.item,self.offer)
        for change in (dict(kind='stool'),dict(category='bath'),dict(frame={'up':'Y'}),dict(sha=self.slot['sha']),
                       dict(state='check'),dict(shape='not_checked')):
            with self.assertRaises(ValueError):
                compatible(self.item,dict(self.offer,**change))
        for field in ['placement','fit']:
            row = deepcopy(self.slot)
            row[field][0][0] = 1.6
            with self.assertRaises(ValueError):
                floor_record(row,self.item,self.contact,{'a.glb':'a'*64})

    def test_candidate_retains_own_size_at_target_origin(self):
        self.assertEqual(footprint(self.slot,self.source),[[1.5,1.75,0],[2.5,2.25,.85]])
        turn = dict(self.slot, placement=[[0,-1,0,2],[1,0,0,2],[0,0,1,0],[0,0,0,1]])
        self.assertEqual(footprint(turn,self.source),[[1.75,1.5,0],[2.25,2.5,.85]])
        self.assertEqual(self.f.check_draft('chair2',self.values,{}),self.slot['placement'])

    def test_collision_uses_new_envelope_and_height(self):
        self.f.data['rows'].append(dict(id='shelf',label='Shelf',bounds=[[2.35,1.9,.72],[2.38,2.1,1]]))
        with self.assertRaisesRegex(ValueError,'Shelf'):
            self.f.check_draft('chair2',self.values,{})
        self.f.check_draft('chair2',dict(self.values,x=-400),{})

    def test_binding_controls_choice_and_prevents_an_implicit_merge(self):
        for change in (dict(asset='unknown'),dict(asset='original'),dict(scale=1),dict(id='chair1')):
            with self.assertRaises(ValueError):
                self.f.check_draft('chair2',dict(self.values,**change),{})
        with self.assertRaises(ValueError):
            self.f.check_draft('chair2',self.values,{'chair1':self.slot})

    def test_single_instance_receipt_does_not_drop_original_siblings(self):
        instance = dict(instance_id='chair2',fit={'matrix':matrix()},placement={'matrix':matrix(2,2)})
        c3 = dict(asset_id='original',instances=[dict(instance,instance_id='chair1'),instance],
                  normalization={'matrix':matrix()},source_files=[{'sha256':self.slot['sha']}])
        task = dict(assets=[dict(assembly=c3, task={'task_id':'a'})])
        selected = selected_task(task,self.slot)
        self.assertEqual(selected['assets'][0]['assembly']['instances'],[instance])
        self.assertEqual(len(c3['instances']),2)
        with self.assertRaises(ValueError):
            selected_task(task,dict(self.slot,placement=matrix()))

    def test_event_replay_stale_head_and_store_reopen(self):
        cmd=self.draft()
        r=self.f.save(cmd)
        self.assertEqual(r,self.f.save(cmd))
        self.assertEqual(self.f.history()[3],cmd)
        self.assertEqual(r['trials']['chair2']['blue'],'donor')
        with self.assertRaises(ValueError):
            self.f.save(dict(cmd,operation='3'*32))
        self.assertEqual(self.f.state()['head'],r['head'])

    def test_missing_or_changed_input_halts_publication(self):
        self.f.save(self.draft())
        head=self.f.history()[0]
        self.f.inputs={'base.blend'}
        self.f.review.snapshot['watch']['base.blend']='0'*64
        with self.assertRaises(ValueError), patch('project_swap.run_native') as worker:
            self.f.save(dict(head=head,operation='2'*32,action='apply'))
        worker.assert_not_called()
        self.assertEqual(self.f.history()[0],head)
        self.assertTrue(self.f.history()[3])

    def test_failed_source_verdict_blocks_writes(self):
        self.f.review.wait_ready=lambda _:False
        with self.assertRaises(ValueError):
            self.f.save(self.draft())
        self.assertEqual(self.f.history()[0],self.f.base)
