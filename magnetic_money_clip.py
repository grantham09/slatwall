"""Magnetic money clip with a captive print-in-place hinge (millimetres).

Run: uv run magnetic_money_clip.py
View exported STEP: uv run --extra viewer magnetic_money_clip.py --view
Print output/money_clip_print_in_place.stl as oriented, with no supports
inside the hinge. One jaw lies flat and the wallet-side jaw stands upright
at 90 degrees, ready to join an upright wallet. The hinge axis is horizontal.
The axle is fused to the three-knuckle jaw; the other jaw rotates around it.
The jaws close parallel; a second joint in the flat jaw adapts to money thickness.
Gently free the hinge after cooling. Clearances are starting values for PLA+;
verify with your printer before relying on the clip. Install sixteen 10 x 5 x 2 mm
magnets in two rows per jaw, each with its own small snap cap. Both jaws
load from their money-facing sides (top of the flat jaw), so
its outer back stays continuous for wallet mounting. No glue is required.
"""
from pathlib import Path
from build123d import (
    Align, Axis, Box, Circle, Compound, Cylinder, GeomType, Matrix, Plane, Polygon, Pos, RectangleRounded, Rot, Sphere,
    BuildSketch, BuildLine, Bezier, Polyline, make_face,
    extrude, fillet, loft, export_step, export_stl,
)
import argparse
from math import radians, cos, tan, sqrt

# ------- User-adjustable parameters (millimetres) -------
WIDTH = 37.0
BODY_START_X = 5.3
TIP_X = 61.8  # About 1.5 times the previous 41.2 mm reach.
CORNER_RADIUS = 3.0
PLATE_EDGE_RADIUS = 0.6  # Round the outer face rims, not pocket or hinge edges.
PLATE_THICKNESS = 3.4
FINGER_RECESS_WIDTH = 9.0
FINGER_RECESS_REACH = 1.8
FINGER_RECESS_DEPTH = 1.0
JAW_ANGLE = 0.0  # Both clamping faces are parallel; the extra joint adapts to cash.
HINGE_BLEND_RADIUS = 0.9
BED_LAND_RADIUS = 0.3
UPRIGHT_ROOT_RISE = 1.1  # Rise/run across the upright jaw width.

# The tips meet at closure; the moving jaw has clearance toward its root.
# The hinge is only a rotational joint: no flexing of printed jaws.
PIVOT_X = 0.0
PIVOT_Z = PLATE_THICKNESS
KNUCKLE_RADIUS = PLATE_THICKNESS  # Flat jaw and upright curved land remain on the bed
HINGE_END_RADIUS = 0.3
PRIMARY_LAND_HEIGHT = KNUCKLE_RADIUS/3
PRIMARY_LAND_HALF_WIDTH = KNUCKLE_RADIUS*sqrt(5)/3
AXLE_D = 2.4
RADIAL_CLEARANCE = 0.30
PIN_HOLE_D = AXLE_D + 2 * RADIAL_CLEARANCE

# Second captive hinge, before the magnet pockets. Its barrel stays within
# the plate thickness so neither face gets a raised lump.
SECOND_PIVOT_X = 12.0
SECOND_PIVOT_Z = PLATE_THICKNESS/2
SECOND_RADIUS = PLATE_THICKNESS/2
SECOND_END_RADIUS = 0.2
SECOND_LAND_HEIGHT = SECOND_RADIUS/3
SECOND_LAND_HALF_WIDTH = SECOND_RADIUS*sqrt(5)/3
SECOND_AXLE_D = 1.2
SECOND_BORE_D = SECOND_AXLE_D + 2*RADIAL_CLEARANCE
SECOND_MIN_WALL = .6
SECOND_SHOULDER = SECOND_RADIUS + .4

