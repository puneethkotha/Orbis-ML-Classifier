"""Coverage tests for the Mondrian conformal layer.

Verifies the per-class guarantee empirically on synthetic, exchangeable data:
for each class c, P(c in C(X) | Y=c) >= 1 - alpha within sampling error.
"""

import numpy as np

from orbis.conformal import (
    MondrianConformal,
    compute_ece,
    per_class_coverage,
    reliability_curve,
)


def _make_synthetic(n, classes, concentration, rng):
    """Draw labels uniformly and probabilities from a Dirichlet centered on the
    true class, giving a moderately (im)perfectly calibrated classifier."""
    K = len(classes)
    labels = rng.choice(classes, size=n)
    proba = np.zeros((n, K))
    idx = {c: i for i, c in enumerate(classes)}
    for i in range(n):
        alpha_vec = np.ones(K)
        alpha_vec[idx[labels[i]]] = concentration
        proba[i] = rng.dirichlet(alpha_vec)
    return proba, labels


def test_per_class_coverage_holds():
    classes = np.array(["a", "b", "c"])
    rng = np.random.default_rng(0)
    cal_proba, cal_labels = _make_synthetic(4000, classes, 6.0, rng)
    test_proba, test_labels = _make_synthetic(4000, classes, 6.0, rng)

    alpha = 0.1
    mc = MondrianConformal.fit(cal_proba, cal_labels, classes, alpha)
    sets = mc.predict_sets(test_proba)
    cov = per_class_coverage(sets, test_labels, classes)

    for c in classes:
        # allow a small finite-sample slack below the 1-alpha target
        assert cov[c] >= (1 - alpha) - 0.03, f"class {c} coverage {cov[c]:.3f} too low"


def test_coverage_tightens_with_smaller_alpha():
    classes = np.array(["a", "b", "c"])
    rng = np.random.default_rng(1)
    cal_proba, cal_labels = _make_synthetic(4000, classes, 6.0, rng)
    test_proba, test_labels = _make_synthetic(4000, classes, 6.0, rng)

    cov_strict = per_class_coverage(
        MondrianConformal.fit(cal_proba, cal_labels, classes, 0.02)
        .predict_sets(test_proba), test_labels, classes)
    cov_loose = per_class_coverage(
        MondrianConformal.fit(cal_proba, cal_labels, classes, 0.20)
        .predict_sets(test_proba), test_labels, classes)
    # smaller alpha -> higher (or equal) coverage
    for c in classes:
        assert cov_strict[c] + 1e-9 >= cov_loose[c] - 0.05


def test_singleton_acceptance():
    classes = np.array(["a", "b", "c"])
    rng = np.random.default_rng(2)
    cal_proba, cal_labels = _make_synthetic(3000, classes, 8.0, rng)
    test_proba, test_labels = _make_synthetic(1000, classes, 8.0, rng)

    mc = MondrianConformal.fit(cal_proba, cal_labels, classes, 0.1)
    labels, accepted, sizes = mc.predict_selective(test_proba)
    # accepted rows are exactly the singleton sets
    assert np.all((sizes == 1) == accepted)
    # accepted labels are valid classes; abstains marked
    assert set(labels[accepted]).issubset(set(classes.tolist()))
    assert np.all(labels[~accepted] == "abstain")


def test_ece_and_reliability_run():
    rng = np.random.default_rng(3)
    max_proba = rng.uniform(0.5, 1.0, 500)
    correct = (rng.uniform(0, 1, 500) < max_proba).astype(int)
    ece = compute_ece(max_proba, correct, n_bins=10)
    assert 0.0 <= ece <= 1.0
    centers, conf, acc, count = reliability_curve(max_proba, correct, n_bins=10)
    assert len(centers) == 10
    assert count.sum() == 500
