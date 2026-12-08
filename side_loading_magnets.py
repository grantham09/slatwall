"""Opposed four-magnet inserts preserve a solid centre spine in each plate.

Coordinates follow magnetic_money_clip: X is jaw length (upright height),
Y is across the jaw and the loading direction, Z is plate thickness.
Insert geometry is returned flat on Z=0; install it at the 0.8 mm backing.
Snap frames are 2.6 mm thick and require the matching 4.0 mm plates.
"""
from build123d import (
    Align, Bezier, Box, BuildLine, Color, Compound, Mesher, Plane, Polygon,
    Polyline, Pos, RectangleRounded, Rot, export_step, extrude, make_face,
)

import magnetic_money_clip as clip

BACKING = .8
FACE_SKIN = .4
CARRIER_THICKNESS = clip.MAGNET_THICKNESS+.6
CHANNEL_DEPTH = round(CARRIER_THICKNESS+.2, 2)
PLATE_THICKNESS = round(BACKING+CHANNEL_DEPTH+FACE_SKIN, 2)
# Leave room for a 0.8 mm spring rail to flex clear of a loaded magnet.
CARRIER_HEIGHT = clip.MAGNET_LENGTH+2.4
CHANNEL_HALF_HEIGHT = CARRIER_HEIGHT/2+.2
INSTALL_Z = BACKING
MAGNET_SEAT_Z = .3
STOP_THICKNESS = .2
CATCH_UNDERSIDE = CARRIER_THICKNESS-.2  # Contact height at the nominal magnet edge.
MAGNET_CATCH_BEAM = .8
MAGNET_CATCH_REACH = .25
MAGNET_CATCH_LENGTH = 5.6
CENTER_SPINE_WIDTH = 2.8
CHANNEL_END = -CENTER_SPINE_WIDTH/2
CARRIER_END = CHANNEL_END-.2
TAIL_END = -clip.WIDTH/2
WINDOW_SIZE = (clip.MAGNET_LENGTH+.2, clip.MAGNET_WIDTH+.2)
LATCH_BEAM = .8
LATCH_LENGTH = 8.5
LATCH_REACH = .45
MOUTH_LENGTH = .8
MOUTH_OVERLAP = .6
MOUTH_CLEARANCE = .1
PLATE_ENTRY_PLUG_LENGTH = .8
LATCH_START = TAIL_END+PLATE_ENTRY_PLUG_LENGTH
GUIDE_SPREAD_RATIO = 1.55  # Horizontal growth stays below the layer rise upright.
CONNECTOR_CLEARANCE = .1
CONNECTOR_THICKNESS = .8
FIT_TEST_ROWS = (12.0, 34.0)
FIT_TEST_HEIGHT = 48.0
MAGNET_Y = (-13.5, -5.1, 5.1, 13.5)
LEFT_MAGNET_Y = tuple(y for y in MAGNET_Y if y < 0)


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
    cut = Pos(row-CARRIER_HEIGHT/2-LATCH_REACH-.2, LATCH_START+1.8, BACKING)*Box(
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
    """Small tool access above the latch; it lies outside the magnet windows."""
    cut = Pos(row-CARRIER_HEIGHT/2+.1, LATCH_START+2.1, BACKING+CHANNEL_DEPTH-.3)*Box(
        1.0, 1.0, FACE_SKIN+.6, align=(Align.MIN, Align.MIN, Align.MIN))
    return handed(cut, side)


def plate_cavities(*, latch=True, rows=clip.MAGNET_ROWS, recessed=False, back_wall=2.4):
    cuts = []
    for i, row in enumerate(rows):
        for side in (-1, 1):
            cuts.append(row_channel(row, side))
            if latch:
                cuts.append(mouth_seat(row, clip.WIDTH/2, side=side))
                if i == 0:
                    cuts.extend((latch_pocket(row, side), release_opening(row, side)))
    if latch and len(rows) > 1:
        cuts.extend(connector_seat(back_wall, recessed, rows, side) for side in (-1, 1))
    return Compound(cuts)


def access_cavities(half_width, back_wall, *, rows=clip.MAGNET_ROWS):
    """Open, symmetric scallops blend the channel floor into the wallet face."""
    if back_wall < 2.2:
        raise ValueError('Side loading needs at least a 2.2 mm wallet back wall')
    cuts = []
    for row in rows:
        low, high = BACKING, max(back_wall, PLATE_THICKNESS)+.2
        half = CHANNEL_HALF_HEIGHT+MOUTH_OVERLAP+MOUTH_CLEARANCE
        spread = GUIDE_SPREAD_RATIO*(back_wall-low)
        with BuildLine() as outline:
            Polyline((-half, low), (half, low))
            Bezier((half, low), (half+spread/3, low),
                   (half+2*spread/3, back_wall), (half+spread, back_wall))
            Polyline((half+spread, back_wall), (half+spread+1, back_wall),
                     (half+spread+1, high), (-half-spread-1, high),
                     (-half-spread-1, back_wall), (-half-spread, back_wall))
            Bezier((-half-spread, back_wall), (-half-2*spread/3, back_wall),
                   (-half-spread/3, low), (-half, low))
        guide = Pos(row, TAIL_END, 0)*extrude(
            Plane.XZ*make_face(outline.edges()), amount=half_width+TAIL_END+.2, dir=(0, -1, 0))
        for side in (-1, 1):
            cuts.append(handed(guide, side))
    return Compound(cuts)


def connector_base(back_wall, recessed):
    if not recessed:
        return 0.0
    base = round(PLATE_THICKNESS-INSTALL_Z-CONNECTOR_THICKNESS, 2)
    if base < back_wall-INSTALL_Z+CONNECTOR_CLEARANCE:
        raise ValueError('The raised connector needs clearance above the wallet wall')
    return base


def connector_web(a, b, back_wall, recessed, clearance=0):
    """The fixed tray's raised link passes above the wallet between grooves."""
    base = max(0, connector_base(back_wall, recessed)-clearance)
    top = (PLATE_THICKNESS-INSTALL_Z if recessed else CHANNEL_DEPTH)+clearance
    if recessed:
        half = CHANNEL_HALF_HEIGHT+MOUTH_OVERLAP
        left, right = a+half, b-half
        points = [(a+6-clearance, 0), (left+clearance, 0),
                  (left+base+clearance, base), (right-base-clearance, base),
                  (right-clearance, 0), (b-6+clearance, 0),
                  (b-6+clearance, top), (a+6-clearance, top)]
        arch = depth_prism(points, TAIL_END-clearance, TAIL_END+MOUTH_LENGTH+clearance)
        if clearance:
            return arch
        y0, y1 = TAIL_END-clearance, TAIL_END+MOUTH_LENGTH+clearance
        radius = .4+clearance
        with BuildLine() as outline:
            Polyline((y0, 0), (y1, 0), (y1, top), (y0+radius, top))
            Bezier((y0+radius, top), (y0+.448*radius, top),
                   (y0, top-.448*radius), (y0, top-radius))
            Polyline((y0, top-radius), (y0, 0))
        roof = Pos(a+6-clearance, 0, 0)*extrude(
            Plane.YZ*make_face(outline.edges()), amount=b-a-12+2*clearance, dir=(1, 0, 0))
        return arch & roof
    return Pos(a+6-clearance, TAIL_END-clearance, base)*Box(
        b-a-12+2*clearance, MOUTH_LENGTH+2*clearance, top-base,
        align=(Align.MIN, Align.MIN, Align.MIN))


def connector_seat(back_wall, recessed, rows, side):
    """A flat seat roof clears the rounded link throughout its sliding stroke."""
    pieces = [Pos(0, 0, INSTALL_Z)*connector_web(a, b, back_wall, recessed, .1)
              for a, b in zip(rows, rows[1:])]
    return handed(Compound(pieces), side) if pieces else Compound()


def make_carrier(half_width=clip.WIDTH/2, back_wall=2.4, *, tooth=True, side=-1, open_back=None):
    """A short two-magnet frame with its entrance cap at the clip edge."""
    start = TAIL_END
    half = CARRIER_HEIGHT/2
    beam_inner = -half+LATCH_BEAM
    frame = Pos(0, (start+CARRIER_END)/2)*extrude(
        RectangleRounded(CARRIER_HEIGHT, CARRIER_END-start, .3),
        amount=CARRIER_THICKNESS)
    head = depth_prism(mouth_profile(back_wall, False), start, start+MOUTH_LENGTH)
    frame = frame.fuse(head)
    cut_height = max(CARRIER_THICKNESS, back_wall-BACKING, CHANNEL_DEPTH)+.2
    for y in LEFT_MAGNET_Y:
        frame -= Pos(0, y, -.1)*extrude(
            RectangleRounded(*WINDOW_SIZE, .2), amount=CARRIER_THICKNESS+.2)
        # Diagonal fingers flex in the bed plane. The upper catches grow
        # inward at 45 degrees and keep a ledge at 0.2 mm layer centres.
        span = MAGNET_CATCH_LENGTH+.4
        for sign in (-1, 1):
            edge = WINDOW_SIZE[1]/2
            outer = sign*(edge+MAGNET_CATCH_BEAM)
            end = outer+sign*.4
            if sign > 0 and CARRIER_END-(y+end) < .8:
                end = CARRIER_END-y+.1
            if sign < 0 and y+end-TAIL_END < .8:
                end = TAIL_END-y-.1
            frame -= Pos(-span/2, y+min(outer, end), -.1)*Box(
                span, abs(end-outer), CARRIER_THICKNESS+.2,
                align=(Align.MIN, Align.MIN, Align.MIN))
            free = span/2-.4 if sign > 0 else -span/2
            frame -= Pos(free, y+(edge-.2 if sign > 0 else -edge-MAGNET_CATCH_BEAM), -.1)*Box(
                .4, MAGNET_CATCH_BEAM+.2, CARRIER_THICKNESS+.2,
                align=(Align.MIN, Align.MIN, Align.MIN))
            ramp_start = CATCH_UNDERSIDE-(edge-clip.MAGNET_WIDTH/2)
            tip_z = ramp_start+MAGNET_CATCH_REACH
            tip = (sign*(edge-MAGNET_CATCH_REACH), tip_z)
            top = (sign*edge, CARRIER_THICKNESS)
            with BuildLine() as outline:
                Polyline(tip, (sign*edge, ramp_start), (sign*(edge+.3), ramp_start),
                         (sign*(edge+.3), CARRIER_THICKNESS), top)
                Bezier(top, (tip[0], (tip_z+CARRIER_THICKNESS)/2), tip)
            lip = make_face(outline.edges())
            lip_x = span/2-.4-1.6 if sign > 0 else -span/2+.4
            frame = frame.fuse(Pos(lip_x, y, 0)*extrude(
                Plane.YZ*lip, amount=1.6, dir=(1, 0, 0)))
            # Corner stops leave most of each magnet face open.
            for x in (-4.2, 4.2):
                frame = frame.fuse(Pos(x, y+sign*(edge-.05), 0)*Box(
                    1.2, .8, STOP_THICKNESS,
                    align=(Align.CENTER, Align.CENTER, Align.MIN)))
    if tooth:
        # Only the latched row gets a spring relief. Both plate types keep
        # the complete arm and tooth inside the covered money-clip channel.
        frame -= Pos(beam_inner, LATCH_START+.6, -.1)*Box(
            .4, LATCH_LENGTH+.4, cut_height, align=(Align.MIN, Align.MIN, Align.MIN))
        frame -= Pos(-half-.8, LATCH_START+.6, -.1)*Box(
            LATCH_BEAM+1.2, .4, cut_height, align=(Align.MIN, Align.MIN, Align.MIN))
        bead = extrude(Polygon((-half+.2, LATCH_START+2), (-half-LATCH_REACH, LATCH_START+2),
                               (-half-LATCH_REACH, LATCH_START+2.15), (-half, LATCH_START+3.6),
                               (-half+.2, LATCH_START+3.6), align=None),
                       amount=CARRIER_THICKNESS, dir=(0, 0, 1))
        frame = frame.fuse(bead)
    # A blind finger hold leaves a solid wall behind the whole loading port.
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


def make_plate_insert(half_width=clip.WIDTH/2, back_wall=2.4, *, side=-1,
                      open_back=None, rows=clip.MAGNET_ROWS, tooth=True):
    """One four-magnet insert links two half-row trays at their outside caps."""
    open_back = half_width > clip.WIDTH/2+.01 if open_back is None else open_back
    pieces = [Pos(row, 0, 0)*make_carrier(half_width, back_wall,
                                        side=-1, open_back=open_back, tooth=tooth and i == 0)
              for i, row in enumerate(rows)]
    pieces.extend(connector_web(a, b, back_wall, open_back) for a, b in zip(rows, rows[1:]))
    insert = handed(pieces[0].fuse(*pieces[1:]) if len(pieces) > 1 else pieces[0], side)
    insert.label, insert.color = f'PLA - {"Left" if side == -1 else "Right"} {2*len(rows)}-magnet insert', Color(.90, .65, .20)
    if not insert.is_valid or len(insert.solids()) != 1:
        raise ValueError('The linked magnet insert must be one valid solid')
    return insert


def make_fit_test(wallet_width=58.98, back_wall=2.4):
    """A two-row centre-spine sample and its left/right four-magnet inserts."""
    if wallet_width < clip.WIDTH+2 or not 2.2 <= back_wall <= 3:
        raise ValueError('Fit test needs wallet width >= 39 mm and back wall 2.2..3.0 mm')
    half = wallet_width/2
    rows, height = FIT_TEST_ROWS, FIT_TEST_HEIGHT
    body = Pos(height/2, 0, 0)*Box(height, wallet_width, back_wall,
                                   align=(Align.CENTER, Align.CENTER, Align.MIN))
    raised = Pos(height/2, 0, back_wall)*Box(
        height, clip.WIDTH, PLATE_THICKNESS-back_wall,
        align=(Align.CENTER, Align.CENTER, Align.MIN))
    body = body.fuse(raised)-plate_cavities(rows=rows, recessed=True, back_wall=back_wall)
    body -= access_cavities(half, back_wall, rows=rows)
    upright = Rot(0, 0, -90)*Rot(0, -90, 0)*body
    upright.label, upright.color = 'PLA - Upright recessed magnet-loading fit test', Color(.43, .61, .75)
    inserts = []
    for i, side in enumerate((-1, 1)):
        carrier = Rot(0, 0, 90)*make_plate_insert(half, back_wall, side=side, open_back=True, rows=rows)
        carrier = Pos(half+3-carrier.bounding_box().min.X+34*i,
                      2-carrier.bounding_box().min.Y, 0)*carrier
        carrier.label = f'PLA - Fit-test {"left" if side == -1 else "right"} four-magnet insert'
        inserts.append(carrier)
    return upright, *inserts


def main():
    import argparse
    from pathlib import Path
    parser = argparse.ArgumentParser(description='Print the centre-spine sample and its two magnet inserts.')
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
    print(f'Fit test exported to {args.output}; use eight 10 x 5 x 2 mm magnets.')


if __name__ == '__main__':
    main()
