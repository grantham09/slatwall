"""Flush and thicker rear walls retain loading access and joint clearances."""
from contextlib import redirect_stdout
from io import StringIO
from itertools import product
from pathlib import Path
import unittest
from unittest.mock import patch

from build123d import Box, GeomType, Mesher, Pos, Rot

import magnetic_money_clip as clip
import parametric_wallet as wallet
import side_loading_magnets as loading


def common_volume(a, b):
    common = a & b
    return sum(abs(s.volume) for s in common) if isinstance(common, list) else abs(common.volume if common else 0)


class FlushWalletTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.builds = [wallet.make_wallet(wallet.WalletParameters(
            card_count=n, tracker_slot=tracker, top_catches=False, back_wall=wall), style)
            for n, tracker, wall, style in ((3, False, loading.PLATE_THICKNESS, 'hinged'),
                                           (9, True, 6, 'hinged'),
                                           (3, True, loading.PLATE_THICKNESS, 'mixed'),
                                           (9, False, 6, 'mixed'))]

    def test_fixed_face_is_flush_and_card_space_and_backing_stay_solid(self):
        for build in self.builds:
            p = build.parameters
            self.assertAlmostEqual(p.clip_face_y, p.back_outer_y)
            mount = build.magnet_mounts[0]
            for row in clip.MAGNET_ROWS:
                skin = mount*Pos(row, 0, loading.PLATE_THICKNESS-.1)*Box(.5, clip.WIDTH-.4, .1)
                outside = mount*Pos(row, 0, loading.PLATE_THICKNESS+.1)*Box(.5, clip.WIDTH-.4, .1)
                self.assertAlmostEqual(common_volume(build.case, skin), skin.volume, places=5)
                self.assertLess(common_volume(build.case, outside), 1e-6)
                depth = p.clip_back_y-p.rear_wall_inner_y+loading.BACKING
                z = (mount*Pos(row, 0, 0)).position.Z
                backing = Pos(0, p.rear_wall_inner_y+depth/2, z)*Box(clip.WIDTH-2, depth, 1)
                self.assertAlmostEqual(common_volume(build.case, backing), backing.volume, places=5)
            cards = wallet.make_cards(p)
            if p.tracker_slot:
                cards.append(wallet.make_tracker_card(p))
            for card in (cards[0], cards[-1]):
                self.assertLess(common_volume(build.case, card), 1e-6)

    def test_parts_and_cases_are_valid_and_printable(self):
        for build in self.builds:
            self.assertEqual(len(build.parts), 12)
            for part in build.parts:
                self.assertTrue(part.is_valid)
                self.assertEqual(len(part.solids()), 1)
            for part in (build.case, *build.extras):
                mesh = Mesher()
                mesh.add_shape(part, linear_deflection=.01)
                self.assertTrue(mesh.meshes[0].IsManifoldAndOriented())

    def test_four_loading_exits_keep_a_web_and_supported_shoulders(self):
        for build in self.builds:
            p, mount = build.parameters, build.magnet_mounts[0]
            middle = sum(clip.MAGNET_ROWS)/2
            for side in (-1, 1):
                web = mount*Pos(middle, side*(p.outer_width/2-2), 3.5)*Box(.6, .3, .8)
                self.assertAlmostEqual(common_volume(build.case, web), web.volume, places=6)
        guide = loading.access_cavities(29.49, loading.PLATE_THICKNESS)
        curves = [edge for edge in guide.edges() if edge.geom_type in (GeomType.CIRCLE, GeomType.BEZIER)]
        self.assertTrue(curves)
        for edge in curves:
            for t in (0, .25, .5, .75, 1):
                tangent = edge.tangent_at(t)
                self.assertLessEqual(abs(tangent.Z), abs(tangent.X)/loading.GUIDE_MIN_SPREAD_RATIO+1e-6)

    def test_loaded_trays_fit_and_slide_through_thick_wallet_edges(self):
        frames = {side: loading.make_carrier(tooth=False, side=side) for side in (-1, 1)}
        for build in self.builds:
            moving = build.extras[1 if build.clip_style == 'hinged' else 0]
            for mount, body in zip(build.magnet_mounts, (build.case, moving)):
                for row, side in product(clip.MAGNET_ROWS, (-1, 1)):
                    for distance in (0, 12, build.parameters.outer_width/2+2):
                        location = mount*Pos(row, side*distance, loading.INSTALL_Z)
                        self.assertLess(common_volume(body, location*frames[side]), 1e-6)
            for carrier, body in zip(build.installed_carriers, [build.case]*4+[moving]*4):
                self.assertLess(common_volume(body, carrier), 1e-6)
                self.assertLess(carrier.distance_to(body), .3)

    def test_thicker_wall_clears_the_hinges_and_tpu(self):
        for build in self.builds:
            self.assertTrue(build.case.is_valid)
            mesh = Mesher()
            mesh.add_shape(build.case, linear_deflection=.01)
            self.assertTrue(mesh.meshes[0].IsManifoldAndOriented())
            if build.clip_style == 'mixed':
                moving, tpu = build.extras
                for a, b in ((build.case, moving), (build.case, tpu), (moving, tpu)):
                    self.assertLess(common_volume(a, b), 1e-6)
                continue
            root, closing = build.extras
            thickness = build.parameters.clip_plate_thickness
            mount = build.magnet_mounts[1]*clip.bottom_hinge_location(90, thickness)
            for angle in (0, -45, -90):
                with self.subTest(wall=build.parameters.back_wall, angle=angle):
                    primary = mount*clip.main_hinge_location(angle, thickness)*mount.inverse()
                    secondary = mount*clip.bottom_hinge_location(-angle, thickness)*mount.inverse()
                    self.assertLess(common_volume(build.case, primary*root), 1e-6)
                    self.assertLess(common_volume(build.case, primary*secondary*closing), 1e-6)

    def test_cli_exposes_wall_thickness_and_rejects_nonfinite_walls(self):
        with patch.object(wallet, 'export_design', return_value=(None, {})) as export, redirect_stdout(StringIO()):
            wallet.main(['--clip', 'hinged', '--back-wall', '4', '--output', 'output/flush_cli_test'])
        p, style, output = export.call_args.args
        self.assertEqual(p.back_wall, 4)
        self.assertEqual(style, 'hinged')
        self.assertEqual(output, Path('output/flush_cli_test'))
        for wall in (0, -1, float('nan'), float('inf')):
            with self.assertRaises(ValueError):
                wallet.WalletParameters(back_wall=wall)


class FlushFitTests(unittest.TestCase):
    def test_fit_samples_load_at_the_correct_depth_with_thicker_walls(self):
        rotation = Rot(0, 0, -90)*Rot(0, -90, 0)
        frames = {side: loading.make_carrier(tooth=False, side=side) for side in (-1, 1)}
        for wall in (loading.PLATE_THICKNESS, 6):
            body, *inserts = loading.make_fit_test(back_wall=wall)
            self.assertAlmostEqual(body.bounding_box().size.Y, wall, places=5)
            self.assertTrue(all(part.is_valid and len(part.solids()) == 1 for part in (body, *inserts)))
            mesh = Mesher()
            mesh.add_shape(body, linear_deflection=.01)
            self.assertTrue(mesh.meshes[0].IsManifoldAndOriented())
            depth = loading.INSTALL_Z+max(0, wall-loading.PLATE_THICKNESS)
            for row, side, distance in product(loading.FIT_TEST_ROWS, (-1, 1), (0, 12, 32)):
                placed = rotation*Pos(row, side*distance, depth)*frames[side]
                self.assertLess(common_volume(body, placed), 1e-6)


if __name__ == '__main__':
    unittest.main()
