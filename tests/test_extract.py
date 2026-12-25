import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from rendersched.data import class_pools, load_hosts, load_scenes


def rec(i, dtype, times):
    return {"id": f"{i:08d}-aaaa", "schema_version": "v3", "created_at": "2021-01-01T00:00:00+00:00",
            "data": [{"blender_version": {"version": "2.93.1"},
                      "device_info": {"device_type": dtype, "compute_devices": [{"name": "dev", "type": dtype}]},
                      "scene": {"label": s}, "stats": {"total_render_time": t, "device_peak_memory": 1.0}}
                     for s, t in times.items()]}


def test_extract_on_fixture(tmp_path):
    scenes = ["bmw27", "classroom", "fishy_cat", "koro"]
    lines = []
    for i in range(520):
        k = 1.0 + (i % 5) * 0.1
        lines.append(json.dumps(rec(i, "CPU" if i % 2 else "CUDA", {s: 100.0 * (j + 1) * k for j, s in enumerate(scenes)})))
    lines.append(json.dumps(rec(9999, "CPU", {"bmw27": 5.0})))
    src = tmp_path / "f.jsonl"
    src.write_text("\n".join(lines) + "\n")
    out = tmp_path / "out"
    subprocess.run([sys.executable, str(ROOT / "scripts" / "extract_opendata.py"), str(src), "--out", str(out)], check=True,
                   capture_output=True)
    hosts = load_hosts(out / "host_profiles.csv")
    sc = load_scenes(out / "scene_reference.csv")
    assert len(hosts) == 520
    assert set(sc) == set(scenes)
    assert all(h["rel"] > 0 for h in hosts)
    assert abs(sc["bmw27"] - 120.0) < 25


def test_shipped_derived_tables_sane():
    hosts = load_hosts()
    scenes = load_scenes()
    assert len(scenes) == 7 and len(hosts) > 10000
    pools = class_pools(hosts)
    assert set(pools) >= {"CPU", "CUDA", "OPTIX", "OPENCL"}
    med = {c: sorted(h["rel"] for h in p)[len(p) // 2] for c, p in pools.items()}
    assert med["OPTIX"] < med["CUDA"] < med["CPU"]
