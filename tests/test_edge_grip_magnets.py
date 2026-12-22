"""Smooth edge pockets, unobstructed loading paths and thin clip structure."""
from itertools import combinations
import unittest
from unittest.mock import patch

from build123d import Align, Box, Mesher, Pos, Rot
import trimesh

import edge_grip_magnets as edge
import magnetic_money_clip as clip
import mixed_filament_money_clip as mixed
from merge_wallet_clip import as_manifold
import parametric_wallet as wallet


def common(first, second):
    result = first & second
    return sum(s.volume for s in result) if isinstance(result, list) else result.volume if result else 0


def mesh_solid(shape):
    mesher = Mesher()
    mesher.add_shape(shape, linear_deflection=.005)
    meshes = [trimesh.Trimesh(
        vertices=[v.Coordinates[:3] for v in mesh.GetVertices()],
        faces=[mesh.GetTriangle(i).Indices[:3] for i in range(mesh.GetTriangleCount())],
        process=False) for mesh in mesher.meshes]
    return as_manifold(trimesh.util.concatenate(meshes))


class EdgeGripTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        blank = Pos(edge.FIT_HEIGHT/2, 0, 0)*Box(
            edge.FIT_HEIGHT, clip.WIDTH, edge.PLATE_THICKNESS,
            align=(Align.CENTER, Align.CENTER, Align.MIN))
        cls.body = blank-edge.plate_cavities()
        cls.body_mesh = mesh_solid(cls.body)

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
        self.assertAlmostEqual(sum(m.volume for m in edge.magnets()), 2*20*10*1)

    def test_smooth_pocket_fits_exact_magnet_thickness(self):
        for side in (-1, 1):
            magnet = edge.magnets(side)[0]
            self.assertLess(common(self.body, magnet), 1e-6)
            # Nominal contact on both faces, without depth slack. Friction
            # force still depends on the actual print and magnet coating.
            for delta in (-.02, .02):
                self.assertAlmostEqual(common(self.body, Pos(0, 0, delta)*magnet), 4.0, places=5)
        self.assertEqual(edge.MAGNET_SIZE, (20, 10, 1))
        self.assertEqual(edge.CHANNEL_DEPTH, 1)
        self.assertEqual(edge.PLATE_THICKNESS, 2.2)
        self.assertEqual(edge.BACKING, .6)
        self.assertEqual(edge.FACE_SKIN, .6)

    def test_magnets_slide_all_the_way_out_without_releasing_anything(self):
        for side in (-1, 1):
            for distance in (0, .2, .5, 1, 3, 8, 15, 30):
                magnet = mesh_solid(Pos(0, side*distance, 0)*edge.magnets(side)[0])
                self.assertLess(abs((magnet ^ self.body_mesh).volume()), 1e-5)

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
        # The former spring and release openings below the pocket are solid.
        band = Pos(edge.CHANNEL_FLOOR_X-6, -clip.WIDTH/2, edge.BACKING)*Box(
            6, clip.WIDTH, edge.CHANNEL_DEPTH, align=(Align.MIN, Align.MIN, Align.MIN))
        self.assertAlmostEqual(common(self.body, band), band.volume, places=5)

    def test_wallet_entries_are_symmetric_without_a_lower_tool_groove(self):
        guides = edge.access_cavities(29.49, edge.PLATE_THICKNESS)
        reflected = Pos(2*edge.MAGNET_ROW, 0, 0)*Rot(0, 0, 180)*guides
        self.assertAlmostEqual(common(guides, reflected), guides.volume, places=5)
        self.assertEqual(len(guides.solids()), 2)

    def test_wide_spine_and_short_insertion_path_are_preserved(self):
        self.assertEqual(edge.CENTER_SPINE_WIDTH, 12.8)
        self.assertAlmostEqual(edge.CHANNEL_END-edge.ENTRY_Y, 12.1, places=6)
        for side in (-1, 1):
            magnet = edge.magnets(side)[0].bounding_box()
            recess = clip.WIDTH/2-(abs(magnet.min.Y) if side == -1 else magnet.max.Y)
            self.assertAlmostEqual(recess, 2.0, places=6)
            self.assertGreater(recess, clip.FINGER_RECESS_REACH)

    def test_optional_fit_geometry_prints_upright_as_one_manifold_part(self):
        for wall in (2.2, 2.4, 3.4):
            sample, _ = edge.make_fit_test(back_wall=wall)
            self.assertTrue(sample.is_valid)
            self.assertEqual(len(sample.solids()), 1)
            self.assertAlmostEqual(sample.bounding_box().min.Z, 0, places=5)
            self.assertAlmostEqual(sample.bounding_box().size.Z, edge.FIT_HEIGHT-edge.FIT_BOTTOM_X, places=5)
            mesh = Mesher()
            mesh.add_shape(sample, linear_deflection=.01)
            self.assertTrue(mesh.meshes[0].IsManifoldAndOriented())


class ThinClipStructureTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.hinged = clip.make_clip(90, -90, magnet_pockets=False,
                                    thickness=2.2, upright_closing=True)
        cls.mixed = mixed.make_clip(magnet_pockets=False, thickness=2.2,
                                    anchor_core_thickness=1.0, anchor_skin=.6)

    def test_thin_hinge_keeps_bearing_walls_and_captive_motion(self):
        self.assertAlmostEqual(clip.second_hinge_radius(2.2)-clip.SECOND_BORE_D/2, .6, places=6)
        root, closing, fixed = self.hinged
        for shape in self.hinged:
            self.assertTrue(shape.is_valid)
            self.assertEqual(len(shape.solids()), 1)
            self.assertAlmostEqual(shape.bounding_box().min.Z, 0, places=5)
            mesher = Mesher()
            mesher.add_shape(shape, linear_deflection=.01)
            self.assertTrue(mesher.meshes[0].IsManifoldAndOriented())
        for angle in (0, -15, -30, -45, -60, -75, -85, -90):
            primary = clip.main_hinge_location(angle, 2.2)
            moved = (primary*root, primary*clip.bottom_hinge_location(-angle, 2.2)*closing, fixed)
            for a, b in combinations(moved, 2):
                self.assertLess(common(a, b), 1e-6)
        for sign in (-1, 1):
            self.assertGreater(common(root, Pos(0, sign*.5, 0)*closing), .01)

    def test_thin_tpu_keys_retain_both_skins_and_rigid_bridges(self):
        parts = self.mixed
        for shape in (parts.fixed, parts.moving, parts.tpu):
            self.assertTrue(shape.is_valid)
            self.assertEqual(len(shape.solids()), 1)
        for a, b in combinations((parts.fixed, parts.moving, parts.tpu), 2):
            self.assertLess(common(a, b), 1e-6)
        z = mixed.ANCHOR_TOP-mixed.ANCHOR_WINDOW_TOP_WALL-mixed.ANCHOR_WINDOW_SIZE/2
        for rigid, centre in ((parts.fixed, -1.1), (parts.moving, mixed.PRINT_GAP+1.1)):
            for x in mixed.ANCHOR_CENTRES:
                for offset in (-.8, .8):
                    skin = Pos(x, centre+offset, 11.6)*Box(1, .58, .4)
                    self.assertAlmostEqual(common(rigid, skin), skin.volume, places=6)
                bridge = Pos(x, centre, z)*Box(.6, 2, .6)
                self.assertAlmostEqual(common(rigid, bridge), bridge.volume, places=6)
                self.assertLess(common(parts.tpu, bridge), 1e-6)
            keys = mixed.make_anchor_keys(centre, core_thickness=1.0)
            for sign in (-1, 1):
                self.assertGreater(common(rigid, Pos(0, sign*.3, 0)*keys), .1)


class EdgeWalletTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.builds = [wallet.make_wallet(wallet.WalletParameters(
            card_count=n, tracker_slot=True, back_wall=wall, magnet_loading='edge'), style)
            for n, wall, style in ((3, 2.4, 'hinged'), (9, 2.2, 'mixed'))]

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
                skin = mount*Pos(edge.MAGNET_ROW, 0, edge.PLATE_THICKNESS-edge.FACE_SKIN/2)*Box(
                    20, 23, edge.FACE_SKIN)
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
            self.assertEqual(params.clip_plate_thickness, 2.2)
            self.assertEqual(output.name, '6_cards_mixed_edge_20x10')
        for args in (['--magnet-loading', 'edge'],
                     ['--clip', 'mixed', '--magnet-loading', 'edge', '--view-state', 'trays']):
            with self.assertRaises(SystemExit):
                wallet.main(args)

    def test_magnets_slide_through_recessed_wallet_guides_without_a_latch(self):
        for build in self.builds:
            moving = build.extras[1 if build.clip_style == 'hinged' else 0]
            for mount, body in zip(build.magnet_mounts, (build.case, moving)):
                frame = mesh_solid(mount.inverse()*body)
                for side in (-1, 1):
                    for distance in (0, .5, 1, 3, 8, 15, 30):
                        magnet = mesh_solid(Pos(0, side*distance, 0)*edge.magnets(side)[0])
                        self.assertLess(abs((frame ^ magnet).volume()), 1e-5)

    def test_hinged_wallet_closes_without_thinning_the_card_backing(self):
        build = next(b for b in self.builds if b.clip_style == 'hinged')
        t = build.parameters.clip_plate_thickness
        root, closing = build.extras
        mount = build.magnet_mounts[1]*clip.bottom_hinge_location(-90, t).inverse()
        for angle in (0, -30, -60, -85, -90):
            primary = mount*clip.main_hinge_location(angle, t)*mount.inverse()
            secondary = mount*clip.bottom_hinge_location(-angle, t)*mount.inverse()
            self.assertLess(common(build.case, primary*root), 1e-6)
            self.assertLess(common(build.case, primary*secondary*closing), 1e-6)
        backing = Pos(0, build.parameters.rear_wall_inner_y+.3,
                      t+clip.SECOND_PIVOT_X)*Box(clip.WIDTH-1, .6, 3)
        self.assertAlmostEqual(common(build.case, backing), backing.volume, places=5)


if __name__ == '__main__':
    unittest.main()
