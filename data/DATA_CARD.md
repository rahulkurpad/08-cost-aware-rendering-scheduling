# Data card

## What is real and what is synthetic

| Item | Source | Real or synthetic |
|---|---|---|
| Render times per scene and host | Blender Open Data snapshot dated 2026-12-23 (https://opendata.blender.org/download/) | Real, volunteer-submitted benchmark results |
| Scene list and reference times | Same snapshot, schemas v1 and v3 | Real, aggregated |
| GPU/CPU speed cross-check | Same snapshot, schema v4 | Real, aggregated |
| Arrivals, batch sizes, users, job size multipliers, deadlines | `src/rendersched/workload.py` | Synthetic |
| Failures, repair times | `src/rendersched/sim.py` | Synthetic |
| License seats and which jobs need one | `src/rendersched/workload.py`, `config.py` | Synthetic |
| Prices | `src/rendersched/config.py` | Synthetic, normalized (CPU = 1.0 per hour) |

| Measured local renders | `results/real_renders/renders.csv`, Blender 4.2.9 LTS on one Apple M1 Pro laptop | Real measurements, 54 renders (calibration set); see below |
| Validation renders, several workers on one host | `results/interference/renders.csv`, same laptop | Real measurements, 108 renders (validation set); see below |
| Fixed overhead and CPU/GPU interference in the calibrated simulator | `results/calibration/calibration.json` | Fitted from the 54 calibration renders; applied to synthetic hosts by assumption |

The simulator uses only benchmark timings and device-class labels. Separately, two public demo scenes were rendered locally to test the simulator's timing assumptions; no scene files, textures or rendered images are redistributed, only the timings.

## Measured renders (`results/real_renders/`)

- Tool: Blender 4.2.9 LTS for macOS arm64 from the Blender release mirror (`mirrors.ocf.berkeley.edu/blender/release/Blender4.2/`), SHA-256 `955e1730...48e5`, which matches the official `blender-4.2.9.sha256`; code signature checked as Stichting Blender Foundation, notarized.
- Scenes: `BMW27_2.blend.zip` (SHA-256 `74f5dc6d...ee4`, file `bmw27_cpu.blend`) and `classroom.zip` (SHA-256 `0f0ecc58...e5f6`) from the Blender demo mirror. The full hashes are pinned in `scripts/real_renders.py`, which refuses to run on a mismatch.
- Machine: Apple M1 Pro (8 performance and 2 efficiency cores, 16-core GPU), 32 GB, on mains power. The host was shared with other work during the run; the one-minute load average is recorded before and after every render and was high (see `env.json` and the paper).
- Design: 2 scenes x 4 settings (CPU with 2, 4 and 8 threads; Metal GPU) x 2 sample counts (S and 4S) x 3 repeats, order shuffled with a fixed seed, after four discarded warm-up renders (the first Metal render compiles kernels); then 3 co-runs of a Metal and an 8-thread CPU render at once. 50% resolution (960 x 540), adaptive sampling and denoising off, fixed seed, compositing off.
- `render_s` is the time of the render call inside Blender; `process_s` is the whole process including start-up and scene load.
- The 2-, 4- and 8-thread settings are thread caps on one CPU, not different machines.
- These 54 renders are the **calibration set**: `scripts/calibrate.py` fits the fixed overhead and the CPU/GPU interference factors from them only (`results/calibration/calibration.json`).

## Validation renders (`results/interference/`)

- Same pinned Blender 4.2.9 and scenes, re-downloaded on 2026-12-29 from `mirrors.ocf.berkeley.edu/blender/` (the `download.blender.org` host returned HTTP 403 to the command-line client); the three SHA-256 values matched the pins, and the app's signature was checked again with `codesign --verify --deep --strict` and `spctl -a` (notarized, Stichting Blender Foundation).
- Same laptop, same 50% resolution and render settings. Several Blender workers on **one host** at once: 2 and 3 four-thread CPU workers, the Metal GPU with one or two CPU workers, and solo references in the same session; plus solo renders at a middle sample count. 66 shuffled units, 108 renders, 3 repeats, in 59.7 minutes after four warm-up renders.
- The host was shared with other heavy work: the one-minute load average before a render ranged from 57 to 470 (median 329). Some of this repository's own simulation probes (3 to 8 processes) also ran during parts of the session. Solo repeats differ by up to 5.8 times. These renders validate (or fail to validate) the calibration; they were never used to fit anything.

## Source snapshot

- Archive: `opendata.zip`, downloaded 2026-12-23 from `https://opendata.blender.org/snapshots/opendata-latest.zip`.
- Archive SHA-256: `464d5dfddb5acdad74a260142f85b61eaa98076a4bb9f51a346ef2fd6f28fb76` (103,977,891 bytes).
- Inside: `opendata-2026-12-23-000000+0000.jsonl` (1,928,586,937 bytes, SHA-256 `acae6b94d12797ad3454b776f3a80308a74c9722ed9fba38e1ff2cffff6d45bf`, 442,137 lines), `LICENSE.txt` (CC0 1.0 legal code, SHA-256 `7179683e8000e6bdc9bbc60d85edf0a4ac8e76f951857f54fcb775d5886f1309`) and `README.txt`.
- The URL always serves the newest daily snapshot, so a later download will not match these hashes. The committed derived tables are the inputs to every result in the paper.
- Schema versions in the dump: v4 354,289 records, v3 76,804, v1 11,043, v2 1. Only v1 and v3 (full-scene renders) feed the job runtimes. v2 has a single record and is not used.

## Derived tables (`data/derived/`)

| File | Rows | SHA-256 | Content |
|---|---|---|---|
| `host_profiles.csv` | 37,208 | `868f14bbd07a006c4e47dcb927611ddf9b292b9bfc577c8297124232d44f8ad3` | One row per submission with at least 4 scenes: first 8 characters of the submission id, device class, device name of the first compute device, Blender version, schema, scene count, `rel_time` (median over scenes of time / scene reference time) and `resid_sd` (sd of log residuals) |
| `scene_reference.csv` | 7 | `2443a55df5255ac070d16a3bba5aa0372e751c5cd85ac991e6b6757b157ce423` | Per scene: record count, median, 10th and 90th percentile seconds |
| `v4_spm_by_class.csv` | 6 | `558c259d7e33ec9ec1be2dfc5a7b330a121af03b02bf6b01c5432a1d03e7abd2` | Median samples per minute by scene and class (CPU or GPU), single-device submissions |

### Filters (in `scripts/extract_opendata.py`)

1. Keep full-scene records (v1, v3) with a positive `total_render_time` (v1 only if `result == "OK"`).
2. Keep CPU records, and GPU records with exactly one compute device.
3. Keep scenes with at least 500 records: barbershop_interior, bmw27, classroom, fishy_cat, koro, pavillon_barcelona, victor.
4. Keep submissions with at least 4 of those scenes.
5. If a submission lists a scene twice, the first value is kept.

Host counts by class: CPU 18,270, CUDA 12,469, OptiX 4,660, OpenCL 1,809.

## Device backends

`device_backend_counts.csv` (from `scripts/count_backends.py`) counts scene-device entries by schema and backend. Schemas v1 and v3 contain only CPU, CUDA, OpenCL and OptiX. HIP (63,868 entries), Metal (33,918) and oneAPI (10,102 single-device, 3 multi-device) appear only in v4, which is not used for runtimes, so those backends are not in the simulated fleet. Multi-device submissions (151 v1 OpenCL entries) are excluded by filter 2.

## Privacy

The dump holds no names or addresses. Submission ids are hashed to 8 characters in the derived table; device names (for example a GPU or CPU model) are retained, since they are hardware labels. `host` is a submission, not a verified unique machine.

## Known limits of the data

- Volunteer submissions: no control over thermals, driver versions, background load or whether a time came from a stock Blender build.
- Blender versions in v1/v3 range from 2.7x to 2.93, and different versions render the same scene differently.
- The v4 cross-check shows a GPU over CPU samples-per-minute ratio of about 13 to 17 on three newer scenes, against about 6 from v1/v3 for OptiX over CPU. The simulated fleet's GPU advantage is therefore probably smaller than on current hardware.
- Reference scene times are medians over all hosts, which blend hardware classes. Relative speeds are only meaningful as ratios.
- A single benchmark frame stands in for a job; job size is a synthetic multiplier.
- No real farm trace is used: arrivals, failures, prices, deadlines and licenses are synthetic.
- Runtime noise is drawn once per job and worker, so a retry on the same worker repeats its duration.
- The workload was calibrated on a pilot (seeds 9000 to 9005). The original pilot output was not kept; `results/pilot/pilot_log.txt` is a re-run of the final code on those seeds.

## Synthetic generator parameters

All defaults are in `src/rendersched/config.py` and the full default configuration is stored in `results/raw/run_info.json`.
