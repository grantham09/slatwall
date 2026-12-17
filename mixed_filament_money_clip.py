"""Upright magnetic money clip with a TPU 95A flexure (millimetres).

Both rigid jaws print upright, facing each other across a small release gap.
The entire bottom section is TPU, with thin webs and embedded dovetail keys.
Import the 3MF as one assembly; assign TPU 95A only to the named TPU part.
The original magnetic_money_clip.py and wallet merge are unchanged.
"""
import argparse
from copy import deepcopy
from dataclasses import dataclass
import json
from math import isfinite
from pathlib import Path

from build123d import (
    Align, Bezier, Box, BuildLine, CenterArc, Color, Compound, Plane, Polygon,
    Polyline, Pos, RectangleRounded, Rot, Mesher, export_step,
    extrude, fillet, import_step, make_face,
)

import magnetic_money_clip as original


# Reuse the existing 10 x 5 x 2 mm pockets, 0.8 mm backing and flush snap caps.
WIDTH = original.WIDTH
PLATE_THICKNESS = original.PLATE_THICKNESS
TIP_HEIGHT = original.TIP_X
PRINT_GAP = 0.6
FLEXURE_THICKNESS = 0.8  # Two nominal 0.4 mm extrusion widths, TPU 95A.
FLEXURE_TOP = 4.0
WEB_ROOT_RADIUS = 0.8  # Round the four web-to-flare corners, without thinning the webs.
ANCHOR_BASE = 6.0  # Exposed TPU height; the rigid plates begin here.
ANCHOR_TOP = 12.0  # Six mm of buried overlap above the exposed TPU section.
ANCHOR_CORE_THICKNESS = 1.8  # Leaves 0.8 mm rigid skins on both faces.
ANCHOR_NECK_WIDTH = 3.2
ANCHOR_HEAD_WIDTH = 6.0
ANCHOR_CENTRES = (-13.5, -4.5, 4.5, 13.5)
ANCHOR_WINDOW_SIZE = 2.4  # Diamond openings become rigid bridges through the TPU.
ANCHOR_WINDOW_TOP_WALL = 0.8
BED_BEVEL = 0.8
BED_BEVEL_RUN = 0.6  # Less than the rise, leaving room for a curved support slope.

# Local X (jaw length) -> world Z; local Y -> world X; local Z -> world Y.
UPRIGHT = Rot(0, 0, -90) * Rot(0, -90, 0)


@dataclass
class ClipParts:
    fixed: object
    moving: object
    tpu: object

    @property
    def rigid(self):
        return Compound([self.fixed, self.moving])

    @property
    def assembly(self):
        return Compound([self.fixed, self.moving, self.tpu])


def plate_location(moving=False, gap=PRINT_GAP, thickness=PLATE_THICKNESS):
    if moving:
        return Pos(0, gap+thickness, 0) * Rot(0, 0, 180) * UPRIGHT
    return Pos(0, -thickness, 0) * UPRIGHT


def make_rigid_plate(*, moving=False, magnet_pockets=True, thickness=PLATE_THICKNESS):
    """Retain the original magnet-bearing plate, without either pin hinge."""
    if magnet_pockets and abs(thickness-PLATE_THICKNESS) > 1e-6:
        raise ValueError('Custom thickness requires magnet_pockets=False and matching side channels')
    # Keep the old root outline corners below the new, lower TPU/PLA seam.
    start = min(original.BODY_START_X, ANCHOR_BASE-original.CORNER_RADIUS)
    jaw = Pos((start+TIP_HEIGHT)/2, 0, 0) * extrude(
        RectangleRounded(TIP_HEIGHT-start, WIDTH, original.CORNER_RADIUS),
        amount=thickness)
    rims = [e for e in jaw.edges() if e.bounding_box().size.Z < 1e-6]
    jaw = fillet(rims, original.PLATE_EDGE_RADIUS)
    # Everything below the rigid plate belongs to the TPU bottom section.
    keep = Pos(ANCHOR_BASE, -WIDTH, -1) * Box(
        TIP_HEIGHT-ANCHOR_BASE+1, 2*WIDTH, thickness+2,
        align=(Align.MIN, Align.MIN, Align.MIN))
    jaw = jaw & keep
    if magnet_pockets:
        jaw = original.cut_magnet_pockets(jaw, money_side=True)
    return original.add_finger_recesses(jaw, thickness) if moving else jaw


