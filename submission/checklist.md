# Pre-submission checklist

Status is as of the build recorded in `manifest.sha256`. "Done" means I checked it in this repository. "Owner" means it needs a person or a live site.

## Manuscript
- [x] Title, abstract and keywords in `title.txt`, `abstract.txt`, `keywords.txt` (word count in `metadata.txt`; limit 250 words, from memory).
- [x] IEEEtran journal class; PDF builds with no undefined references or citations.
- [x] Every number in the text comes from a generated macro or table (`paper/generated/`); none is typed by hand except the data-description figures in Section III, which are in `data/DATA_CARD.md`.
- [x] Figures are vector PDF, colour-blind-safe palette, no overlapping labels in the figures I inspected.
- [x] Limits section states: simulation only, volunteer benchmark times, synthetic parameters, pilot tuning, partial analytic check, nominal against realized load, billing assumptions.
- [x] Related work has 32 bibliography entries; each has a record in `docs/references_verification.md`. Several were checked by bibliographic record only, and the paper says so.
- [x] AI-assistance disclosure in the Acknowledgments (see `ai_disclosure.md`).
- [x] No employer, internal or customer information (scan in the final report).

## Reproducibility
- [x] `scripts/reproduce.sh` runs tests, experiments, the analytic check, figures and the PDF; result recorded in `results/raw/run_info.json` and `results/raw/pdf_build.json`.
- [x] 98 unit tests pass (42 new for RDB, lease billing and the controller).
- [x] RDB tuned on seeds 5000-5039 only (`results/tuning/frozen.json`); held-out seeds 10000-10099 run after freezing.
- [x] Measured renders: 54 renders, Blender 4.2.9 and both scenes pinned by SHA-256 (`results/real_renders/`).
- [ ] Owner: confirm the AI-assistance wording in `ai_disclosure.md`, which now says an assistant proposed and implemented RDB.
- [x] Data card and licence notes: `data/DATA_CARD.md`, `data/LICENSES.md`. Source snapshot hash is recorded; the raw 1.9 GB file is not included.

## Owner actions (not done)
- [ ] Read the target venue's current author guidelines (length, abstract limit, template, APC). I could not open them from this session.
- [ ] Confirm the exact AI model names if you can recover them, and add them to the Acknowledgments.
- [ ] Decide whether to link the public repository in the submission and the Data availability section; the paper currently names the folder only.
- [ ] Complete the submission-site forms (author details, ORCID, conflicts, funding: none), upload `manuscript/manuscript.pdf` and, if asked, `manuscript/source.zip`.
- [ ] Re-read the PDF once end to end.
