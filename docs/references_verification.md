# Reference verification log

Checked 2026-12-23. "Crossref" means `https://api.crossref.org/works/<DOI>`; the raw lookup for every DOI below is in `docs/crossref_lookup.json`, produced by `scripts/verify_refs.py`. Only titles, author lists, venues and page ranges were checked. I did not read the full text of most of these papers; the paper cites each one only for the narrow claim listed in the last column.

| Key | Source checked | Result | Claim the paper relies on |
|---|---|---|---|
| mao2011 | Crossref 10.1145/2063384.2063449 | Two authors (Mao, Humphrey), SC 2011, pp. 1-12 match. | Title: cost-minimizing, deadline-meeting auto-scaling exists for cloud workflows. |
| ghodsi2011 | USENIX NSDI '11 paper page (citation block) | Six authors and title match. No DOI; pages not verified and omitted. | Title: multi-resource fair allocation. |
| zaharia2010 | Crossref 10.1145/1755913.1755940 | Six authors, EuroSys 2010, pp. 265-278 match. Crossref's short title is "Delay scheduling"; the bib entry carries the full title as I know it; the subtitle was not re-fetched. | Title: fairness and locality in cluster scheduling. |
| isard2009 | Crossref 10.1145/1629575.1629601 | Six authors, SOSP 2009, pp. 261-276 match. Crossref's short title is "Quincy"; subtitle added from my knowledge of the published title, not re-fetched. | Title: fair scheduling for clusters. |
| schroeder2006 | Crossref 10.1145/1125274.1125276 | **Correction:** my first DOI guess (10.1145/1151087.1151089) resolved to a different article ("A wide-area Distribution Network for free software"). Found the right DOI by Crossref bibliographic search. Two authors, TOIT vol. 6 no. 1, pp. 20-52. Crossref title is "Web servers under overload"; the longer title "...How scheduling can help" is the one Crossref lists for the conference version of the same work, and I kept it in the bib. | Title: shortest-remaining-processing-time style scheduling helps under overload. |
| feitelson2004 | Crossref 10.1007/11407522_1 | Three authors, LNCS, pp. 1-16. Crossref year is 2005 (volume year); workshop was 2004. | Title: survey of parallel job scheduling. |
| feitelson1997 | Crossref 10.1007/3-540-63574-2_14 | Five authors, LNCS, pp. 1-34. | Source of bounded slowdown as a metric is described in this line of work; I cite it for the metric only and did not re-read the definition. |
| efron1979 | Crossref 10.1214/aos/1176344552 | One author, Annals of Statistics 7(1), pp. 1-26. | The bootstrap. |
| verma2015 | Crossref 10.1145/2741948.2741964 | Six authors, EuroSys 2015, pp. 1-17. | Title: production cluster manager. |
| schroeder2010 | Crossref 10.1109/TDSC.2009.4 | Two authors, TDSC 7(4), pp. 337-350. | Title: failure study in HPC systems. |
| mualem2001 | Crossref 10.1109/71.932708 | Two authors, TPDS 12(6), pp. 529-543. | Title: user runtime estimates in backfilling. |
| tsafrir2007 | Crossref 10.1109/TPDS.2007.70606 | Three authors, TPDS 18(6), pp. 789-803. | Title: runtime predictions versus user estimates. |
| reiss2012 | Crossref 10.1145/2391229.2391236 | Five authors, SoCC 2012, pp. 1-13. Crossref title is "Heterogeneity and dynamicity of clouds at scale"; the "Google trace analysis" subtitle is from my knowledge of the published title and was not re-fetched. | Title: heterogeneity of cloud workloads. |
| jain1984 | arXiv abs/cs/9809099 | Authors R. Jain, D. Chiu, W. Hawe; arXiv comment gives "DEC Research Report TR-301, September 1984". The arXiv copy was submitted in 1998. | Definition of the Jain fairness index. |
| blenderopendata | https://opendata.blender.org/download/ and the snapshot's `LICENSE.txt` / `README.txt` | Download page states CC0 for the archive; `LICENSE.txt` in the archive is the CC0 1.0 legal code (SHA-256 of that file is in `data/DATA_CARD.md`). | The dataset and its licence. |
| stuvel2023 | Crossref 10.1145/3588029.3599738 | One author, SIGGRAPH 2023 Labs, pp. 1-2 match. | Cited as an existing open-source render farm manager; record only, not read in full. |
| cho2014 | Crossref 10.1109/ca.2014.9 | Nine authors, 7th Int. Conf. Control and Automation, pp. 6-11 match. | Cited as an existing hybrid cluster and cloud render farm; record only. |
| cai2023 | Crossref 10.1109/fcce58525.2023.00010 | Four authors, FCCE 2023, pp. 12-16 match. | Cited as a deadline-sensitive cloud scheduling method for scene rendering; record only. |
| woodgaines2015 | Crossref 10.1145/2775280.2792538 | Two authors, SIGGRAPH 2015 Talks. | Cited as render-farm management by data mining; record only. |
| kay1988 | Crossref 10.1145/35043.35047 | Two authors, CACM 31(1), pp. 44-55. | Origin of fair-share scheduling. |
| jackson2001 | Crossref 10.1007/3-540-45540-X_6 | Three authors, JSSPP 2001, pp. 87-102. | Maui as a production batch scheduler; I did not read the paper beyond its record, so the fair-share and backfill statement rests on my background knowledge. |
| yoo2003 | Crossref 10.1007/10968987_3 | Three authors, JSSPP 2003, pp. 44-60. | Slurm is described by this paper. |
| slurmlicenses | https://slurm.schedmd.com/licenses.html, fetched 2026-12-23 | Page states licenses are shared cluster resources and jobs stay pending until licenses are available. | Licenses as countable resources in batch schedulers. |
| ccz | creativecommons.org legal code URL | Not re-fetched; the same legal text is in the archive's `LICENSE.txt`, which was read. | Licence text. |

