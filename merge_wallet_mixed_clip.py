"""Merge the upright PLA/TPU clip into the lever-free side of the Cascade V3 wallet.

Run with uv run merge_wallet_mixed_clip.py. The 3MF retains named PLA and TPU
parts in one assembly for material assignment on the Flashforge Creator 5.
"""
import argparse
from hashlib import sha256
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import xml.etree.ElementTree as ET
from zipfile import ZipFile, ZIP_DEFLATED

import manifold3d as mf
import numpy as np
import trimesh
from build123d import Align, Box, Color, Compound, Polygon, Pos, Rot, extrude, import_stl

import magnetic_money_clip as magnets
import mixed_filament_money_clip as clip
from merge_wallet_clip import (
    CARD_BACK_Y, SOURCE_SHA256, as_manifold, as_mesh, blend_fixed_perimeter,
    tessellate,
)


CLIP_FACE_Y = CARD_BACK_Y+clip.PLATE_THICKNESS
BACKING_THICKNESS = 0.8
RELIEF_BACK_Y = CARD_BACK_Y+BACKING_THICKNESS
FLEX_CLEARANCE = 0.35
ROOT_RAMP_HEIGHT = 0.6
CORE_NS = 'http://schemas.microsoft.com/3dmanufacturing/core/2015/02'


def mount(shape):
    return Pos(0, CLIP_FACE_Y, 0)*shape


def fitted_tpu(shape):
    """Keep the flexure ahead of a retained wallet wall, with a supported root.

    The thin U/webs fit without alteration. Only the rear of the fixed-side
    root taper is trimmed. It approaches the original embedded key plane at
    less than 45 degrees, preserving the complete keys from Z=6 mm upward.
    """
    back = RELIEF_BACK_Y
    front = CLIP_FACE_Y+clip.PRINT_GAP+clip.PLATE_THICKNESS+1
    mask_profile = Polygon(
        (back+FLEX_CLEARANCE, 0), (front, 0), (front, clip.ANCHOR_TOP+1),
        (back, clip.ANCHOR_TOP+1), (back, clip.ANCHOR_BASE),
        (back+FLEX_CLEARANCE, clip.ANCHOR_BASE-ROOT_RAMP_HEIGHT), align=None)
    mask = (Pos(-clip.WIDTH/2-1, 0, 0)*Rot(0, 0, 90)*Rot(90, 0, 0)
            * extrude(mask_profile, amount=clip.WIDTH+2))
    result = mount(shape) & mask
    if not result.is_valid or len(result.solids()) != 1:
        raise ValueError('Recessed TPU must remain one continuous valid part')
    return result


def fixed_pocket_cutters():
    placement = Pos(0, CLIP_FACE_Y, 0)*clip.plate_location()*magnets.magnet_loading_location(True)
    cutters = []
    for x, y in magnets.MAGNET_CENTRES:
        for size, bottom, depth in (
            (magnets.MAGNET_POCKET_SIZE, -.1, magnets.MAGNET_POCKET_DEPTH+.1),
            (magnets.CAP_SEAT_SIZE, -.1, magnets.CAP_SEAT_DEPTH+.1),
            (magnets.CAP_GROOVE_SIZE, magnets.CAP_GROOVE_BOTTOM,
             magnets.CAP_GROOVE_TOP-magnets.CAP_GROOVE_BOTTOM),
        ):
            cutters.append(placement*Pos(x, y, bottom)*magnets.pocket_prism(size, depth))
    return Compound(cutters)


