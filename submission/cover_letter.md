Dear Editors,

I am submitting "Reservation-Based Deadline and Cost Dispatch for Render Farms: A Factorial Study and a Held-Out Evaluation on Public Blender Benchmark Times" for consideration as a regular paper.

The manuscript first separates two decisions that render-farm schedulers usually bundle, the order of the queue and the choice of machine, in a 4 x 3 factorial simulation whose machine speeds come from the public CC0 Blender Open Data benchmark. The factorial shows that a rule which waits for a cheaper machine loses deadlines because each job decides to wait without seeing the others that made the same choice. From that observation I build RDB, a dispatcher that plans placements with reservations on busy machines and prices each placement as its billed cost plus a multiplier times its estimated deadline-miss probability.

RDB was tuned on 40 seeds, frozen, and evaluated on 100 fresh seeds against all twelve grid policies, with seven ablations, three billing models, 26 scenarios and fleets of up to 48 machines. On the held-out seeds it has the lowest cost per job and the highest deadline success of the 13 policies; reservations carry most of that. The paper reports its weak points with the same weight: the longest tail waits and lowest utilization, a saving that shrinks with long billing windows and disappears under always-on billing, and a spending target that does not bind.

Separately, 54 measured renders of two public scenes with a pinned Blender build on one laptop test three assumptions of the simulator's timing model. They show fixed per-render overheads, scene-dependent speed ratios and same-host interference that the model omits. These measurements are small and taken on a loaded machine, and the paper says so; every scheduling result remains a simulation with synthetic arrivals, prices, failures and licenses.

This revision adds a preregistered second held-out block: a starvation guard, a hard budget cap with three admission rules, baselines tuned with the same budget as RDB, a bipartite-assignment optimizer as a further baseline, and timing calibrated from the renders. Three of its eight preregistered tests are not met, and the paper reports them as such: the guard does not shorten the 99th-percentile wait, the cap can overshoot early in a run, and calibration-aware planning gains nothing at the calibrated values. A separate set of 108 validation renders, all on the same laptop, did not confirm the calibrated interference. No result comes from more than one machine.

Code, tests, derived data, raw results, the tuning and preregistration records, the render timings, figures and the paper source will be released in a public repository, and one script reproduces the tables, figures and PDF. I used AI assistants for code, for the design and implementation of RDB, for running the experiments and for drafting text; the acknowledgments describe this by task, and I take responsibility for the content.

Length justification: the manuscript is 24 pages in the IEEE Access template, above the 20 pages IEEE Access recommends. It reports two preregistered held-out blocks, a tuning record, ablations, three billing models, larger fleets and measured-render calibration, and every table and figure supports a claim in the text or a negative result the paper reports. I did not cut technical content to reach 20 pages. I can move the tuning, robustness and fleet-size tables to supplementary material if the Editor prefers.

The work has not been published or submitted elsewhere. I have no funding or competing interests to declare.

Sincerely,
Rahul Kurpad
Independent researcher
rahul.kurpad@gmail.com
ORCID 0009-0007-1478-9881
