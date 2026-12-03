"""Check the actual recessed multi-material wallet assembly and export meshes."""
from contextlib import redirect_stdout
from io import StringIO
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch
import xml.etree.ElementTree as ET
from zipfile import ZipFile

import numpy as np
import trimesh
import mixed_filament_money_clip as clip
import merge_wallet_mixed_clip as merge
from merge_wallet_clip import as_manifold


class MixedWalletTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.directory = TemporaryDirectory()
        cls.output = Path(cls.directory.name)
        cls.source = Path(__file__).resolve().parents[1]/'assets/cascade_card_wallet_v3_no_clip.stl'
        cls.report = merge.build(cls.source, cls.output)

    @classmethod
    def tearDownClass(cls):
        cls.directory.cleanup()

    @classmethod
    def mesh(cls, suffix):
        return trimesh.load_mesh(cls.output/f'cascade_wallet_mixed_{suffix}.stl')

    def test_material_meshes_are_closed_and_have_twenty_parts(self):
        self.assertEqual(self.report['print_components'], 20)
        for name, count in (('wallet', 1), ('moving', 1), ('tpu', 1), ('mechanism', 1),
                            ('caps', 16), ('pla', 19), ('closed_pla', 19)):
            with self.subTest(name=name):
                mesh = self.mesh(name)
                self.assertTrue(mesh.is_watertight)
                parts = mesh.split(only_watertight=False, repair=False)
                self.assertEqual(len(parts), count)
                self.assertTrue(all(p.is_watertight and p.volume > 0 for p in parts))
        for name in ('wallet', 'mechanism', 'tpu', 'caps'):
            self.assertAlmostEqual(self.mesh(name).bounds[0, 2], 0, places=4)
        self.assertAlmostEqual(self.mesh('moving').bounds[0, 2], clip.ANCHOR_BASE, places=4)

    def test_original_card_lifting_mechanism_is_unchanged(self):
        original = trimesh.load_mesh(self.source)
        mechanism = min(original.split(repair=False), key=lambda p: p.extents[2])
        exported = self.mesh('mechanism')
        self.assertEqual(len(mechanism.faces), len(exported.faces))
        np.testing.assert_array_equal(np.unique(mechanism.vertices, axis=0),
                                      np.unique(exported.vertices, axis=0))

    def test_recess_preserves_card_space_and_rigid_backing(self):
        self.assertGreaterEqual(self.report['new_material_min_y_mm'], merge.CARD_BACK_Y-.001)
        self.assertGreaterEqual(self.report['removed_material_min_y_mm'], merge.RELIEF_BACK_Y-.001)
        self.assertAlmostEqual(self.report['fixed_face_protrusion_mm'], .9, places=4)
        self.assertAlmostEqual(self.report['retained_wallet_backing_mm'], .8)
        self.assertAlmostEqual(self.report['print_gap_mm'], .6)
        self.assertAlmostEqual(self.mesh('tpu').bounds[0, 1], merge.RELIEF_BACK_Y, places=4)
        self.assertAlmostEqual(self.mesh('moving').bounds[0, 1], merge.CLIP_FACE_Y+.6, places=4)
        original = max(trimesh.load_mesh(self.source).split(repair=False), key=lambda p: p.extents[2])
        removed = as_manifold(original)-as_manifold(self.mesh('wallet'))
        protected_loss = removed.trim_by_plane((0, -1, 0), -merge.RELIEF_BACK_Y+1e-5).volume()
        self.assertLess(abs(protected_loss), 1e-6)

    def test_material_interfaces_caps_and_mechanism_do_not_overlap(self):
        checks = self.report['intersection_checks_mm3']
        self.assertGreaterEqual(len(checks), 17)
        for name, volume in checks.items():
            with self.subTest(name=name):
                self.assertLess(abs(volume), 1e-5)

    def test_flexure_has_air_clearance_behind_the_thin_web(self):
        # Behind the fixed-side bending web, outside the retained rigid wall.
        probe = trimesh.creation.box(extents=[2, .2, .2])
        probe.apply_translation([0, merge.RELIEF_BACK_Y+.25, 3.2])
        solid = as_manifold(probe)
        for name in ('wallet', 'moving', 'tpu'):
            self.assertLess(abs((solid ^ as_manifold(self.mesh(name))).volume()), 1e-6)

    def test_all_eight_anchor_bridges_remain_captured(self):
        z = clip.ANCHOR_TOP-clip.ANCHOR_WINDOW_TOP_WALL-clip.ANCHOR_WINDOW_SIZE/2
        for name, y in (('wallet', merge.CLIP_FACE_Y-clip.PLATE_THICKNESS/2),
                        ('moving', merge.CLIP_FACE_Y+clip.PRINT_GAP+clip.PLATE_THICKNESS/2)):
            rigid = as_manifold(self.mesh(name))
            tpu = as_manifold(self.mesh('tpu'))
            for x in clip.ANCHOR_CENTRES:
                probe = trimesh.creation.box(extents=[.6, clip.PLATE_THICKNESS-.2, .6])
                probe.apply_translation([x, y, z])
                solid = as_manifold(probe)
                self.assertAlmostEqual((rigid ^ solid).volume(), probe.volume, places=5)
                self.assertLess(abs((tpu ^ solid).volume()), 1e-6)
                frame = trimesh.creation.box(extents=[.8, 1.6, .8])
                frame.apply_translation([x+2.3, y, z])
                self.assertAlmostEqual((tpu ^ as_manifold(frame)).volume(), frame.volume, places=5)

    def test_3mf_has_one_assembly_with_twenty_named_material_parts(self):
        ns = {'m': merge.CORE_NS}
        with ZipFile(self.output/'cascade_wallet_mixed_print.3mf') as archive:
            root = ET.fromstring(archive.read('3D/3dmodel.model'))
        items = root.findall('m:build/m:item', ns)
        self.assertEqual(len(items), 1)
        objects = root.findall('m:resources/m:object', ns)
        meshes = [o for o in objects if o.find('m:mesh', ns) is not None]
        self.assertEqual(len(meshes), 20)
        self.assertEqual(sum(o.get('pindex') == '1' for o in meshes), 1)
        self.assertTrue(all(o.get('name') for o in meshes))
        assembly = next(o for o in objects if o.get('id') == items[0].get('objectid'))
        self.assertEqual(len(assembly.findall('m:components/m:component', ns)), 20)
        for obj in meshes:
            vertices = [[float(v.get(k)) for k in ('x', 'y', 'z')]
                        for v in obj.findall('m:mesh/m:vertices/m:vertex', ns)]
            faces = [[int(v.get(k)) for k in ('v1', 'v2', 'v3')]
                     for v in obj.findall('m:mesh/m:triangles/m:triangle', ns)]
            mesh = trimesh.Trimesh(vertices=vertices, faces=faces)
            self.assertTrue(mesh.is_watertight, obj.get('name'))
            self.assertGreater(mesh.volume, 0)
            if 'card-lifting' in obj.get('name').lower():
                np.testing.assert_array_equal(np.unique(np.asarray(mesh.vertices, np.float32), axis=0),
                                              np.unique(np.asarray(self.mesh('mechanism').vertices, np.float32), axis=0))

    def test_view_loads_both_actual_exported_material_meshes(self):
        for state, key in (('print', 'print_bounds_mm'), ('closed', 'closed_bounds_mm')):
            show = Mock()
            with patch.dict('sys.modules', {'ocp_vscode': SimpleNamespace(show=show)}), \
                 patch.object(merge, 'build', return_value=self.report), redirect_stdout(StringIO()):
                merge.main(['--output', str(self.output), '--view', '--view-state', state])
            show.assert_called_once()
            bounds = [r.bounding_box() for r in show.call_args.args]
            self.assertEqual(len(bounds), 2)
            combined = [np.min([tuple(b.min) for b in bounds], axis=0),
                        np.max([tuple(b.max) for b in bounds], axis=0)]
            np.testing.assert_allclose(combined, self.report[key], atol=.01)


if __name__ == '__main__':
    unittest.main()