def make_anchor_keys(y, core_thickness=ANCHOR_CORE_THICKNESS):
    """Buried, perforated TPU dovetails lock into both rigid face skins.

    PLA fills each diamond window, joining the front/back skins through the
    TPU head. The longer overlap increases contact area; the bridges and
    wide heads resist peeling and sliding independently of adhesion. Flares
    and window roofs use 45-degree slopes, with both materials printed together.
    """
    keys = []
    half_neck, half_head = ANCHOR_NECK_WIDTH/2, ANCHOR_HEAD_WIDTH/2
    flare_start = ANCHOR_BASE+0.8
    flare_top = flare_start+half_head-half_neck
    for x in ANCHOR_CENTRES:
        outline = Polygon(
            (x-half_neck, ANCHOR_BASE), (x+half_neck, ANCHOR_BASE),
            (x+half_neck, flare_start), (x+half_head, flare_top),
            (x+half_head, ANCHOR_TOP), (x-half_head, ANCHOR_TOP),
            (x-half_head, flare_top), (x-half_neck, flare_start), align=None)
        key = Pos(0, y+core_thickness/2, 0) * extrude(
            Plane.XZ * outline, amount=core_thickness)
        half_window = ANCHOR_WINDOW_SIZE/2
        window_z = ANCHOR_TOP-ANCHOR_WINDOW_TOP_WALL-half_window
        window = Polygon((x, window_z-half_window), (x+half_window, window_z),
                         (x, window_z+half_window), (x-half_window, window_z), align=None)
        cutter = Pos(0, y+core_thickness/2+.1, 0) * extrude(
            Plane.XZ * window, amount=core_thickness+.2)
        keys.append(key-cutter)
    return Compound(children=keys)


def make_tpu_bottom_profile(gap=PRINT_GAP, thickness=PLATE_THICKNESS, *, root_radius=WEB_ROOT_RADIUS):
    """U section in Y/Z, with tangent rounds into the full-thickness roots.

    The flat sole contacts the bed across the full width. Its curved bevels
    grow no faster than 45 degrees, unlike a circular U balanced on a point.
    Rounds add material at the four concave web corners, spreading the
    transition into the existing flares without changing the anchor seam.
    """
    if not isfinite(root_radius) or root_radius < 0:
        raise ValueError('The web root radius must be finite and nonnegative')
    centre = gap/2
    radius = (thickness+gap)/2
    outer, inner = radius+FLEXURE_THICKNESS/2, radius-FLEXURE_THICKNESS/2
    bend_z = outer
    left, right = centre-outer, centre+outer
    with BuildLine() as boundary:
        Bezier((left, BED_BEVEL), (left, BED_BEVEL_RUN),
               (left+BED_BEVEL_RUN/2, BED_BEVEL_RUN/2), (left+BED_BEVEL_RUN, 0))
        Polyline((left+BED_BEVEL_RUN, 0), (right-BED_BEVEL_RUN, 0))
        Bezier((right-BED_BEVEL_RUN, 0), (right-BED_BEVEL_RUN/2, BED_BEVEL_RUN/2),
               (right, BED_BEVEL_RUN), (right, BED_BEVEL))
        Polyline((right, BED_BEVEL), (right, FLEXURE_TOP),
                 (gap+thickness, ANCHOR_BASE), (gap, ANCHOR_BASE),
                 (centre+inner, FLEXURE_TOP), (centre+inner, bend_z))
        CenterArc((centre, bend_z), inner, 0, -180)
        Polyline((centre-inner, bend_z), (centre-inner, FLEXURE_TOP),
                 (0, ANCHOR_BASE), (-thickness, ANCHOR_BASE),
                 (left, FLEXURE_TOP), (left, BED_BEVEL))
    section = make_face(boundary.edges()).faces()[0]
    if root_radius:
        roots = [vertex for vertex in section.vertices()
                 if abs(vertex.Y-FLEXURE_TOP) < 1e-7]
        section = section.fillet_2d(root_radius, roots)
    return section