MAGNET_LENGTH = 10.0  # Along the jaw (X).
MAGNET_WIDTH = 5.0    # Across the jaw (Y).
MAGNET_SIZE = (MAGNET_LENGTH, MAGNET_WIDTH)
MAGNET_THICKNESS = 2.0
MAGNET_SKIN = 0.8  # Flat, uninterrupted pocket floor behind each magnet.
MAGNET_POCKET_SIZE = (12.3, 7.3)  # Includes room for the split cap skirt.
MAGNET_POCKET_DEPTH = PLATE_THICKNESS - MAGNET_SKIN
MAGNET_ROWS = (27.0, 49.0)
MAGNET_CENTRES = tuple((x, y) for x in MAGNET_ROWS for y in (-13.5, -4.5, 4.5, 13.5))
CAP_SEAT_SIZE = (12.9, 7.9)
CAP_SEAT_DEPTH = 0.4
CAP_FACE_THICKNESS = 0.4  # Uniform two-layer cover, including the flange.
MAGNET_INSTALL_Z = CAP_FACE_THICKNESS + 0.1
CAP_GROOVE_SIZE = (12.7, 7.7)
CAP_GROOVE_BOTTOM = 1.70
CAP_GROOVE_TOP = 2.35
CAP_FLANGE_SIZE = (12.65, 7.65)
CAP_TAB_THICKNESS = 0.9
CAP_SKIRT_SIZE = (12.1, 7.1)
CAP_SKIRT_INNER_SIZE = (10.3, 5.3)
CAP_BEAD_SIZE = (12.5, 7.5)
CAP_SKIRT_TOP = 2.4
CAP_BEAD_ROOT_Z = 1.6
CAP_BEAD_PEAK_Z = 2.1


def pocket_profile(size):
    """Pointed ends along X become 45-degree roofs on the upright jaw.

    Size gives the magnet's central rectangular space. Each X end adds a
    half-height triangular tip; the top cavity closes gradually instead of
    bridging its full width. The lower, flat jaw retains short roof bridges.
    """
    w, h = size
    return Polygon((-w/2, -h/2), (w/2, -h/2), ((w+h)/2, 0),
                   (w/2, h/2), (-w/2, h/2), (-(w+h)/2, 0), align=None)


def pocket_prism(size, depth):
    return extrude(pocket_profile(size), amount=depth)


def make_magnet_cap():
    """Pointed local snap cap for one 10 x 5 x 2 mm magnet.

    The entire flange is 0.4 mm thick; overall height is 2.4 mm.
    Print flange down, skirt up. The 0.9 mm walls and gradual snap ridge
    avoid thin features and steep cap overhangs. Four open slots split the
    skirt; its bead catches in the matching pointed groove. Physical snap
    force and retention still need a trial with your print settings.
    """
    flange = pocket_prism(CAP_FLANGE_SIZE, CAP_SEAT_DEPTH)
    skirt = Pos(0, 0, CAP_SEAT_DEPTH) * pocket_prism(
        CAP_SKIRT_SIZE, CAP_SKIRT_TOP - CAP_SEAT_DEPTH)
    bead = loft([
        Pos(0, 0, CAP_BEAD_ROOT_Z) * pocket_profile(CAP_SKIRT_SIZE),
        Pos(0, 0, CAP_BEAD_PEAK_Z) * pocket_profile(CAP_BEAD_SIZE),
        Pos(0, 0, CAP_SKIRT_TOP) * pocket_profile(CAP_SKIRT_SIZE),
    ], ruled=True)
    cap = flange.fuse(skirt, bead)
    cap = cap - Pos(0, 0, CAP_FACE_THICKNESS) * pocket_prism(
        CAP_SKIRT_INNER_SIZE, CAP_SKIRT_TOP)
    for sign in (-1, 1):
        x_slot = Pos(sign*(sum(CAP_SKIRT_INNER_SIZE)/2 + 1), 0, CAP_FACE_THICKNESS) * Box(
            3, .8, 3, align=(Align.CENTER, Align.CENTER, Align.MIN))
        y_slot = Pos(0, sign*(CAP_SKIRT_INNER_SIZE[1]/2 + .75), CAP_FACE_THICKNESS) * Box(
            .8, 2, 3, align=(Align.CENTER, Align.CENTER, Align.MIN))
        cap = cap - x_slot - y_slot
    return cap


