"""Optional fixed tracker pocket, lifter isolation, clip mounts and exports."""
from contextlib import redirect_stdout
from dataclasses import replace
from io import StringIO
from itertools import combinations
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch
import xml.etree.ElementTree as ET
from zipfile import ZipFile

from build123d import Align, Box, GeomType, Mesher, Pos, RectangleRounded
import trimesh

import parametric_wallet as wallet
from cad_checks import retaining_heads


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
                       {'tracker_divider': .4}, {'axial_clearance': 0},
                       {'tracker_rail_width': .4}, {'tracker_divider_clearance': .2},
                       {'tracker_height': float('nan')}, {'tracker_height': 120}):
            with self.subTest(kwargs=kwargs), self.assertRaises(ValueError):
                wallet.WalletParameters(tracker_slot=True, **kwargs)

    def test_cli_selects_tracker_thickness_and_separate_output_directory(self):
        with patch.object(wallet, 'export_design', return_value=(None, {})) as export, \
             redirect_stdout(StringIO()):
            wallet.main(['--cards', '4', '--clip', 'mixed', '--tracker-slot',
                         '--tracker-thickness', '3.2', '--tracker-height', '85.0'])
        p, style, output = export.call_args.args
        self.assertTrue(p.tracker_slot)
        self.assertEqual(p.tracker_thickness, 3.2)
        self.assertEqual(p.tracker_height, 85.0)
        self.assertEqual(p.card_count, 4)
        self.assertEqual(style, 'mixed')
        self.assertEqual(output, Path('output/parametric_wallet/4_cards_mixed_tracker'))

    def test_divider_levels_follow_mechanism_travel_and_latch_position(self):
        base = wallet.WalletParameters(tracker_slot=True)
        shorter_travel = replace(base, travel_degrees=30)
        longer_relief = replace(base, catch_length=28)
        self.assertLess(shorter_travel.tracker_divider_top_z, base.tracker_divider_top_z)
        self.assertLess(longer_relief.tracker_rail_top_z, base.tracker_rail_top_z)
        self.assertEqual(longer_relief.tracker_divider_top_z, base.tracker_divider_top_z)
        # A tall cam reaches its highest point before the travel endpoint.
        for p in (base, shorter_travel, replace(base, card_rest_z=60)):
            cam = wallet.make_lifter(p)
            for step in range(12):
                moved = wallet.lift_location(p, p.travel_degrees*step/11)*cam
                self.assertLessEqual(moved.bounding_box().max.Z+p.tracker_divider_clearance,
                                     p.tracker_divider_top_z+1e-5)


