"""Independent two-magnet trays lock into each row on both sides of a plate.

Coordinates follow magnetic_money_clip: X is jaw length (upright height),
Y is across the jaw and the loading direction, Z is plate thickness.
Insert geometry is returned flat on Z=0; install it at the 0.8 mm backing.
Snap frames are 2.6 mm thick and require the matching 4.4 mm plates.
"""
from math import isfinite

from build123d import (
    Align, Bezier, Box, BuildLine, Color, Compound, Mesher, Plane, Polygon,
    Polyline, Pos, RectangleRounded, Rot, export_step, extrude, fillet, make_face,
)

import magnetic_money_clip as clip

BACKING = .8
FACE_SKIN = .8  # Two nominal 0.4 mm extrusion widths in the upright print pose.
CARRIER_THICKNESS = clip.MAGNET_THICKNESS+.6
CHANNEL_DEPTH = round(CARRIER_THICKNESS+.2, 2)
PLATE_THICKNESS = round(BACKING+CHANNEL_DEPTH+FACE_SKIN, 2)
# Leave room for a 0.8 mm spring rail to flex clear of a loaded magnet.
CARRIER_HEIGHT = clip.MAGNET_LENGTH+2.4
CHANNEL_HALF_HEIGHT = CARRIER_HEIGHT/2+.2
INSTALL_Z = BACKING
STOP_THICKNESS = .2
STOP_POSITIONS_X = (-3.8, 4.2)  # Inset the latch-side stop from the straight cap edge.
CATCH_UNDERSIDE = CARRIER_THICKNESS-.3  # 0.1 mm total vertical magnet clearance.
MAGNET_SEAT_Z = (STOP_THICKNESS+CATCH_UNDERSIDE-clip.MAGNET_THICKNESS)/2
MAGNET_CATCH_REACH = .3
MAGNET_TAB_LENGTH = 3.2
MAGNET_TAB_OFFSET = 1.0
CENTER_SPINE_WIDTH = 2.8
CHANNEL_END = -CENTER_SPINE_WIDTH/2
CARRIER_END = CHANNEL_END-.2
TAIL_END = -clip.WIDTH/2
WINDOW_SIZE = (clip.MAGNET_LENGTH+.1, clip.MAGNET_WIDTH+.1)
WINDOW_CORNER_RADIUS = .1
MAGNET_Y = (-13.5, -5.1, 5.1, 13.5)
LEFT_MAGNET_Y = tuple(y for y in MAGNET_Y if y < 0)
LATCH_BEAM = .8
LATCH_REACH = .6
LATCH_TRAILING_REACH = .4
LATCH_CHANNEL_CLEARANCE = .06
LATCH_OUTER_X = -CHANNEL_HALF_HEIGHT+LATCH_CHANNEL_CLEARANCE
LATCH_INNER_X = LATCH_OUTER_X+LATCH_BEAM
LATCH_ROOT_Y = LEFT_MAGNET_Y[0]+WINDOW_SIZE[1]/2-WINDOW_CORNER_RADIUS
# Keep the pocket in the same place as the previously exported clip bodies.
LATCH_POCKET_OUTSET = .65
MOUTH_LENGTH = .8
MOUTH_OVERLAP = .6
MOUTH_CLEARANCE = .1
PLATE_ENTRY_PLUG_LENGTH = .8
LATCH_START = TAIL_END+PLATE_ENTRY_PLUG_LENGTH
LATCH_TOOTH_START_Y = LATCH_START+1.9
LATCH_TOOTH_LENGTH = .8
RELEASE_PADDLE_GAP = .9
RELEASE_TRAVEL = .8  # Input at the end-cap paddle, not rigid tooth translation.
RELEASE_WELL_WIDTH = 2.4
RELEASE_WELL_HEIGHT = 1.9
RELEASE_ROOF_BRIDGE = 1.0
RELEASE_MAGNET_WEB = .8
RELEASE_WINDOW_HALF_LENGTH = clip.MAGNET_LENGTH/2+.1  # Preserve existing wallet wells.
RELEASE_WELL_FLOOR = BACKING+.6
RELEASE_TOOL_WIDTH = 1.5
RELEASE_TOOL_THICKNESS = .4
GUIDE_SPREAD_RATIO = 1.55  # Horizontal growth stays below the layer rise upright.
GUIDE_MIN_SPREAD_RATIO = .9  # Deep flush guides allow at most about 48 degrees.
GUIDE_MIN_WEB = .8
ACCESS_EDGE_RADIUS = .6
DEEP_ACCESS_EDGE_RADIUS = .25
FIT_TEST_ROWS = (12.0, 34.0)
FIT_TEST_HEIGHT = 48.0


