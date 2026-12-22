"""Direct side loading for two 20 x 10 x 1 mm magnets per face.

Coordinates match magnetic_money_clip: X is upright jaw length, Y is the
loading direction, and Z is plate thickness. Smooth, nominal-thickness
pockets hold the magnets by friction, with no catches, carriers or covers.
"""
from math import isfinite

from build123d import (
    Align, Bezier, Box, BuildLine, Color, Compound, Mesher, Plane,
    Polyline, Pos, Rot, export_step, extrude, fillet,
    make_face,
)

import magnetic_money_clip as clip
from side_loading_magnets import depth_prism, handed

MAGNET_SIZE = (20.0, 10.0, 1.0)
BACKING = .6    # Wall behind the magnet, away from the bills.
FACE_SKIN = .6  # Wall between the magnet and the bills.
CHANNEL_DEPTH = MAGNET_SIZE[2]  # Exact nominal thickness, without friction ribs.
PLATE_THICKNESS = round(BACKING+CHANNEL_DEPTH+FACE_SKIN, 2)
MAGNET_ROW = 40.0
# Keep the seated magnets clear of the finger recesses without narrowing
# the solid centre rib.
MAGNET_ENTRY_RECESS = 2.0
END_CLEARANCE = .1
CENTER_SPINE_WIDTH = round(clip.WIDTH-2*(MAGNET_SIZE[1]+MAGNET_ENTRY_RECESS+END_CLEARANCE), 2)
CHANNEL_END = -CENTER_SPINE_WIDTH/2
CHANNEL_HALF_HEIGHT = MAGNET_SIZE[0]/2+.1
MAGNET_Y = -(CENTER_SPINE_WIDTH/2+END_CLEARANCE+MAGNET_SIZE[1]/2)
MAGNET_SEAT_Z = BACKING
ENTRY_Y = -clip.WIDTH/2
CHANNEL_FLOOR_X = MAGNET_ROW-CHANNEL_HALF_HEIGHT
FIT_HEIGHT = 58.0
FIT_BOTTOM_X = CHANNEL_FLOOR_X-3


def channel(side=-1):
    low, high = BACKING, PLATE_THICKNESS-FACE_SKIN
    half = CHANNEL_HALF_HEIGHT
    return handed(depth_prism([
        (MAGNET_ROW-half, low), (MAGNET_ROW+half, low),
        (MAGNET_ROW+half, high), (MAGNET_ROW-half, high),
    ], ENTRY_Y-.2, CHANNEL_END), side)


def plate_cavities():
    return Compound([channel(side) for side in (-1, 1)])


def magnets(side=None):
    result = []
    for handed_side in ((-1, 1) if side is None else (side,)):
        magnet = handed(Pos(MAGNET_ROW, MAGNET_Y, MAGNET_SEAT_Z)*Box(
            *MAGNET_SIZE, align=(Align.CENTER, Align.CENTER, Align.MIN)), handed_side)
        magnet.label, magnet.color = f'Inspection only - 20 x 10 x {MAGNET_SIZE[2]:g} mm magnet', Color(.66, .68, .71)
        result.append(magnet)
    return result


def access_cavities(half_width, back_wall):
    if not isfinite(back_wall) or not 2.2 <= back_wall <= PLATE_THICKNESS+1e-6:
        raise ValueError(f'Local wall depth must be between 2.2 and {PLATE_THICKNESS} mm')
    # Finish beyond the face so the guide crosses its outer round cleanly.
    # A tangent ending exactly on a flush plate produces degenerate mesh
    # triangles where the wallet's face and side rounds meet the guide.
    guide_top = back_wall+.2
    rise = guide_top-BACKING
    half = CHANNEL_HALF_HEIGHT
    spread = 1.55*rise
    with BuildLine() as outline:
        Polyline((-half, BACKING), (half, BACKING))
        Bezier((half, BACKING), (half+spread/3, BACKING),
               (half+2*spread/3, guide_top), (half+spread, guide_top))
        Polyline((half+spread, guide_top), (half+spread+1, guide_top),
                 (half+spread+1, guide_top+.2), (-half-spread-1, guide_top+.2),
                 (-half-spread-1, guide_top), (-half-spread, guide_top))
        Bezier((-half-spread, guide_top), (-half-2*spread/3, guide_top),
               (-half-spread/3, BACKING), (-half, BACKING))
    guide = Pos(MAGNET_ROW, ENTRY_Y, 0)*extrude(
        Plane.XZ*make_face(outline.edges()), amount=half_width+ENTRY_Y+.2, dir=(0, -1, 0))
    return Compound([handed(guide, side) for side in (-1, 1)])


def round_wallet_access_edges(body, half_width, back_wall, radius=.6):
    if radius == 0:
        return body
    radius = min(radius, .25, (back_wall-BACKING)/2)
    span = CHANNEL_HALF_HEIGHT+1.55*(back_wall+.2-BACKING)+1
    rims = []
    for edge in body.edges():
        bounds = edge.bounding_box()
        for side in (-1, 1):
            if (abs(bounds.min.Y-side*half_width) < 1e-5
                    and abs(bounds.max.Y-side*half_width) < 1e-5
                    and bounds.min.X >= MAGNET_ROW-span-1e-5
                    and bounds.max.X <= MAGNET_ROW+span+1e-5
                    and bounds.min.Z >= BACKING-1e-5
                    and bounds.max.Z <= back_wall+1e-5):
                rims.append(edge)
    if not rims:
        raise ValueError('No outside wallet loading edges were found')
    return fillet(rims, radius)


