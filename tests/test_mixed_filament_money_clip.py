"""Geometry and exported assembly checks for the TPU 95A clip variant."""
from itertools import combinations
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
import xml.etree.ElementTree as ET
from zipfile import ZipFile

from build123d import Align, Box, Pos

import magnetic_money_clip as original
import mixed_filament_money_clip as mixed


def overlap(a, b):
    result = a & b
    if isinstance(result, list):
        return sum(s.volume for s in result)
    return result.volume if result else 0


class MixedFilamentTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.parts = mixed.make_clip()

    def test_separate_materials_touch_without_overlapping(self):
        parts = (self.parts.fixed, self.parts.moving, self.parts.tpu)
        for part in parts:
            self.assertTrue(part.is_valid)
            self.assertEqual(len(part.solids()), 1)
        for a, b in combinations(parts, 2):
            self.assertLess(abs(overlap(a, b)), 1e-6)
        for rigid in parts[:2]:
            self.assertAlmostEqual(rigid.distance_to(self.parts.tpu), 0, places=6)
        self.assertAlmostEqual(parts[0].distance_to(parts[1]), mixed.PRINT_GAP, places=6)

    def test_upright_plates_have_a_supported_tpu_base(self):
        for rigid in (self.parts.fixed, self.parts.moving):
            bounds = rigid.bounding_box()
            self.assertAlmostEqual(bounds.min.Z, mixed.ANCHOR_BASE, places=6)
            self.assertAlmostEqual(bounds.max.Z, mixed.TIP_HEIGHT, places=6)
            self.assertAlmostEqual(bounds.size.X, mixed.WIDTH, places=6)
            self.assertAlmostEqual(bounds.size.Y, mixed.PLATE_THICKNESS, places=6)
        bounds = self.parts.tpu.bounding_box()
        self.assertAlmostEqual(bounds.min.Z, 0, places=6)
        self.assertAlmostEqual(bounds.max.Z, mixed.ANCHOR_TOP, places=6)
        sole = Pos(0, mixed.PRINT_GAP/2, 0)*Box(
            mixed.WIDTH-1, 2, .2, align=(Align.CENTER, Align.CENTER, Align.MIN))
        self.assertAlmostEqual(overlap(self.parts.tpu, sole), sole.volume, places=5)

    def test_thin_flexure_webs_and_rigid_anchor_skins(self):
        for y in (-mixed.PLATE_THICKNESS/2, mixed.PRINT_GAP+mixed.PLATE_THICKNESS/2):
            web = Pos(0, y, 3.2)*Box(1, mixed.FLEXURE_THICKNESS, 1)
            self.assertAlmostEqual(overlap(self.parts.tpu, web), web.volume, places=6)
            for offset in (-.6, .6):
                outside = Pos(0, y+offset, 3.2)*Box(1, .1, 1)
                self.assertLess(abs(overlap(self.parts.tpu, outside)), 1e-6)
        for rigid, y in ((self.parts.fixed, -mixed.PLATE_THICKNESS/2),
                         (self.parts.moving, mixed.PRINT_GAP+mixed.PLATE_THICKNESS/2)):
            for offset in (-1.3, 1.3):
                skin = Pos(mixed.ANCHOR_CENTRES[1], y+offset, mixed.ANCHOR_TOP-.8)*Box(1, .7, .4)
                self.assertAlmostEqual(overlap(rigid, skin), skin.volume, places=6)

    def test_short_tpu_base_has_rigid_bridges_through_buried_anchors(self):
        self.assertAlmostEqual(mixed.ANCHOR_BASE, 6)
        self.assertAlmostEqual(mixed.ANCHOR_TOP-mixed.ANCHOR_BASE, 6)
        z = mixed.ANCHOR_TOP-mixed.ANCHOR_WINDOW_TOP_WALL-mixed.ANCHOR_WINDOW_SIZE/2
        for rigid, y in ((self.parts.fixed, -mixed.PLATE_THICKNESS/2),
                         (self.parts.moving, mixed.PRINT_GAP+mixed.PLATE_THICKNESS/2)):
            for x in mixed.ANCHOR_CENTRES:
                # Each PLA bridge crosses the entire TPU core and connects
                # both enclosing skins; TPU still surrounds its opening.
                bridge = Pos(x, y, z)*Box(.6, mixed.PLATE_THICKNESS-.2, .6)
                self.assertAlmostEqual(overlap(rigid, bridge), bridge.volume, places=6)
                self.assertLess(abs(overlap(self.parts.tpu, bridge)), 1e-6)
                frame = Pos(x+2.3, y, z)*Box(.8, 1.6, .8)
                self.assertAlmostEqual(overlap(self.parts.tpu, frame), frame.volume, places=6)

    def test_keys_are_captured_in_pull_and_peel_directions(self):
        for rigid, y in ((self.parts.fixed, -mixed.PLATE_THICKNESS/2),
                         (self.parts.moving, mixed.PRINT_GAP+mixed.PLATE_THICKNESS/2)):
            keys = mixed.make_anchor_keys(y)
            self.assertLess(abs(overlap(rigid, keys)), 1e-6)
            self.assertGreater(overlap(rigid, Pos(0, 0, -1)*keys), 1)
            for direction in (-1, 1):
                self.assertGreater(overlap(rigid, Pos(0, direction*.3, 0)*keys), 1)

    def test_tpu_bottom_undersides_have_supported_slopes(self):
        faces = [f for f in self.parts.tpu.faces()
                 if .01 < f.center().Z < mixed.ANCHOR_BASE-.01
                 and f.normal_at().Z < -1e-5]
        self.assertGreaterEqual(len(faces), 4)
        for face in faces:
            for t in (.05, .25, .5, .75, .95):
                self.assertLessEqual(-face.normal_at(u=t, v=.5).Z, 2**-.5+1e-6)

    def test_existing_magnets_caps_and_backing_are_retained(self):
        cap = original.make_magnet_cap()
        for rigid, moving in ((self.parts.fixed, False), (self.parts.moving, True)):
            loading = mixed.plate_location(moving)*original.magnet_loading_location(True)
            for x, y in original.MAGNET_CENTRES:
                magnet = Pos(x, y, original.MAGNET_INSTALL_Z)*Box(
                    10, 5, 2, align=(Align.CENTER, Align.CENTER, Align.MIN))
                floor = Pos(x, y, original.MAGNET_POCKET_DEPTH+.1)*Box(
                    10, 5, original.MAGNET_SKIN-.2,
                    align=(Align.CENTER, Align.CENTER, Align.MIN))
                self.assertLess(abs(overlap(rigid, loading*magnet)), 1e-6)
                self.assertLess(abs(overlap(rigid, loading*Pos(x, y, 0)*cap)), 1e-6)
                self.assertAlmostEqual(overlap(rigid, loading*floor), floor.volume, places=5)
        self.assertEqual(len(mixed.make_closed_assembly(self.parts).solids()), 19)

    def test_print_gap_rejects_fusing_plates(self):
        with self.assertRaisesRegex(ValueError, 'between upright jaws'):
            mixed.make_clip(0)


