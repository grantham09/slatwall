"""Magnet fit, outside-edge loading, positive latches and card isolation."""
from itertools import combinations, product
import unittest
from pathlib import Path
from unittest.mock import patch
from contextlib import redirect_stdout
from io import StringIO

from build123d import Align, Box, Compound, GeomType, Mesher, Plane, Pos, Rot

import magnetic_money_clip as clip
import parametric_wallet as wallet
import side_loading_magnets as load


def common_volume(a, b):
    common = a & b
    if isinstance(common, list):
        return sum(abs(shape.volume) for shape in common)
    return abs(common.volume if common else 0)


class CarrierTests(unittest.TestCase):
    def test_fit_sample_uses_the_same_loading_path_and_prints_on_the_bed(self):
        body, *inserts = load.make_fit_test()
        self.assertEqual(len(inserts), 4)
        for shape in (body, *inserts):
            self.assertTrue(shape.is_valid)
            self.assertEqual(len(shape.solids()), 1)
            self.assertAlmostEqual(shape.bounding_box().min.Z, 0, places=5)
            mesh = Mesher()
            mesh.add_shape(shape, linear_deflection=.01)
            self.assertTrue(mesh.meshes[0].IsManifoldAndOriented())
        rotation = Rot(0, 0, -90)*Rot(0, -90, 0)
        for row, side in product(load.FIT_TEST_ROWS, (-1, 1)):
            frame = load.make_carrier(tooth=False, side=side)
            for distance in (0, .5, 10, 30, 60.98):
                self.assertLess(common_volume(body, rotation*Pos(row, side*distance, load.INSTALL_Z)*frame), 1e-6)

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
        for half, side in product((clip.WIDTH/2, wallet.WalletParameters().outer_width/2), (-1, 1)):
            carrier = Pos(0, 0, load.INSTALL_Z)*load.make_carrier(half, side=side)
            with self.subTest(half_width=half, side=side):
                self.assertTrue(carrier.is_valid)
                self.assertEqual(len(carrier.solids()), 1)
                self.assertAlmostEqual(carrier.bounding_box().min.Z, load.INSTALL_Z, places=6)
                for magnet in load.magnets(0, side):
                    self.assertLess(common_volume(carrier, magnet), 1e-6)
                    self.assertGreater(common_volume(carrier, Pos(0, 0, .2)*magnet), .005)
                    self.assertGreater(common_volume(carrier, Pos(0, 0, -.2)*magnet), .01)
                frame_band = Pos(0, -side*load.LEFT_MAGNET_Y[0], load.INSTALL_Z+1.3)*Box(13, 8, 2.8)
                self.assertAlmostEqual((carrier & frame_band).bounding_box().size.Z, 2.6, places=5)
                for left_y in load.LEFT_MAGNET_Y:
                    y = -side*left_y
                    for sign in (-1, 1):
                        # Actual material overlaps the magnet edge at the
                        # centre of its 0.2 mm retaining layer.
                        ledge = Pos(-side*sign*1.8, y+sign*2.46, load.INSTALL_Z+2.5)*Box(.02, .02, .02)
                        self.assertAlmostEqual(common_volume(carrier, ledge), ledge.volume, places=7)
                mesh = Mesher()
                mesh.add_shape(carrier, linear_deflection=.01)
                self.assertTrue(mesh.meshes[0].IsManifoldAndOriented())

    def test_channels_keep_the_continuous_backing_and_thin_front_skin(self):
        # The upright money face must survive as two nominal 0.4 mm lines.
        self.assertGreaterEqual(load.FACE_SKIN, .8)
        plate = Pos(27, 0, load.PLATE_THICKNESS/2)*Box(20, clip.WIDTH, load.PLATE_THICKNESS)
        plate -= load.plate_cavities()
        for y in load.MAGNET_Y:
            x = 27
            for start, thickness in ((0, load.BACKING), (load.PLATE_THICKNESS-load.FACE_SKIN, load.FACE_SKIN)):
                skin = Pos(x, y, start)*Box(9.8, 4.8, thickness,
                                           align=(Align.CENTER, Align.CENTER, Align.MIN))
                self.assertAlmostEqual(common_volume(plate, skin), skin.volume, places=6)
        spine = Pos(27, 0, .01)*Box(18, load.CENTER_SPINE_WIDTH-.02, load.PLATE_THICKNESS-.02,
                                    align=(Align.CENTER, Align.CENTER, Align.MIN))
        self.assertAlmostEqual(common_volume(plate, spine), spine.volume, places=5)
        for side in (-1, 1):
            backing = Pos(35, side*18, 0)*Box(.5, .2, load.BACKING,
                align=(Align.CENTER, Align.CENTER, Align.MIN))
            self.assertAlmostEqual(common_volume(plate, backing), backing.volume, places=6)

    def test_back_edge_and_middle_crossbars_have_no_extra_slots(self):
        for side in (-1, 1):
            carrier = load.make_carrier(side=side)
            probes = [Pos(0, y, 1.3)*Box(5, .08, 2.4) for y in (-1.65, -9.9, -8.7)]
            probes.extend((Pos(2.8, -2.0, 1.3)*Box(.1, .2, 2.4),
                           Pos(2.8, -10.5, 1.3)*Box(.1, .2, 2.4),
                           Pos(-2.8, -8.3, 1.3)*Box(.1, .2, 2.4)))
            for probe in probes:
                self.assertAlmostEqual(common_volume(carrier, load.handed(probe, side)), probe.volume, places=6)

    def test_longer_tabs_capture_the_magnets_with_less_play(self):
        for side in (-1, 1):
            carrier = load.make_carrier(side=side)
            installed = Pos(0, 0, load.INSTALL_Z)*carrier
            for y in load.LEFT_MAGNET_Y:
                for sign in (-1, 1):
                    # A 3.1 mm strip lies inside each 3.2 mm printed ledge,
                    # farther into the opening than the old retaining tips.
                    strip = load.handed(Pos(sign, y+sign*2.4, 2.5)*Box(3.1, .02, .02), side)
                    self.assertAlmostEqual(common_volume(carrier, strip), strip.volume, places=7)
            for magnet in load.magnets(0, side):
                self.assertLess(common_volume(installed, magnet), 1e-6)
                # 0.1 mm total seat clearance replaces the former 0.2 mm.
                for z in (-.08, .08):
                    self.assertGreater(common_volume(installed, Pos(0, 0, z)*magnet), .001)

    def test_front_rail_edges_are_straight_and_divider_gap_is_closed(self):
        for side in (-1, 1):
            carrier = load.make_carrier(side=side)
            fixed = load.LATCH_INNER_X+load.RELEASE_PADDLE_GAP
            for y in (load.TAIL_END+.3, load.TAIL_END+.9, load.TAIL_END+1.5):
                for x in (load.LATCH_OUTER_X+.05, load.LATCH_INNER_X-.05, fixed+.05):
                    material = load.handed(Pos(x, y, 1.3)*Box(.04, .1, 2.4), side)
                    self.assertAlmostEqual(common_volume(carrier, material), material.volume, places=7)
                for x in (load.LATCH_OUTER_X-.05, load.LATCH_INNER_X+.05, fixed-.05):
                    air = load.handed(Pos(x, y, 1.3)*Box(.02, .1, 2.4), side)
                    self.assertLess(common_volume(carrier, air), 1e-8)
            # These were inside the old slot extending into the divider.
            for y in (-10.6, -10.0, -9.3):
                filled = load.handed(Pos(-5.1, y, 1.3)*Box(.2, .2, 2.4), side)
                self.assertAlmostEqual(common_volume(carrier, filled), filled.volume, places=6)
            # The arm and frame share one outside line across the root;
            # no curved shoulder or tapered pad projects from that line.
            for y in (load.LATCH_ROOT_Y-.3, load.LATCH_ROOT_Y+.1,
                      load.LATCH_ROOT_Y+.4, load.LATCH_ROOT_Y+.8):
                material = load.handed(Pos(load.LATCH_OUTER_X+.04, y, 1.3)*Box(.04, .06, 2.4), side)
                air = load.handed(Pos(load.LATCH_OUTER_X-.04, y, 1.3)*Box(.04, .06, 2.4), side)
                self.assertAlmostEqual(common_volume(carrier, material), material.volume, places=7)
                self.assertLess(common_volume(carrier, air), 1e-8)
            # The lower magnet stop sits inward of this face rather than
            # making a small foot at the end of the straight cap edge.
            edge = load.handed(Pos(fixed+.1, -15.85, .1)*Box(.04, .1, .1), side)
            self.assertLess(common_volume(carrier, edge), 1e-8)

    def test_upper_catches_grow_at_45_degrees_without_flat_overhangs(self):
        for half, side in product((18.5, 29.49), (-1, 1)):
            carrier = load.make_carrier(half, side=side)
            for y, sign in product(load.LEFT_MAGNET_Y, (-1, 1)):
                for z in (2.32, 2.36, 2.4, 2.44, 2.48, 2.52):
                    # A 45-degree underside moves inward by exactly the
                    # layer rise, through the intended magnet contact edge.
                    edge = clip.MAGNET_WIDTH/2+load.CATCH_UNDERSIDE-z
                    plastic = load.handed(Pos(sign*1.8, y+sign*(edge+.025), z)*Box(.05, .01, .01), side)
                    air = load.handed(Pos(sign*1.8, y+sign*(edge-.025), z)*Box(.05, .01, .01), side)
                    self.assertAlmostEqual(common_volume(carrier, plastic), plastic.volume, places=7)
                    self.assertLess(common_volume(carrier, air), 1e-8)
                for x in (-4.2, 4.2):
                    stop = load.handed(Pos(x, y+sign*2.55, .1)*Box(.1, .1, .1), side)
                    self.assertAlmostEqual(common_volume(carrier, stop), stop.volume, places=7)

    def test_caps_cover_the_loading_aperture_except_the_release_corner(self):
        for half_width, open_back in ((18.5, False), (29.49, True)):
            height = load.CHANNEL_DEPTH
            h = load.CHANNEL_HALF_HEIGHT
            profile = [(-h, 0), (h, 0), (h+height/2, height/2), (h, height), (-h, height)]
            for side in (-1, 1):
                insert = load.make_carrier(half_width, side=side, open_back=open_back)
                # The main cap still covers the peaked entrance. Its
                # negative-X corner is now the independently moving latch.
                opening = load.handed(load.depth_prism(profile, -clip.WIDTH/2+.4, -clip.WIDTH/2+.5), side)
                fixed_cap = Pos(load.LATCH_INNER_X+load.RELEASE_PADDLE_GAP,
                                -30, -.1)*Box(20, 60, 4, align=(Align.MIN, Align.MIN, Align.MIN))
                covered = opening & fixed_cap
                self.assertAlmostEqual(common_volume(insert, covered), covered.volume, places=5)

    def test_open_wallet_guides_are_symmetric_smooth_and_self_supporting(self):
        for wall in (2.2, 2.4, 3.0):
            guide = load.access_cavities(29.49, wall, rows=(0,))
            for plane in (Plane.XZ, Plane.YZ):
                self.assertAlmostEqual(common_volume(guide, guide.mirror(plane)), guide.volume, places=5)
            curves = [e for e in guide.edges() if e.geom_type == GeomType.BEZIER]
            self.assertGreaterEqual(len(curves), 4)
            for curve in curves:
                for t in (0, .1, .2, .3, .4, .5, .6, .7, .8, .9, 1):
                    tangent = curve.tangent_at(t)
                    self.assertLessEqual(abs(tangent.Z), abs(tangent.X)+1e-6)
                self.assertAlmostEqual(curve.tangent_at(0).Z, 0, places=6)
                self.assertAlmostEqual(curve.tangent_at(1).Z, 0, places=6)

    def test_wallet_exit_rounds_stay_outside_the_money_clip(self):
        half = 29.49
        for wall in (2.2, 2.4, 3.0):
            before = Pos(load.FIT_TEST_HEIGHT/2, 0, wall/2)*Box(
                load.FIT_TEST_HEIGHT, 2*half, wall)
            before -= load.access_cavities(half, wall, rows=load.FIT_TEST_ROWS)
            rounded = load.round_wallet_access_edges(before, half, wall, rows=load.FIT_TEST_ROWS)
            self.assertTrue(rounded.is_valid)
            self.assertEqual(len(rounded.solids()), 1)
            removed = Compound(before-rounded)
            self.assertGreater(removed.volume, 1)
            self.assertAlmostEqual(common_volume(before, rounded), rounded.volume, delta=.001)
            # All changes fit in the outer 0.6 mm strips. The recessed
            # plate and its seats are more than 10 mm farther inboard.
            interior = Pos(load.FIT_TEST_HEIGHT/2, 0, wall/2)*Box(
                load.FIT_TEST_HEIGHT+2, 2*(half-.6001), wall+2)
            self.assertLess(common_volume(removed, interior), 1e-6)
            self.assertAlmostEqual(load.round_wallet_access_edges(
                before, half, wall, 0, rows=load.FIT_TEST_ROWS).volume, before.volume, places=6)
            for row, side in product(load.FIT_TEST_ROWS, (-1, 1)):
                corner = Pos(row, side*(half-.05), load.BACKING-.05)*Box(.04, .04, .04)
                self.assertAlmostEqual(common_volume(before, corner), corner.volume, places=7)
                self.assertLess(common_volume(rounded, corner), 1e-8)

    def test_every_row_latches_independently_and_keeps_the_edge_rib_solid(self):
        plate = Pos(38, 0, 0)*Box(44, clip.WIDTH, load.PLATE_THICKNESS,
            align=(Align.CENTER, Align.CENTER, Align.MIN))
        plate -= load.plate_cavities()
        rib = Pos(38, 0, load.PLATE_THICKNESS/2)*Box(2, clip.WIDTH-.2, load.PLATE_THICKNESS-.02)
        self.assertAlmostEqual(common_volume(plate, rib), rib.volume, places=5)
        for row, side in product(clip.MAGNET_ROWS, (-1, 1)):
            tray = Pos(row, 0, load.INSTALL_Z)*load.make_carrier(side=side)
            self.assertLess(common_volume(plate, tray), 1e-6)
            self.assertGreater(common_volume(plate, Pos(0, side*.5, 0)*tray), .01)
            self.assertGreater(common_volume(tray, load.release_opening(row, side)), .01)

    def test_recessed_insert_closes_the_peaked_plate_entrance(self):
        # Check the inner plate mouth separately from the sloping wallet rim.
        # In particular the upper roof and apex must contain solid plastic.
        h, depth = load.CHANNEL_HALF_HEIGHT-.15, load.CHANNEL_DEPTH
        opening = load.depth_prism([(-h, 0), (h, 0), (h+depth/2, depth/2),
                                    (h, depth), (-h, depth)],
                                   -clip.WIDTH/2+.4, -clip.WIDTH/2+.7)
        widths = (wallet.WalletParameters().outer_width,
                  wallet.WalletParameters(side_wall=3).outer_width)
        for half, wall, side in product((w/2 for w in widths), (2.2, 2.4, 3.0), (-1, 1)):
            with self.subTest(half_width=half, back_wall=wall, side=side):
                insert = load.make_carrier(half, wall, side=side, open_back=True)
                cap = Pos(load.LATCH_INNER_X+load.RELEASE_PADDLE_GAP,
                          -30, -.1)*Box(20, 60, 4, align=(Align.MIN, Align.MIN, Align.MIN))
                covered = load.handed(opening & cap, side)
                self.assertAlmostEqual(common_volume(insert, covered), covered.volume, places=5)

    def test_each_tray_has_spring_reliefs_and_stops_at_the_clip_edge(self):
        for row, side in product(clip.MAGNET_ROWS, (-1, 1)):
            insert = Pos(row, 0, 0)*load.make_carrier(side=side)
            slit = load.handed(Pos(row-load.CARRIER_HEIGHT/2+load.LATCH_BEAM+.2,
                                   load.LATCH_START+1.2, 1.3)*Box(.08, .2, 2.4), side)
            cross = load.handed(Pos(row-load.CARRIER_HEIGHT/2+load.LATCH_BEAM+.25,
                                    load.TAIL_END+.4, 1.3)*Box(.1, .1, 2.4), side)
            for relief in (slit, cross):
                self.assertLess(common_volume(insert, relief), 1e-8)
            outside = load.handed(Pos(38, -clip.WIDTH/2-5, 1.6)*Box(40, 9.8, 3.2), side)
            self.assertLess(common_volume(insert, outside), 1e-6)
            link = load.handed(Pos(38, load.TAIL_END+.4, 1.4)*Box(2, .4, 2.8), side)
            self.assertLess(common_volume(insert, link), 1e-6)

    def test_buried_latch_has_clearance_from_the_seated_magnets(self):
        half = load.CARRIER_HEIGHT/2
        low = -half-load.LATCH_REACH-.1
        high = load.LATCH_INNER_X
        region = Pos(low, load.TAIL_END-.1, -.1)*Box(
            high-low, load.LATCH_ROOT_Y-load.TAIL_END+.1,
            load.CARRIER_THICKNESS+.2, align=(Align.MIN, Align.MIN, Align.MIN))
        for width, side in product((18.5, 29.49), (-1, 1)):
            carrier = load.make_carrier(width, side=side, open_back=width > 18.5)
            arm = carrier & load.handed(region, side)
            installed = Pos(0, 0, load.INSTALL_Z)*arm
            port = load.release_opening(0, side)
            self.assertGreater(common_volume(port, Pos(0, 0, load.INSTALL_Z)*arm), .01)
            for magnet in load.magnets(0, side):
                # Complete bent-arm travel is checked in the removable-tray
                # tests; a rigid translation is not its release motion.
                self.assertLess(common_volume(installed, magnet), 1e-6)
                self.assertGreaterEqual(installed.distance_to(magnet), .3)
                self.assertLess(common_volume(port, magnet), 1e-6)


