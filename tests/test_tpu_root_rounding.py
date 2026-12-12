"""Tangent TPU root rounds, print slopes, and recessed wallet clearances."""
from itertools import combinations
import unittest

from build123d import Align, Box, GeomType, Mesher, Pos

import merge_wallet_mixed_clip as merge
import mixed_filament_money_clip as mixed
import parametric_wallet as wallet


def common_volume(first, second):
    shape = first & second
    return shape.volume if shape else 0


def root_arcs(shape):
    return [edge for edge in shape.edges() if edge.geom_type == GeomType.CIRCLE
            and abs(edge.radius-mixed.WEB_ROOT_RADIUS) < 1e-7]


class RoundedTpuRootTests(unittest.TestCase):
    def test_four_tangent_rounds_add_material_without_changing_the_seam(self):
        for thickness in (mixed.PLATE_THICKNESS, wallet.side_load.PLATE_THICKNESS):
            with self.subTest(thickness=thickness):
                profile = mixed.make_tpu_bottom_profile(thickness=thickness)
                original = mixed.make_tpu_bottom_profile(thickness=thickness, root_radius=0)
                arcs = root_arcs(profile)
                self.assertEqual(len(arcs), 4)
                removed = original-profile
                removed_area = sum(shape.area for shape in removed) if isinstance(removed, list) else removed.area
                self.assertLess(abs(removed_area), 1e-7)
                self.assertGreater(profile.area-original.area, .01)
                for arc in arcs:
                    for endpoint in (0, 1):
                        point = arc.position_at(endpoint)
                        neighbours = []
                        for other in profile.edges():
                            if other.is_same(arc):
                                continue
                            for t in (0, 1):
                                if (other.position_at(t)-point).length < 1e-6:
                                    neighbours.append(other.tangent_at(t))
                        self.assertEqual(len(neighbours), 1)
                        self.assertAlmostEqual(abs(neighbours[0].dot(arc.tangent_at(endpoint))), 1, places=6)
                rounded = mixed.make_tpu_bottom(thickness=thickness)
                straight = mixed.make_tpu_bottom(thickness=thickness, root_radius=0)
                for low, high in ((0, 3.7), (4.3, mixed.ANCHOR_BASE+.1)):
                    region = Pos(-mixed.WIDTH, -10, low)*Box(
                        2*mixed.WIDTH, 20, high-low, align=(Align.MIN, Align.MIN, Align.MIN))
                    self.assertAlmostEqual(common_volume(rounded, region), common_volume(straight, region), places=6)
                self.assertAlmostEqual(rounded.bounding_box().max.Z, mixed.ANCHOR_BASE, places=6)

    def test_rounded_undersides_remain_support_friendly_for_both_plate_sizes(self):
        for thickness in (mixed.PLATE_THICKNESS, wallet.side_load.PLATE_THICKNESS):
            bottom = mixed.make_tpu_bottom(thickness=thickness)
            for face in bottom.faces():
                if face.center().Z <= .01:
                    continue
                for u in (.01, .1, .25, .5, .75, .9, .99):
                    self.assertGreaterEqual(face.normal_at(u=u, v=.5).Z, -2**-.5-1e-6)
            mesh = Mesher()
            mesh.add_shape(bottom, linear_deflection=.01)
            self.assertTrue(mesh.meshes[0].IsManifoldAndOriented())

    def test_recessed_cascade_clip_keeps_all_rounds_and_original_anchor_keys(self):
        clip = mixed.make_clip()
        fitted = merge.fitted_tpu(clip.tpu)
        self.assertEqual(len(root_arcs(fitted)), 8)  # Two end edges per round.
        keys = merge.mount(mixed.make_anchor_keys(-mixed.PLATE_THICKNESS/2))
        self.assertAlmostEqual(common_volume(fitted, keys), keys.volume, places=6)

    def test_native_flush_wallet_keeps_rounds_clear_of_pla(self):
        p = wallet.WalletParameters(card_count=9, tracker_slot=True,
                                    back_wall=wallet.side_load.PLATE_THICKNESS)
        build = wallet.make_wallet(p, 'mixed')
        moving, tpu = build.extras
        self.assertEqual(len(root_arcs(tpu)), 8)
        for first, second in combinations((build.case, moving, tpu), 2):
            self.assertLess(abs(common_volume(first, second)), 1e-6)
        mesh = Mesher()
        mesh.add_shape(tpu, linear_deflection=.01)
        self.assertTrue(mesh.meshes[0].IsManifoldAndOriented())

    def test_radius_validation_and_unrounded_reference(self):
        for value in (-.1, float('nan'), float('inf')):
            with self.assertRaises(ValueError):
                mixed.make_tpu_bottom_profile(root_radius=value)
        self.assertTrue(mixed.make_tpu_bottom_profile(root_radius=0).is_valid)


if __name__ == '__main__':
    unittest.main()
