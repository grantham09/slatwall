"""Native build123d card wallet with an internal fan lifter and optional money clip.

No imported wallet STL is used. X is card width, Y is wallet thickness, and
Z is up. The thumb button runs in a curved slot on the front (-Y); either
existing money clip mounts on the back (+Y). Dimensions are millimetres.
"""
import argparse
from copy import deepcopy
from dataclasses import dataclass, field
from math import atan2, ceil, cos, degrees, floor, isfinite, radians, sin, sqrt
from pathlib import Path
import json

import numpy as np

from build123d import (
    Align, Axis, Bezier, Box, BuildLine, CenterArc, Circle, Color, Compound, Cylinder,
    EllipticalCenterArc, Face, GeomType, Matrix, Mesher, Plane, Polygon, Polyline, Pos, Rectangle,
    RectangleRounded, Rot, Shape, Shell, Solid, export_step, extrude, fillet, import_step, make_face, offset, revolve,
)

import magnetic_money_clip as hinged
import mixed_filament_money_clip as mixed
import side_loading_magnets as side_load
import edge_grip_magnets as edge_load


CAM_PROFILE_TOLERANCE = .001  # Maximum chord deviation from the quadratic, in mm.
BUTTON_MESH_DEFLECTION = .001  # Resolve the shallow thumb dish in printed meshes.