def magnet_loading_location(money_side=False):
    """Place rear-loading geometry on the money side of the upright body."""
    return (Pos(0, 0, PLATE_THICKNESS) * Rot(180, 0, 0)
            if money_side else Pos(0, 0, 0))


def cut_magnet_pockets(jaw, *, money_side=False):
    """Cut cap seats and snap grooves while keeping the opposite face solid."""
    loading = magnet_loading_location(money_side)
    for x, y in MAGNET_CENTRES:
        for size, bottom, depth in (
                (MAGNET_POCKET_SIZE, -.1, MAGNET_POCKET_DEPTH + .1),
                (CAP_SEAT_SIZE, -.1, CAP_SEAT_DEPTH + .1),
                (CAP_GROOVE_SIZE, CAP_GROOVE_BOTTOM,
                 CAP_GROOVE_TOP - CAP_GROOVE_BOTTOM)):
            cutter = Pos(x, y, bottom) * pocket_prism(size, depth)
            jaw = jaw - loading * cutter
    return jaw


# Spread the bearings with the plate width while preserving axial clearance.
AXIAL_CLEARANCE = 0.35
OUTER_KNUCKLE_INNER_Y = WIDTH * 9.10/28.0
CENTRE_KNUCKLE_HALF_WIDTH = WIDTH * 2.70/28.0
THREE_KNUCKLES = [
    (-WIDTH/2, -OUTER_KNUCKLE_INNER_Y),
    (-CENTRE_KNUCKLE_HALF_WIDTH, CENTRE_KNUCKLE_HALF_WIDTH),
    (OUTER_KNUCKLE_INNER_Y, WIDTH/2),
]
TWO_KNUCKLES = [
    (-OUTER_KNUCKLE_INNER_Y + AXIAL_CLEARANCE,
     -CENTRE_KNUCKLE_HALF_WIDTH - AXIAL_CLEARANCE),
    (CENTRE_KNUCKLE_HALF_WIDTH + AXIAL_CLEARANCE,
     OUTER_KNUCKLE_INNER_Y - AXIAL_CLEARANCE),
]


def upright_root_mask(thickness=PLATE_THICKNESS, *, body_start=BODY_START_X,
                      knuckles=TWO_KNUCKLES):
    """Keep only body material supported by hinge webs or a slope.

    Gaps between bearings get shallow inverted Vs, and unsupported outside
    corners rise toward the jaw edges. In print orientation these faces slope
    about 42 degrees from vertical, avoiding horizontal underside ledges.
    """
    ys = [-WIDTH/2, *(v for interval in knuckles for v in interval), WIDTH/2]
    ys.extend((left[1]+right[0])/2 for left, right in zip(knuckles, knuckles[1:]))
    points = []
    for y in sorted(set(ys)):
        distance = min(max(low-y, 0, y-high) for low, high in knuckles)
        points.append((body_start + UPRIGHT_ROOT_RISE*distance, y))
    points += [(TIP_X+1, WIDTH/2), (TIP_X+1, -WIDTH/2)]
    return extrude(Polygon(*points, align=None), amount=thickness, dir=(0, 0, 1))


def moving_body_location(thickness=PLATE_THICKNESS):
    """Body placement about its inner tip; zero cant keeps clamping faces parallel."""
    return (Pos(TIP_X, 0, thickness) * Rot(0, -JAW_ANGLE, 0)
            * Pos(-TIP_X, 0, -thickness))


def round_hinge_transitions(jaw, captive_axle, thickness=PLATE_THICKNESS):
    """Blend side-profile corners without rounding knuckle ends or the bore.

    Only edges parallel to the axle are changed. Flat centres of the bed
    lands remain, and the axial clearance faces keep their original positions.
    """
    def blend(predicate, radius):
        nonlocal jaw
        edges = [edge for edge in jaw.edges().filter_by(Axis.Y)
                 if predicate(edge.center())]
        if not edges:
            raise ValueError('Expected hinge transition edges were not found')
        jaw = fillet(edges, radius)

    if captive_axle:
        blend(lambda p: abs(p.X-thickness) < 1e-5
              and abs(p.Z-thickness) < 1e-5, HINGE_BLEND_RADIUS)
        blend(lambda p: abs(p.X+thickness*sqrt(5)/3) < 1e-5
              and p.Z < thickness/3+.01, BED_LAND_RADIUS)
    # The moving underside is already a smooth Bezier down to its flat base.
    return jaw