class MixedExportTests(unittest.TestCase):
    def test_exported_material_meshes_and_single_assembly_3mf(self):
        import trimesh
        with TemporaryDirectory() as temporary:
            output = Path(temporary)
            report = mixed.export_design(output)
            self.assertEqual(report['assembly_parts'], 19)
            for name, count in (('rigid_plates', 2), ('tpu_bottom', 1), ('caps', 16)):
                mesh = trimesh.load_mesh(output/f'mixed_filament_money_clip_{name}.stl')
                self.assertTrue(mesh.is_watertight, name)
                parts = mesh.split(only_watertight=False, repair=False)
                self.assertEqual(len(parts), count)
                self.assertTrue(all(p.volume > 0 and p.is_watertight for p in parts))
            with ZipFile(output/'mixed_filament_money_clip_print.3mf') as archive:
                model = ET.fromstring(archive.read('3D/3dmodel.model'))
            ns = {'m': 'http://schemas.microsoft.com/3dmanufacturing/core/2015/02'}
            self.assertEqual(len(model.findall('m:build/m:item', ns)), 1)
            objects = model.findall('m:resources/m:object', ns)
            meshes = [o for o in objects if o.find('m:mesh', ns) is not None]
            self.assertEqual(len(meshes), 19)
            self.assertTrue(any('TPU 95A' in o.get('name', '') for o in meshes))
            for obj in meshes:
                vertices = [[float(v.get(axis)) for axis in ('x', 'y', 'z')]
                            for v in obj.findall('m:mesh/m:vertices/m:vertex', ns)]
                triangles = [[int(t.get(axis)) for axis in ('v1', 'v2', 'v3')]
                             for t in obj.findall('m:mesh/m:triangles/m:triangle', ns)]
                mesh = trimesh.Trimesh(vertices=vertices, faces=triangles)
                self.assertTrue(mesh.is_watertight, obj.get('name'))
                self.assertGreater(mesh.volume, 0)
            build_id = model.find('m:build/m:item', ns).get('objectid')
            assembly = next(o for o in objects if o.get('id') == build_id)
            self.assertEqual(len(assembly.findall('m:components/m:component', ns)), 19)


if __name__ == '__main__':
    unittest.main()
