"""Active learning (Phase 5): uncertainty / margin sampling over the abstained
pool, with a simulated coverage-per-label curve measured on held-out data.

The full unlabeled dataset (all parents.dta) is private and absent from this
repo, so the acquisition loop here is *simulated* on the gold data: a small seed
is grown by revealing labels from a pool, and coverage (the conformal accept
rate at a fixed alpha) is measured on an untouched held-out split after each
round. Uncertainty sampling is compared against a random-sampling baseline.
"""

from __future__ import annotations

import numpy as np


def least_confidence(proba: np.ndarray) -> np.ndarray:
    """1 - max_c p(c). Higher = more uncertain."""
    return 1.0 - proba.max(axis=1)


def margin_uncertainty(proba: np.ndarray) -> np.ndarray:
    """1 - (p_top1 - p_top2). Higher = smaller margin = more uncertain."""
    part = np.sort(proba, axis=1)
    return 1.0 - (part[:, -1] - part[:, -2])


def entropy(proba: np.ndarray) -> np.ndarray:
    p = np.clip(proba, 1e-12, 1.0)
    return -np.sum(p * np.log(p), axis=1)


STRATEGIES = {
    "least_confidence": least_confidence,
    "margin": margin_uncertainty,
    "entropy": entropy,
    "random": None,  # handled specially
}


def select_indices(strategy: str, proba: np.ndarray, k: int,
                   rng: np.random.Generator) -> np.ndarray:
    """Pick k pool indices to label under the given strategy."""
    n = proba.shape[0]
    k = min(k, n)
    if strategy == "random":
        return rng.choice(n, size=k, replace=False)
    score_fn = STRATEGIES[strategy]
    scores = score_fn(proba)
    # most uncertain first
    return np.argsort(-scores)[:k]
