# Gold-set annotation guideline (Phase 1)

This guideline governs how the independent human gold set is built. It is written
so that two annotators working separately reach the same label on the same row,
and so disagreements can be adjudicated consistently. The resulting set is the
one no model trains on and no threshold is tuned against.

Status: this document defines the process. The current repository ships a
machine-suggested **provisional bootstrap** (see `scripts/label_harness.py`),
which is explicitly NOT a human gold set. No human inter-annotator numbers are
claimed until two real annotation passes are completed.

## The four classes

- **company** -- a commercial/corporate entity: has (or is) a legal trading
  form, or is clearly an operating business. Legal-form suffixes/prefixes are the
  strongest signal.
- **individual** -- a natural person named as the parent (personal name, often
  with a title or patronymic).
- **family_firm** -- a business explicitly framed around a family relationship
  ("& Sons", "Hermanos", "E Figli", "Family Holdings").
- **government** -- a state body, ministry, municipality, state-owned enterprise
  acting in a public capacity, central bank, or public authority.
- **unknown / abstain** -- use only when the name genuinely gives no basis to
  decide even after applying the rules below. Prefer abstain over guessing.

## Sampling (before labeling)

Sample stratified by **class and country**, deliberately over-sampling:
- the rare classes `family_firm` and `government` (target >= 150 accepted-eligible
  rows per class, vs the 10-23 in the current test set), and
- the high-unknown jurisdictions (India, Turkey, the Gulf) where names rarely
  carry legal-form indicators.

The set must be provably disjoint from all training/validation IDs (assert on
`parent_id`).

## Adjudication rules for the known ambiguities

The audit named these genuine ambiguities. Decide them consistently:

- **Joint ventures.** Label by the *named parent's* nature. "X-Y JV" between two
  companies -> `company`. A JV explicitly with a state body -> `government` only
  if the state body is the named parent.
- **Trusts.** A **family** trust ("The Abernathy Family Trust") -> `family_firm`.
  A generic corporate/holding trust -> `company`. A public pension trust run by a
  state body -> `government`.
- **NGOs / non-profits / foundations.** Default to `company` (private
  organization) unless the name shows it is a government body. A private
  `FOUNDATION`/`STIFTUNG` is `company`; a state foundation is `government`.
- **Cooperatives.** `company` unless explicitly a state cooperative.
- **State-owned enterprises.** `government` when the name marks public ownership
  (e.g. Russian FGUP/GUP prefixes, "EMPRESA PUBLICA"). A commercially-named SOE
  with only a corporate suffix and no public marker -> `company`, and note it.
- **The `WW` country placeholder.** `WW` is treated as "worldwide"/a data-quality
  placeholder, not a real jurisdiction. Do not let it drive the label; judge on
  the name alone and flag the row.

## Two-pass process

1. Two annotators label independently using only this guideline.
2. Compute Cohen's kappa on the two passes (report it; do not invent it).
3. A third adjudicator resolves disagreements; the adjudicated label is final.
4. Record provenance per row: both passes, the adjudicated label, and the
   annotator IDs. Version the result as `data/gold_v1.csv` outside the public
   repo (real personal names).

## Acceptance criteria

- >= 150 accepted-eligible rows per class.
- Cohen's kappa reported from real passes.
- The set is provably disjoint from all training/validation IDs.
