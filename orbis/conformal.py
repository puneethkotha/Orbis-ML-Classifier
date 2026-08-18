"""Conformal selective classification (Phase 3).

Replaces the hand-picked 0.72 abstain threshold with split-conformal calibration
that emits a prediction SET per record and accepts only singletons.

We use Mondrian (class-conditional) conformal so the coverage guarantee holds
PER CLASS, not just marginally -- marginal coverage can hide rare-class failure,
and the rare classes (family_firm, government) are exactly the ones this project
must not silently mislabel.

Guarantee (finite-sample, distribution-free under exchangeability):
    for every class c,  P( c in C(X) | Y = c )  >=  1 - alpha
where C(X) is the emitted prediction set and alpha is the target error rate.

The nonconformity score is s(x, c) = 1 - p_hat(x)[c], the calibrated model's
shortfall on class c. Class c enters the set iff s(x, c) <= q_c, where q_c is the
conformal quantile calibrated on held-out points whose TRUE label is c.

Exchangeability caveat: split conformal assumes calibration and test data are
exchangeable. Entity names drift by jurisdiction and over time, so we do not
assert coverage -- we verify it empirically on the held-out gold set (see
eval.py / reports).
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np


@dataclass
class MondrianConformal:
    classes_: np.ndarray          # class order matching proba columns
    alpha: float
    thresholds_: dict             # class -> conformal quantile q_c
    n_cal_per_class_: dict        # class -> calibration count (for honesty)

    @classmethod
    def fit(cls, cal_proba: np.ndarray, cal_labels: np.ndarray,
            classes: np.ndarray, alpha: float) -> "MondrianConformal":
        """Calibrate a per-class threshold on the calibration split.

        cal_proba : (n_cal, K) calibrated probabilities in `classes` order
        cal_labels: (n_cal,) true labels (strings matching `classes`)
        """
        classes = np.asarray(classes)
        col = {c: i for i, c in enumerate(classes)}
        thresholds: dict = {}
        n_per: dict = {}
        for c in classes:
            idx = np.where(cal_labels == c)[0]
            n_c = len(idx)
            n_per[c] = int(n_c)
            if n_c == 0:
                # No calibration data for this class: cannot guarantee -> never
                # emit it alone (threshold -inf means it never satisfies s<=q).
                thresholds[c] = -np.inf
                continue
            scores = 1.0 - cal_proba[idx, col[c]]  # nonconformity of true class
            # finite-sample conformal quantile with the (n+1) correction
            k = int(np.ceil((n_c + 1) * (1.0 - alpha)))
            if k > n_c:
                # not enough calibration points to certify at this alpha -> be
                # conservative and always keep the class in the set (q = +inf).
                thresholds[c] = np.inf
            else:
                thresholds[c] = float(np.sort(scores)[k - 1])
        return cls(classes, alpha, thresholds, n_per)

    def predict_sets(self, proba: np.ndarray) -> list[set]:
        """Return a prediction set (of class labels) for each row of proba."""
        col = {c: i for i, c in enumerate(self.classes_)}
        sets = []
        for row in proba:
            s = {c for c in self.classes_
                 if (1.0 - row[col[c]]) <= self.thresholds_[c]}
            sets.append(s)
        return sets

    def predict_selective(self, proba: np.ndarray):
        """Accept only singleton sets.

        Returns (labels, accepted_mask, set_sizes) where labels[i] is the single
        class for accepted rows and "abstain" otherwise.
        """
        sets = self.predict_sets(proba)
        labels = np.empty(len(sets), dtype=object)
        accepted = np.zeros(len(sets), dtype=bool)
        sizes = np.zeros(len(sets), dtype=int)
        for i, s in enumerate(sets):
            sizes[i] = len(s)
            if len(s) == 1:
                labels[i] = next(iter(s))
                accepted[i] = True
            else:
                labels[i] = "abstain"
        return labels, accepted, sizes


def per_class_coverage(sets: list[set], y_true: np.ndarray,
                       classes: np.ndarray) -> dict:
    """Empirical P(c in C(X) | Y=c) for each class c."""
    cov = {}
    for c in classes:
        idx = np.where(y_true == c)[0]
        if len(idx) == 0:
            cov[c] = float("nan")
        else:
            cov[c] = float(np.mean([c in sets[i] for i in idx]))
    return cov


def selective_report(labels: np.ndarray, accepted: np.ndarray,
                     y_true: np.ndarray, classes: np.ndarray) -> dict:
    """Accept rate and empirical error ON ACCEPTED (singleton) records.

    Reports overall accept rate and, per predicted class, the error rate among
    accepted records the model actually labeled that class. This is the practical
    selective-classification view; the formal guarantee is per-class coverage.
    """
    n = len(labels)
    accept_rate = float(np.mean(accepted))
    acc_idx = np.where(accepted)[0]
    overall_err = (
        float(np.mean(labels[acc_idx] != y_true[acc_idx])) if len(acc_idx) else float("nan")
    )
    per_class = {}
    for c in classes:
        pred_c = acc_idx[labels[acc_idx] == c]
        if len(pred_c) == 0:
            per_class[c] = {"n_accepted": 0, "error": float("nan")}
        else:
            per_class[c] = {
                "n_accepted": int(len(pred_c)),
                "error": float(np.mean(y_true[pred_c] != c)),
            }
    return {
        "n": n,
        "accept_rate": accept_rate,
        "error_on_accepted": overall_err,
        "per_class": per_class,
    }


def compute_ece(max_proba: np.ndarray, correct: np.ndarray,
                n_bins: int = 10) -> float:
    """Expected Calibration Error over `n_bins` equal-width confidence bins."""
    bins = np.linspace(0.0, 1.0, n_bins + 1)
    ece = 0.0
    n = len(max_proba)
    for i in range(n_bins):
        lo, hi = bins[i], bins[i + 1]
        mask = (max_proba > lo) & (max_proba <= hi) if i > 0 else (max_proba >= lo) & (max_proba <= hi)
        if mask.sum() == 0:
            continue
        conf = float(np.mean(max_proba[mask]))
        acc = float(np.mean(correct[mask]))
        ece += (mask.sum() / n) * abs(acc - conf)
    return float(ece)


def reliability_curve(max_proba: np.ndarray, correct: np.ndarray,
                      n_bins: int = 10):
    """Return (bin_centers, bin_confidence, bin_accuracy, bin_count)."""
    bins = np.linspace(0.0, 1.0, n_bins + 1)
    centers, conf, acc, count = [], [], [], []
    for i in range(n_bins):
        lo, hi = bins[i], bins[i + 1]
        mask = (max_proba > lo) & (max_proba <= hi) if i > 0 else (max_proba >= lo) & (max_proba <= hi)
        centers.append((lo + hi) / 2)
        count.append(int(mask.sum()))
        if mask.sum() == 0:
            conf.append(float("nan"))
            acc.append(float("nan"))
        else:
            conf.append(float(np.mean(max_proba[mask])))
            acc.append(float(np.mean(correct[mask])))
    return np.array(centers), np.array(conf), np.array(acc), np.array(count)


def crepes_crosscheck(cal_proba, cal_labels, test_proba, classes, alpha):
    """Optional independent cross-check of per-class coverage using crepes.

    Returns None if crepes is not installed. Uses class-conditional (Mondrian)
    conformal classification via crepes.WrapClassifier is not applicable here
    (we already have probabilities), so we drive crepes.ConformalClassifier
    directly with hinge nonconformity and Mondrian bins = the true class.
    """
    try:
        from crepes import ConformalClassifier
    except Exception:
        return None
    classes = np.asarray(classes)
    class_to_int = {c: i for i, c in enumerate(classes)}
    cal_int = np.array([class_to_int[c] for c in cal_labels])
    cc = ConformalClassifier(mondrian=True)
    # hinge nonconformity = 1 - p[true]; crepes computes this from proba + labels
    cc.fit(cal_proba, cal_int, bins=cal_int)
    # p-values per class for the test set, binned by candidate class
    # Build sets at significance alpha for each candidate label.
    sets = []
    for row in test_proba:
        s = set()
        for c in classes:
            ci = class_to_int[c]
            p = cc.predict_p(row.reshape(1, -1), bins=np.array([ci]))
            if p[0, ci] > alpha:
                s.add(c)
        sets.append(s)
    return sets
