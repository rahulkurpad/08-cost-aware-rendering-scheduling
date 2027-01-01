# Study 08: Queue order, machine choice and cost in render-farm scheduling

Reproducible artifact for the manuscript *Reservation-Based Deadline and Cost Dispatch for Render Farms: A Factorial Study and a Held-Out Evaluation on Public Blender Benchmark Times* (`paper/paper.pdf`, IEEEtran journal format). It is an unreviewed preprint and has not been submitted. Contact: rahul.kurpad@gmail.com. A submission package is in `submission/`.

## Scope and venue fit

This is a simulation with synthetic arrivals, failures, prices and license limits, driven by volunteer benchmark times. It has no farm trace. It contains a 4 x 3 factorial of queue order and machine rule, a new dispatcher (RDB) designed from that factorial and evaluated on held-out seeds, and 54 measured Blender renders on one laptop that check the simulator's timing model. Intended venue and fallbacks are in `submission/venue_selection.md`.

## RDB in one paragraph

RDB plans the first K queued jobs in earliest-deadline order. Each up worker has an expected free time; planning a job on a worker advances it by the job's estimated runtime, so later jobs in the plan see earlier reservations. Each placement is scored as billed marginal cost plus lambda times a log-normal estimate of the miss probability (sigma learned online). The job starts if its best worker is idle and not promised, otherwise it holds the reservation and waits; a job whose best miss probability exceeds 0.95 takes the cheapest idle worker. Lambda follows a multiplicative controller on spending against a budget ratio. Tuned on seeds 5000-5039 (lambda0 = 2, kappa = 0.2, K = 1 x workers, budget ratio 0.90), frozen, then run on held-out seeds 10000-10099: cost per job 0.426 against 0.522 for EDF with the fastest machine (-19.1%, interval -20.6 to -17.6) and 0.442 for EDF with the cost-aware rule (-3.5%, -4.3 to -2.6); deadline success 0.953 against 0.936 and 0.889. It has the longest P99 wait (796 min against 388 for EDF) and the lowest utilization (0.57). Without reservations deadline success drops 17.5 points. Its saving shrinks with lease windows (-8.2% against FIFO with 4-hour leases, where EDF/cost-aware saves 13.6%) and turns into +6.6% under always-on billing. The budget ratio does not bind (spend ratio 0.836 to 0.847 for b = 0.80 to 1.00). On 48 machines it keeps deadline success 0.986 at -22.8% cost. Code: `src/rendersched/rdb.py`.

## Measured renders in one paragraph

Blender 4.2.9 LTS (SHA-256 checked against the official checksum file, notarized signature checked) rendered `bmw27` and `classroom` (pinned by SHA-256) on an Apple M1 Pro with CPU at 2, 4 and 8 threads and the Metal GPU, two sample counts, three repeats, plus three CPU+GPU co-runs: 54 renders in 31 minutes on a heavily loaded host (one-minute load average 87 to 472). Quadrupling samples multiplied time by 1.39 to 3.90, so renders have a fixed part the simulator lacks, largest relative to the GPU's short renders. Speed ratios differ by scene (GPU over 8 CPU threads 0.40 and 0.53). An 8-thread CPU render ran 1.33 times slower while a GPU render shared the host. These are checks of the model's shape, not calibration.

## Second held-out block in one paragraph

Preregistered in `results/v3/preregistration.json` (one amendment, recorded there) and run on fresh seeds 20000-20099 (7,600 runs). RDB-SG adds a wait target and a hard maximum-wait guard; tuned on seeds 5000-5039 under a deadline floor, it froze at A = 16 h with no hard guard. Against RDB it lowers the maximum wait by 341.1 min but raises the 99th-percentile wait by 14.7%, so the preregistered cut of 20% is not met, and its P99 (818 min) is still the longest of all policies. With the same 60-configuration tuning budget for EDF/cost-aware, FIFO/cost-aware and MATCH (a per-event bipartite-assignment optimizer), RDB-SG is -5.9% in cost and +6.6 points in deadline success against tuned EDF/cost-aware, and -11.7% and +7.0 points against tuned MATCH. A hard cap enforced by admission control (reject, delay or degrade) binds in 34 of 36 cells and ends at most 1.2% over, but overshoots early in runs (preregistered test not met); at the tightest cap RDB-SG trails EDF/fastest by 5.6 points. Fixed overhead (3.9 s CPU, 7.9 s GPU) and CPU/GPU interference (1.33, 1.06) calibrated from the 54 earlier renders keep RDB-SG's cost lead but remove its deadline lead over EDF/fastest; calibration-aware planning gains nothing at those values. 108 separate validation renders on the same laptop, all on one host, were too noisy to confirm the interference factors. 3 of 8 preregistered tests are not met.

