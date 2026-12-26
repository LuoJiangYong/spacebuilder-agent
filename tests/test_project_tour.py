"""Cross-room shots and read-only reconstruction of archived versions."""
import copy
import hashlib
from io import BytesIO
from pathlib import Path
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]/'skills/spacebuilder-agent/scripts'))
from project_archive import replay
from project_changes import VerifiedFiles
from project_gallery import pair_movie
from project_resume import Resume
from project_tour import bind_views, chapters, check_native, passage
from render_walkthrough import check_motion, prepare
from test_render_walkthrough import specification
from workbench import encoded


class Doorway(unittest.TestCase):
    def setUp(self):
        self.plan = specification()
        self.plan.update(frames=96, tour=dict(from_instance='entry', opening=[[2,1],[2,3]],
                                            second_view='right', turn=[62,78]))
        self.plan['recipe']['lights'] *= 6
        self.plan['stops'] = [
            dict(frame=n, eye=[x,2,1.55], target=[5,y,1], lens_mm=24)
            for n,x,y in [(1,1,2),(48,3,2),(96,3.5,3)]]
        self.data = dict(rooms={'hall':'前室','room-a':'起居室'},
            layout=dict(glass=[], walls=[dict(points=[[1,1],[3,1],[3,0],[1,0]]),
                                        dict(points=[[1,3],[3,3],[3,4],[1,4]])]),
            rows=[dict(id=k,room=room,bounds=[[x,1,0],[x+.5,2,1]]) for k,room,x in
                  [('entry','hall',.2),('fixture-1','room-a',4),('sofa','room-a',5)]],
            calibration=dict(structure=dict(walls=[dict(index=i, name='wall'+str(i), mismatch=False, error=.00001)
                                                    for i in range(2)])))
        self.stills = SimpleNamespace(definition=dict(binding=dict(selection=dict(kind='merge'))),
            known=dict(left=dict(room='room-a',subjects=['fixture-1']),right=dict(room='room-a',subjects=['sofa'])))

    def gate(self):
        return passage(self.plan, self.data, ['fixture-1','sofa'])

    def test_crosses_once_with_measured_sides(self):
        check_motion(self.plan)
        gate = self.gate()
        self.assertEqual((gate['frame'],gate['position'],gate['width']), (25,2,2))
        self.assertEqual(gate['walls'], ['wall0','wall1'])
        with self.assertRaisesRegex(ValueError,'整屋'):
            prepare(self.plan, {}, {})

    def test_glass_closes_otherwise_valid_door(self):
        for glass in ([[2,1],[2,3]], [[1,2.3],[3,2.3]]):
            self.data['layout']['glass'] = [glass]
            with self.assertRaisesRegex(ValueError,'玻璃'):
                self.gate()

    def test_same_room_or_wrong_side(self):
        row = self.data['rows'][0]
        row['room']='room-a'
        with self.assertRaisesRegex(ValueError,'不同空间'):
            self.gate()
        row.update(room='hall',bounds=[[3,1,0],[4,1.5,1]])
        with self.assertRaisesRegex(ValueError,'不同空间'):
            self.gate()

    def test_missing_jamb_and_uncalibrated_wall(self):
        self.plan['tour']['opening'][0][1]=.99
        with self.assertRaisesRegex(ValueError,'校准'):
            self.gate()
        self.plan['tour']['opening'][0][1]=1
        self.data['calibration']['structure']['walls'][1]['mismatch']=True
        with self.assertRaisesRegex(ValueError,'校准'):
            self.gate()

    def test_edge_clearance_and_multiple_crossings(self):
        for stop in self.plan['stops']:
            stop['eye'][1]=1.15
        with self.assertRaisesRegex(ValueError,'开口内部'):
            self.gate()
        self.plan['stops'].insert(2,dict(frame=65,eye=[1.4,2,1.5]))
        with self.assertRaisesRegex(ValueError,'仅穿过'):
            self.gate()

    def test_motion_limit_and_transition_window(self):
        with patch('project_tour.approved',return_value='head') as approval:
            info=bind_views(self.stills,'left',self.plan)
            self.assertEqual(info['review'],'head')
            approval.assert_called_once_with(self.stills,['left','right'])
            self.plan['tour']['turn']=[1,80]
            with self.assertRaisesRegex(ValueError,'转场'):
                bind_views(self.stills,'left',self.plan)
            self.plan['tour']['turn']=[62,78]
            self.plan['stops'][1]['eye'][0]=12
            with self.assertRaisesRegex(ValueError,'过快'):
                bind_views(self.stills,'left',self.plan)

    def test_reject_foreign_view_and_unreviewed_selection(self):
        self.stills.known['right']['room']='other'
        with self.assertRaisesRegex(ValueError,'抵达'):
            bind_views(self.stills,'left',self.plan)
        self.stills.known['right']['room']='room-a'
        with patch('project_tour.approved',side_effect=ValueError('退修')):
            with self.assertRaisesRegex(ValueError,'退修'):
                bind_views(self.stills,'left',self.plan)

    def test_native_evidence_and_chapter_privacy(self):
        tour=dict(subjects=['sofa'],passage=self.gate(),labels=['白桌','沙发'])
        doc=dict(plan=self.plan,anchor=dict(tour=tour))
        cue=chapters(doc)
        self.assertEqual([c['frame'] for c in cue],[1,48,96])
        self.assertEqual([c['start'] for c in cue],[1,25,70])
        self.assertTrue(all(set(c)=={'frame','label','start'} for c in cue))
        result=dict(route=dict(surfaces=[dict(object='wall0'),dict(object='wall1')]),
                    projections={'48':dict(subjects={'fixture-1':{}}),'69':dict(transition=True,in_frame=['sofa']),
                                 '96':dict(subjects={'sofa':{}})})
        check_native(self.plan,tour,result)
        invalid=copy.deepcopy(result)
        invalid['route']['surfaces'].pop()
        with self.assertRaisesRegex(ValueError,'墙体'):
            check_native(self.plan,tour,invalid)
        result['projections']['69']['in_frame']=['unrelated']
        with self.assertRaisesRegex(ValueError,'转场'):
            check_native(self.plan,tour,result)
        tour['labels'][0]='D:/private/path'
        with self.assertRaisesRegex(ValueError,'展示名称'):
            chapters(doc)

    def test_pack_must_cover_both_views(self):
        photo=SimpleNamespace(folder=Path('photos'),known={'right':{},'other':{},'left':{}},
                              definition=dict(run_sha256='ok',binding={},source={}))
        run=SimpleNamespace(project=True,definition=dict(stills='photos',source={},binding={},
                            anchor=dict(view='left',run='ok',tour=dict(views=['left','right']))))
        self.assertEqual(pair_movie(photo,run,['left','right']),1)
        with self.assertRaisesRegex(ValueError,'全部'):
            pair_movie(photo,run,['left','other'])

    def test_expanded_index_cannot_change_lineage(self):
        index=SimpleNamespace(plan=dict(comparison='source',captures=[{'run':'a'}]),signature='pinned')
        with tempfile.TemporaryDirectory() as folder:
            harness=SimpleNamespace(plan=dict(index.plan, merge_index=dict(sha256='pinned',ref='old.json'),
                                              captures=[{'run':'b'},{'run':'a'}]),
                                    review=SimpleNamespace(root=Path(folder)),snapshot=None)
            with patch('project_resume.Resume',return_value=index):
                self.assertIs(Resume.merge_source(harness),index)
                harness.plan['comparison']='different'
                with self.assertRaisesRegex(ValueError,'增补'):
                    Resume.merge_source(harness)