def handed(shape, side):
    if side not in (-1, 1):
        raise ValueError('side must be -1 (left) or +1 (right)')
    return shape if side == -1 else shape.mirror(Plane.XZ)


def depth_prism(points, start, end):
    """Extrude an X/Z section along the loading direction Y."""
    return Pos(0, end, 0)*extrude(Plane.XZ*Polygon(*points, align=None),
                                amount=end-start, dir=(0, -1, 0))


def row_channel(row, side=-1):
    """45-degree peaked roof closes the upright tunnel without a long bridge."""
    low, high = BACKING, BACKING+CHANNEL_DEPTH
    half = CHANNEL_HALF_HEIGHT
    cut = depth_prism([(row-half, low), (row+half, low),
                        (row+half+CHANNEL_DEPTH/2, (low+high)/2),
                        (row+half, high), (row-half, high)],
                       -clip.WIDTH/2-.2, CHANNEL_END)
    return handed(cut, side)


def latch_pocket(row, side=-1):
    """The tooth catches inside the money-clip plate, behind its face skin."""
    cut = Pos(row-CARRIER_HEIGHT/2-LATCH_POCKET_OUTSET, LATCH_START+1.8, BACKING)*Box(
        .8, 2.0, CHANNEL_DEPTH, align=(Align.MIN, Align.MIN, Align.MIN))
    return handed(cut, side)


def mouth_profile(back_wall, open_back, clearance=0):
    """A solid entrance cover overlaps the opening and fits a shallow seat."""
    depth = (back_wall-BACKING if open_back else CHANNEL_DEPTH)+clearance
    half = CHANNEL_HALF_HEIGHT+MOUTH_OVERLAP+clearance
    if open_back:
        return [(-half, 0), (half, 0), (half+depth, depth), (-half, depth)]
    return [(-half, 0), (half, 0), (half+depth/2, depth/2),
            (half, depth), (-half, depth)]


def mouth_seat(row, half_width, *, open_back=False, back_wall=2.4, side=-1):
    cut = Pos(row, 0, BACKING)*depth_prism(
        mouth_profile(back_wall, open_back, MOUTH_CLEARANCE),
        -half_width-.2, -half_width+MOUTH_LENGTH+MOUTH_CLEARANCE)
    return handed(cut, side)


def release_opening(row, side=-1):
    """Retain the face inspection well used by existing clip bodies.

    Its shoulders close at 45 degrees in the upright plate; the final
    bridge is only 1 mm. Keep a 0.8 mm ligament to the magnet window and
    retain the lower channel wall. Release is actuated directly at the
    tray's movable end-cap corner, through the side loading entrance.
    """
    inner = -RELEASE_WINDOW_HALF_LENGTH-RELEASE_MAGNET_WEB
    outer = inner-RELEASE_WELL_HEIGHT
    half, bridge = RELEASE_WELL_WIDTH/2, RELEASE_ROOF_BRIDGE/2
    shoulder = inner-(half-bridge)
    centre = LATCH_START+2.5
    profile = Polygon((outer, centre-half), (shoulder, centre-half),
                      (inner, centre-bridge), (inner, centre+bridge),
                      (shoulder, centre+half), (outer, centre+half), align=None)
    cut = Pos(row, 0, RELEASE_WELL_FLOOR)*extrude(
        profile, amount=PLATE_THICKNESS-RELEASE_WELL_FLOOR+.3)
    return handed(cut, side)


