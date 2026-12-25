"""Closed-form queueing results used as a sanity check on the simulator (homogeneous fleet, no failures)."""
import math

import numpy as np


def mg1_fifo_wq(lam, s):
    """Pollaczek-Khinchine mean queueing delay of an M/G/1 FIFO queue with service sample s."""
    s = np.asarray(s, float)
    rho = lam * s.mean()
    return lam * (s ** 2).mean() / (2.0 * (1.0 - rho))


def mg1_sjf_wq(lam, s):
    """Mean queueing delay of non-preemptive shortest-job-first M/G/1 with exact sizes (Cobham priority
    formula with one class per job size, averaged over the sample)."""
    s = np.sort(np.asarray(s, float))
    w0 = lam * (s ** 2).mean() / 2.0
    cum = np.cumsum(s) * lam / len(s)
    prev = cum - s * lam / len(s)
    return float(np.mean(w0 / ((1.0 - prev) * (1.0 - cum))))


def erlang_c(c, a):
    """Probability of waiting in M/M/c with offered load a = lambda/mu < c."""
    top = a ** c / math.factorial(c) * c / (c - a)
    return top / (sum(a ** k / math.factorial(k) for k in range(c)) + top)


def mgc_fifo_wq_approx(lam, s, c):
    """Allen-Cunneen approximation of the mean queueing delay of an M/G/c FIFO queue."""
    s = np.asarray(s, float)
    es = s.mean()
    cv2 = s.var() / es ** 2
    a = lam * es
    return erlang_c(c, a) * es / (c - a) * (1.0 + cv2) / 2.0
