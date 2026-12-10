"""Blade access, positive locking, and loaded-tray withdrawal clearances."""
from itertools import product
import unittest

from build123d import Align, Box, Mesher, Pos

import magnetic_money_clip as clip
import parametric_wallet as wallet
import side_loading_magnets as loading


def volume_common(first, second):
    result = first & second
    if isinstance(result, list):
        return sum(shape.volume for shape in result)
    return result.volume if result else 0


def flex_region():
    half = loading.CARRIER_HEIGHT/2
    return Pos(-half-loading.LATCH_REACH-.1, loading.LATCH_START+.6, -.1)*Box(
        loading.LATCH_BEAM+loading.LATCH_REACH+.1, loading.LATCH_LENGTH+.4,
        loading.CARRIER_THICKNESS+.2, align=(Align.MIN, Align.MIN, Align.MIN))


def blade(side, travel=0):
    # A face push of 'travel' rides the actual 45-degree tooth chamfer,
    # moving the latch the same distance toward its magnet windows.
    right = -loading.CARRIER_HEIGHT/2-loading.LATCH_REACH+loading.RELEASE_PAD_RISE-.05
    return loading.handed(Pos(
        right-loading.RELEASE_TOOL_THICKNESS,
        loading.LATCH_START+2.5-loading.RELEASE_TOOL_WIDTH/2,
        loading.INSTALL_Z+loading.CARRIER_THICKNESS-.05-travel)*Box(
            loading.RELEASE_TOOL_THICKNESS, loading.RELEASE_TOOL_WIDTH, 3,
            align=(Align.MIN, Align.MIN, Align.MIN)), side)


class RemovableTrayTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.plate = Pos(clip.TIP_X/2, 0, 0)*Box(
            clip.TIP_X, clip.WIDTH, loading.PLATE_THICKNESS,
            align=(Align.CENTER, Align.CENTER, Align.MIN))-loading.plate_cavities()
        cls.carriers = {side: loading.make_carrier(side=side) for side in (-1, 1)}
        cls.arms = {side: carrier & loading.handed(flex_region(), side)
                    for side, carrier in cls.carriers.items()}

    def test_face_push_reaches_and_drives_the_latch_without_hitting_the_plate(self):
        for row, side, travel in product(clip.MAGNET_ROWS, (-1, 1), (0, .1, .2, loading.RELEASE_TRAVEL)):
            arm = Pos(row+travel, 0, loading.INSTALL_Z)*self.arms[side]
            tool = Pos(row, 0, 0)*blade(side, travel)
            with self.subTest(row=row, side=side, travel=travel):
                self.assertLess(abs(volume_common(self.plate, tool)), 1e-7)
                self.assertLess(abs(volume_common(arm, tool)), 1e-7)
                self.assertAlmostEqual(arm.distance_to(tool), 0, places=6)
        # Keep pressing while starting the pull. The lower channel wall
        # then keeps the tooth inward after it leaves the locking pocket.
        for side in (-1, 1):
            arm = Pos(clip.MAGNET_ROWS[0]+loading.RELEASE_TRAVEL,
                      side*.5, loading.INSTALL_Z)*self.arms[side]
            tool = Pos(clip.MAGNET_ROWS[0], 0, 0)*blade(side, loading.RELEASE_TRAVEL)
            self.assertLess(abs(volume_common(arm, tool)), 1e-7)
            self.assertAlmostEqual(arm.distance_to(tool), 0, places=6)

    def test_full_height_spring_beam_and_square_lower_tooth_are_preserved(self):
        half = loading.CARRIER_HEIGHT/2
        for side in (-1, 1):
            carrier = self.carriers[side]
            beam = loading.handed(Pos(-half+.04, loading.LATCH_START+2.4,
                                     loading.CARRIER_THICKNESS-.08)*Box(.04, .3, .1), side)
            tooth = loading.handed(Pos(-half-loading.LATCH_REACH+.04,
                                      loading.LATCH_START+2.4, 1.1)*Box(.04, .3, 2.0), side)
            for probe in (beam, tooth):
                self.assertAlmostEqual(volume_common(carrier, probe), probe.volume, places=7)

    def test_latches_still_block_withdrawal_until_pressed(self):
        for row, side in product(clip.MAGNET_ROWS, (-1, 1)):
            carrier = self.carriers[side]
            seated = Pos(row, 0, loading.INSTALL_Z)*carrier
            pulled = Pos(row, side*.5, loading.INSTALL_Z)*carrier
            self.assertLess(abs(volume_common(self.plate, seated)), 1e-7)
            self.assertGreater(volume_common(self.plate, pulled), .01)

    def test_released_loaded_trays_clear_the_complete_exit_path(self):
        for side in (-1, 1):
            arm = self.arms[side]
            free = self.carriers[side]-arm
            moved_arm = Pos(loading.RELEASE_TRAVEL, 0, 0)*arm
            for magnet in loading.magnets(0, side):
                installed = Pos(0, 0, loading.INSTALL_Z)*moved_arm
                self.assertLess(abs(volume_common(installed, magnet)), 1e-7)
                self.assertGreaterEqual(installed.distance_to(magnet), .099)
            for row, distance in product(clip.MAGNET_ROWS, (0, .25, .5, 1, 3, 5, 12, 18)):
                position = Pos(row, side*distance, loading.INSTALL_Z)
                for shape in (free, moved_arm):
                    self.assertLess(abs(volume_common(self.plate, position*shape)), 1e-6)
                for magnet in loading.magnets(row, side):
                    self.assertLess(abs(volume_common(self.plate, Pos(0, side*distance, 0)*magnet)), 1e-6)

    def test_recesses_keep_the_backing_flush_ends_and_short_roof_bridges(self):
        backing = Pos(clip.TIP_X/2, 0, 0)*Box(
            clip.TIP_X-.2, clip.WIDTH-.2, loading.BACKING,
            align=(Align.CENTER, Align.CENTER, Align.MIN))
        self.assertAlmostEqual(volume_common(self.plate, backing), backing.volume, places=5)
        for side in (-1, 1):
            well = loading.release_opening(0, side)
            self.assertAlmostEqual(-loading.WINDOW_SIZE[0]/2-well.bounding_box().max.X,
                                   loading.RELEASE_MAGNET_WEB, places=6)
            self.assertAlmostEqual(self.carriers[side].bounding_box().min.Y if side == -1
                                   else -self.carriers[side].bounding_box().max.Y, loading.TAIL_END, places=6)
            for face in well.faces():
                if face.normal_at().X > 2**-.5+1e-6:
                    self.assertLessEqual(face.bounding_box().size.Y, loading.RELEASE_ROOF_BRIDGE+1e-6)
            mesh = Mesher()
            mesh.add_shape(self.carriers[side], linear_deflection=.01)
            self.assertTrue(mesh.meshes[0].IsManifoldAndOriented())
        mesh = Mesher()
        mesh.add_shape(self.plate, linear_deflection=.01)
        self.assertTrue(mesh.meshes[0].IsManifoldAndOriented())


class WalletReleaseAccessTests(unittest.TestCase):
    def test_blade_access_on_all_eight_trays_of_both_flush_wallet_styles(self):
        for style in ('hinged', 'mixed'):
            build = wallet.make_wallet(wallet.WalletParameters(tracker_slot=True, back_wall=4), style)
            bodies = (build.case, build.extras[1 if style == 'hinged' else 0])
            for plate, row, side, travel in product(range(2), clip.MAGNET_ROWS, (-1, 1), (0, loading.RELEASE_TRAVEL)):
                with self.subTest(style=style, plate=plate, row=row, side=side, travel=travel):
                    tool = build.magnet_mounts[plate]*Pos(row, 0, 0)*blade(side, travel)
                    self.assertLess(abs(volume_common(bodies[plate], tool)), 1e-6)


if __name__ == '__main__':
    unittest.main()