## Result of the factorial in one paragraph

Over 100 paired seeds at nominal load 0.85, queue order sets waiting and deadlines: SJF and DEADLINE (earliest-deadline) lift deadline success from about 0.49 (FIFO) to 0.91 and 0.93 and cut mean wait by 60 to 70% at the same cost, but their maximum waits are about 1.9 times FIFO's. Machine rule sets cost: the cost-aware rule that waits for a cheaper machine lowers cost per job by about 12% on average over the four orders (10.6% under FIFO, busy time billed), while the cheapest-idle rule changes it by about 0.5%. When an always-on fleet is billed in full over the arrival window (common to all schedulers) the cost-aware change is about 0, not the 2.5% that makespan-based billing shows. Realized utilization is 0.88 for the non-waiting rules and 0.76 for the cost-aware rule at nominal 0.85. Fair share protects users under their equal share (15.7 min wait against 68.7 for FIFO) and delays users over it (94.2 against 70.5). On 24 and 48 machines the cost-aware rule saves more but loses more deadline success (21 points at 48 machines). The simulator matches M/G/1 FIFO and SJF formulas within 2% of the mean.

## What is here

| Path | Content |
|---|---|
| `src/rendersched/` | Library: config, data loading, workload and fleet generator, discrete-event simulator (failures with retry, license seat pool, busy and down intervals), schedulers as a grid of queue order (FIFO, SJF, EDF, FAIR) and machine rule (fastest, cheapest, cost-aware), metrics, bootstrap statistics, closed-form queueing formulas (`analytic.py`) |
| `scripts/extract_opendata.py` | Builds `data/derived/` from the Blender Open Data snapshot |
| `scripts/count_backends.py` | Counts scene-device entries by schema and backend |
| `src/rendersched/rdb.py` | RDB, its seven variants, RDB-SG (starvation guard), RDB-SG-Cal, MATCH, and lease-window billing |
| `results/v3/`, `scripts/tune_v3.py`, `scripts/run_v3.py`, `scripts/analyze_v3.py` | Preregistration, tuning grids and frozen parameters, held-out runs on seeds 20000-20099, hypothesis outcomes |
| `scripts/calibrate.py`, `scripts/interference_renders.py`, `scripts/validate_calibration.py`, `results/calibration/`, `results/interference/` | Calibration from the 54 earlier renders; 108 validation renders with several workers on one host; their comparison |
| `scripts/check_readiness.py`, `scripts/scan_repo.py`, `submission/READINESS_CHECKLIST.md` | Submission readiness checklist and its checker; scope, secret and path scan |
| `scripts/tune_rdb.py` | RDB tuning on seeds 5000-5039; writes `results/tuning/tuning.csv` and `frozen.json` |
| `scripts/run_experiments.py` | Characterization runs on seeds 0-99 (baseline, sweeps, COST parameters, factorial cells, larger fleets) and the held-out block on seeds 10000-10099 (all policies, RDB ablations, budget ratios, lease windows, larger fleets); writes `results/raw/runs.csv` |
| `scripts/real_renders.py`, `scripts/render_job.py` | Measured Blender renders (needs a local Blender and the two scenes; checks their hashes); writes `results/real_renders/` |
| `scripts/tables_rdb.py`, `scripts/render_analysis.py` | Tables, macros and figures for RDB and the renders |
| `scripts/sanity_check.py` | Simulator against Pollaczek-Khinchine, Cobham and an M/G/c approximation; writes `results/raw/sanity*.csv` |
| `scripts/analyze.py`, `scripts/tables_extra.py` | Summary CSV with bootstrap intervals, paired differences, figures, LaTeX tables and number macros |
| `scripts/pilot.py` | Pilot on seeds 9000 to 9005 (disjoint from evaluation seeds); the committed log is a re-run |
| `scripts/verify_refs.py`, `docs/` | Crossref lookups and the reference verification log |
| `scripts/make_submission.py` | Assembles `submission/` |
| `scripts/reproduce.sh` | One command for tests, experiments, analytic check, figures and PDF |
| `tests/` | 149 tests, including `tests/test_v3.py` (starvation guard, hard budget invariants, calibrated timing, MATCH and its solver against brute force, exact reproduction of the committed held-out rows with every new option off), and: RDB hand-built cases (waiting, tight deadlines, reservations, always-on, lost causes, licenses), controller direction, online sigma, lease-window billing, hand-computed schedules, license and failure invariants, cost and idle-billing accounting, determinism, paired workloads, deadline variants, bootstrap coverage, extraction on a fixture, analytic formulas and simulator agreement, grid structure, utilization and fairness metrics |
| `data/DATA_CARD.md`, `data/LICENSES.md` | What is real or synthetic, filters, hashes, licenses, excluded backends |
| `data/derived/` | Host profiles (37,208 rows), scene reference times, GPU/CPU cross-check, backend counts |
| `results/raw/` | `runs.csv` (one row per run), `summary.csv`, `run_info.json`, `pdf_build.json`, `sanity.csv`, `sanity_summary.csv` |
| `results/figures/` | Figures as PDF and PNG |
| `paper/` | `paper.tex`, `references.bib`, generated tables and macros, `paper.pdf` |
| `submission/` | Venue assessment, cover letter, AI-assistance disclosure, checklist, manuscript and source bundle, manifest |

