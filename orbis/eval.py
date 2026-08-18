"""Evaluation harness (Phase 2): per-class metrics with bootstrap CIs, confusion
matrix, and plots. Every published number comes from a real run over the gold set.
"""

from __future__ import annotations

import numpy as np
import pandas as pd
from sklearn.metrics import confusion_matrix, precision_recall_fscore_support

from .config import Config
from .model import TrainedModel
from .rules import classify_rule


def run_cascade(df: pd.DataFrame, model: TrainedModel, cfg: Config):
    """Run rules -> RF argmax over every row (forced choice, no abstain).

    Returns:
      preds        : (n,) combined predictions (rule label where a rule fired,
                     else RF argmax)
      provenance   : (n,) 'rule_exact' | 'rule_heuristic' | 'ml'
      rf_proba     : (n, K) RF calibrated probabilities for every row
      rule_mask    : (n,) bool, True where a rule fired
    """
    names = df[cfg.name_col].astype(str).tolist()
    rule_labels = np.empty(len(df), dtype=object)
    provenance = np.empty(len(df), dtype=object)
    rule_mask = np.zeros(len(df), dtype=bool)
    for i, nm in enumerate(names):
        cat, _score, prov = classify_rule(nm)
        if cat:
            rule_labels[i] = cat
            provenance[i] = prov
            rule_mask[i] = True
        else:
            rule_labels[i] = None
            provenance[i] = "ml"

    rf_proba = model.predict_proba(df)
    classes = model.classes_
    rf_argmax = np.array([classes[i] for i in rf_proba.argmax(axis=1)])

    preds = np.where(rule_mask, rule_labels, rf_argmax)
    return preds, provenance, rf_proba, rule_mask


def per_class_metrics_with_ci(y_true: np.ndarray, y_pred: np.ndarray,
                              classes, n_boot: int = 2000, seed: int = 42):
    """Per-class precision/recall/F1 with bootstrap 95% CIs.

    Bootstrap resamples rows with replacement n_boot times and reports the
    2.5 / 97.5 percentiles alongside the point estimate.
    """
    classes = list(classes)
    y_true = np.asarray(y_true)
    y_pred = np.asarray(y_pred)

    def _metrics(yt, yp):
        p, r, f, _ = precision_recall_fscore_support(
            yt, yp, labels=classes, average=None, zero_division=0
        )
        return p, r, f

    p0, r0, f0 = _metrics(y_true, y_pred)

    rng = np.random.default_rng(seed)
    n = len(y_true)
    boot_p = np.zeros((n_boot, len(classes)))
    boot_r = np.zeros((n_boot, len(classes)))
    boot_f = np.zeros((n_boot, len(classes)))
    for b in range(n_boot):
        idx = rng.integers(0, n, n)
        bp, br, bf = _metrics(y_true[idx], y_pred[idx])
        boot_p[b], boot_r[b], boot_f[b] = bp, br, bf

    out = {}
    for i, c in enumerate(classes):
        out[c] = {
            "precision": (float(p0[i]), float(np.percentile(boot_p[:, i], 2.5)),
                          float(np.percentile(boot_p[:, i], 97.5))),
            "recall": (float(r0[i]), float(np.percentile(boot_r[:, i], 2.5)),
                       float(np.percentile(boot_r[:, i], 97.5))),
            "f1": (float(f0[i]), float(np.percentile(boot_f[:, i], 2.5)),
                   float(np.percentile(boot_f[:, i], 97.5))),
            "support": int(np.sum(y_true == c)),
        }
    # macro
    out["macro"] = {
        "precision": (float(np.mean(p0)), float(np.percentile(boot_p.mean(1), 2.5)),
                      float(np.percentile(boot_p.mean(1), 97.5))),
        "recall": (float(np.mean(r0)), float(np.percentile(boot_r.mean(1), 2.5)),
                   float(np.percentile(boot_r.mean(1), 97.5))),
        "f1": (float(np.mean(f0)), float(np.percentile(boot_f.mean(1), 2.5)),
               float(np.percentile(boot_f.mean(1), 97.5))),
        "support": int(len(y_true)),
    }
    return out


def confusion(y_true, y_pred, classes) -> pd.DataFrame:
    classes = list(classes)
    cm = confusion_matrix(y_true, y_pred, labels=classes)
    return pd.DataFrame(cm, index=[f"true_{c}" for c in classes],
                        columns=[f"pred_{c}" for c in classes])


def fmt_ci(triple) -> str:
    v, lo, hi = triple
    return f"{v:.3f} [{lo:.3f}, {hi:.3f}]"


def plot_reliability(centers, conf, acc, count, path, title="Reliability diagram"):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    fig, ax = plt.subplots(figsize=(4.5, 4.5))
    ax.plot([0, 1], [0, 1], linestyle="--", color="#999", label="perfect")
    valid = count > 0
    ax.plot(conf[valid], acc[valid], marker="o", color="#2f6f4f", label="model")
    ax.set_xlabel("mean predicted confidence")
    ax.set_ylabel("empirical accuracy")
    ax.set_title(title)
    ax.set_xlim(0, 1)
    ax.set_ylim(0, 1)
    ax.legend(loc="upper left", fontsize=8)
    fig.tight_layout()
    fig.savefig(path, dpi=130)
    plt.close(fig)


def plot_risk_coverage(alphas, coverages, risks, path):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    fig, ax = plt.subplots(figsize=(5, 4))
    ax.plot(coverages, risks, marker="o", color="#2f6f4f")
    for a, cov, rk in zip(alphas, coverages, risks):
        ax.annotate(f"a={a:.2f}", (cov, rk), fontsize=7,
                    textcoords="offset points", xytext=(4, 4))
    ax.set_xlabel("coverage (accept rate)")
    ax.set_ylabel("empirical error on accepted")
    ax.set_title("Risk-coverage curve")
    fig.tight_layout()
    fig.savefig(path, dpi=130)
    plt.close(fig)