def plate_cavities(*, latch=True, rows=clip.MAGNET_ROWS):
    cuts = []
    for row in rows:
        for side in (-1, 1):
            cuts.append(row_channel(row, side))
            if latch:
                cuts.append(mouth_seat(row, clip.WIDTH/2, side=side))
                cuts.extend((latch_pocket(row, side), release_opening(row, side)))
    return Compound(cuts)


def _access_spread(back_wall, rows):
    spread = GUIDE_SPREAD_RATIO*(back_wall-BACKING)
    ordered = sorted(set(rows))
    if len(ordered) > 1:
        pitch = min(b-a for a, b in zip(ordered, ordered[1:]))
        half = CHANNEL_HALF_HEIGHT+MOUTH_OVERLAP+MOUTH_CLEARANCE
        spread = min(spread, (pitch-GUIDE_MIN_WEB)/2-half)
    if spread <= GUIDE_MIN_SPREAD_RATIO*(back_wall-BACKING):
        raise ValueError('Magnet rows are too close for separate self-supporting wallet guides')
    return spread


def access_cavities(half_width, back_wall, *, rows=clip.MAGNET_ROWS):
    """Scallops use local plate depth, not any extra wall behind a flush clip."""
    if not isfinite(back_wall) or not 2.2 <= back_wall <= PLATE_THICKNESS+1e-6:
        raise ValueError(f'Local side-loading wall depth must be between 2.2 and {PLATE_THICKNESS:.1f} mm')
    rows = tuple(rows)
    spread = _access_spread(back_wall, rows)
    rise = back_wall-BACKING
    bounded = spread < GUIDE_SPREAD_RATIO*rise-1e-6
    if bounded:
        # Preserve the row web without moving any magnets or changing trays.
        # Shallow guides retain their 45-degree ramps. At full 4.4 mm depth,
        # a 0.9 run/rise ratio needs 0.222 mm sideways growth per 0.2 mm layer.
        ramp_ratio = 1 if spread > rise else GUIDE_MIN_SPREAD_RATIO
        bend = (spread-ramp_ratio*rise)/2
        bend_rise = bend/ramp_ratio
    cuts = []
    for row in rows:
        low, high = BACKING, max(back_wall, PLATE_THICKNESS)+.2
        half = CHANNEL_HALF_HEIGHT+MOUTH_OVERLAP+MOUTH_CLEARANCE
        with BuildLine() as outline:
            Polyline((-half, low), (half, low))
            if bounded:
                Bezier((half, low), (half+bend, low), (half+2*bend, low+bend_rise))
                Polyline((half+2*bend, low+bend_rise), (half+spread-2*bend, back_wall-bend_rise))
                Bezier((half+spread-2*bend, back_wall-bend_rise),
                       (half+spread-bend, back_wall), (half+spread, back_wall))
            else:
                Bezier((half, low), (half+spread/3, low),
                       (half+2*spread/3, back_wall), (half+spread, back_wall))
            Polyline((half+spread, back_wall), (half+spread+1, back_wall),
                     (half+spread+1, high), (-half-spread-1, high),
                     (-half-spread-1, back_wall), (-half-spread, back_wall))
            if bounded:
                Bezier((-half-spread, back_wall), (-half-spread+bend, back_wall),
                       (-half-spread+2*bend, back_wall-bend_rise))
                Polyline((-half-spread+2*bend, back_wall-bend_rise), (-half-2*bend, low+bend_rise))
                Bezier((-half-2*bend, low+bend_rise), (-half-bend, low), (-half, low))
            else:
                Bezier((-half-spread, back_wall), (-half-2*spread/3, back_wall),
                       (-half-spread/3, low), (-half, low))
        guide = Pos(row, TAIL_END, 0)*extrude(
            Plane.XZ*make_face(outline.edges()), amount=half_width+TAIL_END+.2, dir=(0, -1, 0))
        for side in (-1, 1):
            cuts.append(handed(guide, side))
    return Compound(cuts)