## Reproduce

```
scripts/reproduce.sh            # tests, 100 seeds, all sweeps, analytic check, figures, pilot log, PDF
scripts/reproduce.sh --quick    # 8 seeds, scratch output, tracked files untouched
BLENDER=.../Blender.app/Contents/MacOS/Blender SCENES=dir-with-bmw27-and-classroom DOWNLOADS=dir-with-the-three-archives \
  scripts/reproduce.sh --renders  # also re-measure the renders (about 35 min)
```

The full run first calibrates the timing model, tunes RDB-SG and the baselines (9,600 runs, 59 minutes) and runs the second held-out block (7,600 runs, 2.7 hours), then tunes RDB (about 25 minutes) and runs 37,320 simulations; times are from `results/v3/frozen_v3.json` and `results/v3/run_info.json` on 10 processes on a heavily loaded laptop. The validation renders (`--renders`) take about an hour more. Blender and the scene archives are not stored; download `blender-4.2.9-macos-arm64.dmg` and its `.sha256` from the Blender release mirror and `BMW27_2.blend.zip` and `classroom.zip` from the Blender demo mirror (`demo/test/`). `scripts/real_renders.py` refuses to run if a hash differs.

Requirements: Python 3.13, network for `pip install -r requirements.lock`, and Tectonic 0.17.0 for the PDF (`TECTONIC=/path/to/tectonic`; the macOS arm64 release archive `tectonic-0.17.0-aarch64-apple-darwin.tar.gz` used here has SHA-256 `a3f1cac7c5678f01661a92212f58480ae3b0634115d880dbc59e2953ded45667`). The script exports `SOURCE_DATE_EPOCH=1798000000`, builds the PDF twice and stops if the two builds differ, writes the Tectonic version, page count and PDF SHA-256 to `results/raw/pdf_build.json`, the two hashes to `results/raw/pdf_repeat.json` and the TeX log to `results/raw/tectonic.log`, then assembles `submission/` and runs `scripts/check_readiness.py`. The committed `data/derived/` tables are the inputs to every result. The source snapshot URL always serves the newest daily snapshot, so `--refresh-data` gives different tables and different results; the hash I used is in `data/DATA_CARD.md`.