class ColdRevision(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        root=self.root=Path(tmp.name).resolve()
        self.native=root/'scene.blend'
        store=root/'.spacebuilder-history'
        store.mkdir()
        self.data=store/'data.bin'
        self.data.write_bytes(b'ABCD123')
        self.sha=hashlib.sha256(b'123ABCD123').hexdigest()
        self.index=store/(hashlib.sha256(b'scene.blend').hexdigest()+'.json')
        self.doc=dict(version=1,ref='scene.blend',sha256=self.sha,bytes=10,ranges=[[4,3],[0,4],[4,3]])
        self.index.write_bytes(encoded(self.doc))
        self.reader=VerifiedFiles()
        self.reader.review=SimpleNamespace(root=root)
        self.reader.verified={}

    def test_reconstructs_shared_ranges_without_writing_source(self):
        output=BytesIO()
        self.assertTrue(replay(self.root,self.native,self.sha,output=output))
        self.assertEqual(output.getvalue(),b'123ABCD123')
        self.assertTrue(self.reader.matches(self.native,self.sha,True))
        self.assertFalse(self.native.exists())

    def test_local_modification_is_never_masked(self):
        self.assertTrue(self.reader.matches(self.native,self.sha,True))
        self.native.write_bytes(b'changed')
        self.assertFalse(self.reader.matches(self.native,self.sha,True))

    def test_corrupt_archive_after_cached_read(self):
        self.assertTrue(self.reader.matches(self.native,self.sha,True))
        self.data.write_bytes(b'ABCD9876')
        with self.assertRaisesRegex(ValueError,'摘要'):
            self.reader.matches(self.native,self.sha,True)

    def test_bounds_path_and_wrong_digest(self):
        for change in [dict(ref='../scene.blend'),dict(bytes=7),dict(ranges=[[0,9]]),
                       dict(ranges=[[False,2]]),dict(sha256='0'*64)]:
            self.index.write_bytes(encoded(dict(self.doc,**change)))
            with self.assertRaises(ValueError):
                replay(self.root,self.native,self.sha)
        with self.assertRaises(ValueError):
            replay(self.root,self.root.parent/'scene.blend',self.sha)

    def test_missing_other_files_fail_closed(self):
        with self.assertRaises(FileNotFoundError):
            self.reader.matches(self.root/'scene.glb',self.sha,True)
        with self.assertRaises(ValueError):
            self.reader.matches(self.root/'other.blend',self.sha,True)
