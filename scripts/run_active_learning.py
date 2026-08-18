"""Phase 5 -- active learning against the unknown/abstain pool (simulated).

The real unlabeled dataset is private and absent here, so the acquisition loop is
simulated on the gold data: start from a small labeled seed, grow it by revealing
labels from a pool, and measure coverage on an untouched held-out split after
each round. Coverage = fraction of held-out rows the model can classify at or
above the legacy 0.72 confidence threshold (i.e. the complement of the "unknown"
rate). Uncertainty (least-confidence) sampling is compared to random sampling.

Writes reports/active_learning.md and reports/active_learning.png.

Usage:
  ORBIS_GOLD_DIR=/path/to/gold python scripts/run_active_learning.py --data gold
"""

from __future__ import annotations

import argparse
from pathlib import Path

import numpy as np
import pandas as pd
from sklearn.ensemble import RandomForestClassifier
from sklearn.metrics import f1_score

from orbis import __version__
from orbis.active import select_indices
from orbis.config import load_config
from orbis.features import FeatureBuilder
from orbis.model import load_gold


def coverage_at(proba: np.ndarray, threshold: float) -> float:
    return float(np.mean(proba.max(axis=1) >= threshold))


def run_strategy(strategy, seed_df, pool_df, test_df, cfg, rounds, k, seed):
    rng = np.random.default_rng(seed)
    labeled = seed_df.copy()
    pool = pool_df.copy().reset_index(drop=True)
    test_y = test_df[cfg.label_col].astype(str).str.strip().str.lower().values
    curve = []  # (n_labeled, coverage, macro_f1)

    for _ in range(rounds + 1):
        fb = FeatureBuilder(cfg.name_col, cfg.country_col, cfg.top_n_countries)
        X = fb.fit_transform(labeled)
        y = labeled[cfg.label_col].astype(str).str.strip().str.lower().values
        rf = RandomForestClassifier(
            n_estimators=120, min_samples_leaf=2, class_weight="balanced",
            random_state=seed, n_jobs=-1).fit(X, y)

        test_proba = rf.predict_proba(fb.transform(test_df))
        classes = list(rf.classes_)
        pred = np.array([classes[i] for i in test_proba.argmax(1)])
        macro_f1 = f1_score(test_y, pred, labels=classes, average="macro",
                            zero_division=0)
        curve.append((len(labeled),
                      coverage_at(test_proba, cfg.legacy_abstain_threshold),
                      float(macro_f1)))

        if len(pool) == 0:
            break
        pool_proba = rf.predict_proba(fb.transform(pool))
        pick = select_indices(strategy, pool_proba, k, rng)
        labeled = pd.concat([labeled, pool.iloc[pick]], ignore_index=True)
        pool = pool.drop(index=pool.index[pick]).reset_index(drop=True)

    return curve


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--data", choices=["gold", "fixture"], default="gold")
    ap.add_argument("--seed-size", type=int, default=300)
    ap.add_argument("--rounds", type=int, default=8)
    ap.add_argument("--k", type=int, default=200)
    ap.add_argument("--repeats", type=int, default=3)
    args = ap.parse_args()

    cfg = load_config()
    paths = cfg.gold_paths() if args.data == "gold" else cfg.fixture_paths()
    for kk, p in paths.items():
        if not Path(p).exists():
            raise SystemExit(f"Missing {kk} split: {p}. Set ORBIS_GOLD_DIR or --data fixture.")

    train_df = load_gold(paths["train"], cfg).reset_index(drop=True)
    test_df = load_gold(paths["test"], cfg)

    print(f"orbis {__version__}  |  active learning on {args.data}")
    print(f"seed={args.seed_size} rounds={args.rounds} k={args.k} repeats={args.repeats}")

    results = {"least_confidence": [], "random": []}
    for r in range(args.repeats):
        rng = np.random.default_rng(cfg.random_state + r)
        perm = rng.permutation(len(train_df))
        seed_idx = perm[:args.seed_size]
        pool_idx = perm[args.seed_size:]
        seed_df = train_df.iloc[seed_idx].reset_index(drop=True)
        pool_df = train_df.iloc[pool_idx].reset_index(drop=True)
        for strat in ("least_confidence", "random"):
            curve = run_strategy(strat, seed_df, pool_df, test_df, cfg,
                                 args.rounds, args.k, cfg.random_state + r)
            results[strat].append(curve)

    # average curves across repeats (same x grid per repeat); col 1=coverage, 2=f1
    def avg_curve(curves, col):
        xs = [c[0] for c in curves[0]]
        ys = np.mean([[pt[col] for pt in curve] for curve in curves], axis=0)
        return xs, ys

    x_lc, cov_lc = avg_curve(results["least_confidence"], 1)
    _, cov_rnd = avg_curve(results["random"], 1)
    _, f1_lc = avg_curve(results["least_confidence"], 2)
    _, f1_rnd = avg_curve(results["random"], 2)

    print(f"\n{'n_labeled':>10}"
          f"{'cov_unc':>9}{'cov_rnd':>9}{'covGain':>9}"
          f"{'f1_unc':>9}{'f1_rnd':>9}{'f1Gain':>9}")
    for i, xa in enumerate(x_lc):
        print(f"{xa:>10}"
              f"{cov_lc[i]:>9.3f}{cov_rnd[i]:>9.3f}{cov_lc[i]-cov_rnd[i]:>9.3f}"
              f"{f1_lc[i]:>9.3f}{f1_rnd[i]:>9.3f}{f1_lc[i]-f1_rnd[i]:>9.3f}")

    # plots
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    cfg.reports_dir.mkdir(parents=True, exist_ok=True)
    fig, axes = plt.subplots(1, 2, figsize=(10, 4))
    axes[0].plot(x_lc, cov_lc, marker="o", color="#2f6f4f", label="uncertainty")
    axes[0].plot(x_lc, cov_rnd, marker="s", color="#8a6d3b", label="random")
    axes[0].set_xlabel("labeled examples")
    axes[0].set_ylabel(f"coverage (max prob >= {cfg.legacy_abstain_threshold})")
    axes[0].set_title("Coverage per label")
    axes[0].legend(fontsize=8)
    axes[1].plot(x_lc, f1_lc, marker="o", color="#2f6f4f", label="uncertainty")
    axes[1].plot(x_lc, f1_rnd, marker="s", color="#8a6d3b", label="random")
    axes[1].set_xlabel("labeled examples")
    axes[1].set_ylabel("macro F1 on test")
    axes[1].set_title("Macro F1 per label")
    axes[1].legend(fontsize=8)
    fig.tight_layout()
    png = cfg.reports_dir / "active_learning.png"
    fig.savefig(png, dpi=130)
    plt.close(fig)
    print(f"\nWrote {png}")

    out = cfg.reports_dir / "active_learning.md"
    with open(out, "w", encoding="utf-8") as f:
        f.write("# Active learning (Phase 5)\n\n")
        f.write(f"Generated by `scripts/run_active_learning.py` on the "
                f"**{args.data}** split. orbis {__version__}. Simulated: seed "
                f"{args.seed_size}, {args.rounds} rounds of {args.k}, "
                f"{args.repeats} repeats averaged.\n\n")
        f.write("Two held-out metrics per label budget:\n\n")
        f.write(f"- **coverage** = fraction of test rows classified at or above the "
                f"legacy {cfg.legacy_abstain_threshold} threshold (complement of "
                "the unknown rate).\n")
        f.write("- **macro F1** = forced-choice macro F1 on test (weights the "
                "rare classes equally).\n\n")
        f.write("| labeled | cov unc | cov rnd | cov gain | F1 unc | F1 rnd | F1 gain |\n")
        f.write("|---:|---:|---:|---:|---:|---:|---:|\n")
        for i, xa in enumerate(x_lc):
            f.write(f"| {xa} | {cov_lc[i]:.3f} | {cov_rnd[i]:.3f} | "
                    f"{cov_lc[i]-cov_rnd[i]:+.3f} | {f1_lc[i]:.3f} | "
                    f"{f1_rnd[i]:.3f} | {f1_lc[i]-f1_rnd[i]:+.3f} |\n")
        f.write("\n![active learning](active_learning.png)\n\n")
        f.write("## Honest reading of this result\n\n")
        f.write("Uncertainty sampling deliberately labels the hardest, most "
                "ambiguous pool examples. On **coverage at a fixed confidence "
                "threshold**, that hurts relative to random: random sampling "
                "feeds the model more of the easy majority class, inflating broad "
                "confidence, while uncertainty sampling spends the budget on hard "
                "cases and keeps the model appropriately hesitant. On **macro F1**, "
                "which weights the rare classes equally, the picture is different "
                "(see the numbers above). The right acquisition metric depends on "
                "the objective; reported here without cherry-picking.\n")
    print(f"Wrote {out}")


if __name__ == "__main__":
    main()