def make_tpu_bottom(gap=PRINT_GAP, thickness=PLATE_THICKNESS, *, root_radius=WEB_ROOT_RADIUS):
    """Extrude the rounded U section across the full width of the clip."""
    section = make_tpu_bottom_profile(gap, thickness, root_radius=root_radius)
    # Section X/Y are world Y/Z, extruded across world X.
    bottom = Pos(-WIDTH/2, 0, 0) * Rot(0, 0, 90) * Rot(90, 0, 0) * extrude(
        section, amount=WIDTH)
    return bottom


def make_clip(gap=PRINT_GAP, *, magnet_pockets=True, thickness=PLATE_THICKNESS,
              anchor_core_thickness=ANCHOR_CORE_THICKNESS, anchor_skin=.8):
    if gap < 0.4:
        raise ValueError('Keep at least 0.4 mm between upright jaws for printing')
    first_pocket = min(x for x, _ in original.MAGNET_CENTRES) - sum(original.CAP_SEAT_SIZE)/2
    if ANCHOR_TOP+0.4 > first_pocket:
        raise ValueError('TPU anchors need clearance below the first magnet seats')
    if magnet_pockets and abs(thickness-PLATE_THICKNESS) > 1e-6:
        raise ValueError('Custom thickness requires magnet_pockets=False and matching side channels')
    if not isfinite(anchor_skin) or anchor_skin < .6:
        raise ValueError('Anchor sockets need at least 0.6 mm rigid face skins')
    if not isfinite(anchor_core_thickness) or anchor_core_thickness < .8:
        raise ValueError('TPU anchor cores need at least 0.8 mm thickness')
    if anchor_core_thickness > thickness-2*anchor_skin+1e-9:
        raise ValueError(f'Anchor sockets must retain at least {anchor_skin:g} mm rigid face skins')
    fixed_keys = make_anchor_keys(-thickness/2, anchor_core_thickness)
    moving_keys = make_anchor_keys(gap+thickness/2, anchor_core_thickness)
    fixed = plate_location(gap=gap, thickness=thickness) * make_rigid_plate(
        magnet_pockets=magnet_pockets, thickness=thickness)
    moving = plate_location(True, gap, thickness) * make_rigid_plate(
        moving=True, magnet_pockets=magnet_pockets, thickness=thickness)
    fixed = (fixed-fixed_keys).solids()[0]
    moving = (moving-moving_keys).solids()[0]
    tpu = make_tpu_bottom(gap, thickness).fuse(*fixed_keys.solids(), *moving_keys.solids())
    for shape, name, color in (
        (fixed, 'PLA - wallet-side magnet plate', (0.25, 0.50, 0.75)),
        (moving, 'PLA - closing magnet plate', (0.90, 0.65, 0.20)),
        (tpu, 'TPU 95A - flexible bottom and captured anchors', (0.35, 0.75, 0.50)),
    ):
        if not shape.is_valid or len(shape.solids()) != 1:
            raise ValueError(f'{name}: expected one valid solid')
        shape.label, shape.color = name, Color(*color)
    return ClipParts(fixed, moving, tpu)


