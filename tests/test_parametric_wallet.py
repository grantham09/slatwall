"""Native wallet capacity, card fan, complete lifter travel and both clip mounts."""
from contextlib import redirect_stderr, redirect_stdout
from dataclasses import replace
from io import StringIO
from itertools import combinations
from math import cos, radians, sin
from pathlib import Path
from types import SimpleNamespace
import os
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import Mock, patch
import xml.etree.ElementTree as ET
from zipfile import ZipFile

from build123d import Align, Box, Mesher, Pos, RectangleRounded
import numpy as np
import trimesh

import parametric_wallet as wallet


def volume_common(a, b):
    common = a & b
    if isinstance(common, list):
        return sum(s.volume for s in common)
    return common.volume if common else 0


class NativeWalletTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.plain = {n: wallet.make_wallet(wallet.WalletParameters(card_count=n)) for n in range(3, 10)}
        cls.clips = {(n, style): wallet.make_wallet(wallet.WalletParameters(card_count=n), style)
                     for n in (3, 6, 9) for style in ('hinged', 'mixed')}

    def test_card_count_validation(self):
        for n in (0, 2, 10, 3.5, True):
            with self.assertRaises(ValueError):
                wallet.WalletParameters(card_count=n)

    def test_every_capacity_has_one_case_and_a_captive_bed_supported_lifter(self):
        for n, build in self.plain.items():
            with self.subTest(cards=n):
                p = build.parameters
                self.assertEqual(len(build.parts), 2)
                self.assertAlmostEqual(p.card_back_y-p.card_front_y, n*p.card_thickness)
                for shape in build.parts:
                    self.assertTrue(shape.is_valid)
                    self.assertEqual(len(shape.solids()), 1)
                    self.assertAlmostEqual(shape.bounding_box().min.Z, 0, places=5)
                for a, b in combinations(build.parts, 2):
                    self.assertLess(abs(volume_common(a, b)), 1e-6)
                bed = Pos(0, 0, 0)*Box(150, 150, .05,
                            align=(Align.CENTER, Align.CENTER, Align.MIN))
                self.assertGreater(volume_common(build.lifter, bed), 1)
                self.assertAlmostEqual(build.case.bounding_box().size.Z, p.height, places=5)
                mesher = Mesher()
                mesher.add_shape(build.case, linear_deflection=.01)
                self.assertTrue(mesher.meshes[0].IsManifoldAndOriented())

    def test_every_card_contact_end_is_rounded_and_pivot_wall_is_preserved(self):
        for n, build in self.plain.items():
            with self.subTest(cards=n):
                p = build.parameters
                for i in range(n):
                    # Probe the removed square contact corner in each band,
                    # including the bands hidden behind the foremost finger.
                    y = p.card_front_y+(i+.5)*p.card_thickness
                    corner = Pos(p.toe_x(i)+.5, y, p.card_rest_z-.5)*Box(.2, .2, .2)
                    self.assertLess(abs(volume_common(build.lifter, corner)), 1e-6)
                    bearing = Pos(p.toe_x(i)+p.lifter_end_radius+.2,
                                  y, p.card_rest_z-.2)*Box(.2, .2, .2)
                    self.assertAlmostEqual(volume_common(build.lifter, bearing), bearing.volume, places=5)
                bore = p.pin_diameter/2+p.radial_clearance
                annulus = wallet.y_cylinder(p.pivot_x, p.card_front_y, p.pivot_z,
                    bore+.8, p.card_back_y-p.card_front_y)-wallet.y_cylinder(
                    p.pivot_x, p.card_front_y-.1, p.pivot_z,
                    bore, p.card_back_y-p.card_front_y+.2)
                self.assertAlmostEqual(volume_common(build.lifter, annulus), annulus.volume, places=5)
                mesher = Mesher()
                mesher.add_shape(build.lifter, linear_deflection=.01)
                self.assertTrue(mesher.meshes[0].IsManifoldAndOriented())

    def test_all_card_counts_clear_the_case_through_button_travel(self):
        for n, build in self.plain.items():
            p = build.parameters
            for fraction in (0, .2, .4, .6, .8, 1):
                with self.subTest(cards=n, fraction=fraction):
                    lifted = wallet.lift_location(p, fraction*p.travel_degrees)*build.lifter
                    self.assertLess(abs(volume_common(build.case, lifted)), 1e-6)

    def test_fewer_cards_have_larger_steps_with_same_overall_spread(self):
        gaps, spans = [], []
        for n in range(3, 10):
            p = self.plain[n].parameters
            values = wallet.card_lifts(p, p.travel_degrees)
            self.assertEqual(len(values), n)
            self.assertTrue(all(a < b for a, b in zip(values, values[1:])))
            self.assertGreater(min(values)-p.top_recess, 5)
            spans.append(values[-1]-values[0])
            gaps.append((values[-1]-values[0])/(n-1))
            np.testing.assert_allclose(wallet.card_lifts(p, 0), np.zeros(n), atol=1e-8)
        np.testing.assert_allclose(spans, np.full(7, spans[0]))
        self.assertTrue(all(a > b for a, b in zip(gaps, gaps[1:])))
        self.assertAlmostEqual(gaps[0]/gaps[-1], 4)
        self.assertAlmostEqual(spans[0], 18.3490, places=4)

    def test_extended_internal_lifter_keeps_a_compact_supported_button(self):
        for n, build in self.plain.items():
            with self.subTest(cards=n):
                p = build.parameters
                neck_surround = wallet.y_cylinder(p.button_x, p.card_front_y, p.button_z,
                    p.button_stem_diameter/2+.8, p.card_thickness)
                self.assertAlmostEqual(volume_common(build.lifter, neck_surround),
                                       neck_surround.volume, places=5)
                self.assertGreater(p.inner_width/2+p.longest_toe_x, p.radial_clearance)
                self.assertLessEqual(p.inner_width/2+p.longest_toe_x, 1)
                # All fingers extend internally; the spread stays unchanged.
                self.assertAlmostEqual(p.longest_toe_x, -23-3.5)
                self.assertAlmostEqual(p.shortest_toe_x, -.6-3.5)
                thumb = Pos(p.button_x, -p.axial_clearance-p.button_thickness/2,
                            p.button_z)*Box(3, .5, 2)
                self.assertAlmostEqual(volume_common(build.lifter, thumb), thumb.volume, places=5)
                exterior = build.lifter & (Pos(0, -1, 5)*Box(100, 1, 20))
                self.assertAlmostEqual(exterior.bounding_box().size.X, 8, places=5)
                self.assertAlmostEqual(exterior.bounding_box().size.Z, 5, places=5)

    def test_case_face_perimeters_and_mouth_rims_are_rounded(self):
        for build in [*self.plain.values(), *self.clips.values()]:
            p = build.parameters
            with self.subTest(cards=p.card_count, clip=build.clip_style):
                for sign in (-1, 1):
                    for y in (.05, p.back_outer_y-.05):
                        corner = Pos(sign*(p.outer_width/2-.05), y, 30)*Box(.06, .06, .3)
                        self.assertLess(abs(volume_common(build.case, corner)), 1e-6)
                    core = Pos(sign*(p.outer_width/2-p.edge_radius-.1),
                               p.edge_radius+.1, 30)*Box(.08, .08, .3)
                    self.assertAlmostEqual(volume_common(build.case, core), core.volume, places=6)
                r = p.rim_radius
                mouth_edge = Pos(0, p.front_wall-r/8, p.height-r/8)*Box(.3, r/8, r/8)
                self.assertLess(abs(volume_common(build.case, mouth_edge)), 1e-6)

    def test_real_cam_contacts_the_predicted_card_bottoms(self):
        for n in (3, 9):
            build = self.plain[n]
            p = build.parameters
            for angle in (0, p.travel_degrees/4, p.travel_degrees/2, p.travel_degrees):
                moved = wallet.lift_location(p, angle)*build.lifter
                for card in wallet.make_cards(p, angle):
                    self.assertLess(abs(volume_common(moved, card)), 1e-6)
                for i, lift in enumerate(wallet.card_lifts(p, angle)):
                    # Independently slice the solid at each card's centre.
                    slab = Pos(-50, p.card_front_y+(i+.5)*p.card_thickness-.05, -2)*Box(
                        100, .1, 150, align=(Align.MIN, Align.MIN, Align.MIN))
                    section = moved & slab
                    self.assertAlmostEqual(section.bounding_box().max.Z, p.card_rest_z+lift, places=5)

    def test_optional_retention_can_be_removed_for_exact_card_fit(self):
        p = replace(wallet.WalletParameters(card_count=9), top_catches=False)
        case = wallet.make_case(p)
        for angle in (0, p.travel_degrees):
            for card in wallet.make_cards(p, angle):
                self.assertLess(abs(volume_common(case, card)), 1e-6)

    def test_internal_catches_have_blind_flex_pockets_and_full_thickness_beams(self):
        for n, build in self.plain.items():
            with self.subTest(cards=n):
                p = build.parameters
                for sign in (-1, 1):
                    # The old mid-height gripper projected into this strip.
                    lower_edge = Pos(sign*(p.inner_width/2-.2),
                        (p.card_front_y+p.card_back_y)/2, p.catch_base_z/2+8)*Box(
                            .3, n*p.card_thickness, p.catch_base_z-20)
                    self.assertLess(abs(volume_common(build.case, lower_edge)), 1e-6)
                    for z in (p.catch_base_z+.1, p.catch_base_z+6):
                        beam = Pos(sign*(p.catch_beam_inner_x+p.catch_thickness/2),
                            (p.card_front_y+p.card_back_y)/2, z)*Box(
                                p.catch_thickness, n*p.card_thickness-2*(p.rim_radius+.05), .1)
                        self.assertAlmostEqual(volume_common(build.case, beam), beam.volume, places=5)
                    # The blind pocket and face gaps leave room to bend.
                    pocket = Pos(sign*(p.catch_beam_inner_x+p.catch_thickness+.2),
                        (p.card_front_y+p.card_back_y)/2, p.catch_base_z+6)*Box(
                            .15, n*p.card_thickness-.1, 5)
                    self.assertLess(abs(volume_common(build.case, pocket)), 1e-6)
                    for y in (p.front_wall+p.axial_clearance/2,
                              p.card_back_y+p.axial_clearance/2):
                        gap = Pos(sign*(p.catch_beam_inner_x+p.catch_thickness/2), y, p.height-6)*Box(
                            .4, p.axial_clearance-.04, 5)
                        self.assertLess(abs(volume_common(build.case, gap)), 1e-6)
                    ceiling = Pos(sign*(p.inner_width/2+.5),
                        (p.card_front_y+p.card_back_y)/2, p.catch_roof_z-.3)*Box(.1, .1, .1)
                    # Stay below the rounded blend into the fixed outer skin.
                    below_ceiling = Pos(0, 0, -.6)*ceiling
                    self.assertAlmostEqual(volume_common(build.case, ceiling), ceiling.volume, places=6)
                    self.assertLess(abs(volume_common(build.case, below_ceiling)), 1e-6)

    def test_catches_keep_outer_walls_and_the_card_entry_continuous(self):
        parameters = [build.parameters for build in self.plain.values()]
        parameters.append(replace(parameters[0], corner_radius=4, side_wall=2.4))
        for p in parameters:
            with self.subTest(cards=p.card_count, radius=p.corner_radius, wall=p.side_wall):
                cached = self.plain[p.card_count]
                case = cached.case if p == cached.parameters else wallet.make_case(p)
                envelope = Pos(0, 0, p.height/2)*wallet.y_extrude(
                    RectangleRounded(p.outer_width, p.height, p.corner_radius), 0, p.back_outer_y)
                for sign in (-1, 1):
                    catch = wallet.make_top_catch(p, sign)
                    outside = catch-envelope
                    self.assertLess(abs(outside.volume if outside else 0), 1e-6)
                    # A fixed outer skin stays joined around the blind pocket.
                    skin = Pos(sign*(p.outer_width/2-p.catch_outer_wall/2),
                        (p.card_front_y+p.card_back_y)/2, p.catch_base_z+6)*Box(
                            .2, p.card_count*p.card_thickness-.1, 5)
                    self.assertAlmostEqual(volume_common(case, skin), skin.volume, places=5)
                    # Preserve the fixed wall through the rounded crown too.
                    radius = p.corner_radius-p.catch_outer_wall+.1
                    crown = Pos(sign*(p.outer_width/2-p.corner_radius+radius*cos(radians(20))),
                                (p.card_front_y+p.card_back_y)/2,
                                p.height-p.corner_radius+radius*sin(radians(20)))*Box(.05, .1, .05)
                    self.assertAlmostEqual(volume_common(case, crown), crown.volume, places=6)
                    # Check the old slit positions at the card-entry rim,
                    # including both gaps between the spring and face walls.
                    for y in (p.front_wall+p.axial_clearance/2,
                              (p.card_front_y+p.card_back_y)/2,
                              p.card_back_y+p.axial_clearance/2):
                        entry = Pos(sign*(p.inner_width/2+.2), y,
                                    p.catch_roof_z+.15)*Box(.1, .1, .1)
                        self.assertAlmostEqual(volume_common(case, entry), entry.volume, places=6)
                self.assertGreaterEqual(p.catch_stop_travel, p.catch_clearance_travel+.05)

    def test_top_lips_catch_card_corners_and_have_room_to_open(self):
        for n in (3, 6, 9):
            with self.subTest(cards=n):
                p = self.plain[n].parameters
                case = self.plain[n].case
                cards = wallet.make_cards(p)
                catches = [wallet.make_top_catch(p, sign) for sign in (-1, 1)]
                body = case.cut(*catches)
                for card in cards:
                    # Rounded ID-1 corners fit below the lips at rest.
                    self.assertLess(abs(volume_common(case, card)), 1e-6)
                    # The lips intercept a card being lifted out.
                    self.assertGreater(volume_common(case, Pos(0, 0, 2)*card), .1)
                for sign, catch in zip((-1, 1), catches):
                    head = catch & (Pos(0, 0, p.catch_ramp_start_z+.1)*Box(
                                      100, 50, p.height-p.catch_ramp_start_z+1,
                                      align=(Align.CENTER, Align.CENTER, Align.MIN)))
                    for fraction in (0, .5, 1):
                        opened = Pos(sign*p.catch_clearance_travel*fraction, 0, 0)*head
                        self.assertLess(abs(volume_common(body, opened)), 1e-6)
                    opened = Pos(sign*p.catch_clearance_travel, 0, 0)*head
                    for card in cards:
                        for lift in (0, 1, 2, 4, 10, 34):
                            self.assertLess(abs(volume_common(opened, Pos(0, 0, lift)*card)), 1e-6)

    def test_standard_stock_fan_heights_when_positioned_against_the_button_side(self):
        # Nominal 0.76 mm ID-1 cards are thinner than the default 0.8 mm
        # cam pitch. Their highest support must still be the intended step.
        actual_thickness = .76
        for n in (3, 6, 9):
            build = self.plain[n]
            p = build.parameters
            moved = wallet.lift_location(p, p.travel_degrees)*build.lifter
            front = p.front_wall
            for i, lift in enumerate(wallet.card_lifts(p, p.travel_degrees)):
                slab = Pos(-50, front+i*actual_thickness+.01, -2)*Box(
                    100, actual_thickness-.02, 150,
                    align=(Align.MIN, Align.MIN, Align.MIN))
                self.assertAlmostEqual((moved & slab).bounding_box().max.Z,
                                       p.card_rest_z+lift, places=5)

    def test_card_chamber_and_front_wall_are_clear_of_the_removed_tongue(self):
        for build in [*self.plain.values(), *self.clips.values()]:
            p = build.parameters
            with self.subTest(cards=p.card_count, clip=build.clip_style):
                # Check the card chamber up to the start of the top catches.
                chamber = Pos(0, (p.front_wall+p.back_inner_y)/2,
                    (p.card_rest_z+p.catch_base_z-1)/2)*Box(
                        p.inner_width-.2, p.back_inner_y-p.front_wall-.04,
                        p.catch_base_z-1-p.card_rest_z)
                self.assertLess(abs(volume_common(build.case, chamber)), 1e-6)
                # The former flexure relief is filled back to wall thickness.
                wall = Pos(0, p.front_wall-.2, 58)*Box(8.5, .3, 16)
                self.assertAlmostEqual(volume_common(build.case, wall), wall.volume, places=5)

    def test_both_clips_mount_at_the_parameterized_back_without_entering_cards(self):
        for (n, style), build in self.clips.items():
            with self.subTest(cards=n, clip=style):
                p = build.parameters
                self.assertEqual(len(build.parts), 20)
                self.assertEqual(len(build.caps), 16)
                self.assertEqual(sum(s.label.startswith('TPU') for s in build.parts), int(style == 'mixed'))
                for shape in build.parts:
                    self.assertTrue(shape.is_valid)
                    self.assertEqual(len(shape.solids()), 1)
                for other in [build.lifter, *build.extras]:
                    self.assertLess(abs(volume_common(build.case, other)), 1e-6)
                self.assertLess(abs(volume_common(*build.extras)), 1e-6)
                for angle in (0, p.travel_degrees/2, p.travel_degrees):
                    self.assertLess(abs(volume_common(build.case,
                        wallet.lift_location(p, angle)*build.lifter)), 1e-6)
                # The rear .8 mm backing is inside the closed pocket footprint;
                # magnet recesses end before the card-facing back plane.
                for x in (-10, 0, 10):
                    probe = Pos(x, p.back_inner_y+.4, 30)*Box(.4, .6, .4)
                    self.assertAlmostEqual(volume_common(build.case, probe), probe.volume, places=5)


