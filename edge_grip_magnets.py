"""Direct side loading for two 20 x 10 x 2 mm magnets on each clip face.

Coordinates match magnetic_money_clip: X is upright jaw length, Y is the
loading direction, and Z is plate thickness. Grips and release catches
are part of the plate; there are no loose carriers or covers.
"""
from math import isfinite, sqrt

from build123d import (
    Align, Bezier, Box, BuildLine, Color, Compound, Mesher, Plane, Polygon,
    Polyline, Pos, Rectangle, Rot, export_step, extrude, fillet, loft,
    make_face, offset,
)

import magnetic_money_clip as clip
from side_loading_magnets import depth_prism, handed

MAGNET_SIZE = (20.0, 10.0, 2.0)
BACKING = .8
FACE_SKIN = .8
CHANNEL_DEPTH = 2.2
PLATE_THICKNESS = 3.8
MAGNET_ROW = 40.0
CENTER_SPINE_WIDTH = 3.0
CHANNEL_END = -CENTER_SPINE_WIDTH/2
CHANNEL_HALF_HEIGHT = MAGNET_SIZE[0]/2+.1
MAGNET_Y = -(CENTER_SPINE_WIDTH/2+.1+MAGNET_SIZE[1]/2)
MAGNET_OUTER_Y = MAGNET_Y-MAGNET_SIZE[1]/2
MAGNET_LOW_X = MAGNET_ROW-MAGNET_SIZE[0]/2
MAGNET_SEAT_Z = PLATE_THICKNESS-FACE_SKIN-MAGNET_SIZE[2]
ENTRY_Y = -clip.WIDTH/2
GRIP_INTERFERENCE = .05
GRIP_HEIGHT = MAGNET_SEAT_Z-BACKING+GRIP_INTERFERENCE
BEAM_WIDTH = .8
BEAM_Z = BACKING+.3
BEAM_DEPTH = CHANNEL_DEPTH-.6
ARCH_PEAK_X = MAGNET_LOW_X-.7
ARCH_APEX_Y = MAGNET_OUTER_Y-1.2
ARCH_BASE_X = ARCH_PEAK_X-5.7
ROOT_X = ARCH_BASE_X+.2
RELIEF = .3
TOOTH_MAX_X = MAGNET_LOW_X+.4
TOOTH_STOP_Y = MAGNET_OUTER_Y-.2
RELEASE_TRAVEL = .6
TOOL_THICKNESS = .4
TOOL_WIDTH = 1.2
TOOL_CONTACT_X = MAGNET_LOW_X-1.1
TOOL_TIP_Y = MAGNET_OUTER_Y-1.8
FIT_HEIGHT = 58.0


def channel(side=-1):
    low, high = BACKING, PLATE_THICKNESS-FACE_SKIN
    half = CHANNEL_HALF_HEIGHT
    return handed(depth_prism([
        (MAGNET_ROW-half, low), (MAGNET_ROW+half, low),
        (MAGNET_ROW+half+CHANNEL_DEPTH/2, (low+high)/2),
        (MAGNET_ROW+half, high), (MAGNET_ROW-half, high),
    ], ENTRY_Y-.2, CHANNEL_END), side)


def tooth_profile():
    tooth = Polygon(
        (MAGNET_LOW_X-1.7, MAGNET_OUTER_Y-2.2),
        (MAGNET_LOW_X-1.7, MAGNET_OUTER_Y-1.6),
        (MAGNET_LOW_X-.3, TOOTH_STOP_Y),
        (TOOTH_MAX_X, TOOTH_STOP_Y),
        (TOOTH_MAX_X, MAGNET_OUTER_Y-.8), align=None)
    pad = Polygon((MAGNET_LOW_X-1.7, MAGNET_OUTER_Y-2.2),
                  (MAGNET_LOW_X-1.7, MAGNET_OUTER_Y-1.6),
                  (TOOL_CONTACT_X, TOOL_TIP_Y),
                  (TOOL_CONTACT_X, TOOL_TIP_Y-.5), align=None)
    return tooth+pad


def latch(side=-1):
    """Two 45-degree spring arms meet below an insertion-ramp catch.

    Both roots start on solid material. Each arm grows at 45 degrees in
    the upright print, closing a very short gap beneath the arch crown.
    """
    span = ARCH_PEAK_X-ARCH_BASE_X
    outer = Polygon((ARCH_BASE_X, ARCH_APEX_Y-span),
                    (ARCH_PEAK_X, ARCH_APEX_Y),
                    (ARCH_BASE_X, ARCH_APEX_Y+span), align=None)
    inner_peak = ARCH_PEAK_X-BEAM_WIDTH*sqrt(2)
    inner_base = ARCH_BASE_X-.6
    inner_span = inner_peak-inner_base
    inner = Polygon((inner_base, ARCH_APEX_Y-inner_span),
                    (inner_peak, ARCH_APEX_Y),
                    (inner_base, ARCH_APEX_Y+inner_span), align=None)
    beam = extrude(outer-inner, amount=BEAM_DEPTH, dir=(0, 0, 1))
    tooth = extrude(tooth_profile(), amount=BEAM_DEPTH, dir=(0, 0, 1))
    return handed(Pos(0, 0, BEAM_Z)*beam.fuse(tooth), side)


