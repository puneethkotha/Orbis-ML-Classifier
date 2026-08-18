"""Stage 2 model: train / load / predict for the calibrated RF baseline.

Exposes a small, model-agnostic prediction interface (predict_proba returning an
(n, n_classes) array plus the class order) so the conformal layer in
conformal.py works unchanged whether the backbone is the RF baseline or the
BGE-M3 embedding head in embed.py.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

import joblib
import numpy as np
import pandas as pd
from sklearn.calibration import CalibratedClassifierCV
from sklearn.ensemble import RandomForestClassifier

from .config import Config
from .features import FeatureBuilder


@dataclass
class TrainedModel:
    """Bundle of the calibrated estimator and its feature builder."""
    estimator: object
    feature_builder: FeatureBuilder
    classes_: np.ndarray

    def predict_proba(self, df: pd.DataFrame) -> np.ndarray:
        X = self.feature_builder.transform(df)
        return self.estimator.predict_proba(X)

    def save(self, models_dir: Path) -> None:
        models_dir.mkdir(parents=True, exist_ok=True)
        joblib.dump(self.estimator, models_dir / "calibrated_rf.pkl")
        joblib.dump(self.feature_builder, models_dir / "feature_builder.pkl")

    @classmethod
    def load(cls, models_dir: Path) -> "TrainedModel":
        estimator = joblib.load(models_dir / "calibrated_rf.pkl")
        feature_builder = joblib.load(models_dir / "feature_builder.pkl")
        return cls(estimator, feature_builder, estimator.classes_)


def load_gold(path: Path, cfg: Config) -> pd.DataFrame:
    """Load a gold/fixture CSV and normalize its columns to the configured names."""
    df = pd.read_csv(path)
    df.columns = [c.lower() for c in df.columns]
    # tolerate the fixture/gold using either parent_id or parent_ID etc.
    return df


def train_rf(train_df: pd.DataFrame, cfg: Config,
             n_estimators: int = 200) -> TrainedModel:
    fb = FeatureBuilder(cfg.name_col, cfg.country_col, cfg.top_n_countries)
    X = fb.fit_transform(train_df)
    y = train_df[cfg.label_col].astype(str).str.strip().str.lower().values

    rf = RandomForestClassifier(
        n_estimators=n_estimators,
        max_depth=None,
        min_samples_leaf=2,
        class_weight="balanced",
        random_state=cfg.random_state,
        n_jobs=-1,
    )
    # cv is capped at the rarest class count so tiny fixtures still calibrate.
    import collections
    min_class = min(collections.Counter(y).values())
    cv = max(2, min(3, min_class))
    model = CalibratedClassifierCV(estimator=rf, cv=cv, method="isotonic")
    model.fit(X, y)
    return TrainedModel(model, fb, model.classes_)
