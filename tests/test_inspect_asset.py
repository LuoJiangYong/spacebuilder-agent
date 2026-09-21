import importlib.util
from pathlib import Path
import unittest

spec=importlib.util.spec_from_file_location('inspect_asset',Path(__file__).resolve().parents[1]/'skills/spacebuilder-agent/scripts/inspect_asset.py')
m=importlib.util.module_from_spec(spec); spec.loader.exec_module(m)


class AssetInspection(unittest.TestCase):
    def test_bounds_and_invalid_geometry(self):
        self.assertEqual(m.bounds([(3,2,1),(-2,4,0)])['extent_xyz'],[5,2,1])
        self.assertIsNone(m.bounds([]))
        with self.assertRaises(ValueError):m.bounds([(float('nan'),0,0)])

    def test_duplicate_and_immutable_revision(self):
        first=dict(asset_id='chair',asset_revision='r1',sha256='a'*64)
        self.assertEqual(m.inventory_conflicts([first]),[])
        duplicate=dict(first,asset_id='other')
        self.assertEqual(len(m.inventory_conflicts([first,duplicate])),1)
        with self.assertRaises(ValueError):
            m.inventory_conflicts([first,dict(first,sha256='b'*64)])
        self.assertEqual(m.inventory_conflicts([first,dict(first,asset_revision='r2',sha256='b'*64)]),[])


if __name__=='__main__':unittest.main()
