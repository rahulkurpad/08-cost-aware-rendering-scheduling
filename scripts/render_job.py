"""Blender-side driver for one measured render. Run as
    Blender -b <scene.blend> --factory-startup -noaudio --python render_job.py -- \
        --device CPU|METAL --threads N --samples S --percent P --out /path/frame --seed 0
Sets only the settings named here; everything else comes from the scene file. Prints one line
starting with RENDER_JSON holding the in-process timings, so the caller can parse it."""
import json
import sys
import time

import bpy


def args():
    a = sys.argv[sys.argv.index("--") + 1:]
    d = dict(zip(a[0::2], a[1::2]))
    return dict(device=d["--device"], threads=int(d["--threads"]), samples=int(d["--samples"]),
                percent=int(d["--percent"]), out=d["--out"], seed=int(d.get("--seed", 0)))


def main():
    a = args()
    t_load = time.perf_counter()
    sc = bpy.context.scene
    c = sc.cycles
    prefs = bpy.context.preferences.addons["cycles"].preferences
    if a["device"] == "METAL":
        prefs.compute_device_type = "METAL"
        prefs.get_devices()
        for d in prefs.devices:
            d.use = d.type == "METAL"
        c.device = "GPU"
    else:
        prefs.compute_device_type = "NONE"
        c.device = "CPU"
    sc.render.threads_mode = "FIXED"
    sc.render.threads = a["threads"]
    c.samples = a["samples"]
    c.use_adaptive_sampling = False
    c.use_denoising = False
    c.seed = a["seed"]
    c.use_animated_seed = False
    sc.render.resolution_percentage = a["percent"]
    sc.render.use_compositing = False
    sc.render.use_sequencer = False
    sc.render.image_settings.file_format = "PNG"
    sc.render.filepath = a["out"]
    used = [d.name for d in prefs.devices if d.use] if a["device"] == "METAL" else ["CPU"]
    t0 = time.perf_counter()
    bpy.ops.render.render(write_still=True)
    t1 = time.perf_counter()
    print("RENDER_JSON " + json.dumps(dict(render_s=t1 - t0, setup_s=t0 - t_load, devices=used,
                                           blender=bpy.app.version_string, res_x=sc.render.resolution_x,
                                           res_y=sc.render.resolution_y, **a)))


main()