def round_wallet_access_edges(body, half_width, back_wall, radius=ACCESS_EDGE_RADIUS,
                              *, rows=clip.MAGNET_ROWS):
    """Round only the four groove exits at the wallet's outer side planes.

    The body uses clip coordinates. The recessed plate and tray seats are
    farther inboard and are excluded from the edge selection.
    """
    if radius == 0:
        return body
    radius = min(radius, ACCESS_EDGE_RADIUS, (back_wall-BACKING)/2)
    spread = _access_spread(back_wall, rows)
    if spread < GUIDE_SPREAD_RATIO*(back_wall-BACKING)-1e-6:
        radius = min(radius, DEEP_ACCESS_EDGE_RADIUS)
    span = CHANNEL_HALF_HEIGHT+MOUTH_OVERLAP+MOUTH_CLEARANCE+spread
    edge_bounds = [(edge, edge.bounding_box()) for edge in body.edges()]
    rims = []
    for row in rows:
        for side in (-1, 1):
            exit_edges = []
            for edge, bounds in edge_bounds:
                if (abs(bounds.min.Y-side*half_width) < 1e-5
                        and abs(bounds.max.Y-side*half_width) < 1e-5
                        and bounds.min.X >= row-span-1e-5
                        and bounds.max.X <= row+span+1e-5
                        and bounds.min.Z >= BACKING-1e-5
                        and bounds.max.Z <= back_wall+1e-5):
                    exit_edges.append(edge)
            if not exit_edges:
                raise ValueError(f'No wallet loading-rim edges at row {row}, side {side}')
            rims.extend(exit_edges)
    rounded = fillet(rims, radius)
    rounded.label, rounded.color = body.label, body.color
    return rounded


