"""Magnet fit, outside-edge loading, positive latches and card isolation."""
from itertools import combinations
import unittest
from pathlib import Path
from unittest.mock import patch
from contextlib import redirect_stdout
from io import StringIO

from build123d import Align, Box, Mesher, Pos, Rot

import magnetic_money_clip as clip
import parametric_wallet as wallet
import side_loading_magnets as load


def common_volume(a, b):
    common = a & b
    return abs(common.volume if common else 0)


class CarrierTests(unittest.TestCase):
    def test_fit_sample_uses_the_same_loading_path_and_prints_on_the_bed(self):
        body, loose = load.make_fit_test()
        for shape in (body, loose):
            self.assertTrue(shape.is_valid)
            self.assertEqual(len(shape.solids()), 1)
            self.assertAlmostEqual(shape.bounding_box().min.Z, 0, places=5)
            mesh = Mesher()
            mesh.add_shape(shape, linear_deflection=.01)
            self.assertTrue(mesh.meshes[0].IsManifoldAndOriented())
        rotation = Rot(0, 0, -90)*Rot(0, -90, 0)
        frame = load.make_carrier(29.49, tooth=False)
        for distance in (0, 10, 30, 60.98):
            self.assertLess(common_volume(body, rotation*Pos(8, -distance, load.INSTALL_Z)*frame), 1e-6)

    def test_cli_keeps_the_previous_caps_as_an_explicit_option(self):
        with patch.object(wallet, 'export_design', return_value=(None, {})) as export, redirect_stdout(StringIO()):
            wallet.main(['--cards', '6', '--clip', 'mixed', '--tracker-slot', '--magnet-loading', 'caps'])
        p, style, output = export.call_args.args
        self.assertEqual(p.magnet_loading, 'caps')
        self.assertEqual(style, 'mixed')
        self.assertEqual(output, Path('output/parametric_wallet/6_cards_mixed_tracker_caps'))
        with self.assertRaises(ValueError):
            wallet.WalletParameters(magnet_loading='invalid')

    def test_flat_frames_fit_real_magnets_and_mesh_as_one_solid(self):
        for half in (clip.WIDTH/2, wallet.WalletParameters().outer_width/2):
            carrier = Pos(0, 0, load.INSTALL_Z)*load.make_carrier(half)
            with self.subTest(half_width=half):
                self.assertTrue(carrier.is_valid)
                self.assertEqual(len(carrier.solids()), 1)
                self.assertAlmostEqual(carrier.bounding_box().min.Z, load.INSTALL_Z, places=6)
                for magnet in load.magnets(0):
                    self.assertLess(common_volume(carrier, magnet), 1e-6)
                    self.assertGreater(common_volume(carrier, Pos(0, 0, .2)*magnet), .005)
                    self.assertGreater(common_volume(carrier, Pos(0, 0, -.2)*magnet), .01)
                self.assertAlmostEqual(carrier.bounding_box().size.Z, 2.6, places=6)
                for y in load.MAGNET_Y:
                    for sign in (-1, 1):
                        # Actual material overlaps the magnet edge at the
                        # centre of its 0.2 mm retaining layer.
                        ledge = Pos(sign*1.8, y+sign*2.46, load.INSTALL_Z+2.5)*Box(.02, .02, .02)
                        self.assertAlmostEqual(common_volume(carrier, ledge), ledge.volume, places=7)
                mesh = Mesher()
                mesh.add_shape(carrier, linear_deflection=.01)
                self.assertTrue(mesh.meshes[0].IsManifoldAndOriented())

    def test_channels_keep_the_continuous_backing_and_thin_front_skin(self):
        plate = Pos(27, 0, load.PLATE_THICKNESS/2)*Box(20, clip.WIDTH, load.PLATE_THICKNESS)
        plate -= load.plate_cavities()
        for x, y in clip.MAGNET_CENTRES[:4]:
            for start, thickness in ((0, load.BACKING), (load.PLATE_THICKNESS-load.FACE_SKIN, load.FACE_SKIN)):
                skin = Pos(x, y, start)*Box(9.8, 4.8, thickness,
                                           align=(Align.CENTER, Align.CENTER, Align.MIN))
                self.assertAlmostEqual(common_volume(plate, skin), skin.volume, places=6)