@dataclass(frozen=True)
class WalletParameters:
    card_count: int = 6
    card_width: float = 53.98
    card_height: float = 85.60
    card_corner_radius: float = 3.18
    card_thickness: float = 0.80  # Adjustable pitch; nominal ID-1 card stock is about 0.76.
    width_clearance: float = 1.0
    axial_clearance: float = 0.30
    front_wall: float = 1.6
    back_wall: float = 2.4
    side_wall: float = 2.0
    floor_thickness: float = 1.6
    corner_radius: float = 3.0
    edge_radius: float = 0.6
    card_rest_z: float = 10.0
    top_recess: float = 1.6
    pivot_x: float = 21.0
    pivot_z: float = 3.6
    hub_radius: float = 3.6
    pin_diameter: float = 2.4
    radial_clearance: float = 0.30
    travel_degrees: float = 55.0
    longest_toe_x: float = -26.5
    shortest_toe_x: float = -4.1
    lifter_crest_x: float | None = None  # None centres the cam crest above the pivot.
    lifter_crest_spread: float = 1.0  # Total X separation sets initial rise across the stack.
    button_x: float = 0.0
    button_z: float = 3.2  # Keep a 0.8 mm stem surround and room to round the slot rim.
    button_width: float = 12.0
    button_height: float = 6.4
    button_thickness: float = 2.4
    button_edge_radius: float = 1.0
    button_dish_depth: float = 0.4
    button_stem_diameter: float = 3.2
    top_catches: bool = True
    catch_length: float = 24.0
    catch_projection: float = 1.4
    catch_face_gap: float = 0.3
    catch_root_run: float = 8.0
    catch_root_width: float = 2.4
    catch_guide_thickness: float = 1.2
    catch_root_radius: float = 4.0
    magnet_loading: str = 'side'
    tracker_slot: bool = False
    tracker_thickness: float = 1.78  # Pebblebee Card 5 listing; adjustable for other trackers.
    tracker_height: float | None = None  # None follows the bank-card height.
    tracker_divider: float = 0.8
    tracker_divider_clearance: float = 0.8
    tracker_rail_width: float = 2.0
    tracker_notch_shoulder_radius: float = 2.0

    def __post_init__(self):
        if self.magnet_loading not in ('side', 'caps', 'edge'):
            raise ValueError('magnet_loading must be side, caps or edge')
        if isinstance(self.card_count, bool) or not isinstance(self.card_count, int) or not 3 <= self.card_count <= 9:
            raise ValueError('card_count must be an integer from 3 through 9')
        if self.card_thickness < .7:
            raise ValueError('Use at least 0.7 mm pitch for the printed stepped lifter')
        if not isfinite(self.edge_radius) or self.edge_radius < 0:
            raise ValueError('edge_radius must be a finite nonnegative value')
        if not isinstance(self.tracker_slot, bool):
            raise ValueError('tracker_slot must be True or False')
        if self.tracker_slot:
            if not isfinite(self.tracker_thickness) or self.tracker_thickness <= 0:
                raise ValueError('tracker_thickness must be a positive finite measurement in mm')
            if not isfinite(self.tracker_card_height) or self.tracker_card_height <= 2*self.card_corner_radius:
                raise ValueError('tracker_height must leave room for the rounded card corners')
            if self.tracker_seat_z < self.floor_thickness:
                raise ValueError('The tracker is too tall to align its top above the case floor')
            if not isfinite(self.tracker_divider) or self.tracker_divider < .8:
                raise ValueError('The fixed tracker divider must be at least 0.8 mm thick')
            if not isfinite(self.tracker_divider_clearance) or self.tracker_divider_clearance < .4:
                raise ValueError('Keep at least 0.4 mm above the full lifter sweep')
            if not .8 <= self.tracker_rail_width < self.inner_width/2-1:
                raise ValueError('Tracker side rails must be at least 0.8 mm wide and leave an open centre')
            if not isfinite(self.tracker_notch_shoulder_radius) or not 0 <= self.tracker_notch_shoulder_radius <= 6:
                raise ValueError('Tracker notch shoulder radius must be between 0 and 6 mm')
            if self.axial_clearance <= 0:
                raise ValueError('The tracker slot needs positive axial_clearance for fit and catch gaps')
        if not 0 < self.card_corner_radius < min(self.card_width, self.card_height)/2:
            raise ValueError('card_corner_radius must fit within the card dimensions')
        if self.top_catches:
            if not .25 <= self.catch_face_gap <= .5:
                raise ValueError('Use a face relief gap between 0.25 and 0.5 mm')
            if self.width_clearance/2-self.catch_face_gap-.1 < .1-1e-6:
                raise ValueError('Increase width_clearance or reduce catch_face_gap to keep the upper relief stems outside the card edges')
            if not 12 <= self.catch_length <= 30:
                raise ValueError('Catch length must be between 12 and 30 mm')
            if not self.width_clearance/2 < self.catch_projection <= 2:
                raise ValueError('Catch projection must overlap the card edge and be at most 2 mm')
            if self.catch_base_z+1.2 >= self.catch_ramp_start_z:
                raise ValueError('Increase catch_length to leave room for the flush retaining lip')
            if not 6 <= self.catch_root_run <= 12:
                raise ValueError('Use a diagonal catch-root run between 6 and 12 mm')
            if not 1.2 <= self.catch_root_width <= 2.4:
                raise ValueError('Use a diagonal spring width between 1.2 and 2.4 mm')
            if not .8 <= self.catch_guide_thickness <= self.side_wall-.4:
                raise ValueError('Keep at least 0.8 mm of inner guide and 0.4 mm of outer root relief')
            if not isfinite(self.catch_root_radius) or not 1 <= self.catch_root_radius <= 6:
                raise ValueError('Use a catch root bend radius between 1 and 6 mm')
            if self.catch_root_bend_start_z+.5 >= self.height-6:
                raise ValueError('Increase catch_length to leave room above the diagonal roots')
            if self.catch_root_bend_end_x <= self.catch_root_end_x+.8:
                raise ValueError('Increase catch_root_run to leave room after the rounded bend')
            if self.catch_root_end_x < 8 or self.catch_root_outer_end_z <= self.catch_base_z+.5:
                raise ValueError('The diagonal catch roots need clearance from the centre and base')
        if not 1 <= self.travel_degrees <= 55:
            raise ValueError('travel_degrees must be between 1 and 55 degrees')
        if self.longest_toe_x >= self.shortest_toe_x or self.shortest_toe_x >= self.pivot_x:
            raise ValueError('Toe positions must run from the longest lever to the shortest, before the pivot')
        if (not isfinite(self.cam_crest_x)
                or not self.shortest_toe_x < self.cam_crest_x <= self.pivot_x):
            raise ValueError('The cam crest must be after the shortest toe and at or before the pivot')
        if not isfinite(self.lifter_crest_spread) or not .8 <= self.lifter_crest_spread <= 4:
            raise ValueError('Use a cam crest spread between 0.8 and 4 mm')
        if self.crest_x(self.card_count-1) <= self.longest_toe_x:
            raise ValueError('The rear cam crest must finish after its toe')
        if not isfinite(self.card_rest_z) or self.card_rest_z <= self.pivot_z+self.pin_diameter/2+self.radial_clearance+.8:
            raise ValueError('card_rest_z must leave at least 0.8 mm above the pivot bore')
        if any(not isfinite(value) or value <= 0 for value in
               (self.front_wall, self.back_wall, self.side_wall, self.floor_thickness)):
            raise ValueError('Wall and floor dimensions must be positive finite values')
        if (abs(self.longest_toe_x) >= self.card_width/2
                or self.pivot_x+self.hub_radius+self.radial_clearance >= self.inner_width/2):
            raise ValueError('The card cavity must contain the lifter and its pivot clearance')
        if any(not isfinite(value) or value <= .2 for value in
               (self.button_width, self.button_height, self.button_thickness)):
            raise ValueError('Thumb-button dimensions must be finite and greater than 0.2 mm')
        if not isfinite(self.button_edge_radius) or self.button_edge_radius < 0:
            raise ValueError('The thumb-button edge radius must be finite and nonnegative')
        if (not isfinite(self.button_dish_depth) or self.button_dish_depth < 0
                or self.button_dish_depth > min(self.button_thickness-.8, .3*self.button_thickness)+1e-6):
            raise ValueError('Keep thumb-dish depth within 30% of pad thickness and leave at least 0.8 mm behind it')
        if not isfinite(self.button_stem_diameter) or self.button_stem_diameter <= 0:
            raise ValueError('The button stem diameter must be finite and positive')
        if (self.button_dish_depth and min(self.button_width, self.button_height)*self.button_back_seat_fraction/2
                < self.button_stem_diameter/2+.1):
            raise ValueError('Increase button size or reduce shoulder rounding to leave a full seat around the stem')
        if self.button_z+self.button_stem_diameter/2 > self.card_rest_z:
            raise ValueError('The thumb-button stem must stay below the resting cards')
        if self.button_z-self.button_height/2 < -1e-6:
            raise ValueError('The thumb button must not extend below the print bed')
        if self.tracker_slot and self.tracker_rail_top_z <= self.tracker_divider_top_z+2:
            raise ValueError('The latch cutouts must leave room for rails above the lifter shield')

    @property
    def inner_width(self):
        return self.card_width+self.width_clearance

    @property
    def outer_width(self):
        return self.inner_width+2*self.side_wall

    @property
    def card_front_y(self):
        return self.front_wall+self.axial_clearance

    @property
    def card_back_y(self):
        return self.card_front_y+self.card_count*self.card_thickness

    @property
    def back_inner_y(self):
        return self.card_back_y+self.axial_clearance

    @property
    def back_outer_y(self):
        return self.rear_wall_inner_y+self.back_wall

    @property
    def clip_plate_thickness(self):
        if self.magnet_loading == 'edge':
            return edge_load.PLATE_THICKNESS
        return side_load.PLATE_THICKNESS if self.magnet_loading == 'side' else hinged.PLATE_THICKNESS

    @property
    def clip_face_y(self):
        return self.rear_wall_inner_y+max(self.back_wall, self.clip_plate_thickness)

    @property
    def clip_back_y(self):
        return self.clip_face_y-self.clip_plate_thickness

    @property
    def clip_wall_depth(self):
        # Algebraically identical to subtracting the mounting planes,
        # without cancellation at the 2.2 mm minimum wall setting.
        return min(self.back_wall, self.clip_plate_thickness)

    @property
    def tracker_front_y(self):
        return self.back_inner_y+self.tracker_divider

    @property
    def tracker_back_y(self):
        return self.tracker_front_y+self.tracker_thickness+2*self.axial_clearance

    @property
    def tracker_card_height(self):
        return self.card_height if self.tracker_height is None else self.tracker_height

    @property
    def tracker_seat_z(self):
        """Place the tracker top level with the fully lowered bank cards."""
        return self.card_rest_z+self.card_height-self.tracker_card_height

    @property
    def lifter_sweep_top_z(self):
        """Highest cam contact, including peaks before the travel endpoint.

        At a stationary support height the cam radius is normal to its
        tangent. The squared radius of the quadratic profile has a cubic
        derivative, so check its real roots as well as the travel endpoints.
        """
        span = self.crest_x(self.card_count-1)-self.longest_toe_x
        arm = self.pivot_x-self.crest_x(self.card_count-1)
        rise = self.card_rest_z-self.pivot_z
        angles = [0, self.travel_degrees]
        coefficients = [span*arm, 2*span**2-span*arm-self.card_rest_z*rise,
                        -3*span**2, span**2+self.card_rest_z**2]
        for root in np.polynomial.polynomial.polyroots(coefficients):
            if abs(root.imag) < 1e-8 and 0 < root.real < 1:
                t = root.real
                angle = degrees(atan2(self.card_rest_z*t, span*(1-t)))
                if 0 < angle < self.travel_degrees:
                    angles.append(angle)
        return self.card_rest_z+max(card_lifts(self, angle)[-1] for angle in angles)

    @property
    def tracker_divider_top_z(self):
        return ceil((self.lifter_sweep_top_z+self.tracker_divider_clearance)/.2)*.2

    @property
    def tracker_rail_top_z(self):
        rim = min(self.rim_radius, self.catch_face_gap/4)
        limit = self.catch_base_z-self.catch_face_gap/2-rim-self.axial_clearance
        return floor(limit/.2)*.2

    @property
    def tracker_rail_cap_radius(self):
        return min(self.tracker_rail_width,
                   (self.tracker_rail_top_z-self.tracker_divider_top_z)/2)

    @property
    def rear_wall_inner_y(self):
        """Inner face of the outer rear wall, behind either card compartment."""
        return self.tracker_back_y if self.tracker_slot else self.back_inner_y

    @property
    def height(self):
        return self.card_rest_z+self.card_height+self.top_recess

    @property
    def button_radius(self):
        return ((self.button_x-self.pivot_x)**2+(self.button_z-self.pivot_z)**2)**.5

    @property
    def button_home_angle(self):
        return degrees(atan2(self.button_z-self.pivot_z, self.button_x-self.pivot_x))

    @property
    def button_rim_radius(self):
        if self.edge_radius == 0:
            return 0
        return min(self.button_edge_radius, self.button_thickness*.45,
                   min(self.button_width, self.button_height)/4,
                   .9*(min(self.button_width, self.button_height)/2-.1))

    @property
    def button_shoulder_scale(self):
        # Nominal rounding controls shoulder width in the freeform profile.
        return min(1.35, 6.4*self.button_rim_radius/min(self.button_width, self.button_height))

    @property
    def button_back_seat_fraction(self):
        return max(.55, min(.9, 1-.35*self.button_shoulder_scale))

    @property
    def button_dish_size(self):
        # Distance between the rounded crests, at t=1/2 of the front curve.
        crest = (63-13.8*self.button_shoulder_scale)/64
        return self.button_width*crest, self.button_height*crest

    @property
    def rim_radius(self):
        widths = [self.front_wall, self.back_wall, self.side_wall]
        if self.tracker_slot:
            widths.extend((self.tracker_thickness, self.tracker_divider))
        return min(self.edge_radius/4, min(widths)/4)

    @property
    def lifter_tip_x(self):
        return self.pivot_x+self.hub_radius

    @property
    def cam_crest_x(self):
        return self.pivot_x if self.lifter_crest_x is None else self.lifter_crest_x

    @property
    def catch_base_z(self):
        return self.height-self.catch_length

    @property
    def catch_clearance_travel(self):
        """Outward movement per lip to clear a full-width card by 0.1 mm."""
        return self.catch_projection-self.width_clearance/2+.1

    @property
    def catch_face_end_x(self):
        return self.inner_width/2-self.catch_face_gap/2-.1

    @property
    def catch_face_top_x(self):
        return self.outer_width/2-self.corner_radius-1.2

    @property
    def catch_root_top_z(self):
        # Keep 1.2 mm of case below the closed relief ends as the root
        # widens, rather than pushing those cuts down into the anchor.
        return (self.catch_base_z+1.2+self.catch_face_end_x-self.catch_root_end_x
                +(self.catch_root_width+self.catch_face_gap)*sqrt(2))

    @property
    def catch_root_bend_start_z(self):
        return self.catch_root_top_z+self.catch_root_radius*(sqrt(2)-1)

    @property
    def catch_root_bend_end_x(self):
        return self.catch_face_end_x-self.catch_root_radius*(1-1/sqrt(2))

    @property
    def catch_root_bend_end_z(self):
        return self.catch_root_top_z-self.catch_root_radius*(1-1/sqrt(2))

    @property
    def catch_root_end_x(self):
        return self.outer_width/2-self.catch_root_run

    @property
    def catch_root_inner_end_z(self):
        return self.catch_root_top_z-(self.catch_face_end_x-self.catch_root_end_x)

    @property
    def catch_root_outer_end_z(self):
        return self.catch_root_inner_end_z-(self.catch_root_width+self.catch_face_gap)*2**.5

    @property
    def catch_roll_radius(self):
        return min(1.0, self.catch_projection, self.side_wall/2)

    @property
    def catch_ramp_start_z(self):
        # Equally spaced Bezier heights make Z linear. This rise keeps the
        # maximum inward overhang below 1 mm per mm of height (45 degrees).
        reach = self.catch_projection
        rise = max(2.2, 1.5*reach+.1)
        return self.height-1.8-rise

    def toe_x(self, index):
        # Front (button side) rises least; each card behind it rises farther,
        # exposing its face above the card in front. Space the toes by lift,
        # rather than distance, to retain an even fan with the parabolic cams.
        if index == 0:
            return self.shortest_toe_x
        if index == self.card_count-1:
            return self.longest_toe_x
        s, c = sin(radians(self.travel_degrees)), cos(radians(self.travel_degrees))
        def rise(span):
            w = span*s
            return w*w/(w+self.card_rest_z*c)
        first = rise(self.cam_crest_x-self.shortest_toe_x)
        last = rise(self.crest_x(self.card_count-1)-self.longest_toe_x)
        target = first+(last-first)*index/(self.card_count-1)
        w = (target+sqrt(target*target+4*target*self.card_rest_z*c))/2
        return self.crest_x(index)-w/s

    def crest_x(self, index):
        return self.cam_crest_x-self.lifter_crest_spread*index/(self.card_count-1)


