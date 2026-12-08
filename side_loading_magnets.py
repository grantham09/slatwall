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
CARRIER_HEIGHT = clip.MAGNET_LENGTH+2.0
CHANNEL_HALF_HEIGHT = CARRIER_HEIGHT/2+.2
INSTALL_Z = BACKING
MAGNET_SEAT_Z = .3
STOP_THICKNESS = .2
CATCH_UNDERSIDE = CARRIER_THICKNESS-.2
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
TAIL_INSET = 0.0
MOUTH_LENGTH = .8
MOUTH_OVERLAP = .6
MOUTH_CLEARANCE = .1
PLATE_ENTRY_PLUG_LENGTH = .8
PLATE_ENTRY_SIDE_CLEARANCE = .1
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


def latch_pocket(row, half_width, *, open_back=False, back_wall=2.4, side=-1):
    """Recess for the carrier's downward tooth, with a positive withdrawal stop."""
    top = max(back_wall+.2, BACKING+CHANNEL_DEPTH) if open_back else BACKING+CHANNEL_DEPTH
    cut = Pos(row-CARRIER_HEIGHT/2-LATCH_REACH-.2, -half_width+1.8, BACKING)*Box(
        .8, 2.0, top-BACKING, align=(Align.MIN, Align.MIN, Align.MIN))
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


def release_opening(row, half_width, side=-1):
    """Small tool access above the latch; it lies outside the magnet windows."""
    cut = Pos(row-6.1, -half_width+1.0, BACKING+CHANNEL_DEPTH-.3)*Box(
        1.2, 1.0, FACE_SKIN+.6, align=(Align.MIN, Align.MIN, Align.MIN))
    return handed(cut, side)


def plate_cavities(*, latch=True, rows=clip.MAGNET_ROWS):
    cuts = []
    for i, row in enumerate(rows):
        for side in (-1, 1):
            cuts.append(row_channel(row, side))
            if latch:
                cuts.append(mouth_seat(row, clip.WIDTH/2, side=side))
                if i == 0:
                    cuts.extend((latch_pocket(row, clip.WIDTH/2, side=side),
                                 release_opening(row, clip.WIDTH/2, side)))
    if latch and len(rows) > 1:
        cuts.extend(connector_seat(clip.WIDTH/2, 2.4, False, rows, side) for side in (-1, 1))
    return Compound(cuts)


def access_cavities(half_width, back_wall, *, rows=clip.MAGNET_ROWS):
    """Open guides extend through the wallet rim; upper edges climb at 45 degrees."""
    if back_wall < 2.2:
        raise ValueError('Side loading needs at least a 2.2 mm wallet back wall')
    cuts = []
    for i, row in enumerate(rows):
        low, high = BACKING, max(back_wall, PLATE_THICKNESS)+.2
        half = CHANNEL_HALF_HEIGHT
        guide = depth_prism([(row-half, low), (row+half, low),
                            (row+half+high-low, high), (row-half, high)],
                           -half_width-.2, TAIL_END)
        for side in (-1, 1):
            cuts.extend((handed(guide, side),
                         mouth_seat(row, half_width, open_back=True, back_wall=back_wall, side=side)))
            if i == 0:
                cuts.append(latch_pocket(row, half_width, open_back=True, back_wall=back_wall, side=side))
    if len(rows) > 1:
        cuts.extend(connector_seat(half_width, back_wall, True, rows, side) for side in (-1, 1))
    return Compound(cuts)


def connector_seat(half_width, back_wall, open_back, rows, side):
    """Only a shallow outside-edge rebate connects the two blind pockets."""
    height = back_wall-BACKING if open_back else CHANNEL_DEPTH
    pieces = [Pos(a+6-.1, -half_width-.2, BACKING)*Box(
        b-a-12+.2, MOUTH_LENGTH+.3, height+.1,
        align=(Align.MIN, Align.MIN, Align.MIN)) for a, b in zip(rows, rows[1:])]
    return handed(Compound(pieces), side) if pieces else Compound()