## Not verified

- The Zaharia, Isard and Reiss subtitles are now confirmed from the Crossref `subtitle` field (`docs/crossref_lookup.json`).
- A license-aware render scheduling paper was not found in Crossref searches (queries on license-aware, license-constrained and floating-license scheduling); this is a search result, not proof that none exists.
- I cite Schroeder and Harchol-Balter and the Jain index paper for general statements only. The paper does not claim that its result reproduces theirs.
| wierman2011 | Crossref 10.1016/j.sorms.2010.07.002 | One author, Surveys in OR/MS 16(1), pp. 39-48 match (added in this revision). | Survey of fairness measures for single-server scheduling; cited for the framing that fairness depends on the policy's own target. Record only, not read in full. |
| bansal2001 | Crossref 10.1145/384268.378792 | Two authors, SIGMETRICS PER 29(1), pp. 279-290 match. | SRPT does not starve large jobs in the settings analyzed there; cited for comparison with my SJF tail. Record only. |
| malawski2015 | Crossref 10.1016/j.future.2015.01.004 | Four authors, FGCS 48, pp. 1-18 match. | Cost- and deadline-constrained provisioning for workflow ensembles. Record only. |
| rodriguez2014 | Crossref 10.1109/tcc.2014.2314655 | Two authors, IEEE TCC 2(2), pp. 222-235 match. | Deadline-based provisioning and scheduling for workflows on clouds. Record only. |
| cobham1954 | Crossref 10.1287/opre.2.1.70 | One author, 1954, pp. 70-76 match. | Mean waiting time formula for non-preemptive priority classes, used for the SJF analytic check. Formula re-derived in code and tested against simulation. |
| whitt1993 | Crossref 10.1111/j.1937-5956.1993.tb00094.x | One author, POM 2(2), pp. 114-161 match. | Approximations for multi-server queues; cited for the M/G/c approximation used as a rough check. Record only. |
| tirmazi2020 | Crossref 10.1145/3342195.3387517 | Eight authors, EuroSys 2020, pp. 1-14 match. | Public Borg 2019 trace study, as a source of real workload data that this study does not use. Record only. |
| harchol2013 | Crossref 10.1017/cbo9781139226424 | One author, Cambridge University Press, 2013. | Pollaczek-Khinchine formula and M/G/1 results used in the analytic check. |

## Re-check of subtitles, 2026-12-29

The four entries above whose subtitles were "from my knowledge, not re-fetched" were re-read from `https://api.crossref.org/works/<DOI>` on 2026-12-29. Crossref's `subtitle` field matches the bib title in each case: zaharia2010 "a simple technique for achieving locality and fairness in cluster scheduling", isard2009 "fair scheduling for distributed computing clusters", reiss2012 "Google trace analysis", schroeder2006 "How scheduling can help". The record-only caveat for stuvel2023, cho2014, cai2023, woodgaines2015 and jackson2001 still stands: their full texts were not read.
The two web references were re-fetched the same day: `https://creativecommons.org/publicdomain/zero/1.0/legalcode` returned HTTP 200 with the heading "CC0 1.0 Universal" (ccz), and `https://slurm.schedmd.com/licenses.html` returned HTTP 200 and still says jobs remain "pending until licenses become available" (slurmlicenses).

## Added 2026-12-30

| kiro | https://kiro.dev/, fetched 2026-12-30 | HTTP 200; page title "Kiro: Ship quality software"; the page describes Kiro agents that plan, build, review and verify engineering work. | The AI system named in the AI-use disclosure, cited because the IEEE Access submission guidelines (read 2026-12-30) ask for a citation to the AI system used. |
