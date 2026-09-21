import copy
import json
from pathlib import Path
import sys
import unittest

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'skills/spacebuilder-agent/scripts'))
from build_space import compile_build
from enhance_scene import validate_mapping


class Editability(unittest.TestCase):
    def inputs(self):
        root=ROOT/'skills/spacebuilder-agent/assets/examples/build-demo'
        return [json.loads((root/(n+'.json')).read_text(encoding='utf-8')) for n in ('plan','config')]

    def test_nodes_default_and_explicit_alternative(self):
        p,c=self.inputs()
        self.assertEqual(compile_build(p,c)['geometry_route'],'geometry_nodes')
        c['geometry_route']='driver_mesh'
        with self.assertRaises(ValueError): compile_build(p,c)
        c['route_reason']='Legacy pipeline compatibility'
        self.assertEqual(compile_build(p,c)['geometry_route'],'driver_mesh')

    def test_display_name_does_not_change_identity(self):
        p,c=self.inputs(); c['ui_language']='en'; c['bindings'][0]['display_name']='South wall'; c['bindings'][0]['space_label']='Bedroom'
        element=compile_build(p,c)['elements'][0]
        self.assertEqual(element['display_name'],'South wall'); self.assertEqual(element['element_id'],'south')

    def test_explicit_upgrade_mapping(self):
        entry=dict(object_name='source',stable_id='stable',category='Walls',space='Room',display_name='Wall',geometry_route='preserve',material_route='preserve',reason='Keep mesh')
        mapping=dict(ui_language='en',root_label='Project',elements=[entry])
        validate_mapping(mapping)
        for field,value in [('reason',''),('geometry_route','auto_guess')]:
            bad=copy.deepcopy(mapping); bad['elements'][0][field]=value
            with self.assertRaises(ValueError): validate_mapping(bad)
        mapping['elements'].append(dict(entry))
        with self.assertRaises(ValueError): validate_mapping(mapping)