class ThickerClipTests(unittest.TestCase):
    def test_four_mm_hinged_jaws_keep_both_joints_clear(self):
        for primary, secondary in ((0, 0), (14, 0), (45, 0), (90, -20),
                                   (90, 0), (90, 20), (135, 0), (180, 0)):
            parts = clip.make_clip(primary, secondary, magnet_pockets=False,
                                   thickness=load.PLATE_THICKNESS)
            with self.subTest(primary=primary, secondary=secondary):
                for part in parts:
                    self.assertTrue(part.is_valid)
                    self.assertEqual(len(part.solids()), 1)
                for a, b in combinations(parts, 2):
                    self.assertLess(common_volume(a, b), 1e-6)
                if primary:
                    self.assertAlmostEqual(parts[0].distance_to(parts[2]), clip.RADIAL_CLEARANCE, places=5)


class SideWalletTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.builds = [wallet.make_wallet(wallet.WalletParameters(card_count=n, tracker_slot=tracker), style)
                      for n, tracker, style in ((3, False, 'hinged'), (6, True, 'mixed'), (9, True, 'hinged'))]

    def test_print_parts_are_separate_and_inspection_inserts_fit(self):
        for build in self.builds:
            with self.subTest(cards=build.parameters.card_count, clip=build.clip_style):
                self.assertEqual(len(build.parts), 8)
                self.assertEqual(len(build.carriers), 4)
                self.assertEqual(len(build.caps), 0)
                self.assertEqual(len(build.inspection_magnets), 16)
                for shape in build.parts:
                    self.assertTrue(shape.is_valid)
                    self.assertEqual(len(shape.solids()), 1)
                    mesh = Mesher()
                    mesh.add_shape(shape, linear_deflection=.01)
                    self.assertTrue(mesh.meshes[0].IsManifoldAndOriented())
                for a, b in combinations(build.parts, 2):
                    self.assertLess(common_volume(a, b), 1e-6)
                for inserted in [*build.installed_carriers, *build.inspection_magnets]:
                    for body in [build.case, *build.extras]:
                        self.assertLess(common_volume(body, inserted), 1e-6)

    def test_carriers_can_enter_from_the_outside_and_the_teeth_block_withdrawal(self):
        for build in self.builds:
            p = build.parameters
            moving_body = build.extras[1 if build.clip_style == 'hinged' else 0]
            for plate, (mount, half, body) in enumerate(zip(build.magnet_mounts,
                                                          (p.outer_width/2, clip.WIDTH/2),
                                                          (build.case, moving_body))):
                frame = load.make_carrier(half, p.back_wall, tooth=False)
                latched = load.make_carrier(half, p.back_wall)
                for row in clip.MAGNET_ROWS:
                    with self.subTest(cards=p.card_count, plate=plate, row=row):
                        for distance in (0, 2, 6, 12, 22, 35, 2*half+2):
                            position = mount*Pos(row, -distance, load.INSTALL_Z)
                            self.assertLess(common_volume(body, position*frame), 1e-6)
                            for magnet in load.magnets(row):
                                self.assertLess(common_volume(body, mount*Pos(0, -distance, 0)*magnet), 1e-6)
                        self.assertGreater(common_volume(body, mount*Pos(row, -1, load.INSTALL_Z)*latched), .01)
                        self.assertLess(common_volume(body, mount*Pos(row, 0, load.INSTALL_Z)*latched), 1e-6)

    def test_fixed_tails_are_recessed_and_card_chambers_remain_sealed(self):
        for build in self.builds:
            p = build.parameters
            fixed = build.magnet_mounts[0]
            for row, carrier in zip(clip.MAGNET_ROWS, build.installed_carriers[:2]):
                tail_band = fixed*Pos(row, -p.outer_width/2+5, load.PLATE_THICKNESS/2)*Box(12, 6, load.PLATE_THICKNESS)
                tail = carrier & tail_band
                self.assertAlmostEqual(tail.bounding_box().max.Y, p.back_outer_y-load.TAIL_INSET, places=5)
                backing = fixed*Pos(row, 0, 0)*Box(10, p.outer_width-1, load.BACKING,
                                                       align=(Align.CENTER, Align.CENTER, Align.MIN))
                self.assertAlmostEqual(common_volume(build.case, backing), backing.volume, places=5)
            cards = wallet.make_cards(p)
            if p.tracker_slot:
                cards.append(wallet.make_tracker_card(p))
            for card in cards:
                self.assertLess(common_volume(build.case, card), 1e-6)
            for angle in (0, p.travel_degrees/2, p.travel_degrees):
                self.assertLess(common_volume(build.case, wallet.lift_location(p, angle)*build.lifter), 1e-6)


if __name__ == '__main__':
    unittest.main()
