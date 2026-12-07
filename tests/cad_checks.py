"""Geometry selections shared by wallet motion checks."""
from build123d import Box, Pos, Vector


def retaining_heads(case, p):
    """Extract the actual corner tops, including their broad-face flanges."""
    start = p.catch_ramp_start_z+.1
    band = Pos(0, p.back_outer_y/2, (start+p.height+1)/2)*Box(
        p.outer_width+2, p.back_outer_y+2, p.height+1-start)
    upper = case & band
    heads = []
    for sign in (-1, 1):
        point = Vector(sign*(p.inner_width/2-p.catch_projection+p.catch_roll_radius),
                       (p.front_wall+p.rear_wall_inner_y)/2, p.height-.05)
        matches = [s for s in upper.solids() if s.is_inside(point)]
        if len(matches) != 1:
            raise AssertionError('Expected one connected retaining corner at each crown')
        head = matches[0]
        bounds = head.bounding_box()
        inner = bounds.min.X if sign == 1 else -bounds.max.X
        if inner < p.catch_face_top_x-1e-3:
            raise AssertionError('The corner must be released from the central face plates')
        heads.append(head)
    return heads
