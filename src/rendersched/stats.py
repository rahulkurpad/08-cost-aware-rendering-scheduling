import numpy as np


def boot_ci(x, n_boot=5000, alpha=0.05, seed=0, stat=np.mean):
    """Percentile bootstrap CI over independent replicates (seeds)."""
    x = np.asarray(x, float)
    if len(x) < 2:
        v = float(stat(x)) if len(x) else float("nan")
        return v, v, v
    rng = np.random.default_rng(seed)
    idx = rng.integers(0, len(x), size=(n_boot, len(x)))
    s = np.apply_along_axis(stat, 1, x[idx]) if stat is not np.mean else x[idx].mean(axis=1)
    return float(stat(x)), float(np.quantile(s, alpha / 2)), float(np.quantile(s, 1 - alpha / 2))


def paired_diff_ci(a, b, **kw):
    """CI for mean(a - b) over paired replicates."""
    return boot_ci(np.asarray(a, float) - np.asarray(b, float), **kw)
