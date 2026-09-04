"""
Reduce a mesh's face count for uploading to a site with a face-count or
file-size limit that the raw AI-generated mesh exceeds.

Two-pass approach: a Planar decimate pass first (collapses flat/low-detail
areas, better preserves silhouette and fine detail like fingers/chain links
than a blind percentage cut), then a Collapse pass on top if still over the
target face count, sized to land exactly on --target-faces. A final hole-fill
pass closes any small open-edge tears either decimate pass leaves behind at
tight wrinkle/crease geometry.

Usage:
    "C:/Program Files/Blender Foundation/Blender 5.2/blender.exe" --background --factory-startup \\
        --python decimate_mesh.py -- <in_path> <out_path> --target-faces 1600000 [--planar-angle 5.0]
"""
import sys
import os
import math
import argparse

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from _mesh_io import import_mesh, export_mesh, get_script_args

import bpy


def apply_decimate(obj, decimate_type, **kwargs):
    mod = obj.modifiers.new(name=f"decimate_{decimate_type.lower()}", type='DECIMATE')
    mod.decimate_type = decimate_type
    for key, value in kwargs.items():
        setattr(mod, key, value)
    bpy.context.view_layer.objects.active = obj
    bpy.ops.object.modifier_apply(modifier=mod.name)


def triangulate(obj):
    """DISSOLVE decimate leaves n-gons, which the STL exporter triangulates on
    write -- so the polygon count read straight off the mesh understates the
    real triangle count an STL upload limit actually checks. Triangulate here
    so every face-count reported from this point on matches the exported file."""
    mod = obj.modifiers.new(name="triangulate", type='TRIANGULATE')
    bpy.context.view_layer.objects.active = obj
    bpy.ops.object.modifier_apply(modifier=mod.name)


def fill_holes(obj):
    """Both decimate passes can tear small open edges at tight wrinkle/crease
    geometry (confirmed 2026-08-25 on vlad-master-1-meshy: 5 pre-existing open-edge
    clusters going into decimation, 13-28 coming out, matching visible 'rip' spots
    Mike found on the legs in Satellite). Diagnosed as NOT real polygon holes --
    every affected vertex had boundary-edge degree 1 (a dangling edge end, not a
    closed loop), so bmesh.ops.holes_fill and bpy.ops.mesh.fill both silently do
    nothing (0 faces created either way, confirmed by testing). They're actually
    unwelded near-duplicate vertex pairs left by the COLLAPSE pass, sub-0.5mm
    apart -- a targeted Merge by Distance on just the open-edge-adjacent vertices
    (not the whole mesh, so real detail elsewhere is untouched) welds them back
    into normal 2-face-shared edges instead."""
    import bmesh
    bm = bmesh.new()
    bm.from_mesh(obj.data)
    bm.verts.ensure_lookup_table()
    bm.edges.ensure_lookup_table()
    boundary_edges = [e for e in bm.edges if len(e.link_faces) < 2]
    affected_verts = set()
    for e in boundary_edges:
        affected_verts.update(e.verts)
    if affected_verts:
        bmesh.ops.remove_doubles(bm, verts=list(affected_verts), dist=0.5)
    bm.to_mesh(obj.data)
    obj.data.update()
    bm.free()
    return len(boundary_edges)


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("in_path")
    parser.add_argument("out_path")
    parser.add_argument("--target-faces", type=int, required=True)
    parser.add_argument("--planar-angle", type=float, default=5.0, help="Planar pass angle limit in degrees (default 5.0)")
    args = parser.parse_args(get_script_args())

    obj = import_mesh(args.in_path)
    start_faces = len(obj.data.polygons)
    print(f"Starting faces: {start_faces}")

    apply_decimate(obj, 'DISSOLVE', angle_limit=math.radians(args.planar_angle))  # 'DISSOLVE' is Blender's internal enum for the UI's "Planar" decimate mode
    triangulate(obj)  # count real triangles, not the n-gons DISSOLVE leaves behind
    after_planar = len(obj.data.polygons)
    print(f"After planar pass (angle_limit={args.planar_angle} deg), triangulated: {after_planar} faces")

    if after_planar > args.target_faces:
        ratio = args.target_faces / after_planar
        apply_decimate(obj, 'COLLAPSE', ratio=ratio)
        after_collapse = len(obj.data.polygons)
        print(f"After collapse pass (ratio={ratio:.4f}): {after_collapse} faces")
    else:
        print("Planar pass alone already at or under target -- skipping collapse pass.")

    final_faces = len(obj.data.polygons)
    print(f"Final faces: {final_faces} (target was {args.target_faces})")
    print(f"Total reduction: {100 * (1 - final_faces / start_faces):.1f}%")

    welded = fill_holes(obj)
    print(f"Welded vertices near {welded} decimate-induced boundary edges")

    export_mesh(obj, args.out_path)
    print(f"Exported: {args.out_path}")


if __name__ == "__main__":
    main()
