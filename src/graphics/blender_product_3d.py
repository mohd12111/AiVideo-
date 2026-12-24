"""
Generalized Photorealistic HDRI Product 3D Studio for Blender 4.x / 5.x (0 AI tokens).
Uses a real CC0 studio HDRI (auto-downloaded via scripts/download_assets.py) and AgX
tone mapping. Supports:
  --mode bearing   (exploded deep-groove bearing with chrome balls & brass cage)
  --mode box       (sleek beveled product packaging box turntable)
  --mode bottle    (brushed/glass cylindrical bottle product turntable)
  --mode model     (--input path/to/product.glb|.obj|.stl turntable for ANY product!)

Usage:
  blender --background --python scripts/blender_product_3d.py -- \
    --mode box --frames 48 --out 06_previews/hero_3d.mp4
"""
import argparse
import math
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

import bpy
from mathutils import Vector

ROOT = Path(__file__).resolve().parents[2]
_HDRI_NEW = ROOT / "assets" / "hdri" / "studio_small_09_2k.hdr"
DEFAULT_HDRI = _HDRI_NEW if _HDRI_NEW.exists() else (ROOT / "04_assets_and_elements" / "hdri" / "studio_small_09_2k.hdr")


def parse_args():
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    ap = argparse.ArgumentParser()
    ap.add_argument("--mode", default="box", choices=["bearing", "box", "bottle", "model"])
    ap.add_argument("--input", default="", help="Path to .glb/.obj/.stl when --mode model")
    ap.add_argument("--hdri", default=str(DEFAULT_HDRI))
    ap.add_argument("--frames", type=int, default=48)
    ap.add_argument("--samples", type=int, default=14)
    ap.add_argument("--width", type=int, default=1080)
    ap.add_argument("--height", type=int, default=1920)
    ap.add_argument("--fps", type=int, default=30)
    ap.add_argument("--out", required=True)
    return ap.parse_args(argv)


def setup_scene(args):
    bpy.ops.wm.read_factory_settings(use_empty=True)
    sc = bpy.context.scene
    sc.render.engine = "BLENDER_EEVEE"
    sc.render.resolution_x = args.width
    sc.render.resolution_y = args.height
    sc.render.fps = args.fps
    sc.frame_start = 1
    sc.frame_end = args.frames
    sc.render.image_settings.file_format = "JPEG"
    sc.render.image_settings.quality = 94
    vt_items = [i.identifier for i in sc.view_settings.bl_rna.properties["view_transform"].enum_items]
    sc.view_settings.view_transform = "AgX" if "AgX" in vt_items else "Filmic"
    sc.view_settings.exposure = -0.35
    try:
        sc.eevee.taa_render_samples = args.samples
        sc.eevee.use_raytracing = True
    except Exception:
        pass

    world = bpy.data.worlds.new("StudioHDRI")
    sc.world = world
    world.use_nodes = True
    nt = world.node_tree
    nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputWorld")
    bg_cam = nt.nodes.new("ShaderNodeBackground")
    bg_cam.inputs["Color"].default_value = (0.018, 0.022, 0.029, 1.0)
    lp = nt.nodes.new("ShaderNodeLightPath")
    mix = nt.nodes.new("ShaderNodeMixShader")
    nt.links.new(lp.outputs["Is Camera Ray"], mix.inputs["Fac"])
    nt.links.new(bg_cam.outputs["Background"], mix.inputs[2])
    nt.links.new(mix.outputs["Shader"], out.inputs["Surface"])

    bg_env = nt.nodes.new("ShaderNodeBackground")
    bg_env.inputs["Strength"].default_value = 1.4
    if os.path.exists(args.hdri):
        env = nt.nodes.new("ShaderNodeTexEnvironment")
        env.image = bpy.data.images.load(args.hdri, check_existing=True)
        nt.links.new(env.outputs["Color"], bg_env.inputs["Color"])
    else:
        bg_env.inputs["Color"].default_value = (0.75, 0.80, 0.88, 1.0)
    nt.links.new(bg_env.outputs["Background"], mix.inputs[1])
    return sc


def make_mat(name, color, metallic=0.9, roughness=0.22):
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    b = m.node_tree.nodes.get("Principled BSDF")
    b.inputs["Base Color"].default_value = (*color, 1.0)
    b.inputs["Metallic"].default_value = metallic
    b.inputs["Roughness"].default_value = roughness
    return m