@dataclass
class WalletBuild:
    parameters: WalletParameters
    case: Shape
    lifter: Shape
    extras: list[Shape] = field(default_factory=list)
    caps: list[Shape] = field(default_factory=list)
    carriers: list[Shape] = field(default_factory=list)
    installed_carriers: list[Shape] = field(default_factory=list)
    inspection_magnets: list[Shape] = field(default_factory=list)
    magnet_mounts: list = field(default_factory=list)
    clip_style: str = 'none'

    @property
    def wallet_parts(self):
        """The wallet and clip assembly, excluding loose side-loading trays."""
        return [self.case, self.lifter, *self.extras, *self.caps]

    @property
    def parts(self):
        return [*self.wallet_parts, *self.carriers]

    def inspection(self, angle=None, cards=False):
        p = self.parameters
        angle = p.travel_degrees if angle is None else angle
        pieces = [self.case, lift_location(p, angle)*self.lifter, *self.extras,
                  *self.installed_carriers, *self.inspection_magnets]
        if cards:
            pieces.extend(make_cards(p, angle))
            if p.tracker_slot:
                pieces.append(make_tracker_card(p))
        return Compound(children=[deepcopy(s) for s in pieces])


def lift_location(p, angle):
    return Pos(p.pivot_x, 0, p.pivot_z)*Rot(0, angle, 0)*Pos(-p.pivot_x, 0, -p.pivot_z)


def y_extrude(profile, front_y, depth):
    """Extrude an X/Z sketch toward -Y, ending at front_y."""
    return Pos(0, front_y+depth, 0)*extrude(Plane.XZ*profile, amount=depth, dir=(0, -1, 0))


def y_cylinder(x, y, z, radius, length):
    return Pos(x, 0, z)*y_extrude(Circle(radius), y, length)


def make_button_slot(p):
    r, half = p.button_radius, p.button_stem_diameter/2+p.radial_clearance
    first, last = p.button_home_angle-p.travel_degrees, p.button_home_angle
    def point(radius, angle):
        a = radians(angle)
        return (p.pivot_x+radius*cos(a), p.pivot_z+radius*sin(a))
    with BuildLine() as outline:
        CenterArc((p.pivot_x, p.pivot_z), r+half, first, last-first)
        Polyline(point(r+half, last), point(r-half, last))
        CenterArc((p.pivot_x, p.pivot_z), r-half, last, first-last)
        Polyline(point(r-half, first), point(r+half, first))
    slot = y_extrude(make_face(outline.edges()), -.1, p.front_wall+.2)
    for angle in (first, last):
        x, z = point(r, angle)
        slot = slot.fuse(y_cylinder(x, -.1, z, half, p.front_wall+.2))
    return slot


def top_corner_shoulder(p, sign):
    """Quarter-ellipse shoulder, tangent to the side wall and crown top."""
    outer = p.outer_width/2
    roll_x = p.inner_width/2-p.catch_projection+p.catch_roll_radius
    shoulder = min(p.corner_radius, p.catch_length)
    return EllipticalCenterArc((sign*roll_x, p.height-shoulder),
                               outer-roll_x, shoulder,
                               0 if sign == 1 else 90, 90 if sign == 1 else 180)


def case_outline(p):
    """Use the same extended shoulder on the broad faces and side guides."""
    if not p.top_catches:
        return Pos(0, p.height/2)*RectangleRounded(p.outer_width, p.height, p.corner_radius)
    half, radius = p.outer_width/2, p.corner_radius
    roll_x = p.inner_width/2-p.catch_projection+p.catch_roll_radius
    shoulder = min(radius, p.catch_length)
    with BuildLine() as outline:
        Polyline((-half, radius), (-half, p.height-shoulder))
        top_corner_shoulder(p, -1)
        Polyline((-roll_x, p.height), (roll_x, p.height))
        top_corner_shoulder(p, 1)
        Polyline((half, p.height-shoulder), (half, radius))
        CenterArc((half-radius, radius), radius, 0, -90)
        Polyline((half-radius, 0), (-half+radius, 0))
        CenterArc((-half+radius, radius), radius, 270, -90)
    return make_face(outline.edges())


def make_top_catch(p, sign, front_y=None, back_y=None):
    """Sweep the outer wall into a flush crown and a round inward return."""
    inner, outer = p.inner_width/2, p.outer_width/2
    nose = inner-p.catch_projection
    root, top = p.catch_base_z, p.height
    ramp = p.catch_ramp_start_z
    radius = p.catch_roll_radius
    roll_x, roll_z = nose+radius, top-radius
    # Bury the lower 45 degrees of the half-round in a tangent ramp. The
    # exposed underside never grows inward faster than one mm per mm up.
    join_x, join_z = roll_x-radius/2**.5, roll_z-radius/2**.5
    handle = min((join_z-ramp)/3, inner-join_x)
    shoulder = min(p.corner_radius, top-root)
    def pt(x, z):
        return (sign*x, z)
    with BuildLine() as outline:
        Polyline(pt(inner, root), pt(inner, ramp))
        Bezier(pt(inner, ramp), pt(inner, ramp+(join_z-ramp)/3),
               pt(join_x+handle, join_z-handle), pt(join_x, join_z))
        CenterArc(pt(roll_x, roll_z), radius,
                  225 if sign == 1 else -45, -135*sign)
        top_corner_shoulder(p, sign)
        Polyline(pt(outer, top-shoulder), pt(outer, root), pt(inner, root))
    profile = make_face(outline.edges())
    front_y = 0 if front_y is None else front_y
    back_y = p.back_outer_y if back_y is None else back_y
    return y_extrude(profile, front_y, back_y-front_y)


def catch_relief_paths(p, sign):
    """Offset, rounded-ended slots leave a 45-degree spring in each face."""
    stem, end = p.catch_face_end_x, p.catch_root_end_x
    radius, start_z = p.catch_root_radius, p.catch_root_bend_start_z
    def point(x, z):
        return (sign*x, z)
    with BuildLine() as upper:
        Bezier(point(p.catch_face_top_x, p.height+.4),
               point(p.catch_face_top_x, p.height-3.7),
               point(stem, p.height-6), point(stem, start_z))
        CenterArc(point(stem-radius, start_z), radius,
                  0 if sign == 1 else 180, -45*sign)
        Polyline(point(p.catch_root_bend_end_x, p.catch_root_bend_end_z),
                 point(end, p.catch_root_inner_end_z))
    outer = p.outer_width/2+.4
    with BuildLine() as lower:
        Polyline(point(outer, p.catch_root_outer_end_z+outer-end),
                 point(end, p.catch_root_outer_end_z))
    return upper, lower


def relief_profile(path, gap):
    edges = offset(path.edges(), amount=gap/2).edges()
    # STEP drops surfaces extruded from OCC offset curves. Approximate only
    # those edges; retain the analytic lines and circular slot ends.
    edges = [edge.to_splines(tolerance=1e-6, nurbs=True)
             if edge.geom_type == GeomType.OFFSET else edge for edge in edges]
    return make_face(edges)


def make_face_relief(p, sign, front_y, depth):
    """Two face slots form diagonal roots with a constant normal clearance."""
    return Compound([y_extrude(relief_profile(path, p.catch_face_gap), front_y, depth)
                     for path in catch_relief_paths(p, sign)])


def make_outer_root_relief(p, sign):
    """Relieve the outer wall at the root while keeping a smooth inner liner."""
    _, path = catch_relief_paths(p, sign)
    front, back = p.front_wall-.1, p.rear_wall_inner_y+.1
    cut = y_extrude(relief_profile(path, p.catch_face_gap), front, back-front)
    keep = p.inner_width/2+p.catch_guide_thickness+min(p.rim_radius, p.catch_face_gap/4)
    outer = p.outer_width/2+.5
    mask = Pos(sign*(keep+outer)/2, p.back_outer_y/2, p.height/2)*Box(
        outer-keep, p.back_outer_y+.2, p.height+1)
    return cut & mask


def add_top_catches(case, p, slot_front=None, slot_back=None):
    """Fuse the noses to full side walls; the face cuts release the corners."""
    if not p.top_catches:
        return case
    slot_front = 0 if slot_front is None else slot_front
    slot_back = p.back_outer_y if slot_back is None else slot_back
    for sign in (-1, 1):
        case = case.fuse(make_top_catch(p, sign, slot_front, slot_back))
    return case


def tracker_notch_profile(p):
    """R6 scoop with tangent shoulder arcs into the horizontal top edge."""
    radius, shoulder = 6.0, p.tracker_notch_shoulder_radius
    half_width = sqrt(radius**2+2*radius*shoulder)
    angle = degrees(atan2(shoulder, half_width))
    with BuildLine() as outline:
        if shoulder:
            CenterArc((-half_width, p.height-shoulder), shoulder, 90, angle-90)
        CenterArc((0, p.height), radius, 180+angle, 180-2*angle)
        if shoulder:
            CenterArc((half_width, p.height-shoulder), shoulder, 180-angle, angle-90)
        Polyline((half_width, p.height), (half_width, p.height+1),
                 (-half_width, p.height+1), (-half_width, p.height))
    return make_face(outline.edges())


