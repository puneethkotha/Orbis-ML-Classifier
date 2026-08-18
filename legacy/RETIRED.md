# Retired: Copy A (Rules -> Claude -> XLM-RoBERTa)

The scripts under `legacy/copy_a_pipeline/` are the archived "Copy A" pipeline:
a Rules -> Claude Batch pseudo-label -> XLM-RoBERTa distillation cascade. This is
the pipeline behind the previously published **98.75%** precision claim.

**It is retired, not maintained.** It is kept only as the record of what was
wrong. Nothing in the current `orbis/` package depends on it, and no published
number is derived from it.

## Why it was retired

1. **Self-referential evaluation.** The XLM-R student was scored against labels
   produced by the same Rules+Claude teacher that trained it. See
   `docs/retraction_98_75.md`.
2. **`0 -> company` label collapse.** `copy_a_pipeline/05_train_xlmr.py`
   (lines 128-132) mapped every non-individual seed label to `company`, folding
   `family_firm` and `government` into `company`.
3. **An LLM in the loop.** The cascade required the Anthropic API to generate
   training signal. The consolidated pipeline has no LLM anywhere in inference and
   trains only on real human gold labels.
4. **Hardcoded paths, no tests, no calibration guarantee.** Superseded by the
   config-driven, tested, conformal-backed `orbis/` package.

The current, honest project lives in `orbis/`. Start at the root `README.md` and
`docs/retraction_98_75.md`.