class TrackerNotchTests(unittest.TestCase):
    def test_upper_shoulders_are_tangent_and_keep_the_scoop_depth(self):
        for radius in (0, 1, 2, 4):
            p = wallet.WalletParameters(tracker_slot=True, tracker_notch_shoulder_radius=radius)
            profile = wallet.tracker_notch_profile(p)
            self.assertTrue(profile.is_valid)
            self.assertAlmostEqual(profile.bounding_box().min.Y, p.height-6, places=6)
            self.assertAlmostEqual(profile.bounding_box().min.X, -profile.bounding_box().max.X, places=6)
            arcs = [edge for edge in profile.edges() if edge.geom_type == GeomType.CIRCLE]
            self.assertEqual(len(arcs), 3 if radius else 1)
            self.assertEqual(sorted(round(edge.radius, 6) for edge in arcs),
                             sorted((radius, radius, 6)) if radius else [6])
            if not radius:
                continue
            joins, top_tangents = 0, 0
            for edge in arcs:
                for t in (0, 1):
                    if abs(edge.position_at(t).Y-p.height) < 1e-6:
                        self.assertAlmostEqual(edge.tangent_at(t).Y, 0, places=6)
                        top_tangents += 1
            for first, second in combinations(arcs, 2):
                for a in (0, 1):
                    for b in (0, 1):
                        if (first.position_at(a)-second.position_at(b)).length < 1e-6:
                            self.assertAlmostEqual(abs(first.tangent_at(a).dot(second.tangent_at(b))),
                                                   1, places=6)
                            joins += 1
            self.assertEqual(joins, 2)
            self.assertEqual(top_tangents, 2)
        for radius in (-.1, 6.1, float('nan'), float('inf')):
            with self.assertRaises(ValueError):
                wallet.WalletParameters(tracker_slot=True, tracker_notch_shoulder_radius=radius)

    def test_half_moon_passes_through_full_height_walls_at_each_capacity(self):
        for count in range(3, 10):
            p = wallet.WalletParameters(card_count=count, tracker_slot=True, top_catches=False)
            case = wallet.make_case(p)
            self.assertTrue(case.is_valid)
            self.assertEqual(len(case.solids()), 1)
            walls = ((0, p.front_wall), (p.rear_wall_inner_y, p.back_wall))
            for start, thickness in walls:
                with self.subTest(cards=count, wall_start=start):
                    middle = start+thickness/2
                    opening = Pos(0, middle, p.height-2.5)*Box(2, thickness-.1, 1)
                    self.assertLess(abs(common_volume(case, opening)), 1e-6)
                    # The old sharp shoulder material is now relieved on
                    # both walls; the lower R6 scoop remains unchanged.
                    for x in (-6.4, 6.4):
                        shoulder = Pos(x, middle, p.height-.15)*Box(.05, thickness-.1, .05)
                        self.assertLess(abs(common_volume(case, shoulder)), 1e-6)
                    for x, z in ((0, p.height-7), (8, p.height-2.5), (-8, p.height-2.5)):
                        solid = Pos(x, middle, z)*Box(.4, thickness-.1, .4)
                        self.assertAlmostEqual(common_volume(case, solid), solid.volume, places=6)
            mesh = Mesher()
            mesh.add_shape(case, linear_deflection=.01)
            self.assertTrue(mesh.meshes[0].IsManifoldAndOriented())


class TrackerSeatingTests(unittest.TestCase):
    def test_measured_tracker_heights_share_the_lowered_card_top(self):
        for count in (3, 6, 9):
            for height in (None, 85.0, 86.0):
                p = wallet.WalletParameters(card_count=count, tracker_slot=True,
                                            tracker_height=height, top_catches=False)
                case = wallet.make_case(p)
                tracker = wallet.make_tracker_card(p)
                with self.subTest(cards=count, tracker_height=height):
                    for card in wallet.make_cards(p, 0):
                        self.assertAlmostEqual(tracker.bounding_box().max.Z, card.bounding_box().max.Z, places=6)
                    self.assertLess(abs(common_volume(case, tracker)), 1e-6)
                    floor = Pos(0, (p.tracker_front_y+p.tracker_back_y)/2,
                                p.tracker_seat_z-.2)*Box(20, p.tracker_thickness, .2)
                    self.assertAlmostEqual(common_volume(case, floor), floor.volume, places=6)


class TrackerDividerTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.builds = [wallet.make_wallet(wallet.WalletParameters(card_count=n, tracker_slot=True), style)
                      for n, style in ((3, 'none'), (6, 'hinged'), (9, 'mixed'))]

    def test_low_wall_covers_the_actual_lifter_through_full_travel(self):
        for build in self.builds:
            p = build.parameters
            with self.subTest(cards=p.card_count, clip=build.clip_style):
                for fraction in (0, .25, .5, .75, 1):
                    moved = wallet.lift_location(p, fraction*p.travel_degrees)*build.lifter
                    self.assertLessEqual(moved.bounding_box().max.Z+p.tracker_divider_clearance,
                                         p.tracker_divider_top_z+1e-5)
                    self.assertLess(abs(common_volume(build.case, moved)), 1e-6)

    def test_solid_shield_open_centre_and_rails_stopping_below_latches(self):
        for build in self.builds:
            p, case = build.parameters, build.case
            middle = (p.back_inner_y+p.tracker_front_y)/2
            with self.subTest(cards=p.card_count, clip=build.clip_style):
                bottom, top = p.card_rest_z+.4, p.tracker_divider_top_z-.4
                shield = Pos(0, middle, (bottom+top)/2)*Box(
                    p.inner_width-.4, p.tracker_divider-.4, top-bottom)
                self.assertAlmostEqual(common_volume(case, shield), shield.volume, places=5)
                bottom, top = p.tracker_divider_top_z+min(2, p.tracker_rail_width)+.4, p.height-.1
                opening = Pos(0, middle, (bottom+top)/2)*Box(
                    p.inner_width-2*p.tracker_rail_width-.4, p.tracker_divider-.4, top-bottom)
                self.assertLess(abs(common_volume(case, opening)), 1e-6)
                for sign in (-1, 1):
                    x = sign*(p.inner_width/2-p.tracker_rail_width/2)
                    bottom = p.tracker_divider_top_z+2.4
                    top = p.tracker_rail_top_z-p.tracker_rail_cap_radius-.4
                    rail = Pos(x, middle, (bottom+top)/2)*Box(
                        p.tracker_rail_width-.4, p.tracker_divider-.4, top-bottom)
                    self.assertAlmostEqual(common_volume(case, rail), rail.volume, places=5)
                    # The inner top corner is removed, leaving a curved lead-in.
                    inner = p.inner_width/2-p.tracker_rail_width
                    corner = Pos(sign*(inner+.2), middle, p.tracker_rail_top_z-.2)*Box(.1, .2, .1)
                    self.assertLess(abs(common_volume(case, corner)), 1e-6)
                    rounded = Pos(sign*(inner+.75*p.tracker_rail_cap_radius), middle,
                                  p.tracker_rail_top_z-.5*p.tracker_rail_cap_radius)*Box(.1, .2, .1)
                    self.assertAlmostEqual(common_volume(case, rounded), rounded.volume, places=6)
                    for z in (p.tracker_rail_top_z+.4, p.catch_base_z+6):
                        air = Pos(x, middle, z)*Box(p.tracker_rail_width-.4, p.tracker_divider-.4, .2)
                        self.assertLess(abs(common_volume(case, air)), 1e-6)
                    # Probe inside the rounded retaining nose, above its
                    # tangent lower return, across both card pockets.
                    nose = Pos(sign*(p.inner_width/2-p.catch_projection+.25),
                               middle, p.height-1.2)*Box(.1, .2, .1)
                    self.assertAlmostEqual(common_volume(case, nose), nose.volume, places=6)

    def test_tracker_floor_fit_and_print_mesh_survive_the_open_divider(self):
        for build in self.builds:
            p = build.parameters
            with self.subTest(cards=p.card_count, clip=build.clip_style):
                self.assertTrue(build.case.is_valid)
                self.assertEqual(len(build.case.solids()), 1)
                tracker = wallet.make_tracker_card(p)
                self.assertLess(abs(common_volume(build.case, tracker)), 1e-6)
                floor = Pos(0, (p.tracker_front_y+p.tracker_back_y)/2,
                            p.tracker_seat_z-.2)*Box(p.card_width, p.tracker_back_y-p.tracker_front_y-.1, .3)
                self.assertAlmostEqual(common_volume(build.case, floor), floor.volume, places=5)
                mesh = Mesher()
                mesh.add_shape(build.case, linear_deflection=.01)
                self.assertTrue(mesh.meshes[0].IsManifoldAndOriented())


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
                self.assertEqual(len(build.parts), 2 if build.clip_style == 'none' else 12)
                tracker = wallet.make_tracker_card(p)
                for shape in build.parts:
                    self.assertLess(abs(common_volume(shape, tracker)), 1e-6)
                middle = (p.tracker_front_y+p.tracker_back_y)/2
                floor = Pos(0, middle, p.tracker_seat_z-.2)*Box(
                    p.card_width, p.tracker_back_y-p.tracker_front_y-.04, .3)
                low, high = p.card_rest_z+.4, p.tracker_divider_top_z-.4
                divider = Pos(0, (p.back_inner_y+p.tracker_front_y)/2, (low+high)/2)*Box(
                    p.card_width, p.tracker_divider-.04, high-low)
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
                    self.assertAlmostEqual(fixed[0].bounding_box().min.Z, p.tracker_seat_z, places=5)

    def test_tracker_has_top_retention_and_manual_removal_access(self):
        build = self.plain[6]
        p = build.parameters
        tracker = wallet.make_tracker_card(p)
        self.assertGreater(common_volume(build.case, Pos(0, 0, 2)*tracker), .1)
        notch = Pos(0, p.rear_wall_inner_y+p.back_wall/2, p.height-2.5)*Box(2, p.back_wall-.2, 1)
        self.assertLess(abs(common_volume(build.case, notch)), 1e-6)
        heads = retaining_heads(build.case, p)
        body = build.case.cut(*heads)
        for sign, head in zip((-1, 1), heads):
            for fraction in (0, .5, 1):
                opened = Pos(sign*p.catch_clearance_travel*fraction, 0, 0)*head
                self.assertLess(abs(common_volume(body, opened)), 1e-6)
            opened = Pos(sign*p.catch_clearance_travel, 0, 0)*head
            for lift in (0, 2, 10, 40, 90):
                self.assertLess(abs(common_volume(opened, Pos(0, 0, lift)*tracker)), 1e-6)

    def test_tracker_has_face_relief_and_continuous_side_guides(self):
        for n in (3, 6, 9):
            build = self.plain[n]
            p = build.parameters
            for sign in (-1, 1):
                with self.subTest(cards=n, side=sign):
                    guide = Pos(sign*(p.inner_width/2+p.catch_guide_thickness/2),
                        (p.tracker_front_y+p.tracker_back_y)/2, p.catch_base_z+8)*Box(
                            p.catch_guide_thickness-.2, p.tracker_back_y-p.tracker_front_y-.4, 10)
                    self.assertAlmostEqual(common_volume(build.case, guide), guide.volume, places=5)
                    mouth = Pos(sign*(p.inner_width/2+.15),
                        (p.tracker_front_y+p.tracker_back_y)/2, p.height-1.4)*Box(
                            .1, p.tracker_back_y-p.tracker_front_y-.4, .3)
                    self.assertAlmostEqual(common_volume(build.case, mouth), mouth.volume, places=6)
                    for y in (p.front_wall/2, p.rear_wall_inner_y+p.back_wall/2):
                        gap = Pos(sign*p.catch_root_end_x, y, p.catch_root_inner_end_z)*Box(.1, .1, .1)
                        self.assertLess(abs(common_volume(build.case, gap)), 1e-6)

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
            self.assertEqual(len(meshes), 4)
            self.assertEqual(sum(o.get('name', '').startswith('TPU') for o in meshes), 1)
            self.assertFalse(any('Inspection only' in o.get('name', '') for o in meshes))
            with ZipFile(output/'magnet_trays.3mf') as archive:
                trays = ET.fromstring(archive.read('3D/3dmodel.model'))
            tray_meshes = [o for o in trays.findall('m:resources/m:object', ns)
                           if o.find('m:mesh', ns) is not None]
            self.assertEqual(len(tray_meshes), 8)
            self.assertTrue(all(o.get('name', '').startswith('PLA') for o in tray_meshes))
            self.assertTrue(trimesh.load_mesh(output/'wallet_pla.stl').is_watertight)
            self.assertTrue(trimesh.load_mesh(output/'wallet_tpu.stl').is_watertight)
            self.assertTrue(report['tracker_slot']['enabled'])
            self.assertFalse(report['tracker_slot']['moves_with_lifter'])
            self.assertAlmostEqual(report['tracker_slot']['added_depth_mm'], 3.18)
            self.assertAlmostEqual(report['money_face_y_mm']-report['rear_wall_inner_y_mm'],
                                   wallet.side_load.PLATE_THICKNESS)


if __name__ == '__main__':
    unittest.main()