def make_carrier(half_width=clip.WIDTH/2, back_wall=2.4, *, tooth=True, side=-1, open_back=None):
    """A short two-magnet frame with its entrance cap at the clip edge."""
    start = TAIL_END
    half = CARRIER_HEIGHT/2
    # Align the frame's outside edge with the latch rail so their junction
    # needs neither a curved shoulder nor a tapered joining pad.
    frame_min_x = min(-half, LATCH_OUTER_X)
    frame = Pos((frame_min_x+half)/2, (start+CARRIER_END)/2)*extrude(
        RectangleRounded(half-frame_min_x, CARRIER_END-start, .3),
        amount=CARRIER_THICKNESS)
    head = depth_prism(mouth_profile(back_wall, False), start, start+MOUTH_LENGTH)
    frame = frame.fuse(head)
    cut_height = max(CARRIER_THICKNESS, back_wall-BACKING, CHANNEL_DEPTH)+.2
    for y in LEFT_MAGNET_Y:
        frame -= Pos(0, y, -.1)*extrude(
            RectangleRounded(*WINDOW_SIZE, WINDOW_CORNER_RADIUS), amount=CARRIER_THICKNESS+.2)
        # Broad retaining tabs grow at 45 degrees from solid crossbars.
        # Omit the old finger reliefs so the rear edge and middle divider
        # remain continuous.
        for sign in (-1, 1):
            edge = WINDOW_SIZE[1]/2
            ramp_start = CATCH_UNDERSIDE-(edge-clip.MAGNET_WIDTH/2)
            tip_z = ramp_start+MAGNET_CATCH_REACH
            tip = (sign*(edge-MAGNET_CATCH_REACH), tip_z)
            top = (sign*edge, CARRIER_THICKNESS)
            with BuildLine() as outline:
                Polyline(tip, (sign*edge, ramp_start), (sign*(edge+.3), ramp_start),
                         (sign*(edge+.3), CARRIER_THICKNESS), top)
                Bezier(top, (tip[0], (tip_z+CARRIER_THICKNESS)/2), tip)
            lip = make_face(outline.edges())
            lip_x = sign*MAGNET_TAB_OFFSET-MAGNET_TAB_LENGTH/2
            frame = frame.fuse(Pos(lip_x, y, 0)*extrude(
                Plane.YZ*lip, amount=MAGNET_TAB_LENGTH, dir=(1, 0, 0)))
            # Corner stops leave most of each magnet face open.
            for x in STOP_POSITIONS_X:
                frame = frame.fuse(Pos(x, y+sign*(edge-.05), 0)*Box(
                    1.2, .8, STOP_THICKNESS,
                    align=(Align.CENTER, Align.CENTER, Align.MIN)))
    if tooth:
        # One straight clearance edge replaces the stepped cap/stem cuts.
        # Stop at the magnet opening so the middle divider stays solid.
        corner_start = -half-MOUTH_OVERLAP-MOUTH_CLEARANCE-.2
        corner_end = LATCH_INNER_X+RELEASE_PADDLE_GAP
        frame -= Pos(corner_start, start-.1, -.1)*Box(
            corner_end-corner_start, LATCH_ROOT_Y-start+.1, cut_height,
            align=(Align.MIN, Align.MIN, Align.MIN))
        # The movable end is the same 0.8 mm rail as the arm: no enlarged
        # paddle, neck or bowed transition. Only its free end is rounded.
        outer, inner, root = LATCH_OUTER_X, LATCH_INNER_X, LATCH_ROOT_Y
        end_radius = .1
        with BuildLine() as rail:
            Polyline((outer, root), (outer, start+end_radius))
            Bezier((outer, start+end_radius), (outer, start), (outer+end_radius, start))
            Polyline((outer+end_radius, start), (inner-end_radius, start))
            Bezier((inner-end_radius, start), (inner, start), (inner, start+end_radius))
            Polyline((inner, start+end_radius), (inner, root), (outer, root))
        arm = extrude(make_face(rail.edges()), amount=CARRIER_THICKNESS, dir=(0, 0, 1))
        frame = frame.fuse(arm)
        front, back = LATCH_TOOTH_START_Y, LATCH_TOOTH_START_Y+LATCH_TOOTH_LENGTH
        bead = extrude(Polygon((-half+.2, front), (-half-LATCH_REACH, front),
                               (-half-LATCH_TRAILING_REACH, back), (-half, back+.8),
                               (-half+.2, back+.8), align=None),
                       amount=CARRIER_THICKNESS, dir=(0, 0, 1))
        frame = frame.fuse(bead)
    # The blind pull groove stays inside the fixed part of the entrance cap.
    # It provides purchase for a fingernail or second blade while the side
    # latch is held inward; it does not actuate the latch itself.
    frame -= Pos(-1.5, start-.1, .4)*Box(
        3, .4, .6, align=(Align.MIN, Align.MIN, Align.MIN))
    frame = handed(frame, side)
    frame.label, frame.color = f'PLA - {"Left" if side == -1 else "Right"} two-magnet insert', Color(.90, .65, .20)
    if not frame.is_valid or len(frame.solids()) != 1:
        raise ValueError('Magnet carrier must be one valid solid')
    return frame


def magnets(row, side=-1):
    result = []
    for left_y in LEFT_MAGNET_Y:
        y = left_y if side == -1 else -left_y
        magnet = Pos(row, y, INSTALL_Z+MAGNET_SEAT_Z)*Box(
            clip.MAGNET_LENGTH, clip.MAGNET_WIDTH, clip.MAGNET_THICKNESS,
            align=(Align.CENTER, Align.CENTER, Align.MIN))
        magnet.label, magnet.color = 'Inspection only - 10 x 5 x 2 mm magnet', Color(.65, .67, .69)
        result.append(magnet)
    return result


