"""Direct magnet loading, skin coverage and an assumed catch release envelope.

The spring bend checks clearance, not material strain or release force.
"""
from itertools import combinations
import unittest
from unittest.mock import patch

from build123d import Align, Box, Compound, Mesher, Pos
import numpy as np
import trimesh

import edge_grip_magnets as edge
import magnetic_money_clip as clip
from merge_wallet_clip import as_manifold
import parametric_wallet as wallet


def common(first, second):
    result = first & second
    return sum(s.volume for s in result) if isinstance(result, list) else result.volume if result else 0


def mesh_solid(shape, travel=0, side=-1):
    mesher = Mesher()
    mesher.add_shape(shape, linear_deflection=.005)
    meshes = [trimesh.Trimesh(
        vertices=[v.Coordinates[:3] for v in mesh.GetVertices()],
        faces=[mesh.GetTriangle(i).Indices[:3] for i in range(mesh.GetTriangleCount())],
        process=False) for mesh in mesher.meshes]
    result = as_manifold(trimesh.util.concatenate(meshes))
    if travel:
        # An anchored displacement envelope normal to the diagonal spring.
        # It is deliberately not a stiffness or fatigue prediction.
        def bend(vertices):
            result = vertices.copy()
            t = np.clip((vertices[:, 0]-edge.ROOT_X)/(edge.ARCH_PEAK_X-edge.ROOT_X), 0, 1)
            displacement = travel*t*t*(3-2*t)
            result[:, 0] -= displacement
            result[:, 1] += side*displacement
            return result
        result = result.refine_to_length(.3).warp_batch(bend)
    return result


class EdgeGripTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        blank = Pos(edge.FIT_HEIGHT/2, 0, 0)*Box(
            edge.FIT_HEIGHT, clip.WIDTH, edge.PLATE_THICKNESS,
            align=(Align.CENTER, Align.CENTER, Align.MIN))
        cls.body = (blank-edge.plate_cavities()).fuse(edge.plate_features())
        cls.latches = Compound([edge.latch(s) for s in (-1, 1)])
        cls.frame = blank-edge.plate_cavities()-cls.latches
        # Subtract coincident spring roots in mesh space: the artificial
        # CAD subtraction leaves zero-width seams at the shared roots.
        cls.frame_mesh = mesh_solid(cls.body)-mesh_solid(cls.latches)
        cls.catch_mesh = {s: {t: mesh_solid(edge.latch(s), t, s) for t in (0, .3, edge.RELEASE_TRAVEL)}
                          for s in (-1, 1)}

    def test_one_connected_plate_with_continuous_skins_and_spine(self):
        self.assertTrue(self.body.is_valid)
        self.assertEqual(len(self.body.solids()), 1)
        for side in (-1, 1):
            for z in (0, edge.PLATE_THICKNESS-edge.FACE_SKIN):
                skin = edge.handed(Pos(edge.MAGNET_ROW, edge.MAGNET_Y, z)*Box(
                    *edge.MAGNET_SIZE[:2], edge.FACE_SKIN,
                    align=(Align.CENTER, Align.CENTER, Align.MIN)), side)
                self.assertAlmostEqual(common(self.body, skin), skin.volume, places=5)
        spine = Pos(edge.MAGNET_ROW, 0, .01)*Box(
            30, edge.CENTER_SPINE_WIDTH-.02, edge.PLATE_THICKNESS-.02,
            align=(Align.CENTER, Align.CENTER, Align.MIN))
        self.assertAlmostEqual(common(self.body, spine), spine.volume, places=5)
        self.assertAlmostEqual(sum(m.volume for m in edge.magnets()), 2*20*10*1.8)

    def test_smooth_pocket_fits_exact_magnet_thickness_and_latch_blocks_exit(self):
        for side in (-1, 1):
            magnet = edge.magnets(side)[0]
            self.assertLess(common(self.frame, magnet), 1e-6)
            self.assertLess(common(self.body, magnet), 1e-6)
            # A magnet displaced through either broad face immediately
            # meets the full wall: there is no former 0.2 mm depth slack.
            for delta in (-.02, .02):
                self.assertAlmostEqual(common(self.body, Pos(0, 0, delta)*magnet), 4.0, places=5)
            self.assertGreater(common(self.body, Pos(0, side*.5, 0)*magnet), .1)
        self.assertEqual(edge.MAGNET_SIZE, (20, 10, 1.8))
        self.assertEqual(edge.CHANNEL_DEPTH, 1.8)
        self.assertEqual(edge.PLATE_THICKNESS, 3.4)
        self.assertEqual(edge.BACKING, .8)
        self.assertEqual(edge.FACE_SKIN, .8)

    def test_depressed_catch_clears_frame_and_complete_magnet_exit(self):
        for side in (-1, 1):
            for travel in (.3, edge.RELEASE_TRAVEL):
                self.assertLess(abs((self.catch_mesh[side][travel] ^ self.frame_mesh).volume()), 1e-5)
            catch = self.catch_mesh[side][edge.RELEASE_TRAVEL]
            self.assertLess(abs((catch ^ self.frame_mesh).volume()), 1e-5)
            for distance in (0, .2, .5, 1, 3, 8, 15, 30):
                magnet = mesh_solid(Pos(0, side*distance, 0)*edge.magnets(side)[0])
                self.assertLess(abs((magnet ^ self.frame_mesh).volume()), 1e-5)
                self.assertLess(abs((magnet ^ catch).volume()), 1e-5)

    def test_flat_roof_bridges_the_measured_magnet_thickness(self):
        roof_x = edge.MAGNET_ROW+edge.MAGNET_SIZE[0]/2+.1
        for side in (-1, 1):
            middle = (edge.ENTRY_Y+edge.CHANNEL_END)/2
            span = edge.CHANNEL_END-edge.ENTRY_Y-.2
            roof = edge.handed(Pos(roof_x+.01, middle, edge.BACKING+edge.CHANNEL_DEPTH/2)*Box(
                .02, span, edge.CHANNEL_DEPTH), side)
            air = Pos(-.02, 0, 0)*roof
            self.assertAlmostEqual(common(self.body, roof), roof.volume, places=6)
            self.assertLess(common(self.body, air), 1e-7)
            self.assertAlmostEqual(edge.tool_channel(side=side).bounding_box().max.X,
                                   edge.CHANNEL_FLOOR_X-.4, places=6)

    def test_blade_reaches_actual_release_pad_below_the_magnet(self):
        for side in (-1, 1):
            for travel in (0, .3, edge.RELEASE_TRAVEL):
                t = (edge.TOOL_CONTACT_X-edge.ROOT_X)/(edge.ARCH_PEAK_X-edge.ROOT_X)
                pad_travel = travel*t*t*(3-2*t)
                tool = edge.handed(Pos(edge.TOOL_CONTACT_X-pad_travel, -32,
                                       (edge.PLATE_THICKNESS-edge.TOOL_WIDTH)/2)*Box(
                    edge.TOOL_THICKNESS, edge.TOOL_TIP_Y-pad_travel+32, edge.TOOL_WIDTH,
                    align=(Align.MIN, Align.MIN, Align.MIN)), side)
                self.assertLess(common(self.frame, tool), 1e-7)
                tool_mesh = mesh_solid(tool)
                catch = self.catch_mesh[side][travel]
                self.assertLess(abs((tool_mesh ^ catch).volume()), 1e-5)
                self.assertLess(catch.min_gap(tool_mesh, .02), .01)
                self.assertLess(common(edge.magnets(side)[0], tool), 1e-7)

    def test_release_separator_is_a_full_point_four_mm_wall(self):
        for ceiling in (edge.TOOL_CHANNEL_HIGH_X, edge.ARCH_PEAK_X+edge.RELIEF*2**.5):
            self.assertGreaterEqual(edge.CHANNEL_FLOOR_X-ceiling, .4-1e-7)
        # Check actual material, including the thin edge lip beside the
        # rounded catch relief. Both in-plane dimensions must print.
        for side in (-1, 1):
            wall = edge.handed(Pos(edge.CHANNEL_FLOOR_X-.4, edge.ENTRY_Y, edge.BACKING)*Box(
                .4, .4, edge.CHANNEL_DEPTH, align=(Align.MIN, Align.MIN, Align.MIN)), side)
            self.assertAlmostEqual(common(self.body, wall), wall.volume, places=7)

    def test_edge_catches_leave_a_wide_spine_and_short_insertion_path(self):
        self.assertEqual(edge.CENTER_SPINE_WIDTH, 12.8)
        self.assertAlmostEqual(edge.CHANNEL_END-edge.ENTRY_Y, 12.1, places=6)
        for side in (-1, 1):
            magnet = edge.magnets(side)[0].bounding_box()
            recess = clip.WIDTH/2-(abs(magnet.min.Y) if side == -1 else magnet.max.Y)
            self.assertAlmostEqual(recess, 2.0, places=6)
            self.assertGreater(recess, clip.FINGER_RECESS_REACH)
            latch = edge.latch(side).bounding_box()
            self.assertGreaterEqual(latch.min.Y, -clip.WIDTH/2-1e-7)
            self.assertLessEqual(latch.max.Y, clip.WIDTH/2+1e-7)
            self.assertGreater(abs(edge.TOOTH_STOP_Y), clip.WIDTH/2-2)
            self.assertLess(abs(edge.TOOL_TIP_Y-edge.ENTRY_Y), .7)

    def test_fit_sample_prints_upright_as_one_manifold_part(self):
        for wall in (2.4, 3.4, 3.6, 3.8):
            sample, _ = edge.make_fit_test(back_wall=wall)
            self.assertTrue(sample.is_valid)
            self.assertEqual(len(sample.solids()), 1)
            self.assertAlmostEqual(sample.bounding_box().min.Z, 0, places=5)
            self.assertAlmostEqual(sample.bounding_box().size.Z, edge.FIT_HEIGHT-edge.ARCH_BASE_X+2, places=5)
            mesh = Mesher()
            mesh.add_shape(sample, linear_deflection=.01)
            self.assertTrue(mesh.meshes[0].IsManifoldAndOriented())


class EdgeWalletTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.builds = [wallet.make_wallet(wallet.WalletParameters(
            card_count=n, tracker_slot=True, back_wall=wall, magnet_loading='edge'), style)
            for n, wall, style in ((3, 2.4, 'hinged'), (9, 3.4, 'mixed'))]

    def test_both_clip_styles_preserve_upright_printing_and_have_no_trays(self):
        for build in self.builds:
            self.assertEqual(len(build.parts), 4)
            self.assertEqual(len(build.carriers), 0)
            self.assertEqual(len(build.inspection_magnets), 4)
            for shape in build.parts:
                self.assertTrue(shape.is_valid)
                self.assertEqual(len(shape.solids()), 1)
                mesh = Mesher()
                mesh.add_shape(shape, linear_deflection=.001 if shape is build.lifter else .01)
                self.assertTrue(mesh.meshes[0].IsManifoldAndOriented())
            for a, b in combinations(build.parts, 2):
                self.assertLess(common(a, b), 1e-6)
            moving = build.extras[1 if build.clip_style == 'hinged' else 0]
            for mount, body in zip(build.magnet_mounts, (build.case, moving)):
                origin = mount.position
                upright = (mount*Pos(1, 0, 0)).position-origin
                self.assertAlmostEqual(upright.Z, 1, places=6)
                skin = mount*Pos(edge.MAGNET_ROW, 0, edge.PLATE_THICKNESS-.4)*Box(20, 23, .8)
                self.assertAlmostEqual(common(body, skin), skin.volume, places=5)
                spine = mount*Pos(edge.MAGNET_ROW, 0, .01)*Box(
                    30, edge.CENTER_SPINE_WIDTH-.02, edge.PLATE_THICKNESS-.02,
                    align=(Align.CENTER, Align.CENTER, Align.MIN))
                self.assertAlmostEqual(common(body, spine), spine.volume, places=5)
                for side in (-1, 1):
                    wall = mount*edge.handed(Pos(edge.CHANNEL_FLOOR_X-.4, edge.ENTRY_Y, edge.BACKING)*Box(
                        .4, .4, edge.CHANNEL_DEPTH, align=(Align.MIN, Align.MIN, Align.MIN)), side)
                    self.assertAlmostEqual(common(body, wall), wall.volume, places=6)
                for magnet in edge.magnets():
                    installed = mount*magnet
                    self.assertLess(common(body, installed), 1e-6)
                    for delta in (-.02, .02):
                        self.assertAlmostEqual(common(body, mount*Pos(0, 0, delta)*magnet), 4.0, places=5)
            cards = wallet.make_cards(build.parameters)+[wallet.make_tracker_card(build.parameters)]
            for card in cards:
                self.assertLess(common(build.case, card), 1e-6)

    def test_cli_keeps_default_and_uses_separate_variant_output(self):
        self.assertEqual(wallet.WalletParameters().magnet_loading, 'side')
        self.assertEqual(wallet.WalletParameters().clip_plate_thickness, 4.4)
        with patch.object(wallet, 'export_design', return_value=(None, {})) as export:
            wallet.main(['--clip', 'mixed', '--magnet-loading', 'edge'])
            params, style, output = export.call_args.args
            self.assertEqual(style, 'mixed')
            self.assertEqual(params.clip_plate_thickness, 3.4)
            self.assertEqual(output.name, '6_cards_mixed_edge_20x10')
        for args in (['--magnet-loading', 'edge'],
                     ['--clip', 'mixed', '--magnet-loading', 'edge', '--view-state', 'trays']):
            with self.assertRaises(SystemExit):
                wallet.main(args)

    def test_edge_pad_and_bent_spring_clear_the_recessed_wallet_guides(self):
        rest = mesh_solid(edge.plate_features())
        bent = {(s, t): mesh_solid(edge.latch(s), t, s)
                for s in (-1, 1) for t in (.3, edge.RELEASE_TRAVEL)}
        for build in self.builds:
            moving = build.extras[1 if build.clip_style == 'hinged' else 0]
            for mount, body in zip(build.magnet_mounts, (build.case, moving)):
                frame = mesh_solid(mount.inverse()*body)-rest
                for side in (-1, 1):
                    for travel in (.3, edge.RELEASE_TRAVEL):
                        self.assertLess(abs((frame ^ bent[side, travel]).volume()), 1e-5)
                    for distance in (0, .5, 1, 3, 8, 15, 30):
                        magnet = mesh_solid(Pos(0, side*distance, 0)*edge.magnets(side)[0])
                        self.assertLess(abs((frame ^ magnet).volume()), 1e-5)


if __name__ == '__main__':
    unittest.main()
