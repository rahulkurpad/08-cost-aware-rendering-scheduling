# Licenses and attribution

| Component | License | Notes |
|---|---|---|
| Blender Open Data snapshot (input) | CC0 1.0 Universal | Stated on https://opendata.blender.org/download/ and in the archive's `LICENSE.txt` (SHA-256 `7179683e8000e6bdc9bbc60d85edf0a4ac8e76f951857f54fcb775d5886f1309`). The raw dump is not stored in this repository; the archive hash is recorded in `DATA_CARD.md`. |
| `data/derived/*.csv` | CC0 1.0 Universal (derived from CC0 data) | Aggregates and per-submission speed ratios. Submission ids are truncated. |
| Code in `src/`, `scripts/`, `tests/` | Apache License 2.0 (repository `LICENSE`) | |
| Results, figures, paper text | Apache License 2.0 for the artifact; the paper text is the author's own | |
| Blender scene files (`bmw27`, `classroom`) | Not redistributed | Used only to measure render times on the author's machine (`scripts/real_renders.py`). The archives were downloaded from the Blender demo mirror and are pinned by SHA-256 in that script. No scene files, textures or rendered images are stored here; only timings are. I could not open the blender.org demo-files page from this session to quote its licence line, so check it before redistributing anything derived from the scenes. |
| Blender 4.2.9 LTS (tool) | GPL | Run as an external program, not distributed. Installer pinned by SHA-256 from the official release checksum file. |
| Python dependencies (numpy, matplotlib, pytest, pymupdf for page checks) | BSD-style, PSF/matplotlib, MIT, AGPL (pymupdf, development check only, not needed to reproduce) | Versions in `requirements.lock`. |
| IEEEtran class | LPPL | Provided by the TeX distribution used to build the PDF. |

The scene names (bmw27, classroom, fishy_cat, koro, pavillon_barcelona, victor, barbershop_interior) are used only as labels from the benchmark dataset.