def make_fit_test(wallet_width=58.98, back_wall=2.4):
    """A two-row centre-spine sample and four independent locking trays."""
    if not isfinite(back_wall) or wallet_width < clip.WIDTH+2 or back_wall < 2.2:
        raise ValueError('Fit test needs wallet width >= 39 mm and a finite back wall >= 2.2 mm')
    half = wallet_width/2
    rows, height = FIT_TEST_ROWS, FIT_TEST_HEIGHT
    body = Pos(height/2, 0, 0)*Box(height, wallet_width, back_wall,
                                   align=(Align.CENTER, Align.CENTER, Align.MIN))
    if back_wall < PLATE_THICKNESS:
        raised = Pos(height/2, 0, back_wall)*Box(
            height, clip.WIDTH, PLATE_THICKNESS-back_wall,
            align=(Align.CENTER, Align.CENTER, Align.MIN))
        body = body.fuse(raised)
    placement = Pos(0, 0, max(0, back_wall-PLATE_THICKNESS))
    depth = min(back_wall, PLATE_THICKNESS)
    body = body-placement*plate_cavities(rows=rows)
    body -= placement*access_cavities(half, depth, rows=rows)
    body = placement*round_wallet_access_edges(placement.inverse()*body, half, depth, rows=rows)
    upright = Rot(0, 0, -90)*Rot(0, -90, 0)*body
    upright.label, upright.color = 'PLA - Upright recessed magnet-loading fit test', Color(.43, .61, .75)
    inserts = []
    for row_index, _ in enumerate(rows):
        for side in (-1, 1):
            i = len(inserts)
            carrier = Rot(0, 0, 90)*make_carrier(side=side)
            carrier = Pos(half+3+22*(i % 2)-carrier.bounding_box().min.X,
                          2+21*(i//2)-carrier.bounding_box().min.Y, 0)*carrier
            carrier.label = (f'PLA - Fit-test row {row_index+1} '
                             f'{"left" if side == -1 else "right"} two-magnet insert')
            inserts.append(carrier)
    return upright, *inserts


def main():
    import argparse
    from pathlib import Path
    parser = argparse.ArgumentParser(description='Print the centre-spine sample and its four locking magnet trays.')
    parser.add_argument('--wallet-width', type=float, default=58.98)
    parser.add_argument('--back-wall', type=float, default=2.4)
    parser.add_argument('--output', type=Path, default=Path('output/side_loading_fit_test'))
    args = parser.parse_args()
    args.output.mkdir(parents=True, exist_ok=True)
    parts = make_fit_test(args.wallet_width, args.back_wall)
    export_step(Compound(parts), args.output/'side_loading_fit_test.step')
    mesher = Mesher()
    mesher.add_shape(parts, linear_deflection=.01)
    items, iterator = [], mesher.model.GetBuildItems()
    while iterator.MoveNext():
        items.append(iterator.GetCurrent())
    for item in items:
        mesher.model.RemoveBuildItem(item)
    assembly = mesher.model.AddComponentsObject()
    assembly.SetName('Side-loading magnet fit test - PLA')
    for mesh in mesher.meshes:
        assembly.AddComponent(mesh, mesher.wrapper.GetIdentityTransform())
    mesher.model.AddBuildItem(assembly, mesher.wrapper.GetIdentityTransform())
    mesher.write(args.output/'side_loading_fit_test.3mf')
    for side, name in ((-1, 'left'), (1, 'right')):
        tray_mesh = Mesher()
        tray_mesh.add_shape(make_carrier(side=side), linear_deflection=.01)
        tray_mesh.write(args.output/f'magnet_tray_{name}.stl')
    print(f'Fit test exported to {args.output}; use eight 10 x 5 x 2 mm magnets.')


if __name__ == '__main__':
    main()
