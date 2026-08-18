"""Stage 2 candidate (Phase 4): BGE-M3 multilingual embeddings -> light head.

BGE-M3 (BAAI/bge-m3, MIT license, 100+ languages) produces a dense embedding of
each "name | country" string; a calibrated logistic-regression head classifies
it. This is a drop-in alternative to the RF baseline and is scored on the SAME
gold set with the SAME conformal layer, so the backbone choice is decided on
gold-set evidence rather than fashion.

sentence-transformers / the BGE-M3 weights are heavy to download and are NOT a
dependency of the core package (import is lazy). If the weights are unavailable,
build_bge_model raises with the exact command to fetch them; the RF baseline
remains the default and the package still imports and tests cleanly.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pandas as pd
from sklearn.calibration import CalibratedClassifierCV
from sklearn.linear_model import LogisticRegression

from .config import Config

BGE_MODEL_NAME = "BAAI/bge-m3"


def _format_inputs(df: pd.DataFrame, cfg: Config) -> list[str]:
    names = df[cfg.name_col].fillna("").astype(str)
    ctys = df[cfg.country_col].fillna("").astype(str)
    return [f"{n} | {c}" for n, c in zip(names, ctys)]


class BGEEmbedder:
    """Lazy wrapper around sentence-transformers BAAI/bge-m3."""

    def __init__(self, model_name: str = BGE_MODEL_NAME, device: str = "cpu"):
        self.model_name = model_name
        self.device = device
        self._model = None

    def _ensure(self):
        if self._model is None:
            try:
                from sentence_transformers import SentenceTransformer
            except ImportError as e:
                raise RuntimeError(
                    "sentence-transformers is not installed. To run the BGE-M3 "
                    "comparison:\n  pip install sentence-transformers\n"
                    "The weights (~2.3GB) download on first use from "
                    f"huggingface.co/{self.model_name}."
                ) from e
            self._model = SentenceTransformer(self.model_name, device=self.device)
        return self._model

    def embed(self, texts: list[str], batch_size: int = 64) -> np.ndarray:
        model = self._ensure()
        return np.asarray(model.encode(
            texts, batch_size=batch_size, normalize_embeddings=True,
            show_progress_bar=False,
        ))


@dataclass
class BGEModel:
    """BGE-M3 embedder + calibrated logistic head. Same interface as model.TrainedModel."""
    embedder: BGEEmbedder
    head: object
    classes_: np.ndarray
    cfg: Config

    def predict_proba(self, df: pd.DataFrame) -> np.ndarray:
        X = self.embedder.embed(_format_inputs(df, self.cfg))
        return self.head.predict_proba(X)


def build_bge_model(train_df: pd.DataFrame, cfg: Config,
                    device: str = "cpu") -> BGEModel:
    embedder = BGEEmbedder(device=device)
    X = embedder.embed(_format_inputs(train_df, cfg))
    y = train_df[cfg.label_col].astype(str).str.strip().str.lower().values

    import collections
    min_class = min(collections.Counter(y).values())
    cv = max(2, min(3, min_class))
    base = LogisticRegression(
        max_iter=2000, class_weight="balanced", C=1.0,
        multi_class="auto", random_state=cfg.random_state,
    )
    head = CalibratedClassifierCV(estimator=base, cv=cv, method="isotonic")
    head.fit(X, y)
    return BGEModel(embedder, head, head.classes_, cfg)
