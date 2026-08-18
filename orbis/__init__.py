"""Orbis: a multilingual entity-name classifier that reports its own accuracy honestly.

Two-stage cascade (rules -> calibrated ML) followed by a conformal selective
layer that accepts a prediction only when it can attach a per-class error
guarantee, and abstains otherwise.

No LLM is used anywhere in the inference path.
"""

__version__ = "0.2.0"

CLASSES = ("company", "individual", "family_firm", "government")