def make_carrier(half_width=clip.WIDTH/2, back_wall=2.4, *, tooth=True, side=-1, open_back=None):
    """A two-magnet frame, shaped tail cover and solid overlapping entrance cap."""
    open_back = half_width > clip.WIDTH/2+.01 if open_back is None else open_back
    start = -half_width
    half = CARRIER_HEIGHT/2
    beam_inner = -half+LATCH_BEAM
    frame = Pos(0, (start+CARRIER_END)/2)*extrude(
        RectangleRounded(CARRIER_HEIGHT, CARRIER_END-start, .3),
        amount=CARRIER_THICKNESS)
    tail_height = back_wall-INSTALL_Z if open_back else CARRIER_THICKNESS
    if tail_height < 1.2:
        raise ValueError('Keep at least 1.2 mm thickness in the recessed carrier tail')
    if open_back:
        frame -= Pos(-half-1, start-.1, tail_height)*Box(
            CARRIER_HEIGHT+2, TAIL_END-start+.1, CARRIER_THICKNESS+.3,
            align=(Align.MIN, Align.MIN, Align.MIN))
        # Fill the angled guide all the way to the wallet's back surface.
        guide = depth_prism([(-CHANNEL_HALF_HEIGHT+.1, 0), (CHANNEL_HALF_HEIGHT-.1, 0),
                             (CHANNEL_HALF_HEIGHT-.1+tail_height, tail_height),
                             (-CHANNEL_HALF_HEIGHT+.1, tail_height)], start, TAIL_END)
        frame = frame.fuse(guide)
        # The open wallet guide becomes a peaked tunnel at the plate edge.
        # Close that inner mouth as well as the outer wallet-wall entrance.
        peak_half = CHANNEL_HALF_HEIGHT-PLATE_ENTRY_SIDE_CLEARANCE
        plug = depth_prism([(-peak_half, 0), (peak_half, 0),
                            (peak_half+CHANNEL_DEPTH/2, CHANNEL_DEPTH/2),
                            (peak_half, CHANNEL_DEPTH), (-peak_half, CHANNEL_DEPTH)],
                           TAIL_END, TAIL_END+PLATE_ENTRY_PLUG_LENGTH)
        frame = frame.fuse(plug)
    head = depth_prism(mouth_profile(back_wall, open_back), start, start+MOUTH_LENGTH)
    frame = frame.fuse(head)
    cut_height = max(CARRIER_THICKNESS, back_wall-BACKING, CHANNEL_DEPTH)+.2
    for y in LEFT_MAGNET_Y:
        frame -= Pos(0, y, -.1)*extrude(
            RectangleRounded(*WINDOW_SIZE, .2), amount=CARRIER_THICKNESS+.2)
        # Diagonal fingers flex in the bed plane. Their curved entries
        # retain a real ledge at 0.2 mm layer centres.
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
            tip = (sign*(edge-MAGNET_CATCH_REACH), CATCH_UNDERSIDE)
            top = (sign*edge, CARRIER_THICKNESS)
            with BuildLine() as outline:
                Polyline(tip, (sign*(edge+.3), CATCH_UNDERSIDE),
                         (sign*(edge+.3), CARRIER_THICKNESS), top)
                Bezier(top, (tip[0], (CATCH_UNDERSIDE+CARRIER_THICKNESS)/2), tip)
            lip = make_face(outline.edges())
            lip_x = span/2-.4-1.6 if sign > 0 else -span/2+.4
            frame = frame.fuse(Pos(lip_x, y, 0)*extrude(
                Plane.YZ*lip, amount=1.6, dir=(1, 0, 0)))
            # Corner stops leave most of each magnet face open.
            for x in (-4.2, 4.2):
                frame = frame.fuse(Pos(x, y+sign*(edge-.05), 0)*Box(
                    1.2, .8, STOP_THICKNESS,
                    align=(Align.CENTER, Align.CENTER, Align.MIN)))
    # The slit and transverse relief free an 8.5 mm arm; its inboard end
    # stays joined to the frame. The tooth flexes 0.25 mm past the entry.
    frame -= Pos(beam_inner, -half_width+.6, -.1)*Box(
        .4, LATCH_LENGTH+.4, cut_height, align=(Align.MIN, Align.MIN, Align.MIN))
    frame -= Pos(-half-.8, -half_width+.6, -.1)*Box(
        LATCH_BEAM+1.2, .4, cut_height, align=(Align.MIN, Align.MIN, Align.MIN))
    if tooth:
        bead = extrude(Polygon((-half+.2, -half_width+2), (-half-LATCH_REACH, -half_width+2),
                               (-half-LATCH_REACH, -half_width+2.15), (-half, -half_width+3.6),
                               (-half+.2, -half_width+3.6), align=None),
                       amount=CARRIER_THICKNESS, dir=(0, 0, 1))
        if open_back:
            bead -= Pos(-half-1, start-.1, tail_height)*Box(
                CARRIER_HEIGHT+2, TAIL_END-start+.1, CARRIER_THICKNESS+.3,
                align=(Align.MIN, Align.MIN, Align.MIN))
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
    height = back_wall-BACKING if open_back else CHANNEL_DEPTH
    pieces.extend(Pos(a+6, -half_width, 0)*Box(
        b-a-12, MOUTH_LENGTH, height, align=(Align.MIN, Align.MIN, Align.MIN))
                  for a, b in zip(rows, rows[1:]))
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
    rows, height = (8.0, 30.0), 40.0
    body = Pos(height/2, 0, 0)*Box(height, wallet_width, back_wall,
                                   align=(Align.CENTER, Align.CENTER, Align.MIN))
    raised = Pos(height/2, 0, back_wall)*Box(
        height, clip.WIDTH, PLATE_THICKNESS-back_wall,
        align=(Align.CENTER, Align.CENTER, Align.MIN))
    body = body.fuse(raised)-plate_cavities(latch=False, rows=rows)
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
