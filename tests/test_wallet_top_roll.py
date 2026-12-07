"""Flush retaining-roll crowns, card release and printable case meshes."""
import unittest
from dataclasses import replace

from build123d import Box, Mesher, Pos, Vector

from cad_checks import retaining_heads

import parametric_wallet as wallet


def common_volume(a, b):
    common = a & b
    return common.volume if common else 0


class TopRollTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.builds = [wallet.make_wallet(wallet.WalletParameters(card_count=n, tracker_slot=tracker), style)
                      for n, tracker, style in ((3, False, 'none'), (6, True, 'hinged'), (9, True, 'mixed'))]

    def test_wall_shoulder_return_and_ramp_meet_without_steps(self):
        base = wallet.WalletParameters()
        for p in (base, replace(base, corner_radius=4, side_wall=2.4),
                  replace(base, catch_projection=2)):
            for sign in (-1, 1):
                catch = wallet.make_top_catch(p, sign)
                inner, outer, radius = p.inner_width/2, p.outer_width/2, p.catch_roll_radius
                x = inner-p.catch_projection+radius
                z = p.height-radius
                joins = [(inner, p.catch_ramp_start_z),
                         (x-radius/2**.5, z-radius/2**.5),
                         (x, p.height), (outer, p.height-min(p.corner_radius, p.catch_length))]
                edges = [e for e in catch.edges()
                         if e.bounding_box().size.Y < 1e-5 and abs(e.center().Y) < 1e-5]
                for px, pz in joins:
                    tangents = []
                    point = Vector(sign*px, 0, pz)
                    for edge in edges:
                        for end in (0, 1):
                            if (edge.position_at(end)-point).length < 1e-5:
                                tangents.append(edge.tangent_at(end).normalized())
                    with self.subTest(projection=p.catch_projection, side=sign, join=point):
                        self.assertEqual(len(tangents), 2)
                        self.assertGreater(abs(tangents[0].dot(tangents[1])), .99999)

    def test_round_crowns_reach_the_case_top_without_protruding_above_it(self):
        for build in self.builds:
            p, case = build.parameters, build.case
            y = (p.front_wall+p.rear_wall_inner_y)/2
            with self.subTest(cards=p.card_count, clip=build.clip_style):
                for sign in (-1, 1):
                    radius = p.catch_roll_radius
                    x = sign*(p.inner_width/2-p.catch_projection+radius)
                    crown = Pos(x, y, p.height-.05)*Box(.1, .2, .05)
                    self.assertAlmostEqual(common_volume(case, crown), crown.volume, places=6)
                    above = Pos(x, y, p.height+.05)*Box(.1, .2, .05)
                    self.assertLess(abs(common_volume(case, above)), 1e-6)
                    curved_edge = Pos(x-sign*.75*radius, y, p.height-.05)*Box(.1, .2, .05)
                    self.assertLess(abs(common_volume(case, curved_edge)), 1e-6)
                # Blend surfaces follow the same 0.01 mm tolerance as the mesh export.
                self.assertAlmostEqual(case.bounding_box().max.Z, p.height, delta=.01)

    def test_stowed_cards_fit_and_the_lower_gripping_ramp_still_retains_them(self):
        for build in self.builds:
            p, case = build.parameters, build.case
            cards = wallet.make_cards(p, 0)
            if p.tracker_slot:
                cards.append(wallet.make_tracker_card(p))
            heads = retaining_heads(case, p)
            body = case.cut(*heads)
            with self.subTest(cards=p.card_count, clip=build.clip_style):
                for card in cards:
                    self.assertLess(abs(common_volume(case, card)), 1e-6)
                    # The circular return has less material below its nose,
                    # but still intercepts each card within 2 mm of lift.
                    self.assertGreater(common_volume(case, Pos(0, 0, 2)*card), .01)
                    self.assertGreater(common_volume(case, Pos(0, 0, 2.5)*card), .1)
                for sign, head in zip((-1, 1), heads):
                    for fraction in (0, .5, 1):
                        opened = Pos(sign*p.catch_clearance_travel*fraction, 0, 0)*head
                        self.assertLess(abs(common_volume(body, opened)), 1e-6)
                    opened = Pos(sign*p.catch_clearance_travel, 0, 0)*head
                    for card in cards:
                        for lift in (0, 2, 10, 40, 90):
                            self.assertLess(abs(common_volume(opened, Pos(0, 0, lift)*card)), 1e-6)

    def test_each_case_is_one_valid_printable_solid(self):
        for build in self.builds:
            with self.subTest(cards=build.parameters.card_count, clip=build.clip_style):
                self.assertTrue(build.case.is_valid)
                self.assertEqual(len(build.case.solids()), 1)
                mesh = Mesher()
                mesh.add_shape(build.case, linear_deflection=.01)
                self.assertTrue(mesh.meshes[0].IsManifoldAndOriented())


if __name__ == '__main__':
    unittest.main()
