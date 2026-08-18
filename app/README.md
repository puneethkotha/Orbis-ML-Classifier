---
title: Orbis Entity Classifier
emoji: "-"
colorFrom: green
colorTo: gray
sdk: gradio
sdk_version: 6.24.0
app_file: app.py
pinned: false
license: mit
---

# Orbis demo (Hugging Face Space)

A single-screen demo of the Orbis entity classifier: type an entity name and a
country, get back a label with a calibrated confidence, an honest abstain when
the model is not sure, and the conformal per-class coverage guarantee shown on
the page.

## Data honesty

The real ~1.18M-row dataset and the human gold labels are private and are NOT in
this Space (they contain real personal names). This public demo trains on a small
synthetic fixture and says so in a banner. The conformal coverage numbers quoted
on the page were measured on the private 752-row human gold test set (see
`reports/conformal.md` in the repo).

## Deploy (needs the maintainer's Hugging Face token)

This is the one step that cannot be completed from CI without a secret. To deploy:

```bash
pip install huggingface_hub
huggingface-cli login            # paste your HF token (write scope)
# create the Space once, then push the app + package
huggingface-cli repo create orbis-entity-classifier --type space --space_sdk gradio
git clone https://huggingface.co/spaces/<your-username>/orbis-entity-classifier
cp -r app/* orbis/ data/fixtures configs <clone>/     # app.py, requirements.txt, package
cd <clone> && git add . && git commit -m "Deploy Orbis demo" && git push
```

To back the Space with the real model instead of the fixture, add the private
gold splits as Space secrets/files and set `ORBIS_GOLD_DIR` in the Space
environment, then restart.

## Run locally

```bash
pip install -r app/requirements.txt
python app/app.py
```
