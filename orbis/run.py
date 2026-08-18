"""Pipeline entry point: rules -> calibrated ML -> conformal selective layer.

Runs the full cascade and prints the accounting checksum
    rule + ml + unknown == total   (exactly)

Data sources:
  --data fixture   run on the shipped synthetic fixture (default; needs no
                   private data, used by CI as a smoke test)
  --data raw       run on the private ~1.18M-row dataset at cfg.raw_data
                   (a .dta with columns Parent_name/parent_ID/parent_cty);
                   absent from this repo on purpose

The conformal layer decides accept vs abstain; "unknown" == abstain. A trained
model is required for --data raw: train it first with the gold splits.

Usage:
  python -m orbis.run --data fixture
  ORBIS_RAW_DATA=/path/to/"all parents.dta" ORBIS_GOLD_DIR=/path/to/gold \
    python -m orbis.run --data raw
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

import numpy as np
import pandas as pd

from orbis import __version__
from orbis.conformal import MondrianConformal
from orbis.config import load_config
from orbis.model import load_gold, train_rf
from orbis.rules import classify_rule


def _load_raw(cfg) -> pd.DataFrame:
    p = Path(cfg.raw_data)
    if not p.exists():
        raise SystemExit(
            f"Raw dataset not found: {p}\n"
            "The real ~1.18M-row dataset is private and not shipped in this repo. "
            "Point ORBIS_RAW_DATA at your local 'all parents.dta', or run "
            "--data fixture."
        )
    df = pd.read_stata(p)
    return df.rename(columns={
        "Parent_name": cfg.name_col,
        "parent_ID": cfg.id_col,
        "parent_cty": cfg.country_col,
    })


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--data", choices=["fixture", "raw"], default="fixture")
    args = ap.parse_args(argv)

    cfg = load_config()
    gold = cfg.gold_paths() if args.data == "raw" else cfg.fixture_paths()
    if not Path(gold["train"]).exists():
        raise SystemExit(
            f"Training split not found: {gold['train']}. "
            "Set ORBIS_GOLD_DIR (for --data raw) or run --data fixture.")

    train_df = load_gold(gold["train"], cfg)
    val_df = load_gold(gold["val"], cfg)
    model = train_rf(train_df, cfg)

    # calibrate the conformal layer on val
    val_proba = model.predict_proba(val_df)
    val_y = val_df[cfg.label_col].astype(str).str.strip().str.lower().values
    mc = MondrianConformal.fit(val_proba, val_y, model.classes_, cfg.conformal_alpha)

    # load the population to classify
    if args.data == "raw":
        pop = _load_raw(cfg)
    else:
        pop = load_gold(gold["test"], cfg)

    print(f"orbis {__version__}  |  pipeline on {args.data}  |  rows={len(pop):,}")

    # Stage 1: rules
    names = pop[cfg.name_col].astype(str).tolist()
    rule_label = np.empty(len(pop), dtype=object)
    rule_mask = np.zeros(len(pop), dtype=bool)
    for i, nm in enumerate(names):
        cat, _s, _p = classify_rule(nm)
        if cat:
            rule_label[i] = cat
            rule_mask[i] = True

    # Stage 2 + conformal on the rule misses
    miss = pop[~rule_mask]
    n_rule = int(rule_mask.sum())
    n_ml = 0
    n_unknown = 0
    if len(miss) > 0:
        proba = model.predict_proba(miss)
        labels, accepted, _sizes = mc.predict_selective(proba)
        n_ml = int(accepted.sum())
        n_unknown = int((~accepted).sum())

    total = len(pop)
    print("\nSTAGE ACCOUNTING")
    print(f"  rule    : {n_rule:>10,}")
    print(f"  ml      : {n_ml:>10,}")
    print(f"  unknown : {n_unknown:>10,}")
    print(f"  total   : {total:>10,}")
    ok = (n_rule + n_ml + n_unknown == total)
    print(f"  checksum rule+ml+unknown == total : {'PASS' if ok else 'FAIL'}")
    if not ok:
        sys.exit(1)


if __name__ == "__main__":
    main()