def make_case(p):
    case = y_extrude(case_outline(p), 0, p.back_outer_y)
    cavity = Pos(-p.inner_width/2, p.front_wall, p.floor_thickness)*Box(
        p.inner_width, p.back_inner_y-p.front_wall, p.height,
        align=(Align.MIN, Align.MIN, Align.MIN))
    case = case-cavity-make_button_slot(p)
    if p.tracker_slot:
        # Its fixed ledge aligns the tracker top with the lowered bank cards.
        # Its divider and floor isolate the tracker from the moving lifter.
        pocket = Pos(-p.inner_width/2, p.tracker_front_y, p.tracker_seat_z)*Box(
            p.inner_width, p.tracker_back_y-p.tracker_front_y, p.height,
            align=(Align.MIN, Align.MIN, Align.MIN))
        case = case-pocket
        # Keep a low lifter shield and two rails below the latch flexures.
        window_height = p.height-p.tracker_divider_top_z+4
        window_width = p.inner_width-2*p.tracker_rail_width
        opening = Pos(0, 0, p.tracker_divider_top_z+window_height/2)*y_extrude(
            RectangleRounded(window_width, window_height,
                             min(2, p.tracker_rail_width, window_width/4)),
            p.back_inner_y, p.tracker_divider)
        above_rails = Pos(-p.inner_width/2, p.back_inner_y, p.tracker_rail_top_z)*Box(
            p.inner_width, p.tracker_divider, p.height-p.tracker_rail_top_z+.1,
            align=(Align.MIN, Align.MIN, Align.MIN))
        case = case-opening-above_rails
        # Round each rail into the side wall without a pocket behind its tip.
        radius = p.tracker_rail_cap_radius
        inner = p.inner_width/2-p.tracker_rail_width
        for sign in (-1, 1):
            square = Pos(sign*(inner+radius/2), p.tracker_rail_top_z-radius/2)*Rectangle(radius, radius)
            disc = Pos(sign*(inner+radius), p.tracker_rail_top_z-radius)*Circle(radius)
            case = case-y_extrude(square-disc, p.back_inner_y, p.tracker_divider)
        # Align finger access across the remaining full-height walls.
        case = case-y_extrude(tracker_notch_profile(p), -.1, p.back_outer_y+.2)
    # Open the floor around the moving comb. Its bottom prints directly on
    # the bed, rather than starting with a long unsupported internal arm.
    for i in range(p.card_count):
        x, y = p.toe_x(i), p.card_front_y+i*p.card_thickness
        foot_clearance = Pos(x-p.radial_clearance, y-p.axial_clearance, -.1)*Box(
            p.lifter_tip_x-x+2*p.radial_clearance,
            p.card_thickness+2*p.axial_clearance, p.floor_thickness+.2,
            align=(Align.MIN, Align.MIN, Align.MIN))
        case = case-foot_clearance
    case = case-y_cylinder(p.pivot_x, p.front_wall, p.pivot_z,
                          p.hub_radius+p.radial_clearance, p.back_inner_y-p.front_wall)
    case = add_top_catches(case, p)
    pivot_wall = p.tracker_divider if p.tracker_slot else p.back_wall
    axle = y_cylinder(p.pivot_x, p.front_wall/2, p.pivot_z, p.pin_diameter/2,
                      p.back_inner_y+pivot_wall/2-p.front_wall/2)
    case = case.fuse(axle)
    case = round_case_outer_edges(case, p)
    cutters = []
    if p.top_catches:
        faces = [(-.1, p.front_wall+.2), (p.rear_wall_inner_y-.1, p.back_wall+.2)]
        for front, depth in faces:
            for sign in (-1, 1):
                for cut in make_face_relief(p, sign, front, depth).solids():
                    cutters.append(cut)
                    case = case-cut
        for sign in (-1, 1):
            cut = make_outer_root_relief(p, sign)
            cutters.append(cut)
            case = case-cut
    # Separate the central opening rim from the moving corner flanges
    # before applying its small round.
    case = round_case_edges(case, p, cutters)
    # The offset paths already have round ends. Keep their normal gap
    # constant; the case perimeter and card-mouth rims are rounded above.
    case.label, case.color = 'PLA - Native parametric wallet case', Color(.43, .61, .75)
    return case


def round_case_outer_edges(case, p):
    """Soften the front/back perimeters before cutting the narrow reliefs."""
    if p.edge_radius == 0:
        return case
    caps = [edge for edge in case.edges() if edge.bounding_box().size.Y < 1e-5
            and (abs(edge.center().Y) < 1e-5 or abs(edge.center().Y-p.back_outer_y) < 1e-5)]
    return fillet(caps, min(p.edge_radius, .45*min(p.front_wall, p.back_wall)))


def round_case_edges(case, p, reliefs=()):
    """Round exposed side edges and opening rims without filling clearances."""
    if p.edge_radius == 0:
        return case
    slot = make_button_slot(p).bounding_box()
    mouth_planes = [p.front_wall, p.back_inner_y]
    if p.tracker_slot:
        mouth_planes.extend((p.tracker_front_y, p.tracker_back_y))

    def on_outer_profile(point):
        x, z, half, r, height = abs(point.X), point.Z, p.outer_width/2, p.corner_radius, p.height
        side = r-1e-5 <= z <= height-r+1e-5 and abs(x-half) < 1e-5
        corner = (z >= height-r-1e-5 and x >= half-r-1e-5
                  and abs((x-half+r)**2+(z-height+r)**2-r*r) < 1e-4)
        top = abs(z-height) < 1e-5 and x <= half-r+1e-5
        return side or corner or top

    face_map = {}
    for face in case.faces():
        for edge in face.edges():
            face_map.setdefault(edge, []).append(face)
    exposed = []
    for edge, faces in face_map.items():
        if len(faces) != 2:
            continue
        point = edge.position_at(.5)
        if any(cut.is_inside(point, tolerance=1e-5) for cut in reliefs):
            continue  # Narrow face-cut rims receive their smaller round later.
        if (p.top_catches and abs(point.Z-p.height) < 1e-5
                and abs(point.X) > p.catch_face_top_x):
            # The inner flange edge ends tangentially at the rolling nose.
            # A second fillet here would taper to zero at that junction.
            continue
        n1, n2 = (face.normal_at(point) for face in faces)
        if n1.dot(n2) > .99999:
            continue  # Already tangent, including the large outer rounds.
        mouth = (point.Z > p.catch_base_z+1.5
                 and any(abs(point.Y-y) < 1e-5 for y in mouth_planes))
        drive_rim = (abs(point.Y-p.front_wall) < 1e-5
                     and slot.min.X-1e-5 <= point.X <= slot.max.X+1e-5
                     and slot.min.Z-1e-5 <= point.Z <= slot.max.Z+1e-5)
        divider_rim = (p.tracker_slot and point.Z >= p.tracker_divider_top_z-1e-5
                       and abs(point.X) <= p.inner_width/2+1e-5
                       and any(abs(point.Y-y) < 1e-5 for y in (p.back_inner_y, p.tracker_front_y)))
        if not (on_outer_profile(point) or mouth or drive_rim or divider_rim):
            continue
        if case.is_inside(point+(n1-n2).normalized()*.002):
            continue  # Concave fillets would add material into a clearance.
        exposed.append(edge)
    return fillet(exposed, p.rim_radius) if exposed else case


def lifter_profile(p, index):
    """A quadratic cam from the bed to a crest near the pivot.

    The vertical tangent at the toe blends into a horizontal crest. Crests
    sit at or just behind the pivot, easing the initial card rise while
    keeping distinct, meshable step boundaries at the top of the comb.
    """
    toe, crest = p.toe_x(index), p.crest_x(index)
    tip = p.lifter_tip_x
    # OCC can leave holes when triangulating the narrow faces between
    # adjacent tangent quadratic surfaces. Chords bounded to 0.001 mm keep
    # the exported comb manifold, below the normal 0.01 mm mesh tolerance.
    # For a quadratic, chord error is <= |B''|*dt**2/8.
    segments = ceil(sqrt(sqrt((crest-toe)**2+p.card_rest_z**2)/(4*CAM_PROFILE_TOLERANCE)))
    points = [(toe+(crest-toe)*(i/segments)**2,
               p.card_rest_z*(2*i/segments-(i/segments)**2)) for i in range(segments+1)]
    # Keep the shared rear curve independent of the leading profile.
    edges = [Polyline(*points),
             Bezier((p.cam_crest_x, p.card_rest_z),
                    (p.cam_crest_x+.55*(tip-p.cam_crest_x), p.card_rest_z),
                    (tip, p.card_rest_z), (tip, 0)),
             Polyline((tip, 0), (toe, 0))]
    if crest < p.cam_crest_x:
        edges.append(Polyline((crest, p.card_rest_z), (p.cam_crest_x, p.card_rest_z)))
    return make_face(edges)


