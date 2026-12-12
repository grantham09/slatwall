"""Direct blade access and clearance under an assumed cantilever bend.

The bend is a kinematic envelope, not a material or release-force simulation.
"""
from itertools import product
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from build123d import Align, Box, Mesher, Pos
import numpy as np
import trimesh

import magnetic_money_clip as clip
from merge_wallet_clip import as_manifold
import parametric_wallet as wallet
import side_loading_magnets as loading


def volume_common(first, second):
    result = first & second
    if isinstance(result, list):
        return sum(shape.volume for shape in result)
    return result.volume if result else 0


def flex_region():
    half = loading.CARRIER_HEIGHT/2
    root = loading.LATCH_START+.6+loading.LATCH_LENGTH+.4
    return Pos(-half-loading.LATCH_REACH-.2, loading.TAIL_END-.1, -.1)*Box(
        loading.LATCH_BEAM+loading.LATCH_REACH+.2, root-loading.TAIL_END+.1,
        loading.CARRIER_THICKNESS+.2, align=(Align.MIN, Align.MIN, Align.MIN))


def solid(shape, travel=0):
    with TemporaryDirectory() as directory:
        path = Path(directory)/'shape.stl'
        mesher = Mesher()
        mesher.add_shape(shape, linear_deflection=.005)
        mesher.write(path)
        mesh = trimesh.load_mesh(path)
    result = as_manifold(mesh)
    if travel:
        # A tip-loaded cantilever, with force applied at the paddle centre.
        # Subdivide before warping so the long arm actually curves.
        root = loading.LATCH_START+.6+loading.LATCH_LENGTH+.4
        length = root-(loading.TAIL_END+loading.MOUTH_LENGTH/2)
        def bend(vertices):
            result = vertices.copy()
            s = np.maximum(0, root-vertices[:, 1]) / length
            result[:, 0] += travel*np.where(s <= 1, s*s*(3-s)/2, 1+1.5*(s-1))
            return result
        result = result.refine_to_length(.3).warp_batch(bend)
    return result


def blade(side, travel=0):
    # Insert from the side along Y and push directly in +X. Blade width
    # lies across plate depth Z; the end-cap corner moves with the arm.
    right = -loading.CARRIER_HEIGHT/2+loading.LATCH_BEAM-loading.RELEASE_PADDLE_WIDTH+travel
    tip_y = loading.TAIL_END+loading.MOUTH_LENGTH/2
    return loading.handed(Pos(
        right-loading.RELEASE_TOOL_THICKNESS, -35, loading.INSTALL_Z+.5)*Box(
            loading.RELEASE_TOOL_THICKNESS, tip_y+35, loading.RELEASE_TOOL_WIDTH,
            align=(Align.MIN, Align.MIN, Align.MIN)), side)


class RemovableTrayTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.plate = Pos(clip.TIP_X/2, 0, 0)*Box(
            clip.TIP_X, clip.WIDTH, loading.PLATE_THICKNESS,
            align=(Align.CENTER, Align.CENTER, Align.MIN))-loading.plate_cavities()
        cls.carrier = loading.make_carrier()
        cls.arm = cls.carrier & flex_region()
        cls.fixed = cls.carrier-cls.arm
        cls.arm_solids = {t: solid(cls.arm, t) for t in (0, .15, .3, loading.RELEASE_TRAVEL)}

    def test_side_blade_contacts_the_actual_arm_and_clears_the_plate(self):
        for row, side, travel in product(clip.MAGNET_ROWS, (-1, 1), self.arm_solids):
            with self.subTest(row=row, side=side, travel=travel):
                tool = Pos(row, 0, 0)*blade(side, travel)
                self.assertLess(abs(volume_common(self.plate, tool)), 1e-7)
                canonical_tool = solid(Pos(0, 0, -loading.INSTALL_Z)*blade(-1, travel))
                arm = self.arm_solids[travel]
                self.assertLess(abs((arm ^ canonical_tool).volume()), 1e-5)
                self.assertLess(arm.min_gap(canonical_tool, .01), .003)
        # Keep the blade with the movable corner while beginning the pull;
        # it remains accessible until the tooth has left its pocket.
        for row, side, distance in product(clip.MAGNET_ROWS, (-1, 1), (.5, 1)):
            tool = Pos(row, side*distance, 0)*blade(side, loading.RELEASE_TRAVEL)
            self.assertLess(abs(volume_common(self.plate, tool)), 1e-7)

    def test_full_height_tooth_beam_and_flush_paddle_print_on_the_bed(self):
        half = loading.CARRIER_HEIGHT/2
        for side in (-1, 1):
            carrier = loading.make_carrier(side=side)
            probes = (
                Pos(-half+.04, loading.LATCH_START+2.4, 1.3)*Box(.04, .3, 2.6),
                Pos(-half-loading.LATCH_REACH+.04, loading.LATCH_START+2.4, 1.3)*Box(.04, .3, 2.6),
                Pos(-half+.3, loading.TAIL_END+.4, 1.3)*Box(.4, .3, 2.6),
                Pos(-half+.3, loading.TAIL_END+1.3, 1.3)*Box(.4, .3, 2.6),
            )
            for probe in probes:
                self.assertAlmostEqual(volume_common(carrier, loading.handed(probe, side)), probe.volume, places=7)
            bounds = carrier.bounding_box()
            self.assertAlmostEqual(bounds.min.Z, 0, places=5)
            self.assertAlmostEqual(bounds.min.Y if side == -1 else -bounds.max.Y, loading.TAIL_END, places=6)
            self.assertTrue(carrier.is_valid)
            self.assertEqual(len(carrier.solids()), 1)
            mesh = Mesher()
            mesh.add_shape(carrier, linear_deflection=.01)
            self.assertTrue(mesh.meshes[0].IsManifoldAndOriented())

    def test_existing_pockets_fit_and_still_block_unpressed_withdrawal(self):
        for row, side in product(clip.MAGNET_ROWS, (-1, 1)):
            # These are the pocket positions in the previous exported bodies.
            pocket = loading.latch_pocket(row, side).bounding_box()
            self.assertAlmostEqual(pocket.min.X, row-6.85, places=6)
            carrier = loading.handed(self.carrier, side)
            self.assertLess(abs(volume_common(self.plate, Pos(row, 0, loading.INSTALL_Z)*carrier)), 1e-7)
            self.assertGreater(volume_common(self.plate, Pos(row, side*.5, loading.INSTALL_Z)*carrier), .01)

    def test_bent_arm_clears_magnets_frame_and_complete_exit_path(self):
        arm = self.arm_solids[loading.RELEASE_TRAVEL]
        fixed = solid(self.fixed)
        self.assertLess(abs((arm ^ fixed).volume()), 1e-5)
        for magnet in loading.magnets(0):
            magnet = solid(Pos(0, 0, -loading.INSTALL_Z)*magnet)
            self.assertLess(abs((arm ^ magnet).volume()), 1e-5)
            self.assertGreater(arm.min_gap(magnet, .2), .07)
        plate = solid(self.plate)
        for row, distance in product(clip.MAGNET_ROWS, (0, .25, .5, 1, 3, 5, 12, 18)):
            for part in (fixed, arm):
                placed = part.translate((row, -distance, loading.INSTALL_Z))
                self.assertLess(abs((plate ^ placed).volume()), 2e-5, (row, distance))
            for magnet in loading.magnets(row):
                self.assertLess(abs(volume_common(self.plate, Pos(0, -distance, 0)*magnet)), 1e-6)
        right = loading.make_carrier(side=1)
        self.assertAlmostEqual(volume_common(right, loading.handed(self.carrier, 1)), right.volume, places=5)

    def test_paddle_gap_limits_travel_and_backing_remains_sealed(self):
        self.assertLess(loading.RELEASE_TRAVEL, loading.RELEASE_PADDLE_GAP)
        band = Pos(-10, loading.TAIL_END-.1, -.1)*Box(10, .9, 3.2, align=(Align.MIN, Align.MIN, Align.MIN))
        paddle = self.arm & band
        self.assertLess(abs(volume_common(self.fixed, Pos(loading.RELEASE_TRAVEL, 0, 0)*paddle)), 1e-7)
        self.assertGreater(volume_common(self.fixed, Pos(loading.RELEASE_PADDLE_GAP+.15, 0, 0)*paddle), .01)
        backing = Pos(clip.TIP_X/2, 0, 0)*Box(
            clip.TIP_X-.2, clip.WIDTH-.2, loading.BACKING,
            align=(Align.CENTER, Align.CENTER, Align.MIN))
        self.assertAlmostEqual(volume_common(self.plate, backing), backing.volume, places=5)


class WalletReleaseAccessTests(unittest.TestCase):
    def test_side_blade_reaches_all_eight_trays_of_both_flush_wallet_styles(self):
        for style in ('hinged', 'mixed'):
            build = wallet.make_wallet(wallet.WalletParameters(
                tracker_slot=True, back_wall=loading.PLATE_THICKNESS), style)
            bodies = (build.case, build.extras[1 if style == 'hinged' else 0])
            for plate, row, side, travel in product(range(2), clip.MAGNET_ROWS, (-1, 1), (0, loading.RELEASE_TRAVEL)):
                with self.subTest(style=style, plate=plate, row=row, side=side, travel=travel):
                    tool = build.magnet_mounts[plate]*Pos(row, 0, 0)*blade(side, travel)
                    self.assertLess(abs(volume_common(bodies[plate], tool)), 1e-6)


if __name__ == '__main__':
    unittest.main()