def build_subject(mode, model_path):
    root = bpy.data.objects.new("HeroRoot", None)
    bpy.context.collection.objects.link(root)

    if mode == "model" and model_path and os.path.exists(model_path):
        ext = Path(model_path).suffix.lower()
        if ext in (".glb", ".gltf"):
            bpy.ops.import_scene.gltf(filepath=model_path)
        elif ext == ".obj":
            bpy.ops.wm.obj_import(filepath=model_path)
        elif ext == ".stl":
            bpy.ops.wm.stl_import(filepath=model_path)
        for obj in bpy.context.selected_objects:
            obj.parent = root
    elif mode == "bottle":
        mat_glass = make_mat("GlassBody", (0.14, 0.36, 0.38), metallic=0.1, roughness=0.08)
        mat_cap = make_mat("BrushedGoldCap", (0.86, 0.66, 0.28), metallic=1.0, roughness=0.20)
        bpy.ops.mesh.primitive_cylinder_add(vertices=64, radius=1.05, depth=3.2, location=(0, 0, 0))
        body = bpy.context.active_object
        bpy.ops.object.shade_smooth()
        body.data.materials.append(mat_glass)
        body.parent = root
        bpy.ops.mesh.primitive_cylinder_add(vertices=48, radius=0.46, depth=0.85, location=(0, 0, 2.0))
        cap = bpy.context.active_object
        bpy.ops.object.shade_smooth()
        cap.data.materials.append(mat_cap)
        cap.parent = root
    elif mode == "bearing":
        mat_steel = make_mat("Steel", (0.78, 0.81, 0.85), 1.0, 0.20)
        mat_brass = make_mat("Brass", (0.86, 0.66, 0.27), 1.0, 0.20)
        bpy.ops.mesh.primitive_torus_add(major_radius=2.1, minor_radius=0.42, major_segments=96, minor_segments=32)
        outer = bpy.context.active_object
        outer.data.materials.append(mat_steel)
        outer.parent = root
        bpy.ops.mesh.primitive_torus_add(major_radius=1.05, minor_radius=0.35, major_segments=96, minor_segments=32)
        inner = bpy.context.active_object
        inner.data.materials.append(mat_steel)
        inner.parent = root
        for i in range(10):
            a = 2 * math.pi * i / 10
            bpy.ops.mesh.primitive_uv_sphere_add(radius=0.34, location=(1.58 * math.cos(a), 1.58 * math.sin(a), 0))
            ball = bpy.context.active_object
            bpy.ops.object.shade_smooth()
            ball.data.materials.append(mat_brass if i % 2 else mat_steel)
            ball.parent = root
        root.rotation_euler = (math.radians(58), math.radians(-12), 0)
    else:  # box
        mat_box = make_mat("MatteBox", (0.14, 0.16, 0.20), 0.15, 0.36)
        bpy.ops.mesh.primitive_cube_add(size=2.6)
        cube = bpy.context.active_object
        bev = cube.modifiers.new("Bevel", "BEVEL")
        bev.width = 0.12
        bev.segments = 4
        cube.data.materials.append(mat_box)
        cube.parent = root
        root.rotation_euler = (math.radians(18), 0, math.radians(24))
    return root


def main():
    args = parse_args()
    sc = setup_scene(args)
    hero = build_subject(args.mode, args.input)

    bpy.ops.object.light_add(type="AREA", location=(6.0, -6.0, 5.5))
    key = bpy.context.active_object
    key.data.energy = 380
    key.data.size = 4.5
    key.rotation_euler = (Vector((0, 0, 0)) - key.location).to_track_quat("-Z", "Y").to_euler()

    bpy.ops.object.camera_add(location=(0.0, -10.5, 0.5))
    cam = bpy.context.active_object
    cam.data.lens = 52
    cam.rotation_euler = (Vector((0, 0, 0)) - cam.location).to_track_quat("-Z", "Y").to_euler()
    sc.camera = cam

    tmp_dir = tempfile.mkdtemp(prefix="ovs_blender_")
    try:
        for f in range(1, args.frames + 1):
            t = (f - 1) / max(1, args.frames - 1)
            hero.rotation_euler.z = t * math.radians(48)
            sc.frame_set(f)
            sc.render.filepath = os.path.join(tmp_dir, f"frame_{f:04d}.jpg")
            bpy.ops.render.render(write_still=True)

        out_path = Path(args.out)
        out_path.parent.mkdir(parents=True, exist_ok=True)
        subprocess.run([
            "ffmpeg", "-y", "-hide_banner", "-loglevel", "error",
            "-framerate", str(args.fps),
            "-i", os.path.join(tmp_dir, "frame_%04d.jpg"),
            "-g", "15", "-c:v", "libx264", "-preset", "fast", "-crf", "16",
            "-pix_fmt", "yuv420p", "-movflags", "+faststart", str(out_path),
        ], check=True)
        print(f"BLENDER_PRODUCT_OK: {out_path} ({out_path.stat().st_size} bytes)")
    finally:
        shutil.rmtree(tmp_dir, ignore_errors=True)


if __name__ == "__main__":
    main()
