# Submission package, study 08

Nothing here has been submitted. The package is not submission-ready: see `READINESS_CHECKLIST.md` for the blocked and failed rows.

| File | Content |
|---|---|
| `manuscript/manuscript.pdf` | The IEEE Access submission PDF, built from the official template by `scripts/build_access.py` |
| `manuscript/source.zip` | Flat LaTeX source (`paper_access.tex`, `.bbl`, bibliography, generated tables, figures) with the unchanged official `ieeeaccess.cls` template files; rebuilds to the same PDF |
| `title.txt`, `abstract.txt`, `keywords.txt`, `metadata.txt` | Text for the submission-site forms; `metadata.txt` has the abstract word count |
| `cover_letter.md` | Cover letter |
| `ai_disclosure.md` | AI-assistance statement and notes |
| `venue_selection.md` | Primary and fallback venues, with what was and was not checked |
| `READINESS_CHECKLIST.md` | The owner's 20-row readiness checklist with status and evidence (checked by `scripts/check_readiness.py`; not in the manifest because it is updated after the manifest is written) |
| `checklist.md` | Pointer to `READINESS_CHECKLIST.md` |
| `manifest.sha256` | SHA-256 of every other file in this folder |

Regenerate with `.venv/bin/python scripts/make_submission.py` after `scripts/reproduce.sh`.
