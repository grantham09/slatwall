"""Progressive cam motion checked against the real rotated CAD surfaces."""
from dataclasses import replace
from math import cos, radians, sin
import unittest

from build123d import Align, Box, Mesher, Pos
import numpy as np

import parametric_wallet as wallet


class QuadraticLifterTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.lifters = {}
        for count in (3, 6, 9):
            p = wallet.WalletParameters(card_count=count)
            cls.lifters[count] = p, wallet.make_lifter(p)

    def test_initial_rise_eases_in_and_is_lower_than_the_previous_round_toe(self):
        for p, cam in self.lifters.values():
            # The old rear bearing was an 8 mm circle with centre (-18.5, 2).
            a = radians(5)
            previous = (3.6+39.5*sin(a)-1.6*cos(a)+8-10)
            moved = wallet.lift_location(p, 5)*cam
            slab = Pos(-50, p.card_back_y-.15, -2)*Box(
                100, .1, 150, align=(Align.MIN, Align.MIN, Align.MIN))
            actual = (moved & slab).bounding_box().max.Z-p.card_rest_z
            self.assertLess(actual, previous*.4)
            # Near home, halving the angle quarters the rise: zero initial
            # lift slope gives the thumb more leverage through the top lips.
            tiny = wallet.card_lifts(p, .01)[0]
            half = wallet.card_lifts(p, .005)[0]
            self.assertAlmostEqual(tiny/half, 4, delta=.01)
            self.assertLess(wallet.card_lifts(p, .01)[-1]/radians(.01), 2)
            heights = [wallet.card_lifts(p, a) for a in np.linspace(0, p.travel_degrees, 41)]
            self.assertTrue(np.all(np.diff(heights, axis=0) > 0))

    def test_rotated_solid_matches_the_follower_through_the_early_stroke(self):
        for count, (p, cam) in self.lifters.items():
            for angle in (0, 1, 5, 10, 25, p.travel_degrees):
                moved = wallet.lift_location(p, angle)*cam
                for i, lift in enumerate(wallet.card_lifts(p, angle)):
                    with self.subTest(cards=count, angle=angle, finger=i):
                        slab = Pos(-50, p.card_front_y+(i+.5)*p.card_thickness-.04, -2)*Box(
                            100, .08, 150, align=(Align.MIN, Align.MIN, Align.MIN))
                        self.assertAlmostEqual((moved & slab).bounding_box().max.Z,
                                               p.card_rest_z+lift,
                                               delta=wallet.CAM_PROFILE_TOLERANCE*1.1)

    def test_full_open_fan_is_even_at_other_travel_settings(self):
        for count in range(3, 10):
            for travel in (25, 40, 55):
                p = wallet.WalletParameters(card_count=count, travel_degrees=travel)
                lifts = wallet.card_lifts(p, travel)
                np.testing.assert_allclose(np.diff(lifts), np.full(count-1, (lifts[-1]-lifts[0])/(count-1)))
                self.assertTrue(all(a > b for a, b in zip(
                    [p.toe_x(i) for i in range(count-1)],
                    [p.toe_x(i) for i in range(1, count)])))

    def test_crest_validation_and_peak_sweep_bound(self):
        for value in (float('nan'), float('inf'), -5, 22):
            with self.assertRaises(ValueError):
                wallet.WalletParameters(lifter_crest_x=value)
        base = wallet.WalletParameters()
        for p in (base, replace(base, travel_degrees=30),
                  replace(base, card_rest_z=60), replace(base, lifter_crest_x=18)):
            cam = wallet.make_lifter(p)
            for angle in np.linspace(0, p.travel_degrees, 31):
                moved = wallet.lift_location(p, float(angle))*cam
                self.assertLessEqual(moved.bounding_box().max.Z, p.lifter_sweep_top_z+1e-5)
            mesher = Mesher()
            mesher.add_shape(cam, linear_deflection=.01)
            self.assertTrue(mesher.meshes[0].IsManifoldAndOriented())


if __name__ == '__main__':
    unittest.main()
