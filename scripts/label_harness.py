"""Phase 1 -- gold-set labeling harness + PROVISIONAL bootstrap.

Two jobs:

  1. build-batch : sample rows to be labeled by humans, stratified by country and
     over-sampling the high-unknown jurisdictions, and emit a blank to-label CSV
     (an `entity_type` column left empty for the annotator) following
     docs/annotation_guideline.md.

  2. bootstrap : attach MACHINE-SUGGESTED provisional labels using the current
     rules->RF cascade, to speed human review. These are explicitly NOT a human
     gold set: every suggested row is tagged provenance="machine_suggested" and
     `is_human_gold=False`. This harness never fabricates human labels and never
     computes an inter-annotator score -- those require real annotation passes.

Usage:
  ORBIS_RAW_DATA=... python scripts/label_harness.py build-batch --n 600 --out to_label.csv
  ORBIS_GOLD_DIR=... python scripts/label_harness.py bootstrap --in to_label.csv --out suggested.csv
"""

from __future__ import annotations

import argparse
from pathlib import Path

import numpy as np
import pandas as pd

from orbis.config import load_config
from orbis.model import load_gold, train_rf
from orbis.rules import classify_rule

HIGH_UNKNOWN = {"IN", "TR", "AE", "SA", "QA", "KW", "OM", "BH", "PK", "BD"}


def _load_population(cfg):
    p = Path(cfg.raw_data)
    if p.exists():
        df = pd.read_stata(p).rename(columns={
            "Parent_name": cfg.name_col, "parent_ID": cfg.id_col,
            "parent_cty": cfg.country_col})
        return df
    # fall back to the fixture so the harness is demonstrable on a fresh clone
    fx = cfg.fixture_paths()
    if Path(fx["test"]).exists():
        print("raw data absent; sampling from the synthetic fixture instead.")
        return load_gold(fx["test"], cfg)
    raise SystemExit("No raw data and no fixture found.")


def build_batch(cfg, n, out):
    df = _load_population(cfg)
    rng = np.random.default_rng(cfg.random_state)
    ctys = df[cfg.country_col].fillna("XX").astype(str).str.upper()
    # weight high-unknown jurisdictions more heavily
    w = np.where(ctys.isin(HIGH_UNKNOWN), 3.0, 1.0)
    w = w / w.sum()
    take = min(n, len(df))
    idx = rng.choice(len(df), size=take, replace=False, p=w)
    batch = df.iloc[idx][[cfg.name_col, cfg.id_col, cfg.country_col]].copy()
    batch["entity_type"] = ""          # to be filled by the human annotator
    batch["annotator_pass1"] = ""
    batch["annotator_pass2"] = ""
    batch["is_human_gold"] = False
    batch.to_csv(out, index=False)
    print(f"wrote {len(batch)} rows to label -> {out}")
    print("Fill 'entity_type' per docs/annotation_guideline.md (two passes).")


def bootstrap(cfg, inp, out):
    to_label = pd.read_csv(inp)
    gold = cfg.gold_paths()
    if not Path(gold["train"]).exists():
        raise SystemExit("Need the gold train split (ORBIS_GOLD_DIR) to fit the "
                         "suggestion model.")
    model = train_rf(load_gold(gold["train"], cfg), cfg)
    classes = list(model.classes_)

    names = to_label[cfg.name_col].astype(str).tolist()
    suggested = []
    provenance = []
    for nm in names:
        cat, _s, prov = classify_rule(nm)
        if cat:
            suggested.append(cat)
            provenance.append(prov)
        else:
            suggested.append(None)
            provenance.append("ml")

    miss = to_label[[c is None for c in suggested]]
    if len(miss) > 0:
        proba = model.predict_proba(miss)
        ml_pred = [classes[i] for i in proba.argmax(1)]
        j = 0
        for i, s in enumerate(suggested):
            if s is None:
                suggested[i] = ml_pred[j]
                j += 1

    to_label["suggested_label"] = suggested
    to_label["suggestion_provenance"] = provenance
    to_label["is_human_gold"] = False   # emphatically not human gold
    to_label.to_csv(out, index=False)
    print(f"wrote {len(to_label)} machine-suggested rows -> {out}")
    print("These are suggestions to speed human review, NOT a human gold set.")


def main():
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    b = sub.add_parser("build-batch")
    b.add_argument("--n", type=int, default=600)
    b.add_argument("--out", default="to_label.csv")
    s = sub.add_parser("bootstrap")
    s.add_argument("--in", dest="inp", required=True)
    s.add_argument("--out", default="suggested.csv")
    args = ap.parse_args()

    cfg = load_config()
    if args.cmd == "build-batch":
        build_batch(cfg, args.n, args.out)
    else:
        bootstrap(cfg, args.inp, args.out)


if __name__ == "__main__":
    main()
