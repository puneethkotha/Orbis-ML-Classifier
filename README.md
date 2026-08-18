# Orbis — a multilingual entity classifier that tells the truth about its own accuracy

Orbis classifies global parent-entity name strings (name + two-letter country
code, nothing else) into four types — `company`, `individual`, `family_firm`,
`government` — with an explicit abstain state. The pipeline is a cheap,
transparent rule stage followed by a calibrated Random Forest, and then a
conformal layer that only accepts a prediction when it can attach a per-class
error guarantee.

**No LLM is used anywhere in the inference path.**

The point of this repository is intellectual honesty about accuracy. The headline
is not a number; it is that a previously published metric was wrong, we can
explain exactly why, and we replaced it with a statistically defensible number
that carries a guarantee.

## The correction (read this first)

A previous version of this project advertised **98.75% precision** for an
XLM-RoBERTa model. **That claim is retracted.** It was student-vs-teacher on the
model's own pseudo-labels, and it was inflated by a label-collapse bug that
folded the two rare classes into `company`. The full explanation, with the honest
replacement numbers and their confidence intervals, is in
[`docs/retraction_98_75.md`](docs/retraction_98_75.md). The XLM-RoBERTa / Claude
pipeline behind the old claim is archived under [`legacy/`](legacy/RETIRED.md).

## Honest headline numbers

Measured on a held-out 752-row human gold test set (rules → RF, forced choice, no
abstain), with bootstrap 95% CIs. Reproduce with
`ORBIS_GOLD_DIR=... python scripts/run_eval.py --data gold`.

| class | support | precision (95% CI) | recall (95% CI) |
|---|---:|---|---|
| company | 549 | 0.922 [0.900, 0.942] | 0.964 [0.947, 0.978] |
| individual | 138 | 0.882 [0.824, 0.933] | 0.870 [0.813, 0.923] |
| government | 42 | 0.846 [0.694, 0.966] | 0.524 [0.368, 0.683] |
| family_firm | 23 | 0.812 [0.583, 1.000] | 0.565 [0.333, 0.765] |
| **macro** | 752 | **0.866 [0.797, 0.924]** | **0.731 [0.662, 0.798]** |

Coverage (accept rate) is reported separately from accuracy — see the conformal
report below. The rare classes have small support and wide CIs; this is stated,
not hidden.

## Uncertainty as a guarantee

The old hand-picked 0.72 confidence cutoff is replaced with **Mondrian
(class-conditional) split conformal** prediction (`orbis/conformal.py`). It emits
a prediction *set* per record and accepts only singletons. On the gold set:

- ECE drops from **0.206** (raw RF) to **0.014** (isotonic calibration).
- Empirical per-class coverage at the ≥ 0.95 target: company 0.964, individual
  0.964, government 0.976, family_firm 1.000 — verified, not asserted.
- At the strict 5% target the layer abstains often rather than guess, because the
  rare-class calibration sets (21–41 examples) are thin. The risk-coverage curve
  quantifies the trade-off. Full detail: [`reports/conformal.md`](reports/conformal.md).

## Layout

```
orbis/            # the package
  rules.py        # Stage 1 rule engine (unit-tested, provenance-tagged)
  features.py     # feature builder for the RF baseline
  model.py        # train/predict for the calibrated RF
  embed.py        # BGE-M3 embedding candidate (Phase 4)
  conformal.py    # Mondrian split conformal, ECE, reliability
  active.py       # uncertainty/margin sampling
  eval.py         # gold metrics, bootstrap CIs, confusion, plots
  config.py       # config loading (no hardcoded paths)
  run.py          # pipeline entry: python -m orbis.run
configs/          # default.toml (paths, thresholds, model choice)
data/fixtures/    # small SYNTHETIC fixture (safe to publish)
tests/            # rule, conformal, path-hygiene, smoke tests
scripts/          # run_eval, run_conformal, run_backbone_comparison,
                  # run_active_learning, label_harness, make_fixtures
app/              # Gradio demo for Hugging Face Spaces
reports/          # generated metric tables + plots (real numbers)
docs/             # retraction, audit, annotation guideline
legacy/           # retired Copy-A pipeline and web report
```

## Data governance

The real ~1.18M-row dataset and the human gold labels contain **real personal
names** and are **not** in this public repository. They are gitignored and pointed
to via config (`ORBIS_RAW_DATA`, `ORBIS_GOLD_DIR`, or `configs/local.toml`). Tests
and the demo run on a small hand-authored synthetic fixture in `data/fixtures/`.

## Quickstart

```bash
pip install -e ".[dev]"
python scripts/make_fixtures.py         # regenerate the synthetic fixture
pytest -q                               # rule + conformal + hygiene + smoke tests
python -m orbis.run --data fixture      # pipeline + checksum on the fixture

# on your machine, with the private gold splits:
ORBIS_GOLD_DIR=/path/to/gold python scripts/run_eval.py --data gold
ORBIS_GOLD_DIR=/path/to/gold python scripts/run_conformal.py --data gold
```

## Reports

- [`reports/gold_eval.md`](reports/gold_eval.md) — per-class metrics + CIs, confusion matrix
- [`reports/conformal.md`](reports/conformal.md) — coverage, ECE, reliability, risk-coverage
- [`reports/backbone_comparison.md`](reports/backbone_comparison.md) — RF vs BGE-M3
- [`reports/active_learning.md`](reports/active_learning.md) — coverage/F1 per label
- [`docs/AUDIT_REPORT.md`](docs/AUDIT_REPORT.md) — the four-role independent audit

## License

MIT (see `LICENSE`).
