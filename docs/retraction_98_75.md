# Why the published 98.75% was wrong

This is a permanent part of the repository, not a footnote. The earlier version
of this project advertised **98.75% precision** for an XLM-RoBERTa classifier.
That number was retired because it was not a measurement of real-world accuracy.
The honest replacement, with confidence intervals, is below.

## The three reasons the 98.75% figure was wrong

**1. It was student-vs-teacher on the model's own pseudo-labels.**
The old cascade was Rules -> Claude Batch pseudo-label -> XLM-RoBERTa
distillation. The XLM-R "student" was then evaluated against labels that the same
Rules+Claude "teacher" had produced. Rule-labeled rows are trivially separable:
they contain the exact suffix the rule matched (e.g. " LTD"). Measuring the
student against those rows measures how well it memorized the teacher, not how
well it classifies reality. The metric is self-referential.

**2. A label-collapse bug poisoned the two rare classes.**
In `legacy/copy_a_pipeline/05_train_xlmr.py` (lines 128-132), the human-seed
labels were binary (`1 = individual`, `0 = not-individual`) and the code mapped
every `0 -> "company"`:

```python
# Map 1 -> "individual"; map 0 -> "company" (majority class in non-individual)
df_train["label"] = df_train["individual"].apply(
    lambda x: "individual" if int(x) == 1 else "company"
)
```

This folded `family_firm` and `government` into `company` in the labeled seed --
exactly the two classes the project most needs to count correctly. Any per-class
number for those classes in the old pipeline is meaningless.

**3. The only ground-truth number was lower and came with caveats.**
The honest predecessor (the calibrated Random Forest, no LLM in inference)
reported 0.966 macro precision, but *only on the records it did not abstain on*,
and that rested on a 752-row test set with roughly 10-23 examples per rare class
(`docs/AUDIT_REPORT.md`). A single false positive swings `family_firm` precision
from 1.000 to about 0.909. The rare-class numbers were underpowered.

## The honest replacement (this repo, measured on the gold set)

Produced by `scripts/run_eval.py` on the held-out 752-row human gold test set
(rules -> calibrated RF, forced choice, no abstain), with bootstrap 95% CIs.
Reproduce with `ORBIS_GOLD_DIR=... python scripts/run_eval.py --data gold`.

| class | support | precision (95% CI) | recall (95% CI) |
|---|---:|---|---|
| company | 549 | 0.922 [0.900, 0.942] | 0.964 [0.947, 0.978] |
| individual | 138 | 0.882 [0.824, 0.933] | 0.870 [0.813, 0.923] |
| government | 42 | 0.846 [0.694, 0.966] | 0.524 [0.368, 0.683] |
| family_firm | 23 | 0.812 [0.583, 1.000] | 0.565 [0.333, 0.765] |
| **macro** | 752 | **0.866 [0.797, 0.924]** | **0.731 [0.662, 0.798]** |

Read the intervals, not just the point estimates. The rare classes
(`family_firm`, `government`) have wide CIs because their support is small --
this is stated, not hidden. `government` recall (0.524) is genuinely weak: the
cascade misses many government entities. `individual` is the historically weak
class on precision; its CI makes the remaining uncertainty explicit.

## What replaced the magic threshold

The old pipeline accepted any prediction above a hand-picked 0.72 confidence
cutoff. This repo replaces that with **Mondrian (class-conditional) split
conformal prediction** (`orbis/conformal.py`). It emits a prediction *set* per
record and accepts only singletons; the per-class coverage guarantee is verified
empirically on the gold set (`reports/conformal.md`), not asserted. At the strict
5% target the layer abstains often rather than guess -- which is the honest
behavior when the calibration data for the rare classes is thin.

## The narrative in one sentence

The headline of this project is not a number; it is that we can show a metric
that was wrong, explain exactly why, and replace it with a statistically
defensible number that carries a guarantee.
