"""Phase 3 -- conformal selective classification on the gold set.

- Calibrates Mondrian (class-conditional) split conformal on the val split.
- Verifies empirical per-class coverage on the held-out test split, and its
  stability across bootstrap resamples of the calibration set (seeds).
- Reports accept rate (coverage) and empirical error on accepted, separately.
- Produces ECE before/after probability calibration and a reliability diagram.
- Sweeps the target error alpha to draw the risk-coverage curve.

Writes reports/conformal.md and reports/*.png. Every number is from this run.

Usage:
  ORBIS_GOLD_DIR=/path/to/gold python scripts/run_conformal.py --data gold
  python scripts/run_conformal.py --data fixture
"""

from __future__ import annotations

import argparse
from pathlib import Path

import numpy as np
from sklearn.ensemble import RandomForestClassifier

from orbis import __version__
from orbis.conformal import (
    MondrianConformal,
    compute_ece,
    per_class_coverage,
    reliability_curve,
    selective_report,
)
from orbis.config import load_config
from orbis.eval import plot_reliability, plot_risk_coverage
from orbis.features import FeatureBuilder
from orbis.model import load_gold, train_rf


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--data", choices=["gold", "fixture"], default="gold")
    ap.add_argument("--seeds", type=int, default=200,
                    help="bootstrap resamples of the calibration set")
    args = ap.parse_args()

    cfg = load_config()
    paths = cfg.gold_paths() if args.data == "gold" else cfg.fixture_paths()
    for k, p in paths.items():
        if not Path(p).exists():
            raise SystemExit(
                f"Missing {k} split: {p}. Set ORBIS_GOLD_DIR or use --data fixture.")

    train_df = load_gold(paths["train"], cfg)
    val_df = load_gold(paths["val"], cfg)
    test_df = load_gold(paths["test"], cfg)

    print(f"orbis {__version__}  |  conformal on {args.data}  |  alpha={cfg.conformal_alpha}")
    print(f"train={len(train_df):,}  cal(val)={len(val_df):,}  test={len(test_df):,}")

    model = train_rf(train_df, cfg)
    classes = np.asarray(model.classes_)

    val_proba = model.predict_proba(val_df)
    test_proba = model.predict_proba(test_df)
    val_y = val_df[cfg.label_col].astype(str).str.strip().str.lower().values
    test_y = test_df[cfg.label_col].astype(str).str.strip().str.lower().values

    # ---- ECE before / after probability calibration ----
    fb = FeatureBuilder(cfg.name_col, cfg.country_col, cfg.top_n_countries)
    fb.fit(train_df)
    X_tr = fb.transform(train_df)
    y_tr = train_df[cfg.label_col].astype(str).str.strip().str.lower().values
    raw_rf = RandomForestClassifier(
        n_estimators=200, min_samples_leaf=2, class_weight="balanced",
        random_state=cfg.random_state, n_jobs=-1).fit(X_tr, y_tr)
    X_te = fb.transform(test_df)
    raw_proba = raw_rf.predict_proba(X_te)
    raw_classes = list(raw_rf.classes_)

    def _ece_of(proba, cls):
        cls = list(cls)
        argmax = proba.argmax(1)
        pred = np.array([cls[i] for i in argmax])
        return compute_ece(proba.max(1), (pred == test_y).astype(int))

    ece_before = _ece_of(raw_proba, raw_classes)
    ece_after = _ece_of(test_proba, classes)
    print(f"\nECE  before calibration: {ece_before:.4f}   after (isotonic): {ece_after:.4f}")

    # ---- Mondrian conformal at the configured alpha ----
    alpha = cfg.conformal_alpha
    mc = MondrianConformal.fit(val_proba, val_y, classes, alpha)
    sets = mc.predict_sets(test_proba)
    cov = per_class_coverage(sets, test_y, classes)
    labels, accepted, sizes = mc.predict_selective(test_proba)
    sel = selective_report(labels, accepted, test_y, classes)

    print(f"\nMondrian thresholds q_c (n_cal per class): ")
    for c in classes:
        print(f"  {c:<13} q={mc.thresholds_[c]:.4f}  n_cal={mc.n_cal_per_class_[c]}")

    print(f"\nTarget per-class coverage >= {1-alpha:.2f}")
    print(f"{'class':<13}{'coverage':>10}{'n_test':>9}")
    for c in classes:
        n_c = int(np.sum(test_y == c))
        print(f"{c:<13}{cov[c]:>10.3f}{n_c:>9}")

    print(f"\nSelective operating point (accept only singletons):")
    print(f"  accept rate (coverage): {sel['accept_rate']:.3f}")
    print(f"  error on accepted:      {sel['error_on_accepted']:.3f}")
    for c in classes:
        pc = sel['per_class'][c]
        print(f"  accepted as {c:<13} n={pc['n_accepted']:>4}  error={pc['error']}")

    # ---- coverage stability across bootstrap resamples of calibration ----
    rng = np.random.default_rng(cfg.random_state)
    boot_cov = {c: [] for c in classes}
    n_val = len(val_y)
    for _ in range(args.seeds):
        idx = rng.integers(0, n_val, n_val)
        mc_b = MondrianConformal.fit(val_proba[idx], val_y[idx], classes, alpha)
        sets_b = mc_b.predict_sets(test_proba)
        cov_b = per_class_coverage(sets_b, test_y, classes)
        for c in classes:
            boot_cov[c].append(cov_b[c])
    print(f"\nCoverage across {args.seeds} calibration resamples (mean +/- std):")
    for c in classes:
        arr = np.array(boot_cov[c])
        print(f"  {c:<13} {arr.mean():.3f} +/- {arr.std():.3f}  "
              f"[min {arr.min():.3f}, max {arr.max():.3f}]")

    # ---- risk-coverage sweep ----
    alphas = [0.01, 0.02, 0.05, 0.10, 0.15, 0.20, 0.30]
    rc_cov, rc_risk = [], []
    for a in alphas:
        mca = MondrianConformal.fit(val_proba, val_y, classes, a)
        la, acc, _ = mca.predict_selective(test_proba)
        sa = selective_report(la, acc, test_y, classes)
        rc_cov.append(sa["accept_rate"])
        rc_risk.append(sa["error_on_accepted"])
    print(f"\nRisk-coverage sweep:")
    print(f"{'alpha':>7}{'accept':>10}{'err_accept':>12}")
    for a, cv, rk in zip(alphas, rc_cov, rc_risk):
        print(f"{a:>7.2f}{cv:>10.3f}{rk:>12.3f}")

    # ---- plots ----
    cfg.reports_dir.mkdir(parents=True, exist_ok=True)
    argmax = test_proba.argmax(1)
    pred = np.array([classes[i] for i in argmax])
    centers, conf, acc, count = reliability_curve(
        test_proba.max(1), (pred == test_y).astype(int))
    rel_png = cfg.reports_dir / "reliability.png"
    rc_png = cfg.reports_dir / "risk_coverage.png"
    plot_reliability(centers, conf, acc, count, rel_png,
                     title=f"Reliability (test, ECE={ece_after:.3f})")
    plot_risk_coverage(alphas, rc_cov, rc_risk, rc_png)
    print(f"\nWrote {rel_png}\nWrote {rc_png}")

    # ---- report ----
    out = cfg.reports_dir / "conformal.md"
    with open(out, "w", encoding="utf-8") as f:
        f.write("# Conformal selective classification (Phase 3)\n\n")
        f.write(f"Generated by `scripts/run_conformal.py` on the **{args.data}** "
                f"split. orbis {__version__}. Target per-class error "
                f"alpha = {alpha} (coverage target {1-alpha:.2f}).\n\n")
        f.write(f"Split sizes: train {len(train_df):,}, calibration(val) "
                f"{len(val_df):,}, test {len(test_df):,}.\n\n")
        f.write("## Probability calibration (ECE)\n\n")
        f.write(f"- ECE before calibration (raw RF): **{ece_before:.4f}**\n")
        f.write(f"- ECE after isotonic calibration: **{ece_after:.4f}**\n\n")
        f.write("![reliability](reliability.png)\n\n")
        f.write("## Empirical per-class coverage on held-out test\n\n")
        f.write(f"Guarantee: for each class c, P(c in prediction set | true=c) "
                f">= {1-alpha:.2f}.\n\n")
        f.write("| class | empirical coverage | n_test | q_c | n_cal |\n")
        f.write("|---|---:|---:|---:|---:|\n")
        for c in classes:
            n_c = int(np.sum(test_y == c))
            f.write(f"| {c} | {cov[c]:.3f} | {n_c} | {mc.thresholds_[c]:.4f} | "
                    f"{mc.n_cal_per_class_[c]} |\n")
        f.write("\n## Coverage stability across "
                f"{args.seeds} calibration resamples\n\n")
        f.write("| class | mean | std | min | max |\n|---|---:|---:|---:|---:|\n")
        for c in classes:
            arr = np.array(boot_cov[c])
            f.write(f"| {c} | {arr.mean():.3f} | {arr.std():.3f} | "
                    f"{arr.min():.3f} | {arr.max():.3f} |\n")
        f.write("\n## Selective operating point (accept only singletons)\n\n")
        f.write(f"- Accept rate (coverage): **{sel['accept_rate']:.3f}**\n")
        f.write(f"- Empirical error on accepted: **{sel['error_on_accepted']:.3f}**\n\n")
        f.write("| accepted as | n | error on accepted |\n|---|---:|---:|\n")
        for c in classes:
            pc = sel['per_class'][c]
            f.write(f"| {c} | {pc['n_accepted']} | {pc['error']} |\n")
        f.write("\n## Risk-coverage curve\n\n")
        f.write("![risk-coverage](risk_coverage.png)\n\n")
        f.write("| alpha | accept rate | error on accepted |\n|---:|---:|---:|\n")
        for a, cv, rk in zip(alphas, rc_cov, rc_risk):
            f.write(f"| {a:.2f} | {cv:.3f} | {rk:.3f} |\n")
        f.write("\n## Exchangeability caveat\n\n")
        f.write("Split conformal assumes calibration and test data are "
                "exchangeable. Entity names drift by jurisdiction and over time, "
                "so coverage is **verified empirically above**, not asserted. "
                "Mondrian (class-conditional) conformal is used specifically so "
                "marginal coverage cannot mask a rare-class failure.\n")
    print(f"Wrote {out}")


if __name__ == "__main__":
    main()
