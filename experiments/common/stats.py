"""Statistics helpers used by every experiment. All numbers in the reports are computed here from raw observations."""
from __future__ import annotations

import math
from typing import Dict, Iterable, List, Sequence, Tuple

import numpy as np
from scipy import stats as sp


def summarize(values: Sequence[float], conf: float = 0.95) -> Dict[str, float]:
    """Mean, sample SD and a t-based confidence interval for the mean (n independent runs)."""
    x = np.asarray(list(values), dtype=float)
    n = len(x)
    if n == 0:
        return {"n": 0, "mean": float("nan"), "sd": float("nan"), "ci_low": float("nan"), "ci_high": float("nan")}
    mean = float(x.mean())
    if n < 2:
        return {"n": n, "mean": mean, "sd": float("nan"), "ci_low": float("nan"), "ci_high": float("nan")}
    sd = float(x.std(ddof=1))
    half = float(sp.t.ppf(0.5 + conf / 2, df=n - 1) * sd / math.sqrt(n))
    return {"n": n, "mean": mean, "sd": sd, "ci_low": mean - half, "ci_high": mean + half}


def paired_comparison(a: Sequence[float], b: Sequence[float], conf: float = 0.95) -> Dict[str, float]:
    """a - b over paired runs (same dataset seed). Paired t-test, Wilcoxon signed-rank, Cohen's d_z, CI of the difference."""
    a, b = np.asarray(list(a), float), np.asarray(list(b), float)
    d = a - b
    n = len(d)
    out = {"n": n, "mean_diff": float(d.mean()), "sd_diff": float(d.std(ddof=1)) if n > 1 else float("nan")}
    if n < 2 or np.allclose(d, d[0]) and d[0] == 0:
        out.update(t=float("nan"), p_t=1.0 if n >= 2 else float("nan"), p_wilcoxon=1.0, d_z=0.0,
                   ci_low=float(d.mean()), ci_high=float(d.mean()))
        return out
    sd = d.std(ddof=1)
    if sd == 0:   # perfectly constant non-zero difference
        out.update(t=float("inf"), p_t=0.0, p_wilcoxon=0.0, d_z=float("inf"), ci_low=float(d.mean()), ci_high=float(d.mean()))
        return out
    t, p = sp.ttest_rel(a, b)
    half = sp.t.ppf(0.5 + conf / 2, df=n - 1) * sd / math.sqrt(n)
    try:
        pw = float(sp.wilcoxon(a, b, zero_method="wilcox", method="auto").pvalue)
    except ValueError:
        pw = 1.0
    out.update(t=float(t), p_t=float(p), p_wilcoxon=pw, d_z=float(d.mean() / sd),
               ci_low=float(d.mean() - half), ci_high=float(d.mean() + half))
    return out


def holm(pvalues: Sequence[float]) -> List[float]:
    """Holm-Bonferroni adjusted p-values (family-wise error control)."""
    m = len(pvalues)
    order = sorted(range(m), key=lambda i: pvalues[i])
    adj = [0.0] * m
    running = 0.0
    for rank, i in enumerate(order):
        running = max(running, (m - rank) * pvalues[i])
        adj[i] = min(1.0, running)
    return adj


def wilson(k: int, n: int, conf: float = 0.95) -> Tuple[float, float]:
    """Wilson score interval for a binomial proportion k/n."""
    if n == 0:
        return (float("nan"), float("nan"))
    z = sp.norm.ppf(0.5 + conf / 2)
    p = k / n
    denom = 1 + z * z / n
    centre = (p + z * z / (2 * n)) / denom
    half = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / denom
    return (max(0.0, centre - half), min(1.0, centre + half))


def bootstrap_ci(values: Sequence[float], stat=np.mean, n_boot: int = 10000, conf: float = 0.95, seed: int = 0) -> Tuple[float, float]:
    rng = np.random.default_rng(seed)
    x = np.asarray(list(values), float)
    idx = rng.integers(0, len(x), size=(n_boot, len(x)))
    boots = np.apply_along_axis(stat, 1, x[idx])
    lo, hi = np.percentile(boots, [(1 - conf) / 2 * 100, (1 + conf / 2) * 100 - 100 + 0])
    return float(lo), float(hi)


def percentile(values: Sequence[float], q: float) -> float:
    return float(np.percentile(np.asarray(list(values), float), q))


def fmt(x: float, nd: int = 3) -> str:
    return "n/a" if x is None or (isinstance(x, float) and math.isnan(x)) else f"{x:.{nd}f}"


def fmt_p(p: float) -> str:
    if p is None or math.isnan(p):
        return "n/a"
    return "<0.0001" if p < 1e-4 else f"{p:.4f}"