def round_barrel_ends(piece, barrel_radius, end_radius):
    """Round only the outer circular end rims; keep bores and end positions."""
    edges = [edge for edge in piece.edges()
             if edge.geom_type == GeomType.CIRCLE
             and abs(edge.radius-barrel_radius) < 1e-6
             and edge.bounding_box().size.Y < 1e-6]
    if not edges:
        raise ValueError('Expected outer barrel end rims were not found')
    return fillet(edges, end_radius)


def make_jaw(knuckles, *, captive_axle=False, magnet_pockets=True, thickness=PLATE_THICKNESS):
    """Build one jaw in its modelling orientation with reinforced hinge webs."""
    if thickness < PIN_HOLE_D/2+.6-1e-9:
        raise ValueError('The primary bearing needs at least a 0.6 mm radial wall')
    if magnet_pockets and abs(thickness-PLATE_THICKNESS) > 1e-6:
        raise ValueError('Custom thickness requires magnet_pockets=False and matching side channels')
    length = TIP_X - BODY_START_X
    jaw = Pos((BODY_START_X + TIP_X)/2, 0, 0) * extrude(
        RectangleRounded(length, WIDTH, CORNER_RADIUS),
        amount=thickness,
    )
    # Round the outside rims before cutting pockets or adding hinge parts.
    # This keeps the cap seats, joint clearances and support slopes exact.
    perimeter = [edge for edge in jaw.edges()
                 if edge.bounding_box().size.Z < 1e-6]
    jaw = fillet(perimeter, PLATE_EDGE_RADIUS)

    if not captive_axle:
        jaw = jaw & upright_root_mask(thickness)
    if magnet_pockets:
        jaw = cut_magnet_pockets(jaw, money_side=True)
    if not captive_axle:
        jaw = moving_body_location(thickness) * jaw

    for low, high in knuckles:
        middle = (low + high) / 2
        segment_width = high - low

        # The barrel surrounds either the integral axle or its clearance bore.
        barrel = (
            Pos(PIVOT_X, middle, thickness) * Rot(90, 0, 0)
            * Cylinder(thickness, segment_width,
                       align=(Align.CENTER, Align.CENTER, Align.CENTER))
        )

        # A deep, broad web joins the barrel to the plate; it is not a spring.
        # 2.0 .. 8.0 mm in X; spans the jaw thickness and overlaps the barrel.
        reinforcement = Pos(5.0, middle, 0) * Box(
            6.0, segment_width, thickness,
            align=(Align.CENTER, Align.CENTER, Align.MIN),
        )

        if not captive_axle:
            # Follow the inclined body back toward the barrel without a
            # raised inner ledge that would touch the straight jaw early.
            a = radians(JAW_ANGLE)
            def inner_z(x):
                return thickness + tan(a) * (x - TIP_X)
            vertical_thickness = thickness / cos(a)
            outer_end = inner_z(BODY_START_X) - vertical_thickness
            run = (BODY_START_X + thickness) / 3
            with BuildSketch(Plane.XZ) as web:
                with BuildLine():
                    Bezier((-thickness, 1.5),
                           (-thickness + run, -1.1),
                           (BODY_START_X - run, outer_end - tan(a)*run),
                           (BODY_START_X, outer_end))
                    Polyline((BODY_START_X, outer_end),
                             (8, inner_z(8) - vertical_thickness),
                             (8, inner_z(8)), (1, inner_z(1)),
                             (1, thickness + 1.3),
                             (-thickness, thickness + 1.3),
                             (-thickness, 1.5))
                make_face()
            reinforcement = Pos(0, low, 0) * extrude(
                web.sketch, amount=segment_width, dir=(0, 1, 0))

        # A flat land on the back of the jaw.
        foot = Pos(0.0, middle, 0) * Box(
            2*thickness*sqrt(5)/3, segment_width, thickness/3,
            align=(Align.CENTER, Align.CENTER, Align.MIN),
        )
        if captive_axle:
            jaw = jaw.fuse(barrel, reinforcement, foot)
        else:
            # The curved web includes its own flat bed land. Extra pads here
            # would protrude through the curve and recreate a small ledge.
            jaw = jaw.fuse(barrel, reinforcement)

    pin_hole = (
        Pos(PIVOT_X, 0, thickness) * Rot(90, 0, 0)
        * Cylinder(PIN_HOLE_D/2, WIDTH + 2,
                   align=(Align.CENTER, Align.CENTER, Align.CENTER))
    )
    if captive_axle:
        axle = (Pos(PIVOT_X, 0, thickness) * Rot(90, 0, 0)
                * Cylinder(AXLE_D/2, WIDTH,
                           align=(Align.CENTER, Align.CENTER, Align.CENTER)))
        jaw = jaw + axle
    else:
        jaw = jaw - pin_hole

    jaw = round_hinge_transitions(jaw, captive_axle, thickness)
    end_radius = min(HINGE_END_RADIUS, (thickness-PIN_HOLE_D/2)/4)
    return round_barrel_ends(jaw, thickness, end_radius)