def button_profile_points(p):
    """Continuous radial valley, crest and rear roll; radius is normalized.

    The front is one degree-six curve. It reaches its only outward crest
    at t=1/2, with no flat band between the valley and the outer shoulder.
    Rear controls match its first two derivatives after rescaling time,
    then meet the flat stem seat with zero slope and curvature.
    """
    front = -p.axial_clearance-p.button_thickness
    depth, rounding = p.button_dish_depth, p.button_shoulder_scale
    radii = (0, 1-.7*rounding, 1-.4*rounding, 1-.15*rounding,
             1-.04*rounding, 1, 1)
    face = [(r, front+depth*c) for r, c in
            zip(radii, (1, 1, .05, -.425, -.75, 1.5, 3))]
    side, back = face[-1][1], -p.axial_clearance
    time_scale = min(1, (back-side)/(3*depth))
    step = side-face[-2][1]
    seat = p.button_back_seat_fraction
    rear = [(1, side), (1, side+time_scale*step),
            (1+time_scale**2*(radii[-3]-1),
             side+2*time_scale*step+time_scale**2*(side-2*face[-2][1]+face[-3][1])),
            (seat+(1-seat)*17/35, back),
            (seat+(1-seat)*.2, back), (seat+(1-seat)*3/35, back), (seat, back)]
    return face, rear


def make_thumb_button(p):
    """Oval pillow whose valley rises directly into rolled shoulders."""
    if p.button_dish_depth:
        face, rear = button_profile_points(p)
        with BuildLine() as outline:
            Bezier(*face)
            Bezier(*rear)
            Polyline(rear[-1], (0, -p.axial_clearance), face[0])
        body = revolve(make_face(outline.edges()), axis=Axis.Y)
        oval = body.transform_geometry(Matrix([
            [p.button_width/2, 0, 0, 0], [0, 1, 0, 0],
            [0, 0, p.button_height/2, 0], [0, 0, 0, 1]]))
        # Affine scaling converts the flat seat to a spline surface too.
        # Restore its analytic plane for dependable stem construction.
        faces = oval.faces()
        back = next(face for face in faces if face.bounding_box().size.Y < 1e-5)
        oval = Solid(Shell([Face(back.outer_wire()) if face == back else face for face in faces]))
        return Pos(p.button_x, 0, p.button_z)*oval
    button = Pos(p.button_x, 0, p.button_z)*y_extrude(
        RectangleRounded(p.button_width, p.button_height,
                         min(p.button_width, p.button_height)/2-.1),
        -p.axial_clearance-p.button_thickness, p.button_thickness)
    if p.button_rim_radius:
        caps = [edge for edge in button.edges() if edge.bounding_box().size.Y < 1e-5]
        button = fillet(caps, p.button_rim_radius)
    return button


def make_lifter(p):
    fingers = []
    for i in range(p.card_count):
        fingers.append(y_extrude(lifter_profile(p, i),
                                 p.card_front_y+i*p.card_thickness, p.card_thickness))
    cam = fingers[0].fuse(*fingers[1:])-y_cylinder(
        p.pivot_x, p.card_front_y-.1, p.pivot_z,
        p.pin_diameter/2+p.radial_clearance, p.card_back_y-p.card_front_y+.2)
    stem = y_cylinder(p.button_x, -p.axial_clearance, p.button_z,
                      p.button_stem_diameter/2, p.card_front_y+p.axial_clearance+.4)
    button = make_thumb_button(p)
    if p.button_dish_depth:
        # Sew the common stem annulus directly. A coplanar boolean against
        # the freeform pad is much slower and adds no useful geometry.
        back = next(face for face in button.faces() if face.bounding_box().size.Y < 1e-5)
        base = next(face for face in stem.faces()
                    if face.geom_type == GeomType.PLANE
                    and abs(face.center().Y+p.axial_clearance) < 1e-5)
        seat = Face(back.outer_wire(), [base.outer_wire()])
        grip = Solid(Shell([face for face in button.faces() if face != back]
                           +[seat]+[face for face in stem.faces() if face != base]))
        cam = cam.fuse(grip)
    else:
        cam = cam.fuse(stem, button)
    cam.label, cam.color = 'PLA - Quadratic staggered lifter and thumb button', Color(.90, .65, .20)
    return cam


def card_lifts(p, angle):
    """Horizontal-follower rise on the ideal quadratic Bezier cam.

    From the crest toward the toe, x = crest-span*(2*t-t*t) and
    z = rest*(1-t*t). Maximising the rotated Z gives the moving contact
    parameter t = span*sin(a)/(span*sin(a)+rest*cos(a)). Card rise is
    progressive, not a prescribed theta-squared law over the whole stroke.
    """
    if not isfinite(angle) or not 0 <= angle <= p.travel_degrees:
        raise ValueError('Card lift angle must be within the configured button travel')
    a = radians(angle)
    s, c = sin(a), cos(a)
    values = []
    for i in range(p.card_count):
        base = (p.pivot_z+(p.pivot_x-p.crest_x(i))*s
                +(p.card_rest_z-p.pivot_z)*c-p.card_rest_z)
        span = p.crest_x(i)-p.toe_x(i)
        w = span*s
        values.append(base+w*w/(w+p.card_rest_z*c))
    return values


def make_cards(p, angle=0):
    cards = []
    for i, lift in enumerate(card_lifts(p, angle)):
        card = Pos(0, 0, p.card_rest_z+lift+p.card_height/2)*y_extrude(
            RectangleRounded(p.card_width, p.card_height, p.card_corner_radius),
            p.front_wall+i*p.card_thickness, p.card_thickness-.04)
        card.label, card.color = f'Inspection only - card {i+1}', Color(.8, .8, .85)
        cards.append(card)
    return cards


def make_tracker_card(p):
    """Stationary inspection proxy; never part of the printing exports."""
    if not p.tracker_slot:
        return None
    card = Pos(0, 0, p.tracker_seat_z+p.tracker_card_height/2)*y_extrude(
        RectangleRounded(p.card_width, p.tracker_card_height, p.card_corner_radius),
        p.tracker_front_y+p.axial_clearance, p.tracker_thickness)
    card.label, card.color = 'Inspection only - Fixed Pebblebee card', Color(.68, .36, .67)
    return card


def make_wallet(p=WalletParameters(), clip_style='none'):
    if clip_style not in ('none', 'hinged', 'mixed'):
        raise ValueError('clip_style must be none, hinged or mixed')
    result = WalletBuild(p, make_case(p), make_lifter(p), clip_style=clip_style)
    if clip_style != 'none':
        attach_clip(result)
    def named_solid(shape):
        if not shape.is_valid or len(shape.solids()) != 1:
            raise ValueError(f'{shape.label}: expected one valid solid')
        solid = shape.solids()[0]
        solid.label, solid.color = shape.label, shape.color
        return solid
    result.case, result.lifter = map(named_solid, (result.case, result.lifter))
    result.extras = list(map(named_solid, result.extras))
    result.caps = list(map(named_solid, result.caps))
    result.carriers = list(map(named_solid, result.carriers))
    return result