def make_caps_print_layout():
    cap = original.make_magnet_cap()
    caps = []
    for i in range(2*len(original.MAGNET_CENTRES)):
        item = Pos(WIDTH/2+15+14*(i % 4), 24*(i//4)-36, 0) * Rot(0, 0, 90) * cap
        item.label = f'PLA - magnet cap {i+1:02d}'
        item.color = Color(0.90, 0.65, 0.20)
        caps.append(item)
    return Compound(children=caps)


def make_closed_assembly(parts, gap=PRINT_GAP):
    """Inspection assembly; retains the printing gap, with caps installed."""
    cap = original.make_magnet_cap()
    caps = []
    for x, y in original.MAGNET_CENTRES:
        fitted = original.magnet_loading_location(True) * Pos(x, y, 0) * cap
        caps.extend([plate_location(gap=gap)*fitted, plate_location(True, gap)*fitted])
    return Compound(children=[deepcopy(s) for s in (parts.fixed, parts.moving, parts.tpu, *caps)])


def export_design(output):
    output = Path(output)
    output.mkdir(parents=True, exist_ok=True)
    parts = make_clip()
    caps = make_caps_print_layout()
    # Assembly parenting is mutable in build123d; copies keep later inspection
    # assemblies from detaching parts from the printing assembly.
    layout = Compound(children=[deepcopy(s) for s in (parts.fixed, parts.moving, parts.tpu, *caps)])
    for name, shape in (('rigid_plates', parts.rigid), ('tpu_bottom', parts.tpu), ('caps', caps)):
        # Mesher welds coincident CAD seam vertices and drops collapsed pole
        # triangles, keeping the inherited fingertip bowls watertight in STL.
        material_mesh = Mesher()
        material_mesh.add_shape(shape, linear_deflection=.01)
        material_mesh.write(output/f'mixed_filament_money_clip_{name}.stl')
    export_step(layout, output/'mixed_filament_money_clip_print.step')
    export_step(make_closed_assembly(parts), output/'mixed_filament_money_clip_closed.step')
    mesher = Mesher()
    mesher.add_shape([parts.fixed, parts.moving, parts.tpu, *caps], linear_deflection=.01)
    # A single build item preserves all parts' common coordinates as an assembly.
    iterator = mesher.model.GetBuildItems()
    items = []
    while iterator.MoveNext():
        items.append(iterator.GetCurrent())
    for item in items:
        mesher.model.RemoveBuildItem(item)
    assembly = mesher.model.AddComponentsObject()
    assembly.SetName('Mixed filament money clip - assign materials by part')
    for mesh in mesher.meshes:
        assembly.AddComponent(mesh, mesher.wrapper.GetIdentityTransform())
    mesher.model.AddBuildItem(assembly, mesher.wrapper.GetIdentityTransform())
    mesher.write(output/'mixed_filament_money_clip_print.3mf')
    report = {
        'materials': {'rigid_plates_and_caps': 'PLA', 'flexible_bottom': 'TPU 95A'},
        'print_gap_mm': PRINT_GAP, 'flexure_web_thickness_mm': FLEXURE_THICKNESS,
        'web_to_anchor_radius_mm': WEB_ROOT_RADIUS,
        'plate_thickness_mm': PLATE_THICKNESS,
        'exposed_tpu_height_mm': ANCHOR_BASE,
        'buried_anchor_overlap_mm': ANCHOR_TOP-ANCHOR_BASE,
        'anchor_bridge_window_mm': ANCHOR_WINDOW_SIZE,
        'rigid_anchor_face_skins_mm': round((PLATE_THICKNESS-ANCHOR_CORE_THICKNESS)/2, 6),
        'magnet_count': 2*len(original.MAGNET_CENTRES), 'magnet_size_mm': [10, 5, 2],
        'assembly_parts': len(layout.solids()),
        'notes': ['Both jaws print upright in closed orientation with a release gap.',
                  'Loose PLA caps print flange-down beside the upright clip.',
                  'Assign the named TPU part in the slicer; colors do not assign extruders.',
                  'Do not auto-arrange the two plates and TPU bottom separately.',
                  'Flexibility, fatigue and material interfaces require a physical trial.'],
    }
    (output/'mixed_filament_money_clip_report.json').write_text(json.dumps(report, indent=2)+'\n')
    return report


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path, default=Path('output/mixed_filament'))
    parser.add_argument('--view', action='store_true')
    parser.add_argument('--view-state', choices=('print', 'closed'), default='print')
    args = parser.parse_args(argv)
    report = export_design(args.output)
    print(json.dumps(report, indent=2))
    if args.view:
        from cad_viewer import ViewerConnectionError, show_cad
        try:
            show_cad(import_step(args.output/f'mixed_filament_money_clip_{args.view_state}.step'),
                     names=[f'Mixed filament clip - {args.view_state}'])
        except ViewerConnectionError as exc:
            parser.exit(1, f'Exports saved. {exc}\n')


if __name__ == '__main__':
    main()
