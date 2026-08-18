"""Feature builder for the calibrated Random Forest baseline (Stage 2).

Ported from entity_classifier_v2/02_stage2_ml.py. Column names are injected from
config instead of being module-level constants, and there is no file I/O here.

Features:
  - TF-IDF char n-grams (2-5), char_wb analyzer
  - TF-IDF word n-grams (1-2)
  - dense structural features (length, digits, punctuation, title regex)
  - country one-hot (top-N most frequent in training + an "other" bucket)
"""

from __future__ import annotations

import re

import numpy as np
import pandas as pd
from scipy.sparse import csr_matrix, hstack
from sklearn.feature_extraction.text import TfidfVectorizer

# Personal-title regex used as a structural feature (mirrors rules.py titles).
TITLE_RE = re.compile(
    r"\b(MR\.?|MRS\.?|MS\.?|MISS|DR\.?|PROF\.?|SIR|LADY|LORD|"
    r"HON\.?|REV\.?|SHEIKH|SHAIKH|DATO'?|DATUK|TAN SRI|TUN|"
    r"HAJI|HAJJA|AL HAJ|BIN|BINT|IBN|VAN DEN|VAN DER|VAN DE|"
    r"DE LA|DEL|VON|ZU|SYED|SAYYED|KHAN)\b"
)


def structural_features(names: pd.Series) -> np.ndarray:
    rows = []
    for name in names:
        n = str(name) if pd.notna(name) else ""
        n_upper = n.upper().strip()
        words = n_upper.split()
        rows.append([
            len(words),
            len(n_upper),
            int(any(c.isdigit() for c in n_upper)),
            int("&" in n_upper),
            int("," in n_upper),
            int(bool(TITLE_RE.search(n_upper))),
            int(n_upper == n_upper.upper() and len(n_upper) > 0),
            len(words[0]) if words else 0,
            len(words[-1]) if words else 0,
        ])
    return np.array(rows, dtype=np.float32)


def country_onehot(cty_series: pd.Series, top_countries: list) -> np.ndarray:
    cty_upper = cty_series.fillna("UNKNOWN").astype(str).str.upper().str.strip()
    n = len(cty_upper)
    col_map = {c: i for i, c in enumerate(top_countries)}
    other_idx = len(top_countries)
    mat = np.zeros((n, len(top_countries) + 1), dtype=np.float32)
    for row_i, c in enumerate(cty_upper):
        idx = col_map.get(c, other_idx)
        mat[row_i, idx] = 1.0
    return mat


class FeatureBuilder:
    def __init__(self, name_col: str, country_col: str, top_n_countries: int = 30):
        self.name_col = name_col
        self.country_col = country_col
        self.top_n_countries = top_n_countries
        self.char_tfidf = TfidfVectorizer(
            analyzer="char_wb", ngram_range=(2, 5), max_features=8000,
            sublinear_tf=True,
        )
        self.word_tfidf = TfidfVectorizer(
            analyzer="word", ngram_range=(1, 2), max_features=4000,
            sublinear_tf=True,
        )
        self.top_countries: list = []

    def fit(self, df: pd.DataFrame):
        names = df[self.name_col].fillna("").astype(str).str.upper()
        self.char_tfidf.fit(names)
        self.word_tfidf.fit(names)
        cty_counts = (
            df[self.country_col].fillna("UNKNOWN").astype(str)
            .str.upper().str.strip().value_counts()
        )
        self.top_countries = list(cty_counts.head(self.top_n_countries).index)
        return self

    def transform(self, df: pd.DataFrame):
        names = df[self.name_col].fillna("").astype(str).str.upper()
        char_mat = self.char_tfidf.transform(names)
        word_mat = self.word_tfidf.transform(names)
        struct = csr_matrix(structural_features(names))
        cty_mat = csr_matrix(country_onehot(df[self.country_col], self.top_countries))
        return hstack([char_mat, word_mat, struct, cty_mat])

    def fit_transform(self, df: pd.DataFrame):
        self.fit(df)
        return self.transform(df)