def attach_clip(wallet):
    """Both clip mounts derive their position from the native card cavity."""
    p, case = wallet.parameters, wallet.case
    rear = p.rear_wall_inner_y
    direct = p.magnet_loading == 'edge'
    side = p.magnet_loading in ('side', 'edge')
    pockets = edge_load if direct else side_load
    thickness = p.clip_plate_thickness
    if side and p.back_wall < 2.2:
        raise ValueError('Side loading needs a wallet back wall of at least 2.2 mm')
    face_y = p.clip_face_y
    if p.outer_width < hinged.WIDTH+2:
        raise ValueError('Wallet must be wider than the money clip')
    if p.height < hinged.TIP_X+thickness+2:
        raise ValueError('Wallet is too short for the money clip')
    if wallet.clip_style == 'hinged':
        second_angle = -90 if side else 0
        root, closing, fixed = hinged.make_clip(
            90, second_angle, magnet_pockets=not side, thickness=thickness, upright_closing=side)
        mount = Pos(0, face_y, 0)*Rot(0, 0, 90)
        fixed = mount*fixed
        fixed_location = (mount*hinged.main_hinge_location(-90, thickness)
                     * Pos(0, 0, 2*thickness)*Rot(180, 0, 0)
                     * hinged.moving_body_location(thickness))
        moving_location = mount*hinged.bottom_hinge_location(second_angle, thickness)
        cavities = (fixed_location*pockets.plate_cavities() if side
                    else clip_cavities(fixed_location*hinged.magnet_loading_location(True)))
        b = fixed.bounding_box()
        keep = Pos(b.min.X-1, rear, b.min.Z-1)*Box(
            b.size.X+2, b.max.Y-rear+1, b.size.Z+2,
            align=(Align.MIN, Align.MIN, Align.MIN))
        fixed = blend_clip_edges(fixed & keep, cavities, p, face_y)
        # A flush wall reaches the concave blend above the root link.
        # Clear its rotational envelope as the surrounding wall grows.
        projection = face_y-p.back_outer_y
        axis_radius = thickness+.35+max(0, hinged.HINGE_BLEND_RADIUS-projection)
        axis = Pos(0, face_y, thickness)*Rot(0, 90, 0)*Cylinder(
            axis_radius, hinged.WIDTH+.7,
            align=(Align.CENTER, Align.CENTER, Align.CENTER))
        foot = Pos(-hinged.WIDTH/2-.35, p.clip_back_y-.1, -.1)*Box(
            hinged.WIDTH+.7, thickness+1.6, 1.3,
            align=(Align.MIN, Align.MIN, Align.MIN))
        case = (case-axis-foot).fuse(fixed)-cavities
        secondary_relief = hinged.secondary_hinge_relief(thickness)
        if secondary_relief is not None:
            case = case-mount*hinged.main_hinge_location(-90, thickness)*secondary_relief
        if side:
            closing = (mount*closing)-moving_location*pockets.plate_cavities()
        else:
            closing = mount*closing
        wallet.extras = [mount*root, closing]
        for shape, name in zip(wallet.extras, ('Root link', 'Closing plate')):
            shape.label, shape.color = f'PLA - Hinged money clip {name}', Color(.90, .65, .20)
    else:
        anchor_options = ({'anchor_core_thickness': edge_load.CHANNEL_DEPTH,
                           'anchor_skin': min(edge_load.BACKING, edge_load.FACE_SKIN)}
                          if direct else {})
        parts = mixed.make_clip(magnet_pockets=not side, thickness=thickness, **anchor_options)
        mount = Pos(0, face_y, 0)
        fixed, moving = mount*parts.fixed, mount*parts.moving
        fixed_location = mount*mixed.plate_location(thickness=thickness)
        moving_location = mount*mixed.plate_location(True, thickness=thickness)
        cavities = (fixed_location*pockets.plate_cavities() if side
                    else clip_cavities(fixed_location*hinged.magnet_loading_location(True)))
        fixed = blend_clip_edges(fixed, cavities, p, face_y)
        back = p.clip_back_y+(edge_load.BACKING if direct else .8)
        clearance, ramp = .35, .6
        front = face_y+mixed.PRINT_GAP+thickness+1
        profile = Polygon((back+clearance, 0), (front, 0),
                          (front, mixed.ANCHOR_TOP+1), (back, mixed.ANCHOR_TOP+1),
                          (back, mixed.ANCHOR_BASE),
                          (back+clearance, mixed.ANCHOR_BASE-ramp), align=None)
        mask = (Pos(-mixed.WIDTH/2-1, 0, 0)*Rot(0, 0, 90)*Rot(90, 0, 0)
                * extrude(profile, amount=mixed.WIDTH+2, dir=(0, 0, 1)))
        tpu = (mount*parts.tpu) & mask
        relief = Pos(-mixed.WIDTH/2-clearance, back, -.1)*Box(
            mixed.WIDTH+2*clearance, front-back, mixed.ANCHOR_BASE+.1,
            align=(Align.MIN, Align.MIN, Align.MIN))
        case = (case-relief-tpu).fuse(fixed)-cavities
        if side:
            moving = moving-moving_location*pockets.plate_cavities()
        moving.label, moving.color = 'PLA - Mixed money clip closing plate', Color(.90, .65, .20)
        tpu.label, tpu.color = 'TPU 95A - Mixed money clip flexure and anchors', Color(.31, .71, .45)
        wallet.extras = [moving, tpu]
    case.label, case.color = f'PLA - Native wallet with {wallet.clip_style} money clip', Color(.43, .61, .75)
    wallet.case = case
    if side:
        wallet.case = case-fixed_location*pockets.access_cavities(p.outer_width/2, p.clip_wall_depth)
        wallet.case = fixed_location*pockets.round_wallet_access_edges(
            fixed_location.inverse()*wallet.case, p.outer_width/2, p.clip_wall_depth, p.edge_radius)
        wallet.case.label, wallet.case.color = case.label, case.color
        wallet.magnet_mounts = [fixed_location, moving_location]
        if direct:
            wallet.case = wallet.case.fuse(fixed_location*edge_load.plate_features())
            wallet.case.label, wallet.case.color = case.label, case.color
            index = 1 if wallet.clip_style == 'hinged' else 0
            closing = wallet.extras[index]
            combined = closing.fuse(moving_location*edge_load.plate_features())
            combined.label, combined.color = closing.label, closing.color
            wallet.extras[index] = combined
            for location in wallet.magnet_mounts:
                wallet.inspection_magnets.extend(location*m for m in edge_load.magnets())
            return
        for plate, location in enumerate(wallet.magnet_mounts):
            for row_index, row in enumerate(hinged.MAGNET_ROWS):
                for side in (-1, 1):
                    carrier = side_load.make_carrier(side=side)
                    installed = location*Pos(row, 0, side_load.INSTALL_Z)*carrier
                    installed.label = (f'PLA - {"Fixed" if plate == 0 else "Closing"} row {row_index+1} '
                                       f'{"left" if side == -1 else "right"} two-magnet insert')
                    wallet.installed_carriers.append(installed)
                    wallet.inspection_magnets.extend(location*m for m in side_load.magnets(row, side))
                    i = len(wallet.carriers)
                    flat = Rot(0, 0, 90)*carrier
                    loose = Pos(p.outer_width/2+3+22*(i % 2)-flat.bounding_box().min.X,
                                2+21*(i//2)-flat.bounding_box().min.Y, 0)*flat
                    loose.label, loose.color = installed.label, carrier.color
                    wallet.carriers.append(loose)
        return
    caps = mixed.make_caps_print_layout()
    offset = max(0, p.outer_width/2+3-caps.bounding_box().min.X)
    wallet.caps = [Pos(offset, 0, 0)*cap for cap in caps]
    for i, cap in enumerate(wallet.caps):
        cap.label, cap.color = f'PLA - Money clip magnet cap {i+1:02d}', Color(.90, .65, .20)


def clip_cavities(placement):
    cutters = []
    for x, y in hinged.MAGNET_CENTRES:
        for size, start, depth in (
            (hinged.MAGNET_POCKET_SIZE, -.1, hinged.MAGNET_POCKET_DEPTH+.1),
            (hinged.CAP_SEAT_SIZE, -.1, hinged.CAP_SEAT_DEPTH+.1),
            (hinged.CAP_GROOVE_SIZE, hinged.CAP_GROOVE_BOTTOM,
             hinged.CAP_GROOVE_TOP-hinged.CAP_GROOVE_BOTTOM),
        ):
            cutters.append(placement*Pos(x, y, start)*hinged.pocket_prism(size, depth))
    return Compound(cutters)


def blend_clip_edges(fixed, cavities, p, face_y):
    """Blend fixed rims into the case in CAD, preserving the cap-seat collars."""
    bounds, pockets = fixed.bounding_box(), cavities.bounding_box()
    if face_y <= p.back_outer_y:
        return fixed

    def profile(edge, width, sign=1):
        inner, back = edge-sign*width, p.back_outer_y
        with BuildLine() as curve:
            Bezier((inner, face_y), (inner+sign*width/3, face_y),
                   (edge-sign*width/3, back), (edge, back))
            Polyline((edge, back), (edge+sign, back),
                     (edge+sign, face_y+1), (inner, face_y+1), (inner, face_y))
        return make_face(curve.edges())

    for edge, pocket, sign in ((bounds.min.X, pockets.min.X, -1),
                               (bounds.max.X, pockets.max.X, 1)):
        width = min(.7, max(0, sign*(edge-pocket)-.35))
        if width:
            cutter = Pos(0, 0, bounds.min.Z-1)*extrude(
                profile(edge, width, sign), amount=bounds.size.Z+2, dir=(0, 0, 1))
            fixed = fixed-cutter
    width = min(1.5, max(0, bounds.max.Z-pockets.max.Z-.35))
    if width:
        cutter = Pos(bounds.max.X+1, 0, 0)*Rot(0, -90, 0)*extrude(
            profile(bounds.max.Z, width), amount=bounds.size.X+2, dir=(0, 0, 1))
        fixed = fixed-cutter
    return fixed


def make_retention_sample(p, case=None):
    """Keep the real top and spring anchors in the wallet's upright print pose."""
    if not p.top_catches:
        raise ValueError('Enable top_catches to make a retention fit sample')
    case = make_case(p) if case is None else case
    bottom = p.catch_base_z-2
    window = Pos(0, p.back_outer_y/2, (bottom+p.height+.2)/2)*Box(
        p.outer_width+2, p.back_outer_y+.4, p.height+.2-bottom)
    sample = Pos(0, 0, -bottom)*(case & window)
    if not sample.is_valid or len(sample.solids()) != 1:
        raise ValueError('The retention sample must be one connected solid')
    sample = sample.solids()[0]
    sample.label, sample.color = 'PLA - Upright diagonal latch test', case.color
    return sample


def export_retention_sample(p, output):
    output = Path(output)
    output.mkdir(parents=True, exist_ok=True)
    sample = make_retention_sample(p)
    export_step(sample, output/'wallet_top_fit_test.step')
    mesher = Mesher()
    mesher.add_shape(sample, linear_deflection=.01)
    mesher.write(output/'wallet_top_fit_test.3mf')
    mesher.write(output/'wallet_top_fit_test.stl')
    report = {'mode': 'upright top-retention fit test', 'card_count': p.card_count,
              'tracker_slot': p.tracker_slot, 'case_width_mm': p.outer_width,
              'case_depth_mm': p.back_outer_y, 'sample_height_mm': sample.bounding_box().size.Z,
              'root_angle_degrees': 45, 'root_width_mm': p.catch_root_width,
              'root_bend_radius_mm': p.catch_root_radius,
              'inner_guide_thickness_mm': p.catch_guide_thickness,
              'clearance_travel_per_side_mm': p.catch_clearance_travel,
              'notes': ['Print upright in the intended wallet material.',
                        'Check insertion, release and repeated flexing before printing a complete wallet.',
                        'The diagonal roots still cross layer bonds; CAD does not predict fatigue life.']}
    (output/'wallet_report.json').write_text(json.dumps(report, indent=2)+'\n')
    return sample, report


def export_print_parts(wallet, output):
    """Write separate wallet/tray print files without moving any components."""
    output = Path(output)
    output.mkdir(parents=True, exist_ok=True)
    p = wallet.parameters
    tracker_label = ' + fixed tracker' if p.tracker_slot else ''
    exports = {}

    def mesh_parts(shapes):
        mesher = Mesher()
        for shape in shapes:
            tolerance = (BUTTON_MESH_DEFLECTION
                         if shape is wallet.lifter and p.button_dish_depth else .01)
            mesher.add_shape(shape, linear_deflection=tolerance)
        return mesher

    for stem, shapes, label in (
        ('wallet_print', wallet.wallet_parts,
         f'Native wallet - {p.card_count} cards - {wallet.clip_style} clip{tracker_label}'),
        ('magnet_trays', wallet.carriers, f'Native wallet magnet trays - {len(wallet.carriers)} PLA parts'),
    ):
        if not shapes:
            for suffix in ('.step', '.3mf', '.stl'):
                (output/f'{stem}{suffix}').unlink(missing_ok=True)
            continue
        layout = Compound(children=[deepcopy(s) for s in shapes])
        export_step(layout, output/f'{stem}.step')
        mesher = mesh_parts(shapes)
        iterator, items = mesher.model.GetBuildItems(), []
        while iterator.MoveNext():
            items.append(iterator.GetCurrent())
        for item in items:
            mesher.model.RemoveBuildItem(item)
        assembly = mesher.model.AddComponentsObject()
        assembly.SetName(label)
        for mesh in mesher.meshes:
            assembly.AddComponent(mesh, mesher.wrapper.GetIdentityTransform())
        mesher.model.AddBuildItem(assembly, mesher.wrapper.GetIdentityTransform())
        mesher.write(output/f'{stem}.3mf')
        exports[stem] = {'3mf': f'{stem}.3mf', 'step': f'{stem}.step',
                         'parts': [s.label for s in shapes]}
    for stem, shapes, group, key in (
        ('wallet_pla', [s for s in wallet.wallet_parts if not s.label.startswith('TPU')],
         'wallet_print', 'pla_stl'),
        ('wallet_tpu', [s for s in wallet.wallet_parts if s.label.startswith('TPU')],
         'wallet_print', 'tpu_stl'),
        ('magnet_trays', wallet.carriers, 'magnet_trays', 'stl'),
    ):
        if shapes:
            material_mesh = mesh_parts(shapes)
            material_mesh.write(output/f'{stem}.stl')
            exports[group][key] = f'{stem}.stl'
        else:
            (output/f'{stem}.stl').unlink(missing_ok=True)
    # Remove only our generated per-part exports so a previous button stand
    # cannot linger when this directory is regenerated with fewer parts.
    for old_part in output.glob('part_[0-9][0-9].stl'):
        old_part.unlink()
    for i, shape in enumerate(wallet.parts):
        one = mesh_parts([shape])
        one.write(output/f'part_{i:02d}.stl')
    return exports


def export_design(p, clip_style, output):
    output = Path(output)
    output.mkdir(parents=True, exist_ok=True)
    wallet = make_wallet(p, clip_style)
    print_exports = export_print_parts(wallet, output)
    export_step(wallet.inspection(angle=0, cards=True), output/'wallet_stowed.step')
    export_step(wallet.inspection(cards=True), output/'wallet_raised.step')
    report = {'card_count': p.card_count, 'clip': clip_style, 'card_pitch_mm': p.card_thickness,
              'tpu_web_to_anchor_radius_mm': mixed.WEB_ROOT_RADIUS if clip_style == 'mixed' else None,
              'case_width_mm': p.outer_width, 'case_height_mm': p.height,
              'case_depth_mm': p.back_outer_y, 'card_cavity_back_y_mm': p.back_inner_y,
              'rear_wall_inner_y_mm': p.rear_wall_inner_y,
              'back_wall_mm': p.back_wall,
              'money_face_y_mm': p.clip_face_y if clip_style != 'none' else None,
              'fixed_clip_projection_mm': round(p.clip_face_y-p.back_outer_y, 6) if clip_style != 'none' else None,
              'fixed_clip_backing_mm': round(p.clip_back_y-p.rear_wall_inner_y+side_load.BACKING, 6)
                                      if wallet.carriers else None,
              'magnet_loading': {'type': p.magnet_loading if clip_style != 'none' else None,
                                 'magnet_size_mm': [10, 5, 2],
                                 'carrier_count': len(wallet.carriers),
                                 'magnets_per_carrier': 2 if wallet.carriers else None,
                                 'inserts_per_plate': 4 if wallet.carriers else None,
                                 'inserts_per_side': 4 if wallet.carriers else None,
                                 'center_spine_width_mm': side_load.CENTER_SPINE_WIDTH if wallet.carriers else None,
                                 'magnet_centres_across_width_mm': list(side_load.MAGNET_Y) if wallet.carriers else None,
                                 'backing_mm': side_load.BACKING if wallet.carriers else None,
                                 'money_face_skin_mm': side_load.FACE_SKIN if wallet.carriers else None,
                                 'carrier_thickness_mm': side_load.CARRIER_THICKNESS if wallet.carriers else None,
                                 'channel_depth_mm': side_load.CHANNEL_DEPTH if wallet.carriers else None,
                                 'plate_thickness_mm': side_load.PLATE_THICKNESS if wallet.carriers else None,
                                 'magnet_retention': 'lower corner stops and two broad upper retaining tabs' if wallet.carriers else None,
                                 'magnet_window_mm': list(side_load.WINDOW_SIZE) if wallet.carriers else None,
                                 'magnet_tab_contact_length_mm': side_load.MAGNET_TAB_LENGTH if wallet.carriers else None,
                                 'magnet_vertical_clearance_mm': round(side_load.CATCH_UNDERSIDE-side_load.STOP_THICKNESS
                                                                       -hinged.MAGNET_THICKNESS, 2) if wallet.carriers else None,
                                 'minimum_magnet_to_money_face_mm': round(side_load.FACE_SKIN+side_load.CARRIER_THICKNESS
                                                                        -side_load.CATCH_UNDERSIDE, 2) if wallet.carriers else None,
                                 'carrier_reaches_wallet_edge': False if wallet.carriers else None,
                                 'independent_tray_latches': True if wallet.carriers else None,
                                 'tray_release': 'flush movable end-cap corner directly connected to latch arm' if wallet.carriers else None,
                                 'release_paddle_travel_mm': side_load.RELEASE_TRAVEL if wallet.carriers else None,
                                 'release_paddle_stop_gap_mm': side_load.RELEASE_PADDLE_GAP if wallet.carriers else None,
                                 'latch_engagement_mm': round(side_load.LATCH_REACH-(side_load.CHANNEL_HALF_HEIGHT-side_load.CARRIER_HEIGHT/2), 2) if wallet.carriers else None,
                                 'release_tool_example_mm': [side_load.RELEASE_TOOL_WIDTH, side_load.RELEASE_TOOL_THICKNESS] if wallet.carriers else None,
                                 'wallet_guides': 'open symmetric curved scallops' if wallet.carriers else None,
                                 'access': 'both side edges; one independent tray per row and side on each plate' if wallet.carriers else None,
                                 'entrance_covers': 'peaked caps with flush movable latch corners' if wallet.carriers else None,
                                 'end_cover_depth_mm': {'fixed': side_load.CHANNEL_DEPTH,
                                                        'closing': side_load.CHANNEL_DEPTH} if wallet.carriers else None,
                                 'upright_channel_roof_degrees': 45 if wallet.carriers else None,
                                 'hinged_second_joint_print_angle_degrees': -90 if wallet.carriers and clip_style == 'hinged' else None,
                                 'flat_jaw_bridge_mm': 0 if wallet.carriers and clip_style == 'hinged' else None,
                                 'flat_jaw_port_bridge_mm': 0 if wallet.carriers and clip_style == 'hinged' else None},
              'tracker_slot': {'enabled': p.tracker_slot,
                               'card_thickness_mm': p.tracker_thickness if p.tracker_slot else None,
                               'card_height_mm': p.tracker_card_height if p.tracker_slot else None,
                               'divider_thickness_mm': p.tracker_divider if p.tracker_slot else None,
                               'divider_top_z_mm': p.tracker_divider_top_z if p.tracker_slot else None,
                               'rail_width_mm': p.tracker_rail_width if p.tracker_slot else None,
                               'rail_top_z_mm': p.tracker_rail_top_z if p.tracker_slot else None,
                               'rail_cap_radius_mm': p.tracker_rail_cap_radius if p.tracker_slot else None,
                               'lifter_sweep_top_z_mm': p.lifter_sweep_top_z,
                               'clearance_per_face_mm': p.axial_clearance if p.tracker_slot else None,
                               'added_depth_mm': p.rear_wall_inner_y-p.back_inner_y,
                               'floor_z_mm': p.tracker_seat_z if p.tracker_slot else None,
                               'stowed_top_z_mm': p.tracker_seat_z+p.tracker_card_height if p.tracker_slot else None,
                               'moves_with_lifter': False},
              'lifter_travel_degrees': p.travel_degrees,
              'lifter_profile': 'quadratic Bezier; vertical toe tangent and horizontal crest',
              'lifter_profile_tolerance_mm': CAM_PROFILE_TOLERANCE,
              'lifter_crest_x_mm': p.cam_crest_x,
              'lifter_crest_spread_mm': p.lifter_crest_spread,
              'lifter_toe_positions_x_mm': [p.toe_x(i) for i in range(p.card_count)],
              'card_lift_samples_mm': {str(a): card_lifts(p, a)
                                       for a in (0, p.travel_degrees/10, p.travel_degrees/2, p.travel_degrees)},
              'fan_view_side': 'button side; front card lowest, rear card highest',
              'button_arc_length_mm': radians(p.travel_degrees)*p.button_radius,
              'button_lever_radius_mm': p.button_radius,
              'button_size_mm': [p.button_width, p.button_height, p.button_thickness],
              'button_edge_radius_mm': p.button_rim_radius,
              'button_dish_depth_mm': p.button_dish_depth,
              'button_dish_size_mm': list(p.button_dish_size) if p.button_dish_depth else [0, 0],
              'button_profile': 'continuous oval valley and rolled shoulders' if p.button_dish_depth else 'flat rounded capsule',
              'button_center_thickness_mm': round(p.button_thickness-p.button_dish_depth, 3),
              'button_mesh_deflection_mm': BUTTON_MESH_DEFLECTION if p.button_dish_depth else .01,
              'button_projection_mm': p.axial_clearance+p.button_thickness,
              'longest_lifter_wall_gap_mm': p.inner_width/2+p.longest_toe_x,
              'case_edge_radius_mm': p.edge_radius,
              'case_rim_radius_mm': p.rim_radius,
              'card_lifts_mm': card_lifts(p, p.travel_degrees),
              'neighbor_stagger_mm': (card_lifts(p, p.travel_degrees)[-1]
                                      -card_lifts(p, p.travel_degrees)[0])/(p.card_count-1),
              'retention': {'type': 'top corners with 45-degree face springs' if p.top_catches else 'none',
                            'side_wall_thickness_mm': p.side_wall if p.top_catches else None,
                            'arm_length_mm': p.catch_length if p.top_catches else None,
                            'lip_projection_mm': p.catch_projection if p.top_catches else None,
                            'roll_radius_mm': p.catch_roll_radius if p.top_catches else None,
                            'roll_top_z_mm': p.height if p.top_catches else None,
                            'continuous_outer_shoulder': p.top_catches,
                            'clearance_travel_per_side_mm': p.catch_clearance_travel if p.top_catches else None,
                            'face_cut_gap_mm': p.catch_face_gap if p.top_catches else None,
                            'root_angle_degrees': 45 if p.top_catches else None,
                            'root_run_mm': p.catch_root_run if p.top_catches else None,
                            'root_width_mm': p.catch_root_width if p.top_catches else None,
                            'root_bend_radius_mm': p.catch_root_radius if p.top_catches else None,
                            'inner_guide_thickness_mm': p.catch_guide_thickness if p.top_catches else None,
                            'side_guides_continuous': True,
                            'shared_tracker_corner_clamps': p.tracker_slot and p.top_catches,
                            'front_alignment_spring': False},
              'parts': [s.label for s in wallet.parts],
              'print_exports': print_exports,
              'notes': ['Native build123d geometry; no wallet STL is imported.',
                        'Use slicer-generated support for the projecting thumb button as needed.',
                        'Keep both face reliefs clear; their diagonal roots share the corner bending load.',
                        'The side guides remain continuous. The tracker stays on its own fixed floor.',
                        'The stack can move in depth; actual card thickness and position affect the stagger.',
                        'Slide the button along the arc to raise cards; return it before inserting them.',
                        'Card retention, print clearances and mechanism durability require a physical trial.']}
    if p.magnet_loading == 'edge' and clip_style != 'none':
        report['magnet_loading'] = edge_load.design_report()
        report['fixed_clip_backing_mm'] = round(p.clip_back_y-p.rear_wall_inner_y+edge_load.BACKING, 6)
        report['magnet_loading']['hinged_second_joint_print_angle_degrees'] = -90 if clip_style == 'hinged' else None
        report['magnet_loading']['hinged_second_joint_barrel_diameter_mm'] = (
            2*hinged.second_hinge_radius(p.clip_plate_thickness) if clip_style == 'hinged' else None)
        report['magnet_loading']['tpu_anchor_core_mm'] = edge_load.CHANNEL_DEPTH if clip_style == 'mixed' else None
    (output/'wallet_report.json').write_text(json.dumps(report, indent=2)+'\n')
    return wallet, report


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--cards', type=int, choices=range(3, 10), default=6)
    parser.add_argument('--card-thickness', type=float, default=.8,
                        help='Pitch for each card in mm; default 0.8, adjust for your actual cards')
    parser.add_argument('--back-wall', type=float, default=WalletParameters.back_wall,
                        help=f'Back wall in mm; {side_load.PLATE_THICKNESS:.1f} makes tray plates flush, {edge_load.PLATE_THICKNESS:.1f} for the edge variant')
    parser.add_argument('--clip', choices=('none', 'hinged', 'mixed'), default='none')
    parser.add_argument('--magnet-loading', choices=('side', 'caps', 'edge'), default='side',
                        help=f'Side trays (default), legacy caps, or smooth 20x10x{edge_load.MAGNET_SIZE[2]:g} mm pockets with integral latches')
    parser.add_argument('--tracker-slot', action='store_true',
                        help='Add a stationary Pebblebee card pocket behind the lifting cards')
    parser.add_argument('--tracker-thickness', type=float, default=1.78,
                        help='Tracker thickness in mm; default 1.78 for Pebblebee Card 5')
    parser.add_argument('--tracker-height', type=float,
                        help='Measured tracker height in mm; its seat aligns the top with the lowered cards')
    parser.add_argument('--output', type=Path)
    parser.add_argument('--retention-fit-test', action='store_true',
                        help='Export only the upright top section to try the diagonal corner springs')
    parser.add_argument('--view', action='store_true')
    parser.add_argument('--view-state', choices=('print', 'stowed', 'raised', 'trays'), default='print',
                        help='Choose the print layout, stowed/raised wallet, or loose magnet trays')
    args = parser.parse_args(argv)
    if args.magnet_loading == 'edge' and args.clip == 'none' and not args.retention_fit_test:
        parser.error('--magnet-loading edge requires --clip hinged or --clip mixed')
    if args.view_state == 'trays':
        if args.retention_fit_test:
            parser.error('--view-state trays cannot be combined with --retention-fit-test')
        if args.clip == 'none' or args.magnet_loading != 'side':
            parser.error('--view-state trays requires --clip hinged or --clip mixed with side-loading magnets (the default)')
    suffix = '_tracker' if args.tracker_slot else ''
    if args.magnet_loading == 'caps' and args.clip != 'none':
        suffix += '_caps'
    if args.magnet_loading == 'edge' and args.clip != 'none':
        suffix += '_edge_20x10'
    p = WalletParameters(card_count=args.cards, card_thickness=args.card_thickness,
                         tracker_slot=args.tracker_slot, tracker_thickness=args.tracker_thickness,
                         tracker_height=args.tracker_height, magnet_loading=args.magnet_loading,
                         back_wall=args.back_wall)
    mode = 'top_fit_test' if args.retention_fit_test else args.clip
    output = args.output or Path('output/parametric_wallet')/f'{args.cards}_cards_{mode}{suffix}'
    if args.retention_fit_test:
        _, report = export_retention_sample(p, output)
        view_file = output/'wallet_top_fit_test.step'
        view_name = 'Wallet top-retention test'
    else:
        _, report = export_design(p, args.clip, output)
        if args.view_state == 'trays':
            view_file = output/'magnet_trays.step'
            view_name = 'Magnet trays - print layout'
        else:
            view_file = output/f'wallet_{args.view_state}.step'
            view_name = f'Native wallet - {args.view_state}'
    print(json.dumps(report, indent=2))
    if args.view:
        from cad_viewer import ViewerConnectionError, show_cad
        try:
            show_cad(import_step(view_file), names=[view_name])
        except ViewerConnectionError as exc:
            parser.exit(1, f'Exports saved. {exc}\n')


if __name__ == '__main__':
    main()