def write_3mf(path, pieces):
    """Write indexed meshes directly, preserving STL geometry and assembly positions."""
    model = ET.Element('model', {'unit': 'millimeter', 'xml:lang': 'en-US', 'xmlns': CORE_NS})
    ET.SubElement(model, 'metadata', {'name': 'Title'}).text = 'Cascade wallet with PLA/TPU clip'
    resources = ET.SubElement(model, 'resources')
    materials = ET.SubElement(resources, 'basematerials', {'id': '1'})
    ET.SubElement(materials, 'base', {'name': 'PLA', 'displaycolor': '#6E9BBEFF'})
    ET.SubElement(materials, 'base', {'name': 'TPU 95A', 'displaycolor': '#50B473FF'})
    ids = []
    for i, (name, mesh, material) in enumerate(pieces, 2):
        ids.append(i)
        obj = ET.SubElement(resources, 'object', {
            'id': str(i), 'type': 'model', 'name': name, 'pid': '1', 'pindex': str(material)})
        geometry = ET.SubElement(obj, 'mesh')
        vertices = ET.SubElement(geometry, 'vertices')
        for point in mesh.vertices:
            ET.SubElement(vertices, 'vertex', dict(zip(('x', 'y', 'z'), (format(v, '.9g') for v in point))))
        triangles = ET.SubElement(geometry, 'triangles')
        for face in mesh.faces:
            ET.SubElement(triangles, 'triangle', dict(zip(('v1', 'v2', 'v3'), map(str, face))))
    assembly_id = str(max(ids)+1)
    assembly = ET.SubElement(resources, 'object', {
        'id': assembly_id, 'type': 'model', 'name': 'Cascade wallet - keep parts together'})
    components = ET.SubElement(assembly, 'components')
    for object_id in ids:
        ET.SubElement(components, 'component', {'objectid': str(object_id)})
    ET.SubElement(ET.SubElement(model, 'build'), 'item', {'objectid': assembly_id})
    types = ('<?xml version="1.0" encoding="UTF-8"?>'
             '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
             '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
             '<Default Extension="model" ContentType="application/vnd.ms-package.3dmanufacturing-3dmodel+xml"/>'
             '</Types>')
    relations = ('<?xml version="1.0" encoding="UTF-8"?>'
                 '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
                 '<Relationship Target="/3D/3dmodel.model" Id="rel0" '
                 'Type="http://schemas.microsoft.com/3dmanufacturing/2013/01/3dmodel"/>'
                 '</Relationships>')
    with ZipFile(path, 'w', compression=ZIP_DEFLATED) as archive:
        archive.writestr('[Content_Types].xml', types)
        archive.writestr('_rels/.rels', relations)
        archive.writestr('3D/3dmodel.model', ET.tostring(model, encoding='utf-8', xml_declaration=True))


