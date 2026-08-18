# Changelog

## 0.2.0 - Honest consolidation, conformal, and retraction

Consolidated the project onto the honest calibrated-RF foundation (no LLM in the
inference path), added a conformal selective layer with a verified per-class
guarantee, and retired the inflated published metric.

### Retracted
- **Removed the 98.75% precision claim** (was in `index.html` and
  `build_report.py`). It was student-vs-teacher on the model's own pseudo-labels
  and was inflated by a label-collapse bug. See `docs/retraction_98_75.md`.

### Confirmed label bugs (named and addressed)
- **`0 -> company` label collapse** (`legacy/copy_a_pipeline/05_train_xlmr.py`
  lines 128-132): binary human-seed labels mapped every non-individual to
  `company`, folding `family_firm` and `government` into `company`. The XLM-R
  pipeline that carried this bug is archived under `legacy/` and is no longer the
  basis of any published number.
- **`UAB `/`SIA ` prefix gap** (audit, 92 confirmed misclassifications): Baltic
  LLCs in prefix form were missed by the rule engine. The consolidated rule
  engine lists `UAB ` and `SIA ` in `COMPANY_PREFIXES`; a regression test
  (`tests/test_uab_sia_regression.py`) pins the fix so it cannot silently return.

### Added
- `orbis/` package: `rules`, `features`, `model`, `embed`, `conformal`, `active`,
  `eval`, `config`, `run`.
- Config-driven paths (`configs/default.toml`); no hardcoded home paths in source
  (enforced by `tests/test_path_hygiene.py`).
- Confidence provenance split: rule matches are tagged `rule_exact` (score 1.0)
  or `rule_heuristic` (score < 1.0), never conflated with the ML model's
  calibrated probability.
- Phase 2 evaluation with per-class bootstrap 95% CIs and confusion matrix
  (`scripts/run_eval.py` -> `reports/gold_eval.md`).
- Phase 3 Mondrian conformal selective classification with ECE, reliability
  diagram, and risk-coverage curve (`scripts/run_conformal.py` ->
  `reports/conformal.md`).
- Phase 4 BGE-M3 backbone candidate (`orbis/embed.py`) and comparison harness.
- Phase 5 active-learning simulation with coverage- and macro-F1-per-label curves.
- Phase 6 Gradio demo (`app/`) with the guarantee shown on the page.
- Pinned dependencies (`pyproject.toml`), CI workflow, small synthetic fixture
  for tests and the demo.

### Data governance
- The real ~1.18M-row dataset and the human gold labels (real personal names)
  are kept private and gitignored; they are pointed to via config. Tests and the
  demo run on a shipped synthetic fixture.
