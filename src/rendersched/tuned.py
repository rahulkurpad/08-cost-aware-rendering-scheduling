"""Names of tuned policies and how they map to a scheduler and its parameters.

A tuned name ends in -T. Its parameters come from results/v3/frozen_v3.json, written by
scripts/tune_v3.py on tuning seeds only; RDB's own parameters come from results/tuning/frozen.json.
"""
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
TUNED = {"RDB-SG-T": "RDB-SG", "RDB-SG-Cal-T": "RDB-SG", "EDF-COST-T": "EDF-COST", "COST-T": "COST",
         "MATCH-T": "MATCH"}
SCHED = {"RDB-SG-T": "RDB-SG", "RDB-SG-Cal-T": "RDB-SG-Cal", "EDF-COST-T": "EDF-COST", "COST-T": "COST",
         "MATCH-T": "MATCH"}


def rdb_frozen(path=ROOT / "results" / "tuning" / "frozen.json"):
    f = json.load(open(path))
    return dict(f["params"], rdb_budget_ratio=f["budget_ratio"])


def v3_frozen(path=ROOT / "results" / "v3" / "frozen_v3.json"):
    return json.load(open(path))["params"]


def resolve(name, cfg, frozen=None):
    """Return (scheduler name, config) for a policy name, applying tuned parameters for -T names."""
    if name not in TUNED:
        return name, cfg
    frozen = v3_frozen() if frozen is None else frozen
    return SCHED[name], cfg.with_(**frozen[TUNED[name]])
