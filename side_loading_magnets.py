"""Sliding four-magnet carriers for the native wallet's recessed money clip.

Coordinates follow magnetic_money_clip: X is jaw length (upright height),
Y is across the jaw and the loading direction, Z is plate thickness.
Carrier geometry is returned flat on Z=0; install it at Z=0.9 mm.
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
INSTALL_Z = BACKING+.1
MAGNET_SEAT_Z = .3
STOP_THICKNESS = .2
CATCH_UNDERSIDE = CARRIER_THICKNESS-.2
MAGNET_CATCH_BEAM = .8
MAGNET_CATCH_REACH = .25
MAGNET_CATCH_LENGTH = 5.6
CARRIER_END = clip.WIDTH/2-1.1
CHANNEL_END = CARRIER_END+.2
WINDOW_SIZE = (clip.MAGNET_LENGTH+.2, clip.MAGNET_WIDTH+.2)
LATCH_BEAM = .8
LATCH_LENGTH = 8.5
LATCH_REACH = .45
TAIL_INSET = .1
MAGNET_Y = tuple(sorted({y for _, y in clip.MAGNET_CENTRES}))


def depth_prism(points, start, end):
    """Extrude an X/Z section along the loading direction Y."""
    return Pos(0, end, 0)*extrude(Plane.XZ*Polygon(*points, align=None),
                                amount=end-start, dir=(0, -1, 0))


def row_channel(row):
    """45-degree peaked roof closes the upright tunnel without a long bridge."""
    low, high = BACKING, BACKING+CHANNEL_DEPTH
    half = CHANNEL_HALF_HEIGHT
    return depth_prism([(row-half, low), (row+half, low),
                        (row+half+CHANNEL_DEPTH/2, (low+high)/2),
                        (row+half, high), (row-half, high)],
                       -clip.WIDTH/2-.2, CHANNEL_END)


def latch_pocket(row, half_width, *, open_back=False, back_wall=2.4):
    """Recess for the carrier's downward tooth, with a positive withdrawal stop."""
    top = max(back_wall+.2, BACKING+CHANNEL_DEPTH) if open_back else BACKING+CHANNEL_DEPTH
    return Pos(row-CARRIER_HEIGHT/2-LATCH_REACH-.2, -half_width+1.8, BACKING)*Box(
        .8, 2.0, top-BACKING, align=(Align.MIN, Align.MIN, Align.MIN))


def plate_cavities(*, latch=True, rows=clip.MAGNET_ROWS):
    return Compound([shape for row in rows
                     for shape in ((row_channel(row), latch_pocket(row, clip.WIDTH/2))
                                   if latch else (row_channel(row),))])


def access_cavities(half_width, back_wall, *, rows=clip.MAGNET_ROWS):
    """Open guides extend through the wallet rim; upper edges climb at 45 degrees."""
    if back_wall < 2.2:
        raise ValueError('Side loading needs at least a 2.2 mm wallet back wall')
    cuts = []
    for row in rows:
        low, high = BACKING, max(back_wall, PLATE_THICKNESS)+.2
        half = CHANNEL_HALF_HEIGHT
        cuts.append(depth_prism([(row-half, low), (row+half, low),
                                 (row+half+high-low, high), (row-half, high)],
                                -half_width-.2, -clip.WIDTH/2+.2))
        cuts.append(latch_pocket(row, half_width, open_back=True, back_wall=back_wall))
    return Compound(cuts)


