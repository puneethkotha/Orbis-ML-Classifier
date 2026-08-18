"""Orbis live demo (Phase 6): name + country -> label + calibrated confidence,
with an honest abstain and the conformal guarantee shown on the page.

Three visually distinct outcomes:
  - rule hit   : transparent legal-form match (shown as such)
  - accepted   : a single class with a calibrated confidence (monospace)
  - abstain    : a calm, muted "not confident enough", listing the candidate
                 classes in the conformal prediction set

Data honesty: the real dataset and human gold labels are private and not shipped.
On a public Space this demo trains on the small synthetic fixture and says so.
Point ORBIS_GOLD_DIR at the real gold and restart to back the demo with the real
model; the conformal coverage numbers quoted below were measured on the private
752-row human gold test set.
"""

from __future__ import annotations

import os
from pathlib import Path

import numpy as np

# make the orbis package importable when run from app/
import sys
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import gradio as gr  # noqa: E402

from orbis import __version__  # noqa: E402
from orbis.conformal import MondrianConformal, per_class_coverage  # noqa: E402
from orbis.config import load_config  # noqa: E402
from orbis.model import load_gold, train_rf  # noqa: E402
from orbis.rules import classify_rule  # noqa: E402

CFG = load_config()

# Pick a data source: real gold if present, else the synthetic fixture.
_gold = CFG.gold_paths()
if Path(_gold["train"]).exists():
    DATA_SOURCE = "gold"
    PATHS = _gold
else:
    DATA_SOURCE = "fixture"
    PATHS = CFG.fixture_paths()

TRAIN_DF = load_gold(PATHS["train"], CFG)
VAL_DF = load_gold(PATHS["val"], CFG)
TEST_DF = load_gold(PATHS["test"], CFG)

MODEL = train_rf(TRAIN_DF, CFG)
CLASSES = np.asarray(MODEL.classes_)

_val_proba = MODEL.predict_proba(VAL_DF)
_val_y = VAL_DF[CFG.label_col].astype(str).str.strip().str.lower().values
CONFORMAL = MondrianConformal.fit(_val_proba, _val_y, CLASSES, CFG.conformal_alpha)

# Measured coverage on whatever test split is available (for transparency).
_test_proba = MODEL.predict_proba(TEST_DF)
_test_y = TEST_DF[CFG.label_col].astype(str).str.strip().str.lower().values
_sets = CONFORMAL.predict_sets(_test_proba)
LIVE_COVERAGE = per_class_coverage(_sets, _test_y, CLASSES)

# The guarantee line quotes the numbers from the private gold run (see
# reports/conformal.md). These are fixed, verified facts, not recomputed here.
GOLD_COVERAGE = {"company": 0.964, "individual": 0.964,
                 "family_firm": 1.000, "government": 0.976}

COUNTRIES = ["US", "GB", "DE", "FR", "IT", "ES", "NL", "IN", "CN", "JP", "KR",
             "RU", "UA", "LT", "LV", "ID", "MY", "SG", "AE", "QA", "SA", "TR",
             "BR", "MX", "CL", "NG", "KE", "EG", "AU", "CA", "SE", "PL", "IE"]


def classify(name: str, country: str):
    name = (name or "").strip()
    if not name:
        return "<div class='card abstain'>Enter a name.</div>"

    # Stage 1: rules
    cat, score, prov = classify_rule(name)
    if cat:
        tag = "exact legal-form match" if score == 1.0 else "heuristic match"
        return _card(
            outcome="rule",
            label=cat,
            conf=f"{score:.2f}",
            conf_kind="rule heuristic" if score < 1.0 else "rule (deterministic)",
            note=f"Stage 1 rule fired: {tag}. No model needed.",
        )

    # Stage 2 + conformal
    import pandas as pd
    row = pd.DataFrame([{CFG.name_col: name, CFG.country_col: country or "UNKNOWN"}])
    proba = MODEL.predict_proba(row)
    labels, accepted, sizes = CONFORMAL.predict_selective(proba)
    pset = sorted(CONFORMAL.predict_sets(proba)[0])
    conf = float(proba[0].max())
    argmax = CLASSES[int(proba[0].argmax())]

    if accepted[0]:
        return _card(
            outcome="accept",
            label=labels[0],
            conf=f"{conf:.3f}",
            conf_kind="calibrated probability",
            note="Accepted: the conformal prediction set is a singleton.",
        )
    # abstain
    cand = ", ".join(pset) if pset else "(empty set)"
    return _card(
        outcome="abstain",
        label="abstain",
        conf=f"{conf:.3f}",
        conf_kind="calibrated probability (top class)",
        note=(f"Not confident enough to commit. Conformal candidate set: "
              f"{cand}. Most likely: {argmax}."),
    )


