# Venue selection

Date of this assessment: 2026-12-24. What I could and could not check is marked on each line.

## What the paper is

A simulation study of render-farm scheduling on 12 to 48 machines, now with a new dispatcher (RDB) motivated by a 4 x 3 factorial and evaluated on held-out seeds with ablations, three billing models and larger fleets, plus 54 measured Blender renders on one laptop that check the timing model. Runtimes in the simulator come from public Blender benchmark data; arrivals, prices, failures, licenses and deadlines are synthetic. It has no farm trace. It is 17 pages in IEEEtran journal format, which may exceed a venue's page limit; check before submitting.

## Primary: IEEE Access (regular paper)

- Fit. The paper is a complete, reproducible study in a computing area (cloud and cluster scheduling) with open data and code. Its novelty claim is modest (a dispatcher built from known pieces, tested in simulation), which suits a soundness-oriented review.
- Format. IEEEtran journal style, which the manuscript already uses. IEEE Access publishes this class of paper.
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
