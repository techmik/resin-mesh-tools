"""
Shared import/export helpers for the other scripts in this repo.
Not a script to run on its own.

The sibling scripts import it normally, after prepending this directory to
sys.path themselves:

    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    from _mesh_io import import_mesh, export_mesh, get_script_args
"""
import bpy


def import_mesh(path):
    """Import an OBJ or STL into a fresh scene and return the single mesh object.

    The importer-applied object transform is baked into the mesh data and
    matrix_world reset to identity, so world (mw @ v.co) and local (v.co)
    coordinates are the same everywhere downstream. This matters for OBJ:
    Blender's OBJ importer applies a +90 deg X rotation (Y-up -> Z-up) as an
    object transform rather than baking it, which otherwise makes the
    world-reading scripts (zslice_footprint, mesh_health_check,
    check_wall_thickness, remove_and_cap) and the local-reading scripts
    (thicken_region, hollow_shell_partial's --cutoff) disagree on which axis is
    "z". STL already imports at identity; this is a no-op for it.
    """
    bpy.ops.wm.read_factory_settings(use_empty=True)
    lower = path.lower()
    if lower.endswith(".obj"):
        bpy.ops.wm.obj_import(filepath=path)
    elif lower.endswith(".stl"):
        bpy.ops.wm.stl_import(filepath=path)
    else:
        raise ValueError(f"Unsupported file extension for {path} (expected .obj or .stl)")
    objs = [o for o in bpy.context.selected_objects if o.type == 'MESH']
    if not objs:
        raise RuntimeError(f"No mesh object found after importing {path}")
    obj = objs[0]
    bpy.context.view_layer.objects.active = obj
    bpy.ops.object.select_all(action='DESELECT')
    obj.select_set(True)
    bpy.ops.object.transform_apply(location=True, rotation=True, scale=True)
    return obj


def export_mesh(obj, path):
    """Export a single mesh object as OBJ or STL, inferred from the path's extension."""
    bpy.ops.object.select_all(action='DESELECT')
    obj.select_set(True)
    bpy.context.view_layer.objects.active = obj
    lower = path.lower()
    if lower.endswith(".obj"):
        bpy.ops.wm.obj_export(filepath=path, export_selected_objects=True)
    elif lower.endswith(".stl"):
        bpy.ops.wm.stl_export(filepath=path, export_selected_objects=True)
    else:
        raise ValueError(f"Unsupported output extension for {path} (expected .obj or .stl)")


def get_script_args():
    """Return the CLI args passed after '--' to `blender --python script.py -- <args>`."""
    import sys
    argv = sys.argv
    if "--" in argv:
        return argv[argv.index("--") + 1:]
    return []