def second_hinge_radius(thickness=PLATE_THICKNESS):
    """Preserve the bearing wall when the magnet plates become thinner."""
    return max(thickness/2, SECOND_BORE_D/2+SECOND_MIN_WALL)


def secondary_hinge_relief(thickness=PLATE_THICKNESS, clearance=.35):
    """Opposing-jaw clearance for an enlarged lower bearing, in closed pose.

    The teardrop points along +X, which becomes upright height when the
    wallet jaw prints vertically. Its roof closes at 45 degrees.
    """
    radius = second_hinge_radius(thickness)
    if radius <= thickness/2+1e-9:
        return None
    outer = radius+clearance
    tangent = outer/sqrt(2)
    profile = (Pos(SECOND_PIVOT_X, radius)*Circle(outer)
               + Polygon((SECOND_PIVOT_X+tangent, radius-tangent),
                         (SECOND_PIVOT_X+outer*sqrt(2), radius),
                         (SECOND_PIVOT_X+tangent, radius+tangent), align=None))
    return Pos(0, -WIDTH/2-clearance, 0)*extrude(
        Plane.XZ*profile, amount=WIDTH+2*clearance, dir=(0, 1, 0))


def split_bottom_jaw(jaw, thickness=PLATE_THICKNESS, *, upright_closing=False):
    """Two rigid pieces with a captive hinge ahead of the magnet channels."""
    def portion(low, high):
        return jaw & (Pos((low+high)/2, 0, 4) * Box(high-low, WIDTH+4, 20))
    radius = second_hinge_radius(thickness)
    shoulder = radius+.4
    root = portion(-10, SECOND_PIVOT_X - shoulder)
    closing = portion(SECOND_PIVOT_X + shoulder, TIP_X + 1)
    root_knuckles, closing_knuckles = THREE_KNUCKLES, TWO_KNUCKLES
    if upright_closing:
        # Three closing bearings support the outside corners and centre.
        # The two intervening ramps finish below the first loading port.
        root_knuckles, closing_knuckles = TWO_KNUCKLES, THREE_KNUCKLES
        closing &= upright_root_mask(thickness, body_start=SECOND_PIVOT_X+shoulder,
                                      knuckles=closing_knuckles)
    for intervals, is_root in ((root_knuckles, True), (closing_knuckles, False)):
        piece = root if is_root else closing
        for low, high in intervals:
            middle, width = (low+high)/2, high-low
            barrel = Pos(SECOND_PIVOT_X, middle, radius) * Rot(90, 0, 0) * Cylinder(
                radius, width, align=(Align.CENTER, Align.CENTER, Align.CENTER))
            end = (SECOND_PIVOT_X - shoulder - .3 if is_root
                   else SECOND_PIVOT_X + shoulder + .3)
            web = Pos((end+SECOND_PIVOT_X)/2, middle, 0) * Box(
                abs(end-SECOND_PIVOT_X), width, thickness,
                align=(Align.CENTER, Align.CENTER, Align.MIN))
            land = Pos(SECOND_PIVOT_X, middle, 0) * Box(
                2*radius*sqrt(5)/3, width, radius/3,
                align=(Align.CENTER, Align.CENTER, Align.MIN))
            if upright_closing and not is_root:
                # A flat bed contact grows into the barrel at 45 degrees.
                # Its swept radius stays within the opposing jaw's shoulder.
                foot, tangent = radius*(sqrt(2)-1), radius/sqrt(2)
                profile = Polygon((SECOND_PIVOT_X-foot, 0), (SECOND_PIVOT_X+foot, 0),
                                  (SECOND_PIVOT_X+tangent, radius-tangent),
                                  (SECOND_PIVOT_X-tangent, radius-tangent), align=None)
                land = Pos(0, low, 0)*extrude(Plane.XZ*profile, amount=width, dir=(0, 1, 0))
                land = bottom_hinge_location(90, thickness)*land
            piece = piece.fuse(barrel, web, land)
        pin = Pos(SECOND_PIVOT_X, 0, radius) * Rot(90, 0, 0) * Cylinder(
            (SECOND_AXLE_D if is_root else SECOND_BORE_D)/2,
            WIDTH if is_root else WIDTH+2,
            align=(Align.CENTER, Align.CENTER, Align.CENTER))
        if is_root:
            root = round_barrel_ends(piece.fuse(pin), radius, SECOND_END_RADIUS)
        else:
            closing = round_barrel_ends(piece-pin, radius, SECOND_END_RADIUS)
    return root, closing


