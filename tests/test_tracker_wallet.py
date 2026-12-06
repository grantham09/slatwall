"""Optional fixed tracker pocket, lifter isolation, clip mounts and exports."""
from contextlib import redirect_stdout
from dataclasses import replace
from io import StringIO
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch
import xml.etree.ElementTree as ET
from zipfile import ZipFile

from build123d import Align, Box, Mesher, Pos, RectangleRounded
import trimesh

import parametric_wallet as wallet


def common_volume(a, b):
    common = a & b
    return common.volume if common else 0


class TrackerOptionTests(unittest.TestCase):
    def test_option_is_off_by_default_and_validates_fit_dimensions(self):
        p = wallet.WalletParameters()
        self.assertFalse(p.tracker_slot)
        self.assertIsNone(wallet.make_tracker_card(p))
        self.assertAlmostEqual(p.back_outer_y, 9.4)
        for kwargs in ({'tracker_thickness': 0}, {'tracker_thickness': float('nan')},
                       {'tracker_divider': .4}, {'axial_clearance': 0}):
            with self.subTest(kwargs=kwargs), self.assertRaises(ValueError):
                wallet.WalletParameters(tracker_slot=True, **kwargs)

    def test_cli_selects_tracker_thickness_and_separate_output_directory(self):
        with patch.object(wallet, 'export_design', return_value=(None, {})) as export, \
             redirect_stdout(StringIO()):
            wallet.main(['--cards', '4', '--clip', 'mixed', '--tracker-slot',
                         '--tracker-thickness', '3.2'])
        p, style, output = export.call_args.args
        self.assertTrue(p.tracker_slot)
        self.assertEqual(p.tracker_thickness, 3.2)
        self.assertEqual(p.card_count, 4)
        self.assertEqual(style, 'mixed')
        self.assertEqual(output, Path('output/parametric_wallet/4_cards_mixed_tracker'))


class TrackerGeometryTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.plain = {n: wallet.make_wallet(wallet.WalletParameters(card_count=n, tracker_slot=True))
                     for n in range(3, 10)}
        cls.clips = {(n, style): wallet.make_wallet(
            wallet.WalletParameters(card_count=n, tracker_slot=True), style)
            for n in (3, 9) for style in ('hinged', 'mixed')}

    def test_fixed_pocket_has_a_complete_divider_floor_and_rear_backing(self):
        for build in [*self.plain.values(), *self.clips.values()]:
            p = build.parameters
            with self.subTest(cards=p.card_count, clip=build.clip_style):
                self.assertTrue(build.case.is_valid)
                self.assertEqual(len(build.case.solids()), 1)
                mesher = Mesher()
                mesher.add_shape(build.case, linear_deflection=.01)
                self.assertTrue(mesher.meshes[0].IsManifoldAndOriented())
                self.assertEqual(len(build.parts), 2 if build.clip_style == 'none' else 20)
                tracker = wallet.make_tracker_card(p)
                for shape in build.parts:
                    self.assertLess(abs(common_volume(shape, tracker)), 1e-6)
                middle = (p.tracker_front_y+p.tracker_back_y)/2
                floor = Pos(0, middle, p.card_rest_z-.2)*Box(
                    p.card_width, p.tracker_back_y-p.tracker_front_y-.04, .3)
                divider = Pos(0, (p.back_inner_y+p.tracker_front_y)/2, 45)*Box(
                    p.card_width, p.tracker_divider-.04, 60)
                pocket = Pos(0, middle, 45)*Box(
                    p.card_width, p.tracker_back_y-p.tracker_front_y-.04, 60)
                self.assertAlmostEqual(common_volume(build.case, floor), floor.volume, places=5)
                self.assertAlmostEqual(common_volume(build.case, divider), divider.volume, places=5)
                self.assertLess(abs(common_volume(build.case, pocket)), 1e-6)
                for x in (-10, 0, 10):
                    backing = Pos(x, p.rear_wall_inner_y+.4, 30)*Box(.4, .6, .4)
                    self.assertAlmostEqual(common_volume(build.case, backing), backing.volume, places=5)

    def test_tracker_stays_fixed_and_clear_through_the_full_lifter_travel(self):
        for build in [*self.plain.values(), *self.clips.values()]:
            p = build.parameters
            tracker = wallet.make_tracker_card(p)
            for fraction in (0, .25, .5, .75, 1):
                with self.subTest(cards=p.card_count, clip=build.clip_style, fraction=fraction):
                    angle = fraction*p.travel_degrees
                    moved = wallet.lift_location(p, angle)*build.lifter
                    self.assertLess(abs(common_volume(moved, tracker)), 1e-6)
                    self.assertLess(abs(common_volume(moved, build.case)), 1e-6)
            if build.clip_style == 'none':
                for angle in (0, p.travel_degrees):
                    inspection = build.inspection(angle, cards=True)
                    fixed = [s for s in inspection.children if s.label.endswith('Fixed Pebblebee card')]
                    self.assertEqual(len(fixed), 1)
                    self.assertAlmostEqual(common_volume(fixed[0], tracker), tracker.volume, places=5)
                    self.assertAlmostEqual(fixed[0].bounding_box().min.Z, p.card_rest_z, places=5)

    def test_tracker_has_top_retention_and_manual_removal_access(self):
        build = self.plain[6]
        p = build.parameters
        tracker = wallet.make_tracker_card(p)
        self.assertGreater(common_volume(build.case, Pos(0, 0, 2)*tracker), .1)
        notch = Pos(0, p.rear_wall_inner_y+p.back_wall/2, p.height-2.5)*Box(2, p.back_wall-.2, 1)
        self.assertLess(abs(common_volume(build.case, notch)), 1e-6)
        catches = [wallet.make_top_catch(p, sign, p.tracker_front_y+p.axial_clearance,
                                       p.tracker_back_y-p.axial_clearance) for sign in (-1, 1)]
        body = build.case.cut(*catches)
        for sign, catch in zip((-1, 1), catches):
            head = catch & (Pos(0, 0, p.catch_ramp_start_z+.1)*Box(
                               100, 50, p.height-p.catch_ramp_start_z+1,
                               align=(Align.CENTER, Align.CENTER, Align.MIN)))
            for fraction in (0, .5, 1):
                opened = Pos(sign*p.catch_clearance_travel*fraction, 0, 0)*head
                self.assertLess(abs(common_volume(body, opened)), 1e-6)
            opened = Pos(sign*p.catch_clearance_travel, 0, 0)*head
            for lift in (0, 2, 10, 40, 90):
                self.assertLess(abs(common_volume(opened, Pos(0, 0, lift)*tracker)), 1e-6)

    def test_tracker_catches_have_a_continuous_outer_wall_and_closed_entry_rim(self):
        for n in (3, 6, 9):
            build = self.plain[n]
            p = build.parameters
            envelope = Pos(0, 0, p.height/2)*wallet.y_extrude(
                RectangleRounded(p.outer_width, p.height, p.corner_radius), 0, p.back_outer_y)
            for sign in (-1, 1):
                with self.subTest(cards=n, side=sign):
                    catch = wallet.make_top_catch(p, sign, p.tracker_front_y+p.axial_clearance,
                                                  p.tracker_back_y-p.axial_clearance)
                    outside = catch-envelope
                    self.assertLess(abs(outside.volume if outside else 0), 1e-6)
                    skin = Pos(sign*(p.outer_width/2-p.catch_outer_wall/2),
                        (p.tracker_front_y+p.tracker_back_y)/2, p.catch_base_z+6)*Box(
                            .2, p.tracker_thickness-.1, 5)
                    self.assertAlmostEqual(common_volume(build.case, skin), skin.volume, places=5)
                    for y in (p.tracker_front_y+p.axial_clearance/2,
                              (p.tracker_front_y+p.tracker_back_y)/2,
                              p.tracker_back_y-p.axial_clearance/2):
                        rim = Pos(sign*(p.inner_width/2+.2), y,
                                  p.catch_roof_z+.15)*Box(.1, .1, .1)
                        self.assertAlmostEqual(common_volume(build.case, rim), rim.volume, places=6)

    def test_measured_tracker_thickness_changes_only_the_fixed_compartment(self):
        for thickness in (2.0, 3.6):
            with self.subTest(thickness=thickness):
                p = replace(self.plain[6].parameters, tracker_thickness=thickness)
                build = wallet.make_wallet(p)
                tracker = wallet.make_tracker_card(p)
                self.assertAlmostEqual(tracker.bounding_box().size.Y, thickness, places=5)
                self.assertAlmostEqual(build.case.bounding_box().max.Y, p.back_outer_y, places=5)
                self.assertLess(abs(common_volume(build.case, tracker)), 1e-6)
                old_lifter = self.plain[6].lifter
                self.assertAlmostEqual(common_volume(old_lifter, build.lifter), old_lifter.volume, places=5)
                mesher = Mesher()
                mesher.add_shape(build.case, linear_deflection=.01)
                self.assertTrue(mesher.meshes[0].IsManifoldAndOriented())


class TrackerExportTests(unittest.TestCase):
    def test_export_keeps_tracker_inspection_only_and_preserves_clip_materials(self):
        with TemporaryDirectory() as directory:
            output = Path(directory)
            _, report = wallet.export_design(wallet.WalletParameters(tracker_slot=True), 'mixed', output)
            with ZipFile(output/'wallet_print.3mf') as archive:
                root = ET.fromstring(archive.read('3D/3dmodel.model'))
            ns = {'m': 'http://schemas.microsoft.com/3dmanufacturing/core/2015/02'}
            meshes = [o for o in root.findall('m:resources/m:object', ns)
                      if o.find('m:mesh', ns) is not None]
            self.assertEqual(len(meshes), 20)
            self.assertEqual(sum(o.get('name', '').startswith('TPU') for o in meshes), 1)
            self.assertFalse(any('Inspection only' in o.get('name', '') for o in meshes))
            self.assertTrue(trimesh.load_mesh(output/'wallet_pla.stl').is_watertight)
            self.assertTrue(trimesh.load_mesh(output/'wallet_tpu.stl').is_watertight)
            self.assertTrue(report['tracker_slot']['enabled'])
            self.assertFalse(report['tracker_slot']['moves_with_lifter'])
            self.assertAlmostEqual(report['tracker_slot']['added_depth_mm'], 3.18)
            self.assertAlmostEqual(report['money_face_y_mm']-report['rear_wall_inner_y_mm'],
                                   wallet.hinged.PLATE_THICKNESS)


if __name__ == '__main__':
    unittest.main()
