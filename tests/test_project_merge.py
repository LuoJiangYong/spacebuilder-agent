"""Controlled composition without a private scene or Blender."""
from pathlib import Path
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import Mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]/'skills/spacebuilder-agent/scripts'))
from project_furniture import NEUTRAL
from project_merge import Merge, check_layout, compatible, decision
from workbench import encoded, file_hash, digest, make_server


def trial(name, x, delta):
    slot = dict(id=name, label=name, placement=[[1,0,0,x],[0,1,0,2],[0,0,1,0],[0,0,0,1]],
                bounds=[[x-.25,1.75,0],[x+.25,2.25,1]])
    moved = [[a+delta/1000,b,c] for a,b,c in slot['bounds']]
    return dict(slot=slot, source=slot, item=dict(id=name,values=dict(NEUTRAL,x=delta),bounds=moved))


class MergeTests(unittest.TestCase):
    def setUp(self):
        self.rows = [trial('a',2,100),trial('b',4,-100)]
        self.data = dict(rows=[r['slot'] for r in self.rows],
                         layout=dict(floor=[[0,0],[7,0],[7,7],[0,7]],walls=[],glass=[]))
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        m = self.m = Merge.__new__(Merge)
        m.blender = Mock()  # Writable session with a simulated builder.
        m.folder = Path(temp.name)
        m.config = dict(mode='rehearsal',manual=None)
        m.base, m.original, m.verified = '0'*64,'1'*64,{}
        m.review = SimpleNamespace(scan=lambda:None)
        m.resume = SimpleNamespace(data=self.data)
        m.inputs = Mock(return_value=dict(zip(('one','two'),self.rows)))
        m.state = lambda:m.timeline()[0]
        self.v = 'm'+'f'*16
        self.current = dict(revision=self.v)
        m.build = Mock(return_value=self.current)
        self.real_receipt = m.receipt
        m.receipt = Mock()
        self.ids = dict(selected=['one','two'], manual=False)
        self.n = 0

    def cmd(self, action, **details):
        self.n += 1
        return dict(action=action,operation=f'{self.n:032x}',head=self.m.history()[0],**details)

    def checked(self):
        token = self.m.save(self.cmd('check',**self.ids))['check']
        return self.cmd('apply',check=token,**self.ids)

    def test_only_explicit_resume_with_blender(self):
        for options in ({},dict(resume='index'),dict(blender='app'),dict(resume='x',blender='x',quality_store='q')):
            with self.assertRaises(ValueError):
                make_server(self.m.folder,self.m.folder,merge_store=self.m.folder,**options)

    def test_composed_envelope_even_if_independent_clear(self):
        a,b = trial('a',2,1000),trial('b',4,-1000)
        for r in [a,b]:
            check_layout(self.data,[r],None)
        with self.assertRaisesRegex(ValueError,'重叠'):
            check_layout(self.data,[a,b],None)

    def test_same_target_or_supply_cycle_fails(self):
        a,b = self.rows
        for pair in ([a,a],[a,dict(b,source=a['slot'])],[dict(a,source=b['slot']),b]):
            with self.assertRaises(ValueError):
                compatible(pair)
        with self.assertRaisesRegex(ValueError,'手改'):
            compatible(self.rows,dict(id='a'))

    def test_manual_move_preserves_other_instance(self):
        third = trial('c',5,0)['slot']
        self.data['rows'].append(third)
        manual = dict(id='c',slot=third,x=50,y=30)
        check_layout(self.data,self.rows,manual)
        self.assertEqual(manual['target'][0][3],5.05)
        self.assertEqual(third['placement'][0][3],5)
        with self.assertRaises(ValueError):
            check_layout(self.data,self.rows,dict(manual,x=-1000))

    def test_choice_is_bound_to_preflight(self):
        cmd = self.checked()
        for ids in ([],['two'],['three'],['one','one']):
            with self.assertRaises(ValueError):
                self.m.save(dict(cmd,selected=ids))
        with self.assertRaises(ValueError):
            self.m.save(dict(cmd,manual=True))
        self.m.build.assert_not_called()

    def test_postcheck_failure_does_not_publish(self):
        cmd = self.checked()
        self.m.receipt.side_effect = ValueError('file')
        with self.assertRaisesRegex(ValueError,'file'):
            self.m.save(cmd)
        self.assertEqual(self.m.history()[0],self.m.base)
        self.assertFalse(self.m.busy())

    def test_idempotent_application_and_stale_page(self):
        self.m.state = lambda:(self.m.timeline()[0],self.m.busy())
        cmd = self.checked()
        head = self.m.save(cmd)
        self.assertFalse(head[1])
        self.assertEqual(head,self.m.save(cmd))
        self.m.build.assert_called_once()
        self.assertFalse(self.m.timeline()[-1])
        for other in [dict(cmd,manual=True),dict(cmd,operation='f'*32),self.cmd('check',**self.ids)]:
            with self.assertRaises(ValueError):
                self.m.save(other)

    def test_rehearsal_cannot_record_formal_decision(self):
        self.m.save(self.checked())
        with self.assertRaises(ValueError):
            self.m.save(self.cmd('adopt', revision=self.v,confirm='正式采用 '+self.v))
        self.m.save(self.cmd('adopt',revision=self.v,confirm='演练采用 '+self.v))
        with self.assertRaises(ValueError):
            self.m.save(self.cmd('undo',revision=self.v))
        self.m.save(self.cmd('withdraw',revision=self.v,confirm='演练撤回采用 '+self.v))
        self.m.save(self.cmd('undo',revision=self.v))
        self.assertEqual(len(self.m.timeline()[2]),4)
        self.assertIsNone(self.m.timeline()[3])

    def test_formal_confirmation_bound_to_exact_revision(self):
        cmd = self.cmd('adopt',revision=self.v,confirm='正式采用 '+self.v)
        self.assertTrue(decision(self.current,False,cmd,'project'))
        for invalid in [dict(cmd,revision='other'),dict(cmd,confirm='演练采用 '+self.v),dict(cmd,confirm='')]:
            with self.assertRaises(ValueError):
                decision(self.current,False,invalid,'project')

    def test_modified_native_or_reopen_stops_readback(self):
        folder = self.m.folder/self.v
        folder.mkdir()
        for name in ('scene.blend','reopen.json','apply.json'):
            (folder/name).write_bytes(encoded(dict(operation=self.v,measured={'a':{}})))
        sha = file_hash(folder/'scene.blend')
        receipt = dict(base=self.m.original,binding=self.m.base,model=sha,revision=self.v,reopen=sha,manual=None,
                       measured={'a':{}},objects=[dict(id='a')])
        (folder/'merge.json').write_bytes(encoded(receipt))
        cur = dict(self.current,receipt=digest(receipt),model=sha)
        self.assertEqual(self.real_receipt(cur),receipt)
        for name in ('scene.blend','apply.json','reopen.json','merge.json'):
            path = folder/name
            old = path.read_bytes()
            path.write_bytes(b'{}')
            with self.assertRaises(ValueError):
                self.real_receipt(cur)
            path.write_bytes(old)

    def test_binding_change_stops_before_action(self):
        cmd = self.checked()
        self.m.inputs.side_effect = ValueError('来源')
        with self.assertRaisesRegex(ValueError,'来源'):
            self.m.save(cmd)
        self.m.build.assert_not_called()

    def test_missing_event_fails_closed(self):
        self.m.save(self.checked())
        self.m.save(self.cmd('undo',revision=self.v))
        (self.m.folder/'event-0000001.json').rename(self.m.folder/'absent')
        with self.assertRaises(ValueError):
            self.m.timeline()

    def test_write_race_preserves_last_head(self):
        cmd = self.checked()
        self.m.inputs.side_effect = [self.m.inputs.return_value,ValueError('来源已变')]
        with self.assertRaisesRegex(ValueError,'来源已变'):
            self.m.save(cmd)
        self.m.build.assert_called_once()
        self.assertFalse(self.m.history()[1])

    def test_candidate_from_another_selection_cannot_be_confirmed(self):
        self.m.save(self.checked())
        cmd = self.cmd('adopt',revision='other',confirm='演练采用 other')
        with self.assertRaisesRegex(ValueError,'当前副本'):
            self.m.save(cmd)
        self.assertFalse(self.m.timeline()[-1])