def finger_recess_cutters(thickness=PLATE_THICKNESS):
    """Smooth bowls centred on the closing plate's three unhinged edges."""
    middle = (SECOND_PIVOT_X + second_hinge_radius(thickness)+.4 + TIP_X)/2
    def bowl(rx, ry):
        return Sphere(1).transform_geometry(Matrix([
            [rx, 0, 0, 0], [0, ry, 0, 0],
            [0, 0, FINGER_RECESS_DEPTH, 0], [0, 0, 0, 1],
        ]))
    side = bowl(FINGER_RECESS_WIDTH/2, FINGER_RECESS_REACH)
    end = bowl(FINGER_RECESS_REACH, FINGER_RECESS_WIDTH/2)
    return [Pos(middle, sign*WIDTH/2, thickness)*side for sign in (-1, 1)] + [
        Pos(TIP_X, 0, thickness)*end]


def add_finger_recesses(closing, thickness=PLATE_THICKNESS):
    for cutter in finger_recess_cutters(thickness):
        closing = closing - cutter
    return closing


def main_hinge_location(angle, thickness=PLATE_THICKNESS):
    return Pos(0, 0, thickness) * Rot(0, angle, 0) * Pos(0, 0, -thickness)


def bottom_hinge_location(angle, thickness=PLATE_THICKNESS):
    radius = second_hinge_radius(thickness)
    return (Pos(SECOND_PIVOT_X, 0, radius) * Rot(0, angle, 0)
            * Pos(-SECOND_PIVOT_X, 0, -radius))