## Changes in this revision

- Added RDB-SG (wait target and hard maximum-wait guard), a hard budget cap with reject, delay and degrade admission rules and infeasibility flags, MATCH (an assignment-optimizer baseline), the same tuning budget for every parameterized baseline, and a calibrated timing model (fixed overhead, CPU/GPU interference on paired hosts) with a calibration-aware RDB-SG variant.
- Preregistered seeds, grids, objectives and hypotheses before the runs, and ran a second held-out block on seeds 20000-20099. Negative outcomes are reported as such.
- Added 108 validation renders (several Blender workers on one laptop) kept separate from the 54 calibration renders.
- Added throughput, rejection, cap and lease metrics; reproduced all 37,320 earlier runs cell by cell with the new options off.

## Changes in the previous revision (response to external review)

- Added RDB, a reservation-based deadline and cost dispatcher motivated by the factorial interactions, with a frozen tuning split (seeds 5000-5039), a held-out evaluation (seeds 10000-10099) against all 12 grid policies, seven ablations, budget ratios, lease-window and always-on billing, 26 characterization scenarios and 24- and 48-machine fleets.
- Added lease-window billing (15 min, 1 h, 4 h), the spend ratio, lateness, and deadline success by job class to the metrics.
- Added 54 measured Blender 4.2.9 renders on one laptop, with pinned inputs, that test the timing model's proportionality, separability and independence assumptions.
- Macro names with digits are now spelled out (for example `p99` becomes `pninenine`), so number macros can be generated for every metric.

## Changes in the revision before that

- Schedulers are a 4 x 3 grid of queue order and machine rule; the six legacy names are aliases and reproduce the earlier results exactly (checked on baseline seeds before the rerun).
- Added the factorial analysis with main effects and interactions, in the baseline and in the loose-deadline and size-independent-deadline scenarios.
- Added realized utilization (busy and service seconds over up seconds) and fixed the load labels as nominal.
- Corrected billing: idle time is now also billed over the arrival window, which is the same for all schedulers. The earlier claim that the cost-aware saving survives full billing came from the makespan, which depends on the drain of a finite run, and does not hold.
- Corrected tail claims: the cost-aware rule's maximum wait is not distinguishable from FIFO's (paired interval includes zero), the four-hour waits of FAIR, COST and FIFO have overlapping intervals, and DEADLINE and SJF are not separated at the 99th percentile.
- Replaced Jain's index as the fairness headline with the mean wait of under-share and over-share users, which matches what fair share promises.
- Added an analytic check, a larger-fleet run (24 and 48 machines, 30 seeds), 8 references, a shorter abstract, cleaner figures, and an AI-assistance statement by task.

## Limitations

See the limits section of the paper. Short list: simulation only and no farm trace; volunteer benchmark times from mixed hardware and Blender 2.7x to 2.93; HIP, Metal, oneAPI and multi-GPU submissions are not in the fleet; arrivals, failures, prices and license limits are my choices; retries on the same worker repeat the same duration; the workload was tuned on a pilot whose original output was not kept, so absolute deadline levels are not findings; the analytic check covers the homogeneous queue only; in the first held-out block the cost-aware rule is untuned and scales poorly while RDB was tuned, which favours RDB (the second block tunes the baselines); RDB's structure came from results on seeds 0-99, its spend target never bound, it has the longest tails and lowest utilization, and its window-aware variant failed; the measured renders are 54 calibration and 108 validation runs on one loaded laptop, all on one host, and the validation did not confirm the calibrated interference; the starvation guard did not shorten the 99th-percentile wait; the hard cap overshoots early in a run; MATCH plans one slot deep and is not a full-horizon optimizer; runs are 1,200 jobs with a drain (larger fleets scale this); no multiple-comparison correction.

## Safety and provenance

Local files and public downloads only: the CC0 benchmark snapshot, and for the measured renders the free Blender release and two demo scenes from the Blender mirror, all verified by SHA-256. No paid service was used. The study uses synthetic workloads. The raw 1.9 GB dump and the archive are git-ignored under `data/download/` and are not part of the artifact.
