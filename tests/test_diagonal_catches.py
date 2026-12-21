"""Diagonal spring sections, continuous guides, card clearance and test coupons."""
from contextlib import redirect_stdout
from dataclasses import replace
from io import StringIO
from itertools import product
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from build123d import Box, GeomType, Mesher, Pos, export_step, import_step

import parametric_wallet as wallet
from cad_checks import retaining_heads


def common_volume(a, b):
    result = a & b
    return sum(abs(s.volume) for s in result) if isinstance(result, list) else abs(result.volume if result else 0)


class DiagonalCatchTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        parameters = [wallet.WalletParameters(card_count=n) for n in (3, 6, 9)]
        parameters.extend((wallet.WalletParameters(tracker_slot=True),
                           wallet.WalletParameters(side_wall=2.4, corner_radius=4, catch_root_run=10)))
        cls.builds = [wallet.make_wallet(p) for p in parameters]

    def test_cases_and_upright_coupons_are_connected_and_manifold(self):
        for build in self.builds:
            p = build.parameters
            sample = wallet.make_retention_sample(p, build.case)
            for shape in (build.case, sample):
                self.assertTrue(shape.is_valid)
                self.assertEqual(len(shape.solids()), 1)
                self.assertAlmostEqual(shape.bounding_box().min.Z, 0, places=5)
                mesher = Mesher()
                mesher.add_shape(shape, linear_deflection=.01)
                self.assertTrue(mesher.meshes[0].IsManifoldAndOriented())
            self.assertAlmostEqual(sample.bounding_box().size.Z, p.catch_length+2, places=5)

    def test_diagonal_roots_keep_their_normal_width_and_rounded_ends(self):
        for build in self.builds:
            p = build.parameters
            x = (p.catch_root_end_x+p.catch_face_end_x-1.5)/2
            z = p.catch_root_top_z+x-p.catch_face_end_x-(p.catch_root_width+p.catch_face_gap)/2**.5
            for sign, y in product((-1, 1), (p.front_wall/2, p.rear_wall_inner_y+p.back_wall/2)):
                for direction in (-1, 1):
                    for distance, filled in ((p.catch_root_width/2-.05, True),
                                             (p.catch_root_width/2+.05, False)):
                        q = direction*distance/2**.5
                        probe = Pos(sign*(x-q), y, z+q)*Box(.04, .04, .04)
                        self.assertAlmostEqual(common_volume(build.case, probe),
                                               probe.volume if filled else 0, places=7)
                paths = wallet.catch_relief_paths(p, sign)
                for path in paths:
                    lines = [e for e in path.edges() if e.geom_type == GeomType.LINE]
                    self.assertTrue(lines)
                    tangent = lines[-1].tangent_at(.5)
                    self.assertAlmostEqual(abs(tangent.X), abs(tangent.Y), places=6)
                cut = wallet.make_face_relief(p, sign, y-.2, .4)
                self.assertEqual(len(cut.solids()), 2)
                self.assertTrue(any(e.geom_type == GeomType.CIRCLE for e in cut.edges()))

    def test_inner_card_guides_stay_solid_and_outer_roots_are_released(self):
        for build in self.builds:
            p = build.parameters
            chambers = [(p.card_front_y, p.card_back_y)]
            if p.tracker_slot:
                chambers.append((p.tracker_front_y, p.tracker_back_y))
            for sign, (front, back) in product((-1, 1), chambers):
                guide = Pos(sign*(p.inner_width/2+p.catch_guide_thickness/2),
                            (front+back)/2, (p.catch_base_z+2+p.height-4)/2)*Box(
                    p.catch_guide_thickness-.2, back-front-.2, p.height-4-(p.catch_base_z+2))
                self.assertAlmostEqual(common_volume(build.case, guide), guide.volume, places=5)
                x = p.inner_width/2+p.catch_guide_thickness+.4
                z = p.catch_root_outer_end_z+x-p.catch_root_end_x
                gap = Pos(sign*x, (front+back)/2, z)*Box(.1, .1, .1)
                self.assertLess(common_volume(build.case, gap), 1e-8)

    def test_root_knees_are_tangent_and_keep_material_through_the_turn(self):
        for build in self.builds:
            p = build.parameters
            self.assertGreaterEqual(p.catch_root_width, 2.4)
            self.assertGreaterEqual(p.catch_guide_thickness, 1.2)
            self.assertAlmostEqual(p.catch_root_outer_end_z-p.catch_base_z, 1.2, places=6)
            for sign in (-1, 1):
                upper, _ = wallet.catch_relief_paths(p, sign)
                edges = list(upper.edges())
                arcs = [edge for edge in edges if edge.geom_type == GeomType.CIRCLE]
                self.assertEqual(len(arcs), 1)
                bend = arcs[0]
                self.assertAlmostEqual(bend.radius, 4.0, places=6)
                for end in (0, 1):
                    point, tangent = bend.position_at(end), bend.tangent_at(end)
                    neighbors = [edge for edge in edges if edge != bend]
                    matches = [edge.tangent_at(t) for edge in neighbors for t in (0, 1)
                               if (edge.position_at(t)-point).length < 1e-6]
                    self.assertEqual(len(matches), 1)
                    self.assertGreater(abs(tangent.normalized().dot(matches[0].normalized())), .99999)
                # Solid material across the curved knee, rather than a
                # thin neck at the transition from vertical to diagonal.
                for t in (0, .25, .5, .75, 1):
                    point = bend.position_at(t)
                    tangent = bend.tangent_at(t).normalized()
                    normal_x, normal_z = -sign*tangent.Y, sign*tangent.X
                    for y in (p.front_wall/2, p.rear_wall_inner_y+p.back_wall/2):
                        probe = Pos(point.X+1.95*normal_x, y,
                                    point.Y+1.95*normal_z)*Box(.04, .04, .04)
                        self.assertAlmostEqual(common_volume(build.case, probe), probe.volume, places=7)

    def test_lips_hold_lowered_cards_and_clear_when_opened(self):
        for build in self.builds:
            p = build.parameters
            cards = wallet.make_cards(p)
            if p.tracker_slot:
                cards.append(wallet.make_tracker_card(p))
            for card in cards:
                self.assertLess(common_volume(build.case, card), 1e-6)
                self.assertGreater(common_volume(build.case, Pos(0, 0, 2)*card), .01)
            heads = retaining_heads(build.case, p)
            body = build.case.cut(*heads)
            for sign, head in zip((-1, 1), heads):
                for fraction in (0, .5, 1):
                    opened = Pos(sign*p.catch_clearance_travel*fraction, 0, 0)*head
                    self.assertLess(common_volume(body, opened), 1e-6)
                for card, lift in product(cards, (0, 2, 10, 34, 90)):
                    self.assertLess(common_volume(opened, Pos(0, 0, lift)*card), 1e-6)

    def test_root_dimensions_are_validated_and_retention_can_be_disabled(self):
        for values in ({'catch_root_run': 4}, {'catch_root_width': .8},
                       {'catch_guide_thickness': .4}, {'catch_guide_thickness': 1.8},
                       {'catch_root_radius': .5}, {'catch_root_radius': 7},
                       {'catch_length': 12}):
            with self.assertRaises(ValueError):
                wallet.WalletParameters(**values)
        p = replace(self.builds[1].parameters, top_catches=False)
        case = wallet.make_case(p)
        for card in wallet.make_cards(p, p.travel_degrees):
            self.assertLess(common_volume(case, card), 1e-6)
        with self.assertRaises(ValueError):
            wallet.make_retention_sample(p)

    def test_coupon_export_and_cli_use_the_matching_card_count(self):
        build = self.builds[1]
        with TemporaryDirectory() as directory, patch.object(wallet, 'make_case', return_value=build.case):
            sample, report = wallet.export_retention_sample(build.parameters, Path(directory))
            self.assertEqual(report['root_angle_degrees'], 45)
            self.assertTrue(sample.is_valid)
            loaded = import_step(Path(directory)/'wallet_top_fit_test.step')
            self.assertTrue(loaded.is_valid)
            self.assertEqual(len(loaded.solids()), 1)
            self.assertAlmostEqual(loaded.volume, sample.volume, places=3)
            export_step(build.case, Path(directory)/'case.step')
            loaded = import_step(Path(directory)/'case.step')
            self.assertTrue(loaded.is_valid)
            self.assertEqual(len(loaded.solids()), 1)
            self.assertAlmostEqual(loaded.volume, build.case.volume, places=3)
            mesher = Mesher()
            reader = mesher.model.QueryReader('3mf')
            reader.ReadFromFile(str(Path(directory)/'wallet_top_fit_test.3mf'))
            self.assertEqual(reader.GetWarningCount(), 0)
        with patch.object(wallet, 'export_retention_sample', return_value=(None, {})) as export, redirect_stdout(StringIO()):
            wallet.main(['--cards', '3', '--retention-fit-test'])
            p, output = export.call_args.args
            self.assertEqual(p.card_count, 3)
            self.assertEqual(output, Path('output/parametric_wallet/3_cards_top_fit_test'))


if __name__ == '__main__':
    unittest.main()