class NativeExportTests(unittest.TestCase):
    def test_actual_3mf_meshes_keep_labels_materials_and_positions(self):
        with TemporaryDirectory() as directory:
            for style in ('none', 'hinged', 'mixed'):
                output = Path(directory)/style
                output.mkdir()
                # Regenerating an older export must not leave its separate
                # button stand among the per-part STL files.
                stale_part = output/'part_99.stl'
                stale_part.write_text('old generated part')
                _, report = wallet.export_design(wallet.WalletParameters(card_count=6), style, output)
                with ZipFile(output/'wallet_print.3mf') as archive:
                    root = ET.fromstring(archive.read('3D/3dmodel.model'))
                ns = {'m': 'http://schemas.microsoft.com/3dmanufacturing/core/2015/02'}
                objects = root.findall('m:resources/m:object', ns)
                meshes = [o for o in objects if o.find('m:mesh', ns) is not None]
                self.assertEqual(len(meshes), 2 if style == 'none' else 20)
                self.assertFalse(stale_part.exists())
                self.assertEqual(len(list(output.glob('part_*.stl'))), len(meshes))
                self.assertFalse(any('support' in o.get('name', '').lower() for o in meshes))
                self.assertTrue(all(o.get('name') for o in meshes))
                self.assertEqual(sum(o.get('name', '').startswith('TPU') for o in meshes), int(style == 'mixed'))
                self.assertEqual(len(root.findall('m:build/m:item', ns)), 1)
                for obj in meshes:
                    vertices = [[float(v.get(k)) for k in ('x', 'y', 'z')]
                                for v in obj.findall('m:mesh/m:vertices/m:vertex', ns)]
                    triangles = [[int(v.get(k)) for k in ('v1', 'v2', 'v3')]
                                 for v in obj.findall('m:mesh/m:triangles/m:triangle', ns)]
                    mesh = trimesh.Trimesh(vertices=vertices, faces=triangles)
                    self.assertTrue(mesh.is_watertight, obj.get('name'))
                    self.assertGreater(mesh.volume, 0)
                    expected_z = wallet.mixed.ANCHOR_BASE if (style == 'mixed' and
                        obj.get('name') == 'PLA - Mixed money clip closing plate') else 0
                    self.assertAlmostEqual(mesh.bounds[0, 2], expected_z, places=4)
                pla = trimesh.load_mesh(output/'wallet_pla.stl')
                self.assertTrue(pla.is_watertight)
                self.assertEqual(len(pla.split(repair=False)), len(meshes)-int(style == 'mixed'))
                self.assertEqual(report['card_count'], 6)
                self.assertEqual(report['lifter_card_contact_radius_mm'], 8)
                self.assertGreater(report['neighbor_stagger_mm'], 0)
                self.assertEqual(report['retention']['type'], 'internal curved catches with blind pockets')
                self.assertFalse(report['retention']['flex_pockets_open_at_card_entry'])
                self.assertFalse(report['retention']['front_alignment_spring'])

    def test_view_uses_the_selected_exported_step(self):
        with TemporaryDirectory() as directory:
            output = Path(directory)
            wallet.export_design(wallet.WalletParameters(), 'none', output)
            for state in ('print', 'raised'):
                show = Mock()
                with patch('cad_viewer.show_cad', show), \
                     patch.object(wallet, 'export_design', return_value=(None, {})), \
                     redirect_stdout(StringIO()):
                    wallet.main(['--output', str(output), '--view', '--view-state', state])
                show.assert_called_once()
                self.assertGreater(show.call_args.args[0].volume, 0)

    def test_missing_viewer_preserves_exports_and_explains_how_to_start_it(self):
        with TemporaryDirectory() as directory:
            viewer = SimpleNamespace(get_port=Mock(return_value=None),
                                     find_and_set_port=Mock(), show=Mock())
            errors = StringIO()
            with patch.dict(os.environ):
                os.environ.pop('OCP_PORT', None)
                with patch('cad_viewer.import_module', return_value=viewer), \
                     redirect_stdout(StringIO()), redirect_stderr(errors), \
                     self.assertRaises(SystemExit) as failure:
                    wallet.main(['--cards', '3', '--output', directory, '--view'])
            self.assertEqual(failure.exception.code, 1)
            self.assertIn('Exports saved.', errors.getvalue())
            self.assertIn('python -m ocp_viewer', errors.getvalue())
            self.assertNotIn('Traceback', errors.getvalue())
            self.assertTrue((Path(directory)/'wallet_print.3mf').is_file())
            viewer.show.assert_not_called()


if __name__ == '__main__':
    unittest.main()