def build(wallet_path, output):
    output = Path(output)
    output.mkdir(parents=True, exist_ok=True)
    if sha256(Path(wallet_path).read_bytes()).hexdigest() != SOURCE_SHA256:
        raise ValueError('This measured fit requires the supplied Cascade V3 wallet STL')
    original = trimesh.load_mesh(wallet_path)
    source_parts = original.split(only_watertight=False, repair=False)
    if (len(source_parts) != 2 or not all(p.is_watertight for p in source_parts)
            or not np.allclose(original.bounds, [[-30, -3.9862411, 0], [30, 11.9, 106.5]], atol=.01)):
        raise ValueError('Wallet geometry differs from the measured source')
    shell = max(source_parts, key=lambda p: p.extents[2])
    mechanism = min(source_parts, key=lambda p: p.extents[2])
    with TemporaryDirectory() as temporary:
        parts = clip.make_clip()
        fixed = tessellate(mount(parts.fixed), temporary, 'fixed')
        moving = tessellate(mount(parts.moving), temporary, 'moving')
        tpu = tessellate(fitted_tpu(parts.tpu), temporary, 'tpu')
        caps = tessellate(clip.make_caps_print_layout(), temporary, 'caps')
        caps.apply_translation((max(0, shell.bounds[1, 0]+3-caps.bounds[0, 0]), 0, 0))
        voids = tessellate(fixed_pocket_cutters(), temporary, 'pocket_voids')
        tpu_solid = as_manifold(tpu)
        source_solid = as_manifold(shell)
        fixed_solid, blends = blend_fixed_perimeter(as_manifold(fixed), fixed.bounds, voids.bounds)
        cavity_solid = mf.Manifold.batch_boolean(
            [as_manifold(p) for p in voids.split(repair=False)], mf.OpType.Add)
        # Leave 0.8 mm of original rigid back wall. Clear the flexible U below
        # the plate, and remove old wall from the buried TPU keys as well.
        relief = mf.Manifold.cube((clip.WIDTH+2*FLEX_CLEARANCE,
                                  clip.PLATE_THICKNESS*2+clip.PRINT_GAP+1,
                                  clip.ANCHOR_BASE+.1)).translate(
            (-clip.WIDTH/2-FLEX_CLEARANCE, float(np.float32(RELIEF_BACK_Y)), -.1))
        body_solid = (source_solid-cavity_solid-relief-tpu_solid)+fixed_solid
        body = as_mesh(body_solid)
        if len(body.split(repair=False)) != 1:
            raise ValueError('The wallet and fixed clip plate must form one connected PLA body')
        pieces = [('PLA - Wallet with recessed fixed plate', body, 0),
                  ('PLA - Original card-lifting mechanism', mechanism, 0),
                  ('PLA - Moving magnet plate', moving, 0),
                  ('TPU 95A - Flexible bottom and captured anchors', tpu, 1)]
        pieces.extend((f'PLA - Magnet cap {i+1:02d}', p, 0)
                      for i, p in enumerate(caps.split(repair=False)))
        if len(pieces) != 20:
            raise ValueError('Expected 20 printing parts')
        for _, mesh, _ in pieces:
            if not mesh.is_watertight or mesh.volume <= 0:
                raise ValueError('Every material part must be a closed positive volume')
        for name, mesh in (('wallet', body), ('mechanism', mechanism), ('moving', moving),
                           ('tpu', tpu), ('caps', caps)):
            mesh.export(output/f'cascade_wallet_mixed_{name}.stl')
        pla = trimesh.util.concatenate([mesh for _, mesh, material in pieces if material == 0])
        pla.export(output/'cascade_wallet_mixed_pla.stl')
        write_3mf(output/'cascade_wallet_mixed_print.3mf', pieces)

        fitted_caps = []
        magnet_boxes = []
        cap = magnets.make_magnet_cap()
        for moving_plate in (False, True):
            placement = (Pos(0, CLIP_FACE_Y, 0)*clip.plate_location(moving_plate)
                         * magnets.magnet_loading_location(True))
            for x, y in magnets.MAGNET_CENTRES:
                fitted_caps.append(placement*Pos(x, y, 0)*cap)
                magnet_boxes.append(placement*Pos(x, y, magnets.MAGNET_INSTALL_Z)*Box(
                    10, 5, 2, align=(Align.CENTER, Align.CENTER, Align.MIN)))
        cap_seats = tessellate(Compound(fitted_caps), temporary, 'assembled_caps')
        chambers = tessellate(Compound(magnet_boxes), temporary, 'magnet_chambers')
        closed_pla = trimesh.util.concatenate([body, mechanism, moving, cap_seats])
        closed_pla.export(output/'cascade_wallet_mixed_closed_pla.stl')
        checks = {}
        moving_solid, mechanism_solid = as_manifold(moving), as_manifold(mechanism)
        for name, a, b in (
            ('wallet_tpu', body_solid, tpu_solid),
            ('wallet_moving', body_solid, moving_solid),
            ('wallet_mechanism', body_solid, mechanism_solid),
            ('tpu_mechanism', tpu_solid, mechanism_solid),
            ('tpu_moving', tpu_solid, moving_solid),
            ('caps_wallet', as_manifold(cap_seats), body_solid),
            ('caps_moving', as_manifold(cap_seats), moving_solid),
            ('magnet_chambers_wallet', as_manifold(chambers), body_solid),
            ('magnet_chambers_moving', as_manifold(chambers), moving_solid),
            ('loose_caps_wallet', as_manifold(caps), body_solid),
            ('loose_caps_tpu', as_manifold(caps), tpu_solid),
            ('loose_caps_moving', as_manifold(caps), moving_solid),
            ('loose_caps_mechanism', as_manifold(caps), mechanism_solid),
        ):
            checks[name] = float((a ^ b).volume())
        # These are clearance samples of the rigid plate, not a TPU strain
        # simulation. The actual flexible joint has no fixed rotation axis.
        pivot = np.array([0, CLIP_FACE_Y+clip.PRINT_GAP, clip.ANCHOR_BASE])
        for angle in (15, 30, 60, 90):
            transform = trimesh.transformations.rotation_matrix(-np.radians(angle), [1, 0, 0], pivot)
            rotated = moving.copy()
            rotated.apply_transform(transform)
            checks[f'plate_outward_{angle}deg'] = float((body_solid ^ as_manifold(rotated)).volume())
        if any(abs(v) > 1e-5 for v in checks.values()):
            raise ValueError(f'Parts collide: {checks}')
        added = as_mesh(body_solid-source_solid)
        removed_solid = source_solid-body_solid
        protected_loss = abs(removed_solid.trim_by_plane(
            (0, -1, 0), -RELIEF_BACK_Y+1e-5).volume())
        if protected_loss > 1e-6:
            raise ValueError('Recess cuts into the retained 0.8 mm back wall')
        # A coplanar Boolean difference can retain zero-volume edges on the
        # old inner wall. Clip those from the removal reference only, after
        # checking volumetrically that the protected backing is intact.
        removed = as_mesh(removed_solid.trim_by_plane(
            (0, 1, 0), float(np.float32(RELIEF_BACK_Y))))
        removed.export(output/'removed_wallet_wall_reference.stl')
        if added.bounds[0, 1] < CARD_BACK_Y-.001:
            raise ValueError('Added clip material enters the card cavity')
        combined = trimesh.util.concatenate([mesh for _, mesh, _ in pieces])
        closed = trimesh.util.concatenate([closed_pla, tpu])
        report = {
            'source_sha256': SOURCE_SHA256, 'mount_side': '+Y, opposite the card lever',
            'print_components': len(pieces), 'pla_components': 19, 'tpu_components': 1,
            'card_cavity_back_y_mm': CARD_BACK_Y, 'fixed_face_y_mm': CLIP_FACE_Y,
            'fixed_face_protrusion_mm': CLIP_FACE_Y-shell.bounds[1, 1],
            'print_gap_mm': clip.PRINT_GAP, 'retained_wallet_backing_mm': BACKING_THICKNESS,
            'exposed_tpu_height_mm': clip.ANCHOR_BASE,
            'web_to_anchor_radius_mm': clip.WEB_ROOT_RADIUS,
            'buried_anchor_overlap_mm': clip.ANCHOR_TOP-clip.ANCHOR_BASE,
            'fixed_plate_edge_blend_widths_mm': blends,
            'new_material_min_y_mm': float(added.bounds[0, 1]),
            'removed_material_min_y_mm': float(removed.bounds[0, 1]),
            'protected_backing_removed_mm3': float(protected_loss),
            'wall_removed_mm3': float(removed.volume),
            'print_bounds_mm': combined.bounds.tolist(), 'closed_bounds_mm': closed.bounds.tolist(),
            'intersection_checks_mm3': checks,
            'notes': ['Assign wallet, mechanism, moving plate and caps to PLA; flexible bottom to TPU 95A.',
                      'Import the 3MF as one assembly and preserve all relative positions.',
                      'Print both jaws upright, retaining the 0.6 mm release gap.',
                      'The closed inspection view retains the print gap; it does not simulate TPU deformation.',
                      'Card mechanism mesh is unchanged; physical motion and flexure durability require testing.'],
        }
        (output/'merge_report.json').write_text(json.dumps(report, indent=2)+'\n')
        return report


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--wallet', type=Path,
                        default=Path(__file__).parent/'assets/cascade_card_wallet_v3_no_clip.stl')
    parser.add_argument('--output', type=Path, default=Path('output/wallet_mixed_merge'))
    parser.add_argument('--view', action='store_true')
    parser.add_argument('--view-state', choices=('print', 'closed'), default='print')
    args = parser.parse_args(argv)
    report = build(args.wallet, args.output)
    print(json.dumps(report, indent=2))
    if args.view:
        from cad_viewer import ViewerConnectionError, show_cad
        pla_name = 'closed_pla' if args.view_state == 'closed' else 'pla'
        pla = import_stl(args.output/f'cascade_wallet_mixed_{pla_name}.stl')
        tpu = import_stl(args.output/'cascade_wallet_mixed_tpu.stl')
        pla.color, tpu.color = Color(.43, .61, .75), Color(.31, .71, .45)
        try:
            show_cad(pla, tpu, names=['PLA - wallet, mechanism, plate and caps', 'TPU 95A - flexure'])
        except ViewerConnectionError as exc:
            parser.exit(1, f'Exports saved. {exc}\n')
    return report


if __name__ == '__main__':
    main()