def make_fit_test(wallet_width=58.98, back_wall=PLATE_THICKNESS):
    if wallet_width < clip.WIDTH+2 or not isfinite(wallet_width):
        raise ValueError('Fit-test wallet width must be at least 39 mm')
    half = wallet_width/2
    body = Pos(FIT_HEIGHT/2, 0, 0)*Box(FIT_HEIGHT, wallet_width, back_wall,
                                     align=(Align.CENTER, Align.CENTER, Align.MIN))
    if back_wall < PLATE_THICKNESS:
        body = body.fuse(Pos(FIT_HEIGHT/2, 0, back_wall)*Box(
            FIT_HEIGHT, clip.WIDTH, PLATE_THICKNESS-back_wall,
            align=(Align.CENTER, Align.CENTER, Align.MIN)))
    placement = Pos(0, 0, max(0, back_wall-PLATE_THICKNESS))
    depth = min(back_wall, PLATE_THICKNESS)
    body = body-placement*plate_cavities()-placement*access_cavities(half, depth)
    body = placement*round_wallet_access_edges(placement.inverse()*body, half, depth)
    if not body.is_valid or len(body.solids()) != 1:
        raise ValueError('The direct-magnet fit test must be one connected solid')
    bottom = FIT_BOTTOM_X
    window = Pos(bottom, -half-1, -1)*Box(FIT_HEIGHT-bottom+1, wallet_width+2,
                                       max(back_wall, PLATE_THICKNESS)+2,
                                       align=(Align.MIN, Align.MIN, Align.MIN))
    body = body & window
    shift = Pos(-bottom, 0, 0)
    upright = Rot(0, 0, -90)*Rot(0, -90, 0)*shift*body
    upright.label, upright.color = 'PLA - Upright 20 x 10 friction-fit test', Color(.43, .61, .75)
    return upright, shift*placement


def design_report():
    return {'type': 'edge', 'variant': f'20x10x{MAGNET_SIZE[2]:g} smooth friction-fit pocket',
            'magnet_size_mm': list(MAGNET_SIZE), 'magnet_count': 4,
            'magnets_per_plate': 2, 'carrier_count': 0, 'inserts_per_plate': 0,
            'center_spine_width_mm': CENTER_SPINE_WIDTH,
            'magnet_entry_recess_mm': MAGNET_ENTRY_RECESS,
            'loading_channel_length_mm': round(CHANNEL_END-ENTRY_Y, 2),
            'magnet_centres_across_width_mm': [MAGNET_Y, -MAGNET_Y],
            'magnet_row_mm': MAGNET_ROW, 'backing_mm': BACKING,
            'money_face_skin_mm': FACE_SKIN, 'channel_depth_mm': CHANNEL_DEPTH,
            'plate_thickness_mm': PLATE_THICKNESS,
            'minimum_magnet_to_money_face_mm': FACE_SKIN,
            'magnet_retention': 'friction between smooth pocket faces',
            'nominal_thickness_clearance_mm': 0.0,
            'friction_rib_count': 0,
            'access': 'one direct-loading opening on each side of each plate',
            'magnet_pocket_roof': 'flat bridge',
            'magnet_pocket_bridge_span_mm': CHANNEL_DEPTH,
            'loose_printed_parts': 0}


def main(argv=None):
    import argparse
    import json
    from pathlib import Path
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--wallet-width', type=float, default=58.98)
    parser.add_argument('--back-wall', type=float, default=PLATE_THICKNESS)
    parser.add_argument('--output', type=Path, default=Path('output/edge_grip_fit_test'))
    parser.add_argument('--view', action='store_true')
    parser.add_argument('--view-state', choices=('print', 'loaded'), default='print')
    args = parser.parse_args(argv)
    body, placement = make_fit_test(args.wallet_width, args.back_wall)
    args.output.mkdir(parents=True, exist_ok=True)
    export_step(body, args.output/'edge_grip_fit_test.step')
    mesh = Mesher()
    mesh.add_shape(body, linear_deflection=.01)
    mesh.write(args.output/'edge_grip_fit_test.3mf')
    mesh.write(args.output/'edge_grip_fit_test.stl')
    turn = Rot(0, 0, -90)*Rot(0, -90, 0)
    loaded = Compound(children=[body, *[turn*placement*m for m in magnets()]])
    export_step(loaded, args.output/'edge_grip_loaded.step')
    report = {**design_report(), 'magnet_count': 2, 'face_skin_mm': FACE_SKIN,
              'backing_mm': BACKING+max(0, args.back_wall-PLATE_THICKNESS),
              'wallet_wall_mm': args.back_wall,
              'notes': ['Print upright, with support disabled in both loading channels.',
                        f'The flat magnet-pocket roofs bridge {CHANNEL_DEPTH:g} mm between the rigid skins.',
                        f'The smooth pocket matches the {MAGNET_SIZE[2]:g} mm magnet thickness; actual fit depends on print and magnet tolerances.',
                        'Use variable-width walls for the 0.6 mm faces.',
                        'Friction and insertion force need a trial with the actual magnets and filament.',
                        'A spare magnet against the outside skin can draw the seated magnet toward the entry for removal.']}
    (args.output/'fit_report.json').write_text(json.dumps(report, indent=2)+'\n')
    print(json.dumps(report, indent=2))
    if args.view:
        from cad_viewer import ViewerConnectionError, show_cad
        try:
            show_cad(loaded if args.view_state == 'loaded' else body,
                     names=['20 x 10 mm direct-magnet fit test'])
        except ViewerConnectionError as exc:
            parser.exit(1, f'Exports saved. {exc}\n')


if __name__ == '__main__':
    main()
