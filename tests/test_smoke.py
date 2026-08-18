"""End-to-end smoke test on the synthetic fixture.

Runs the whole pipeline a fresh clone can run: train RF on the train fixture,
run the rules->ML cascade on the test fixture, calibrate the Mondrian conformal
layer on the val fixture, and emit selective predictions. Asserts the pipeline
is internally consistent (every row is either accepted or abstained; sets are
well formed). This is the CI smoke test.
"""

import numpy as np

from orbis.conformal import MondrianConformal
from orbis.config import load_config
from orbis.eval import run_cascade
from orbis.model import load_gold, train_rf


def test_pipeline_smoke():
    cfg = load_config()
    fx = cfg.fixture_paths()

    train_df = load_gold(fx["train"], cfg)
    val_df = load_gold(fx["val"], cfg)
    test_df = load_gold(fx["test"], cfg)

    model = train_rf(train_df, cfg)

    # forced-choice cascade produces a label for every test row
    preds, provenance, rf_proba, rule_mask = run_cascade(test_df, model, cfg)
    assert len(preds) == len(test_df)
    assert not any(p is None for p in preds)
    assert set(provenance).issubset({"rule_exact", "rule_heuristic", "ml"})

    # conformal layer: calibrate on val, apply on test
    val_proba = model.predict_proba(val_df)
    val_labels = val_df[cfg.label_col].astype(str).str.strip().str.lower().values
    mc = MondrianConformal.fit(val_proba, val_labels, model.classes_,
                               cfg.conformal_alpha)
    labels, accepted, sizes = mc.predict_selective(rf_proba)

    # checksum: accepted + abstained == total
    assert int(accepted.sum()) + int((~accepted).sum()) == len(test_df)
    # accepted rows are singletons
    assert np.all((sizes == 1) == accepted)


def test_rule_ml_unknown_checksum():
    """The Phase-0 accounting identity: rule + ml + unknown = total, exactly.

    Emulated on the fixture: a row is 'rule' if a rule fires, else it goes to ML,
    else (under the conformal layer) it is 'unknown' (abstain). The three buckets
    must partition the input with no double counting.
    """
    cfg = load_config()
    fx = cfg.fixture_paths()
    train_df = load_gold(fx["train"], cfg)
    val_df = load_gold(fx["val"], cfg)
    test_df = load_gold(fx["test"], cfg)

    model = train_rf(train_df, cfg)
    _, provenance, rf_proba, rule_mask = run_cascade(test_df, model, cfg)

    val_proba = model.predict_proba(val_df)
    val_labels = val_df[cfg.label_col].astype(str).str.strip().str.lower().values
    mc = MondrianConformal.fit(val_proba, val_labels, model.classes_,
                               cfg.conformal_alpha)
    _, accepted, _ = mc.predict_selective(rf_proba)

    n_rule = int(rule_mask.sum())
    # among ML-routed rows, accepted by conformal = ml; not accepted = unknown
    ml_routed = ~rule_mask
    n_ml = int((ml_routed & accepted).sum())
    n_unknown = int((ml_routed & ~accepted).sum())
    assert n_rule + n_ml + n_unknown == len(test_df)