def make_carrier(half_width=clip.WIDTH/2, back_wall=2.4, *, tooth=True):
    """One printable frame; a lower 0.8 mm beam locks it at the outside edge."""
    start = -half_width+.1
    half = CARRIER_HEIGHT/2
    beam_inner = -half+LATCH_BEAM
    frame = Pos(0, (start+CARRIER_END)/2)*extrude(
        RectangleRounded(CARRIER_HEIGHT, CARRIER_END-start, .3),
        amount=CARRIER_THICKNESS)
    tail_height = back_wall-TAIL_INSET-INSTALL_Z
    if tail_height < 1.2:
        raise ValueError('Keep at least 1.2 mm thickness in the recessed carrier tail')
    if tail_height < CARRIER_THICKNESS:
        frame -= Pos(-half-1, start-.1, tail_height)*Box(
            CARRIER_HEIGHT+2, -CARRIER_END-start+.1, CARRIER_THICKNESS,
            align=(Align.MIN, Align.MIN, Align.MIN))
    for y in MAGNET_Y:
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
            if sign < 0 and y+end+CARRIER_END < .8:
                end = -CARRIER_END-y-.1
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
        .4, LATCH_LENGTH+.4, CARRIER_THICKNESS+.2, align=(Align.MIN, Align.MIN, Align.MIN))
    frame -= Pos(-half-.8, -half_width+.6, -.1)*Box(
        LATCH_BEAM+1.2, .4, CARRIER_THICKNESS+.2, align=(Align.MIN, Align.MIN, Align.MIN))
    if tooth:
        bead = extrude(Polygon((-half+.2, -half_width+2), (-half-LATCH_REACH, -half_width+2),
                               (-half-LATCH_REACH, -half_width+2.15), (-half, -half_width+3.6),
                               (-half+.2, -half_width+3.6), align=None),
                       amount=CARRIER_THICKNESS, dir=(0, 0, 1))
        if tail_height < CARRIER_THICKNESS:
            bead -= Pos(-half-1, start-.1, tail_height)*Box(
                CARRIER_HEIGHT+2, -CARRIER_END-start+.1, CARRIER_THICKNESS,
                align=(Align.MIN, Align.MIN, Align.MIN))
        frame = frame.fuse(bead)
    # A nail/tool can catch this recessed ledge without a projecting handle.
    frame -= Pos(-1.5, start-.1, min(tail_height, CARRIER_THICKNESS)-.4)*Box(
        3, 1.5, .5, align=(Align.MIN, Align.MIN, Align.MIN))
    frame.label, frame.color = 'PLA - Sliding four-magnet carrier', Color(.90, .65, .20)
    if not frame.is_valid or len(frame.solids()) != 1:
        raise ValueError('Magnet carrier must be one valid solid')
    return frame


def magnets(row):
    result = []
    for y in MAGNET_Y:
        magnet = Pos(row, y, INSTALL_Z+MAGNET_SEAT_Z)*Box(
            clip.MAGNET_LENGTH, clip.MAGNET_WIDTH, clip.MAGNET_THICKNESS,
            align=(Align.CENTER, Align.CENTER, Align.MIN))
        magnet.label, magnet.color = 'Inspection only - 10 x 5 x 2 mm magnet', Color(.65, .67, .69)
        result.append(magnet)
    return result


def make_fit_test(wallet_width=58.98, back_wall=2.4):
    """An upright, one-row wallet-wall sample plus its flat printable carrier."""
    if wallet_width < clip.WIDTH+2 or not 2.2 <= back_wall <= 3:
        raise ValueError('Fit test needs wallet width >= 39 mm and back wall 2.2..3.0 mm')
    half = wallet_width/2
    row, height = 8.0, 18.0
    body = Pos(height/2, 0, 0)*Box(height, wallet_width, back_wall,
                                   align=(Align.CENTER, Align.CENTER, Align.MIN))
    raised = Pos(height/2, 0, back_wall)*Box(
        height, clip.WIDTH, PLATE_THICKNESS-back_wall,
        align=(Align.CENTER, Align.CENTER, Align.MIN))
    body = body.fuse(raised)-plate_cavities(latch=False, rows=(row,))
    body -= access_cavities(half, back_wall, rows=(row,))
    upright = Rot(0, 0, -90)*Rot(0, -90, 0)*body
    upright.label, upright.color = 'PLA - Upright recessed magnet-loading fit test', Color(.43, .61, .75)
    carrier = Pos(half+9.45, half+2, 0)*make_carrier(half, back_wall)
    carrier.label = 'PLA - Fit-test four-magnet carrier'
    return upright, carrier


def main():
    import argparse
    from pathlib import Path
    parser = argparse.ArgumentParser(description='Print one carrier and recessed loading groove before the wallet.')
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
    print(f'Fit test exported to {args.output}; use four 10 x 5 x 2 mm magnets.')


if __name__ == '__main__':
    main()
