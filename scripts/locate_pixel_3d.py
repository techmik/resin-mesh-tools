"""
Trace a real 3D point on a mesh from a pixel coordinate on one of
render_views.py's rendered images -- replaces manually eyeballing/cross-
referencing two views to guess where a defect sits in 3D space.

For each --point <camera_json> <pixel_x> <pixel_y> given, reconstructs the
exact orthographic camera render_views.py used for that render (from its
sidecar *_camera.json), casts a ray from that pixel straight through the
camera's view direction, and reports where it actually hits the mesh
surface. Pass --point more than once (e.g. one for the front view, one for
top) to also get a combined bounding box across all the hit points, as a
cross-view sanity check -- but a single view's hit point is already a real
3D surface coordinate on its own, unlike the old two-view-triangulation
method this replaces.

Deliberately locate-only. The pixel-triangulation saga on Vlad's sword hilt
(2026-08-16/17) found that even with the exact correct region, automated
crease-angle-based deletion still cut too little or into legitimate
geometry three times running -- the person doing the actual vertex/face
selection and deletion in Blender, guided by this script's coordinates,
beat continued automated guessing. This script stops at "here's where it
is" on purpose; it does not select, delete, or modify anything.

Usage:
    "C:/Program Files/Blender Foundation/Blender 5.2/blender.exe" --background --factory-startup \
        --python locate_pixel_3d.py -- <mesh_path> --point <front_camera.json> 512 640 [--point <top_camera.json> 800 200]
"""
import sys
import os
import json
import argparse
import mathutils

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from _mesh_io import import_mesh, get_script_args

import bpy


def clear_cameras():
    for c in list(bpy.data.objects):
        if c.type == 'CAMERA':
            bpy.data.objects.remove(c, do_unlink=True)


def build_camera(scene, camera_state):
    cam_data = bpy.data.cameras.new("LocatorCam")
    cam_data.type = 'ORTHO'
    cam_data.ortho_scale = camera_state["ortho_scale"]
    cam_obj = bpy.data.objects.new("LocatorCam", cam_data)
    bpy.context.collection.objects.link(cam_obj)
    cam_obj.location = camera_state["location"]
    cam_obj.rotation_euler = camera_state["rotation_euler"]
    scene.camera = cam_obj
    scene.render.resolution_x = camera_state["resolution_x"]
    scene.render.resolution_y = camera_state["resolution_y"]
    bpy.context.view_layer.update()
    return cam_obj, cam_data


def pixel_to_ray(scene, cam_obj, cam_data, px, py, resx, resy):
    """Return (origin, direction) in world space for a pixel in this ortho camera's render."""
    local_frame = list(cam_data.view_frame(scene=scene))
    lxs = [p.x for p in local_frame]
    lys = [p.y for p in local_frame]
    lz = local_frame[0].z
    local_x = min(lxs) + (px / resx) * (max(lxs) - min(lxs))
    # Image row 0 is the top of the rendered PNG; Blender's local camera-space
    # +Y points toward the top of the frame, so py=0 must map to max(lys).
    local_y = max(lys) - (py / resy) * (max(lys) - min(lys))
    local_point = mathutils.Vector((local_x, local_y, lz))
    origin = cam_obj.matrix_world @ local_point
    direction = (cam_obj.matrix_world.to_3x3() @ mathutils.Vector((0, 0, -1))).normalized()
    return origin, direction


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mesh_path")
    parser.add_argument("--point", nargs=3, action="append", required=True,
                         metavar=("CAMERA_JSON", "PIXEL_X", "PIXEL_Y"),
                         help="a camera sidecar JSON (from render_views.py) plus the pixel (x,y) "
                              "circled on that render's image; repeatable for a cross-view check")
    args = parser.parse_args(get_script_args())

    obj = import_mesh(args.mesh_path)
    scene = bpy.context.scene
    depsgraph = bpy.context.evaluated_depsgraph_get()

    hits = []
    for camera_json_path, px_str, py_str in args.point:
        with open(camera_json_path) as f:
            camera_state = json.load(f)
        px, py = float(px_str), float(py_str)

        clear_cameras()
        cam_obj, cam_data = build_camera(scene, camera_state)
        origin, direction = pixel_to_ray(
            scene, cam_obj, cam_data, px, py,
            camera_state["resolution_x"], camera_state["resolution_y"],
        )

        result, location, normal, index, hit_obj, matrix = scene.ray_cast(depsgraph, origin, direction)
        if not result:
            print(f"NO HIT: {camera_json_path} pixel ({px:.0f},{py:.0f}) -- ray missed the mesh entirely. "
                  f"Check the pixel is actually on the model in that render, or that this camera JSON "
                  f"matches the image you circled.")
            continue

        print(f"HIT: {camera_json_path} pixel ({px:.0f},{py:.0f}) -> "
              f"world ({location.x:.4f}, {location.y:.4f}, {location.z:.4f})")
        hits.append(location)

    if len(hits) > 1:
        xs = [h.x for h in hits]; ys = [h.y for h in hits]; zs = [h.z for h in hits]
        print(f"\nCombined bbox across {len(hits)} hits: "
              f"X[{min(xs):.4f},{max(xs):.4f}]  Y[{min(ys):.4f},{max(ys):.4f}]  Z[{min(zs):.4f},{max(zs):.4f}]")
        spread = max(max(xs) - min(xs), max(ys) - min(ys), max(zs) - min(zs))
        if spread > 5.0:
            print(f"Warning: hits are {spread:.2f}mm apart at the widest -- that's a big spread for "
                  f"\"the same defect from two views.\" Double check both pixels actually mark the same spot.")


if __name__ == "__main__":
    main()
