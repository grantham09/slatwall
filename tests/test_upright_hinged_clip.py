"""Upright second-joint print pose, sloped channel roofs and captive motion."""
from itertools import combinations, product
import unittest

from build123d import Box, GeomType, Mesher, Pos

import magnetic_money_clip as clip
import parametric_wallet as wallet
import side_loading_magnets as loading


def common_volume(a, b):
    common = a & b
    return sum(abs(s.volume) for s in common) if isinstance(common, list) else abs(common.volume if common else 0)


class UprightClosingTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.thickness = loading.PLATE_THICKNESS
        cls.pose = clip.bottom_hinge_location(-90, cls.thickness)
        cls.root, closing, cls.fixed = clip.make_clip(
            90, -90, magnet_pockets=False, thickness=cls.thickness, upright_closing=True)
        cls.closing = closing-cls.pose*loading.plate_cavities()

    def test_upright_plate_and_bearings_print_as_separate_solids_on_the_bed(self):
        bounds = self.closing.bounding_box()
        self.assertAlmostEqual(bounds.size.X, self.thickness, places=5)
        self.assertAlmostEqual(bounds.size.Z, clip.TIP_X-clip.SECOND_PIVOT_X+self.thickness/2, places=5)
        bed = Pos(30, 0, .025)*Box(100, 60, .05)
        for part in (self.root, self.closing, self.fixed):
            self.assertTrue(part.is_valid)
            self.assertEqual(len(part.solids()), 1)
            self.assertAlmostEqual(part.bounding_box().min.Z, 0, places=5)
            self.assertGreater(common_volume(part, bed), 1)
            mesh = Mesher()
            mesh.add_shape(part, linear_deflection=.01)
            self.assertTrue(mesh.meshes[0].IsManifoldAndOriented())
        for a, b in combinations((self.root, self.closing, self.fixed), 2):
            self.assertLess(common_volume(a, b), 1e-6)

    def test_root_shoulders_and_magnet_channel_roofs_have_support_slopes(self):
        roots, roofs = [], []
        z_offset = clip.SECOND_PIVOT_X-self.thickness/2
        for face in self.closing.faces():
            if face.geom_type != GeomType.PLANE or face.normal_at().Z >= -.1:
                continue
            z = face.center().Z
            if 4 < z < 10:
                roots.append(face)
            if any(loading.CHANNEL_HALF_HEIGHT-1e-5 <= z+z_offset-row
                   <= loading.CHANNEL_HALF_HEIGHT+loading.MOUTH_OVERLAP
                      +loading.MOUTH_CLEARANCE+loading.CHANNEL_DEPTH/2+.1
                   for row in clip.MAGNET_ROWS):
                roofs.append(face)
        self.assertEqual(len(roots), 4)
        self.assertGreaterEqual(len(roofs), 8)
        for face in roots+roofs:
            self.assertGreaterEqual(face.normal_at().Z, -2**-.5-1e-6)
        # The new ramps stay below the complete first-row loading seats.
        for side in (-1, 1):
            backing = self.pose*Pos(clip.MAGNET_ROWS[0], side*8, .4)*Box(12, 12, .8)
            self.assertAlmostEqual(common_volume(self.closing, backing), backing.volume, places=5)

    def test_second_joint_moves_from_upright_to_flat_and_stays_captive(self):
        for angle in (-90, -75, -60, -45, -30, -15, 0):
            moved = clip.bottom_hinge_location(angle+90, self.thickness)*self.closing
            self.assertLess(common_volume(self.root, moved), 1e-6)
        for direction in (-1, 1):
            self.assertGreater(common_volume(self.root, Pos(0, direction*.5, 0)*self.closing), .01)

    def test_opposite_joint_rotations_keep_the_faces_parallel_to_closure(self):
        for angle in (0, -15, -30, -45, -60, -75, -90):
            primary = clip.main_hinge_location(angle, self.thickness)
            root = primary*self.root
            closing = primary*clip.bottom_hinge_location(-angle, self.thickness)*self.closing
            self.assertAlmostEqual(closing.bounding_box().size.X, self.thickness, places=5)
            for a, b in combinations((root, closing, self.fixed), 2):
                self.assertLess(common_volume(a, b), 1e-6)

    def test_loaded_trays_slide_in_upright_and_still_latch(self):
        frames = {side: loading.make_carrier(tooth=False, side=side) for side in (-1, 1)}
        for row, side in product(clip.MAGNET_ROWS, (-1, 1)):
            for distance in (0, 1, 12, 40):
                location = self.pose*Pos(row, side*distance, loading.INSTALL_Z)
                self.assertLess(common_volume(self.closing, location*frames[side]), 1e-6)
                for magnet in loading.magnets(row, side):
                    self.assertLess(common_volume(self.closing, self.pose*Pos(0, side*distance, 0)*magnet), 1e-6)
            carrier = loading.make_carrier(side=side)
            seated = self.pose*Pos(row, 0, loading.INSTALL_Z)*carrier
            pulled = self.pose*Pos(row, side*.5, loading.INSTALL_Z)*carrier
            self.assertLess(common_volume(self.closing, seated), 1e-6)
            self.assertGreater(common_volume(self.closing, pulled), .01)

    def test_wallet_mount_registers_the_trays_and_clears_the_case_when_closing(self):
        p = wallet.WalletParameters(card_count=3, top_catches=False)
        build = wallet.make_wallet(p, 'hinged')
        self.assertEqual(len(build.parts), 12)
        root, closing = build.extras
        self.assertGreater(closing.bounding_box().size.Z, 50)
        self.assertAlmostEqual(closing.bounding_box().size.Y, self.thickness, places=5)
        for carrier in build.installed_carriers[4:]:
            self.assertLess(common_volume(closing, carrier), 1e-6)
            self.assertLess(carrier.distance_to(closing), .3)
        for magnet in build.inspection_magnets[8:]:
            self.assertLess(common_volume(closing, magnet), 1e-6)
        mount = build.magnet_mounts[1]*self.pose.inverse()
        for angle in (0, -45, -80, -90):
            primary = mount*clip.main_hinge_location(angle, self.thickness)*mount.inverse()
            secondary = mount*clip.bottom_hinge_location(-angle, self.thickness)*mount.inverse()
            self.assertLess(common_volume(build.case, primary*root), 1e-6)
            self.assertLess(common_volume(build.case, primary*secondary*closing), 1e-6)


if __name__ == '__main__':
    unittest.main()
