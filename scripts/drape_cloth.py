"""
Drape a rectangular cloth patch over a body mesh using Blender's real Cloth
physics (gravity + collision), pinned along its top edge, and export the
settled result as its own standalone mesh -- a first-pass way to generate an
organic garment shape (a cloak/cape) that neither build123d's parametric CAD
nor a straight AI image->3D conversion is well suited for.

The cloth starts as a flat vertical grid at --y-start, spanning
[x-center - half-width, x-center + half-width] in X and [z-bottom, z-top] in
Z, pinned along its top row (the neckline) so it hangs and drapes over the
collision body under gravity. Use a LOW-POLY collision proxy for --body (see
decimate_mesh.py --target-faces 20000) -- the full-detail source mesh is far
too heavy to step a cloth sim against at interactive speed.

This is an exploratory first pass, not a tuned final shape -- render the
result (render_views.py) and look before trusting it; expect to re-run with
different --y-start/--half-width/--frames/--mass values to get a convincing
drape, same as any cloth-sim workflow.

Usage:
    "C:/Program Files/Blender Foundation/Blender 5.2/blender.exe" --background --factory-startup \\
        --python drape_cloth.py -- <body_mesh> <out_path> \\
        --x-center 105.84 --half-width 35 --z-top 87 --z-bottom 35 --y-start 84 \\
        [--segments-x 24 --segments-z 30 --frames 60 --mass 0.5 --bending-stiffness 0.3]
"""
import sys
import os
import argparse

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from _mesh_io import import_mesh, export_mesh, get_script_args

import bpy
import bmesh


def build_cloth_grid(x_center, half_width, z_top, z_bottom, y_start, segs_x, segs_z):
    mesh = bpy.data.meshes.new("cloth_patch")
    obj = bpy.data.objects.new("cloth_patch", mesh)
    bpy.context.collection.objects.link(obj)

    bm = bmesh.new()
    verts = {}
    for iz in range(segs_z + 1):
        z = z_top + (z_bottom - z_top) * (iz / segs_z)
        for ix in range(segs_x + 1):
            x = x_center - half_width + (2 * half_width) * (ix / segs_x)
            verts[(ix, iz)] = bm.verts.new((x, y_start, z))
    bm.verts.ensure_lookup_table()
    bm.verts.index_update()  # .index stays -1 on every vert until this is called -- ensure_lookup_table() alone does NOT do it (found the hard way, 2026-08-25: this left the "Pin" group empty every run, so nothing was ever actually pinned)
    for iz in range(segs_z):
        for ix in range(segs_x):
            bm.faces.new((verts[(ix, iz)], verts[(ix + 1, iz)], verts[(ix + 1, iz + 1)], verts[(ix, iz + 1)]))
    top_indices = [verts[(ix, 0)].index for ix in range(segs_x + 1)]
    bm.to_mesh(mesh)
    bm.free()

    vg = obj.vertex_groups.new(name="Pin")
    vg.add(top_indices, 1.0, 'REPLACE')

    return obj


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("body_path")
    parser.add_argument("out_path")
    parser.add_argument("--x-center", type=float, required=True)
    parser.add_argument("--half-width", type=float, required=True)
    parser.add_argument("--z-top", type=float, required=True)
    parser.add_argument("--z-bottom", type=float, required=True)
    parser.add_argument("--y-start", type=float, required=True)
    parser.add_argument("--segments-x", type=int, default=24)
    parser.add_argument("--segments-z", type=int, default=30)
    parser.add_argument("--frames", type=int, default=60)
    parser.add_argument("--mass", type=float, default=0.5)
    parser.add_argument("--bending-stiffness", type=float, default=0.3)
    parser.add_argument("--pin-stiffness", type=float, default=50.0)
    args = parser.parse_args(get_script_args())

    body_obj = import_mesh(args.body_path)
    body_obj.modifiers.new(name="collision", type='COLLISION')

    cloth_obj = build_cloth_grid(args.x_center, args.half_width, args.z_top, args.z_bottom,
                                  args.y_start, args.segments_x, args.segments_z)

    cloth_mod = cloth_obj.modifiers.new(name="cloth", type='CLOTH')
    settings = cloth_mod.settings
    settings.mass = args.mass
    settings.bending_stiffness = args.bending_stiffness
    settings.vertex_group_mass = "Pin"
    settings.pin_stiffness = args.pin_stiffness
    settings.use_sewing_springs = False

    scene = bpy.context.scene
    # Real-world gravity (9.81 m/s^2) needs the scene to know these coordinates
    # are millimeters, not meters -- without this a ~100mm-tall figure gets
    # treated as a ~100m object and barely visibly moves in any reasonable
    # frame count (confirmed the hard way, 2026-08-25: came out completely
    # flat until this was set).
    scene.unit_settings.scale_length = 0.001
    scene.frame_start = 1
    scene.frame_end = args.frames
    scene.gravity = (0, 0, -9.81)

    for f in range(1, args.frames + 1):
        scene.frame_set(f)
    print(f"Simulated {args.frames} frames")

    # NOTE: modifier_apply on a CLOTH modifier bakes the *rest* (unsimulated,
    # frame-1) shape, not the current simulated frame -- confirmed the hard way
    # (2026-08-25: came out perfectly flat, 1.7mm Y-range, no drape at all).
    # object.convert(target='MESH') correctly bakes the depsgraph-evaluated
    # (i.e. actually-simulated) result instead.
    bpy.ops.object.select_all(action='DESELECT')
    cloth_obj.select_set(True)
    bpy.context.view_layer.objects.active = cloth_obj
    bpy.ops.object.convert(target='MESH')
    print("Cloth simulation converted to mesh (settled shape baked in)")

    export_mesh(cloth_obj, args.out_path)
    print(f"Exported: {args.out_path}")


if __name__ == "__main__":
    main()