def latch_relief(side=-1):
    # Keep a real floor under the installed magnet. Only the small catch
    # clearance reaches its outside corner; the arch stays below it.
    top = ARCH_PEAK_X+RELIEF*sqrt(2)
    bottom = ROOT_X
    half = top-bottom
    space = Polygon((bottom, ARCH_APEX_Y-half), (top, ARCH_APEX_Y),
                    (bottom, ARCH_APEX_Y+half), align=None)
    arch = Pos(0, 0, BACKING)*extrude(space, amount=CHANNEL_DEPTH, dir=(0, 0, 1))
    catch = Pos(0, 0, BACKING)*extrude(
        offset(tooth_profile(), amount=.5), amount=CHANNEL_DEPTH, dir=(0, 0, 1))
    return handed(arch.fuse(catch), side)


def tool_channel(half_width=clip.WIDTH/2, side=-1):
    low = MAGNET_LOW_X-1.9
    high = MAGNET_LOW_X-.6
    low_z, high_z = BACKING+.2, PLATE_THICKNESS-FACE_SKIN-.2
    middle = (low_z+high_z)/2
    profile = [(low, low_z), (high, low_z),
               (high+(high_z-low_z)/2, middle),
               (high, high_z), (low, high_z)]
    return handed(depth_prism(profile, -half_width-.2, TOOL_TIP_Y+.4), side)


def plate_cavities():
    return Compound([shape for side in (-1, 1)
                     for shape in (channel(side), latch_relief(side), tool_channel(side=side))])


def grip_ribs(side=-1, interference=GRIP_INTERFERENCE):
    """Shallow tapered ribs flex the 0.8 mm skin by a small interference.

    These are supported thickenings of the wall, not thin freestanding
    tabs. Both insertion ramps and upright overhangs are at most 45 degrees.
    """
    if not isfinite(interference) or not 0 <= interference <= .15:
        raise ValueError('Use rib interference between 0 and 0.15 mm')
    height = MAGNET_SEAT_Z-BACKING+interference
    ribs = []
    for x in (MAGNET_LOW_X+3, MAGNET_LOW_X+17):
        for y in (MAGNET_OUTER_Y+2, MAGNET_Y+MAGNET_SIZE[1]/2-2):
            ribs.append(handed(loft([
                Pos(x, y, BACKING-.02)*Rectangle(2.0, 1.4),
                Pos(x, y, BACKING+height)*Rectangle(1.0, .4),
            ], ruled=True), side))
    return ribs


def plate_features(interference=GRIP_INTERFERENCE):
    return Compound([shape for side in (-1, 1)
                     for shape in [latch(side), *grip_ribs(side, interference)]])


def magnets(side=None):
    result = []
    for handed_side in ((-1, 1) if side is None else (side,)):
        magnet = handed(Pos(MAGNET_ROW, MAGNET_Y, MAGNET_SEAT_Z)*Box(
            *MAGNET_SIZE, align=(Align.CENTER, Align.CENTER, Align.MIN)), handed_side)
        magnet.label, magnet.color = 'Inspection only - 20 x 10 x 2 mm magnet', Color(.66, .68, .71)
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
    lower_half = MAGNET_ROW-(MAGNET_LOW_X-1.9)
    spread = 1.55*rise
    with BuildLine() as outline:
        Polyline((-lower_half, BACKING), (half, BACKING))
        Bezier((half, BACKING), (half+spread/3, BACKING),
               (half+2*spread/3, guide_top), (half+spread, guide_top))
        Polyline((half+spread, guide_top), (half+spread+1, guide_top),
                 (half+spread+1, guide_top+.2), (-lower_half-spread-1, guide_top+.2),
                 (-lower_half-spread-1, guide_top), (-lower_half-spread, guide_top))
        Bezier((-lower_half-spread, guide_top), (-lower_half-2*spread/3, guide_top),
               (-lower_half-spread/3, BACKING), (-lower_half, BACKING))
    guide = Pos(MAGNET_ROW, ENTRY_Y, 0)*extrude(
        Plane.XZ*make_face(outline.edges()), amount=half_width+ENTRY_Y+.2, dir=(0, -1, 0))
    return Compound([handed(guide, side) for side in (-1, 1)]
                    +[tool_channel(half_width, side) for side in (-1, 1)])