class ThickerClipTests(unittest.TestCase):
    def test_side_loading_hinged_jaws_keep_both_joints_clear(self):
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
                self.assertEqual(len(build.parts), 12)
                self.assertEqual(len(build.carriers), 8)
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
            for plate, side, row in product(range(2), (-1, 1), clip.MAGNET_ROWS):
                mount = build.magnet_mounts[plate]
                half = (p.outer_width/2, clip.WIDTH/2)[plate]
                body = (build.case, moving_body)[plate]
                frame = load.make_carrier(tooth=False, side=side)
                latched = load.make_carrier(side=side)
                with self.subTest(cards=p.card_count, plate=plate, side=side, row=row):
                    for distance in (0, .5, 2, 12, 2*half+2):
                        position = mount*Pos(row, side*distance, load.INSTALL_Z)
                        self.assertLess(common_volume(body, position*frame), 1e-6)
                        for magnet in load.magnets(row, side):
                            self.assertLess(common_volume(body, mount*Pos(0, side*distance, 0)*magnet), 1e-6)
                    self.assertGreater(common_volume(body, mount*Pos(row, side, load.INSTALL_Z)*latched), .01)
                    self.assertLess(common_volume(body, mount*Pos(row, 0, load.INSTALL_Z)*latched), 1e-6)
                    self.assertGreater(common_volume(body, mount*Pos(row, -side*.5, load.INSTALL_Z)*frame), .1)

    def test_open_guides_leave_the_backing_and_card_chambers_sealed(self):
        for build in self.builds:
            p = build.parameters
            fixed = build.magnet_mounts[0]
            for (row, side), carrier in zip(product(clip.MAGNET_ROWS, (-1, 1)), build.installed_carriers[:4]):
                guide = fixed*Pos(row, side*(p.outer_width/2-5), (load.BACKING+p.back_wall)/2)*Box(
                    10, 6, p.back_wall-load.BACKING-.2)
                self.assertLess(common_volume(build.case, guide), 1e-6)
                self.assertLess(common_volume(carrier, guide), 1e-6)
                # Leave the outer round outside the full-thickness band;
                # the card and magnet areas retain the complete backing.
                backing = fixed*Pos(row, 0, 0)*Box(10, p.outer_width-2, load.BACKING,
                                                       align=(Align.CENTER, Align.CENTER, Align.MIN))
                self.assertAlmostEqual(common_volume(build.case, backing), backing.volume, places=5)
                for y in (load.LATCH_START+.8, load.LATCH_START+8):
                    skin = fixed*load.handed(Pos(row-load.CARRIER_HEIGHT/2+load.LATCH_BEAM+.2,
                                                 y, load.PLATE_THICKNESS-.2)*Box(.08, .2, .2), side)
                    self.assertAlmostEqual(common_volume(build.case, skin), skin.volume, places=6)
            moving = build.extras[1 if build.clip_style == 'hinged' else 0]
            for mount, body in zip(build.magnet_mounts, (build.case, moving)):
                spine = mount*Pos(38, 0, .01)*Box(34, load.CENTER_SPINE_WIDTH-.02, load.PLATE_THICKNESS-.02,
                                                  align=(Align.CENTER, Align.CENTER, Align.MIN))
                self.assertAlmostEqual(common_volume(body, spine), spine.volume, places=5)
                rib = mount*Pos(38, 0, .01)*Box(6, clip.WIDTH-4, load.PLATE_THICKNESS-.02,
                                                align=(Align.CENTER, Align.CENTER, Align.MIN))
                self.assertAlmostEqual(common_volume(body, rib), rib.volume, places=5)
            cards = wallet.make_cards(p)
            if p.tracker_slot:
                cards.append(wallet.make_tracker_card(p))
            for card in cards:
                self.assertLess(common_volume(build.case, card), 1e-6)
            for angle in (0, p.travel_degrees/2, p.travel_degrees):
                self.assertLess(common_volume(build.case, wallet.lift_location(p, angle)*build.lifter), 1e-6)


if __name__ == '__main__':
    unittest.main()