def make_clip(open_angle=90.0, bottom_angle=0.0, *, magnet_pockets=True,
              thickness=PLATE_THICKNESS, upright_closing=False):
    """Return root link, closing plate, wallet jaw; both joint angles in degrees.

    By default, print with the wallet upright at 90 degrees and the closing plate flat.
    The second joint lets the closing plate align with the wallet jaw as
    the short root link swings around different money thicknesses. Custom
    thickness adjusts the round barrels and lands together; use matching
    side-loading cavities instead of the standard cap pockets.
    For upright side loading, use upright_closing=True and bottom_angle=-90;
    this adds three closing bearings, sloped roots and rotated bed contacts.
    """
    if magnet_pockets and abs(thickness-PLATE_THICKNESS) > 1e-6:
        raise ValueError('Custom thickness requires magnet_pockets=False and matching side channels')
    root, closing = split_bottom_jaw(make_jaw(THREE_KNUCKLES, captive_axle=True,
                                            magnet_pockets=magnet_pockets, thickness=thickness),
                                    thickness, upright_closing=upright_closing)
    closing = add_finger_recesses(closing, thickness)
    closing = bottom_hinge_location(bottom_angle, thickness) * closing
    wallet = make_jaw(TWO_KNUCKLES, magnet_pockets=magnet_pockets, thickness=thickness)
    wallet = Pos(0, 0, 2*thickness) * Rot(180, 0, 0) * wallet
    relief = secondary_hinge_relief(thickness)
    if relief is not None:
        wallet = wallet-relief
    wallet = main_hinge_location(-open_angle, thickness) * wallet
    return root, closing, wallet


def make_cash_configuration(root_angle):
    """Demonstrate parallel faces over cash: equal opposite joint rotations."""
    root, closing, wallet = make_clip(0, -root_angle)
    movement = main_hinge_location(root_angle)
    return movement * root, movement * closing, wallet


def make_print_layout():
    """Keep the wallet-side jaw upright, with the opposite jaw flat."""
    return Compound(children=list(make_clip(90)))


def make_caps_print_layout():
    cap = make_magnet_cap()
    return Compound(children=[Pos(TIP_X + 15 + 14*i, y, 0) * Rot(0, 0, 90) * cap
                              for i in range(len(MAGNET_CENTRES)) for y in (-12, 12)])


def make_closed_assembly():
    root, closing, upper = make_clip(0)
    cap = make_magnet_cap()
    caps = []
    for x, y in MAGNET_CENTRES:
        local = Pos(x, y, 0) * cap
        caps.append(magnet_loading_location(True) * local)
        caps.append(Pos(0, 0, 2*PIVOT_Z) * Rot(180, 0, 0)
                    * moving_body_location() * magnet_loading_location(True) * local)
    return Compound(children=[root, closing, upper, *caps])


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path, default=Path('output'))
    parser.add_argument('--view', action='store_true',
                        help='Show the exported STEP in the browser or VS Code OCP viewer')
    parser.add_argument('--view-state', choices=('print', 'closed', 'cash'), default='print',
                        help='Assembly to display with --view (default: print)')
    args = parser.parse_args()
    args.output.mkdir(parents=True, exist_ok=True)
    layout = Compound(children=[make_print_layout(), make_caps_print_layout()])
    export_stl(layout, args.output / 'money_clip_print_in_place.stl')
    export_step(layout, args.output / 'money_clip_print_in_place.step')
    export_stl(make_magnet_cap(), args.output / 'money_clip_magnet_cap.stl')
    export_step(make_magnet_cap(), args.output / 'money_clip_magnet_cap.step')
    export_step(make_closed_assembly(),
                args.output / 'money_clip_closed.step')
    export_step(Compound(children=list(make_cash_configuration(15))),
                args.output / 'money_clip_cash.step')
    print(f'Exported print-in-place clip to {args.output}')
    print('Print as oriented: wallet-side jaw upright at 90 degrees; caps flange-down.')
    if args.view:
        from cad_viewer import ViewerConnectionError, show_cad
        from build123d import import_step
        filename = {'closed': 'money_clip_closed.step',
                    'cash': 'money_clip_cash.step',
                    'print': 'money_clip_print_in_place.step'}[args.view_state]
        exported = import_step(args.output / filename)
        try:
            show_cad(exported, names=[f'Money clip — {args.view_state}'])
        except ViewerConnectionError as exc:
            parser.exit(1, f'Exports saved. {exc}\n')


if __name__ == '__main__':
    main()