def round_wallet_access_edges(body, half_width, back_wall, radius=.6):
    if radius == 0:
        return body
    radius = min(radius, .25, (back_wall-BACKING)/2)
    span = max(CHANNEL_HALF_HEIGHT, MAGNET_ROW-(MAGNET_LOW_X-1.9))+1.55*(back_wall+.2-BACKING)+1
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


def make_fit_test(wallet_width=58.98, back_wall=2.4, interference=GRIP_INTERFERENCE):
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
    body = body.fuse(placement*plate_features(interference))
    if not body.is_valid or len(body.solids()) != 1:
        raise ValueError('The direct-magnet fit test must be one connected solid')
    bottom = ARCH_BASE_X-2
    window = Pos(bottom, -half-1, -1)*Box(FIT_HEIGHT-bottom+1, wallet_width+2,
                                       max(back_wall, PLATE_THICKNESS)+2,
                                       align=(Align.MIN, Align.MIN, Align.MIN))
    body = body & window
    shift = Pos(-bottom, 0, 0)
    upright = Rot(0, 0, -90)*Rot(0, -90, 0)*shift*body
    upright.label, upright.color = 'PLA - Upright 20 x 10 edge-grip fit test', Color(.43, .61, .75)
    return upright, shift*placement


def design_report(interference=GRIP_INTERFERENCE):
    return {'type': 'edge', 'variant': '20x10x2 direct edge grip',
            'magnet_size_mm': list(MAGNET_SIZE), 'magnet_count': 4,
            'magnets_per_plate': 2, 'carrier_count': 0, 'inserts_per_plate': 0,
            'center_spine_width_mm': CENTER_SPINE_WIDTH,
            'magnet_centres_across_width_mm': [MAGNET_Y, -MAGNET_Y],
            'magnet_row_mm': MAGNET_ROW, 'backing_mm': BACKING,
            'money_face_skin_mm': FACE_SKIN, 'channel_depth_mm': CHANNEL_DEPTH,
            'plate_thickness_mm': PLATE_THICKNESS,
            'minimum_magnet_to_money_face_mm': FACE_SKIN,
            'magnet_retention': 'integral tapered grip ribs and two-root arch catch',
            'rib_interference_mm': interference,
            'latch_engagement_mm': TOOTH_MAX_X-MAGNET_LOW_X,
            'release_travel_mm': RELEASE_TRAVEL,
            'release_tool_example_mm': [TOOL_WIDTH, TOOL_THICKNESS],
            'access': 'one direct-loading opening on each side of each plate',
            'upright_channel_roof_degrees': 45,
            'upright_latch_arm_degrees': 45, 'loose_printed_parts': 0}


def main(argv=None):
    import argparse
    import json
    from pathlib import Path
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--wallet-width', type=float, default=58.98)
    parser.add_argument('--back-wall', type=float, default=2.4)
    parser.add_argument('--interference', type=float, default=GRIP_INTERFERENCE)
    parser.add_argument('--output', type=Path, default=Path('output/edge_grip_fit_test'))
    parser.add_argument('--view', action='store_true')
    parser.add_argument('--view-state', choices=('print', 'loaded'), default='print')
    args = parser.parse_args(argv)
    body, placement = make_fit_test(args.wallet_width, args.back_wall, args.interference)
    args.output.mkdir(parents=True, exist_ok=True)
    export_step(body, args.output/'edge_grip_fit_test.step')
    mesh = Mesher()
    mesh.add_shape(body, linear_deflection=.01)
    mesh.write(args.output/'edge_grip_fit_test.3mf')
    mesh.write(args.output/'edge_grip_fit_test.stl')
    turn = Rot(0, 0, -90)*Rot(0, -90, 0)
    loaded = Compound(children=[body, *[turn*placement*m for m in magnets()]])
    export_step(loaded, args.output/'edge_grip_loaded.step')
    report = {'magnet_size_mm': list(MAGNET_SIZE), 'magnet_count': 2,
              'plate_thickness_mm': PLATE_THICKNESS, 'face_skin_mm': FACE_SKIN,
              'backing_mm': BACKING, 'rib_interference_mm': args.interference,
              'release_travel_mm': RELEASE_TRAVEL, 'loose_printed_parts': 0,
              'notes': ['Print upright, with support disabled in both loading channels.',
                        'Fit and release force need a trial with the actual magnets and filament.',
                        'Press the catch down through the side tool groove.',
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
