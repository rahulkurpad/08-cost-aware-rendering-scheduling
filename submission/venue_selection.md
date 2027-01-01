# Venue selection

Date of this assessment: 2026-12-24. What I could and could not check is marked on each line.

## What the paper is

A simulation study of render-farm scheduling on 12 to 48 machines, now with a new dispatcher (RDB) motivated by a 4 x 3 factorial and evaluated on held-out seeds with ablations, three billing models and larger fleets, plus 54 measured Blender renders on one laptop that check the timing model. Runtimes in the simulator come from public Blender benchmark data; arrivals, prices, failures, licenses and deadlines are synthetic. It has no farm trace. It is 24 pages in IEEEtran journal format (`results/raw/pdf_build.json`).

## Primary: IEEE Access (regular paper)

- Fit. The paper is a complete, reproducible study in a computing area (cloud and cluster scheduling) with open data and code. Its novelty claim is modest (a dispatcher built from known pieces, tested in simulation), which suits a soundness-oriented review.
- Format. The submission build now uses the IEEE Access template (see the 2026-12-31 update); `paper/paper.tex` stays as the generic IEEEtran preprint layout. IEEE Access publishes this class of paper.
- Checked live: the IEEE Access home page (https://ieeeaccess.ieee.org/) describes a multidisciplinary, gold open-access journal supported by article processing charges, with rapid peer review.
- Not checked (page unreachable from this session): the current author guidelines, abstract and length limits, and the current APC. Check these on the submission site before paying anything. The abstract here is under 250 words, which is the limit I remember, but I did not confirm it.
- Cost. Gold open access means an APC. I did not look up the amount.
- Risk. A reviewer may ask for a real farm trace. The paper says plainly that it has none. If the reviews demand one, the fallback below is a better home until a trace exists.

## Fallback 1: IEEE Open Journal of the Computer Society

- Fit from my background knowledge, not checked this session (the page did not load): an IEEE Computer Society open-access journal that takes computing papers in IEEEtran style, with a soundness-first emphasis.
- Use if IEEE Access rejects on scope or cost. Confirm scope and APC first.

## Fallback 2: a workshop or short-paper track at an IEEE cloud or cluster conference

- Candidates: IEEE International Conference on Cloud Computing (IEEE CLOUD) workshops, or IEEE/ACM CCGrid and IEEE CLUSTER short-paper or poster tracks. I could not open the 2027 calls (the conference site returned 403), so I know no dates or page limits.
- Fit: a workshop accepts a simulation-only study with limits stated; main tracks of these conferences usually expect a real system or trace. The paper would need cutting to the conference page limit.
- Do not treat any of these as confirmed targets until the call is read.

## Not recommended now

- IEEE Transactions on Cloud Computing, IEEE TPDS, IEEE TCC-class journals: they expect a stronger evidence bar than a simulation without a trace; RDB would need evaluation on a real farm or a public trace first.

## Decision for the owner

Submit to IEEE Access after checking its current guidelines and APC. If cost is a problem or the scope check fails, adapt to a workshop paper. Nothing has been submitted.

## Update 2026-12-30: IEEE Access rules read live

Read on 2026-12-30 from `ieeeaccess.ieee.org/authors/submission-guidelines/`, `ieeeaccess.ieee.org/about/article-processing-charges/` and `open.ieee.org/author-guidelines-for-artificial-intelligence-ai-generated-text/` (all HTTP 200; on 2026-12-29 the same hosts returned 403):

- The manuscript must use the IEEE Access template (double column, single spaced). **This paper uses the generic IEEEtran journal class, so it does not comply yet.**
- Short biographies of all authors are required below the references. **The paper has none.**
- A Word or LaTeX file and a PDF are both required and must match; files under 40 MB. `manuscript/source.zip` and `manuscript/manuscript.pdf` match (same build).
- AI-generated content must be disclosed in the acknowledgments, the AI system identified and cited, and the sections that used it identified. The acknowledgments now cite Kiro; whether a per-section citation is needed is for the author to decide.
- The submitting author needs a public, populated ORCID profile.
- 3 to 10 keywords: `keywords.txt` has 9.
- No page limit, but papers over 20 pages get an initial editorial review and may be returned for shortening or a written justification. This paper is 24 pages.
- APC: US$2,245 per article plus applicable local taxes.
- The portal requires running the IEEE grammar checker, choosing a manuscript type ("Research Article") and, optionally, a list of opposed reviewers. Not done: needs the author's portal account.

## Update 2026-12-31: IEEE Access format built

Re-read live on 2026-12-31 from `ieeeaccess.ieee.org/authors/submission-guidelines/` and `/about/article-processing-charges/`:

- Official template link unchanged: `ACCESS_latex_template_20260513-1-1.zip` (https://ieeeaccess.ieee.org/wp-content/uploads/2026/05/ACCESS_latex_template_20260513-1-1.zip), SHA-256 `60c7efc9db8ac9e8bdb31c550ad4e03cb6f258a878ececc0bc690b6203e45a67`. The class is `ieeeaccess.cls`; the Word template is `Access-Template-2024.docx`.
- APC unchanged: US$2,245 per article plus applicable local taxes. Not paid.
- Rules unchanged: double column single spaced, LaTeX or Word file plus a matching PDF, each under 40 MB, short biographies of all authors, public populated ORCID for the submitting author, IEEE Grammar Checker in the portal, Research Article if unsure.
- Length: no page limit and no overlength charge, but under 20 pages is recommended. Submissions over 20 pages go through initial editorial review and may be returned for length reduction or a written justification. **New for the author:** the FAQ also says an author with a special reason to exceed 20 pages (not counting supplementary material or appendices) must first make a pre-submission inquiry to the Editor-in-Chief for permission. The paper has 24 pages, so this inquiry is a human step before submitting. A length justification is in `cover_letter.md`.
- The guidelines text read does not state an anonymization requirement; the template puts the author name and affiliation on the title page, and the paper does so (single author, independent researcher). Not changed.

Built here: `scripts/build_access.py` builds `submission/manuscript/manuscript.pdf` and `source.zip` from `paper/paper_access.tex` (generated from `paper/paper.tex` by `scripts/make_access_tex.py`, body unchanged) with the official class in the container `research-texlive:2026`. Record: `results/raw/access_build.json`. Result: 24 pages, all fonts embedded, no material overfull box, no undefined reference or citation, two clean builds and a rebuild from `source.zip` give the same PDF. The author biography (research interests taken from the paper's own topics; no degree, job, membership or award stated) needs the author's approval.

Still human: pre-submission inquiry for length, APC, public ORCID check, portal grammar checker, manuscript type and reviewers, author biography approval, AI-disclosure approval, final submission.