def _card(outcome, label, conf, conf_kind, note):
    cls = {"rule": "rulehit", "accept": "accept", "abstain": "abstain"}[outcome]
    head = {"rule": "RULE HIT", "accept": "ACCEPTED", "abstain": "ABSTAIN"}[outcome]
    return f"""
    <div class="card {cls}">
      <div class="head">{head}</div>
      <div class="label">{label}</div>
      <div class="conf"><span class="num">{conf}</span>
        <span class="kind">{conf_kind}</span></div>
      <div class="note">{note}</div>
    </div>
    """


CSS = """
.gradio-container {font-family: 'Inter', system-ui, sans-serif;}
.num, .mono {font-family: 'JetBrains Mono','SFMono-Regular',Menlo,monospace;}
.card {border-radius: 10px; padding: 20px; border: 1px solid #e3e3e0;}
.card .head {font-size: 12px; letter-spacing: .14em; color:#6b6b6b;}
.card .label {font-size: 30px; font-weight: 600; margin: 6px 0;}
.card .conf {margin: 4px 0 10px;}
.card .conf .num {font-size: 22px;}
.card .conf .kind {font-size: 12px; color:#6b6b6b; margin-left: 8px;}
.card .note {font-size: 13px; color:#444; line-height: 1.5;}
.card.accept {background:#f2f7f3; border-color:#cfe3d5;}
.card.accept .label {color:#215c3a;}
.card.rulehit {background:#f3f5f8; border-color:#d6dee9;}
.card.rulehit .label {color:#2b4a6f;}
.card.abstain {background:#f6f5f2; border-color:#e4dfd3;}
.card.abstain .label {color:#8a7a53;}
.guarantee {font-size: 13px; color:#333; background:#fbfbf9;
  border:1px solid #ececE6; border-radius:8px; padding:12px 14px; line-height:1.55;}
.guarantee .g {font-weight:600;}
"""

_gtext = (
    f"<span class='g'>Guarantee.</span> When Orbis commits to a single class, "
    f"that prediction comes from a Mondrian (class-conditional) conformal set. On "
    f"the private 752-row human gold test set, the set contains the true class "
    f"with per-class coverage: company {GOLD_COVERAGE['company']:.3f}, individual "
    f"{GOLD_COVERAGE['individual']:.3f}, family_firm {GOLD_COVERAGE['family_firm']:.3f}, "
    f"government {GOLD_COVERAGE['government']:.3f} (target &ge; "
    f"{1-CFG.conformal_alpha:.2f}). Coverage is verified empirically, not asserted. "
    f"At this strict target the layer abstains often rather than guess; see the "
    f"risk-coverage curve in reports/."
)

_banner = (
    f"This public demo is backed by a model trained on the "
    f"<b>{'real private gold set' if DATA_SOURCE=='gold' else 'small SYNTHETIC fixture'}"
    f"</b> (the real dataset and human labels are private). "
    + ("" if DATA_SOURCE == "gold" else
       "Predictions here are illustrative; the guarantee numbers below were "
       "measured on the private gold set.")
)

with gr.Blocks(title="Orbis - honest entity classifier") as demo:
    # inject CSS via a style block so it applies across gradio versions
    gr.HTML(f"<style>{CSS}</style>")
    gr.Markdown(f"## Orbis &mdash; multilingual entity classifier  \n"
                f"<span class='mono'>v{__version__}</span> &middot; rules &rarr; "
                f"calibrated RF &rarr; conformal selective layer. No LLM in the "
                f"inference path.")
    gr.HTML(f"<div class='guarantee' style='margin-bottom:10px'>{_banner}</div>")
    with gr.Row():
        with gr.Column(scale=1):
            name = gr.Textbox(label="Entity name",
                              placeholder="e.g. NORTHWIND TRADING LIMITED")
            country = gr.Dropdown(COUNTRIES, label="Country", value="US",
                                  allow_custom_value=True)
            btn = gr.Button("Classify", variant="primary")
            gr.Examples(
                examples=[["NORTHWIND TRADING LIMITED", "GB"],
                          ["UAB VILNIUS LOGISTIKA", "LT"],
                          ["MINISTRY OF FINANCE", "GB"],
                          ["HARGREAVES & SONS LTD", "GB"],
                          ["DR PRIYA NANDAKUMAR", "IN"],
                          ["TATA CONSULTANCY", "IN"]],
                inputs=[name, country])
        with gr.Column(scale=1):
            out = gr.HTML()
            gr.HTML(f"<div class='guarantee'>{_gtext}</div>")

    btn.click(classify, inputs=[name, country], outputs=out)
    name.submit(classify, inputs=[name, country], outputs=out)

if __name__ == "__main__":
    demo.launch()
