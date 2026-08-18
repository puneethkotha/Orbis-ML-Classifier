"""Configuration loading. No hardcoded absolute home-directory paths in source.

Resolution order for every path:
  1. an explicit override passed to load_config()
  2. an environment variable (ORBIS_RAW_DATA, ORBIS_GOLD_DIR, ...)
  3. the value in configs/default.toml
  4. a repo-relative default

The real 1.18M-row dataset and the real human gold labels are NOT shipped with
this repository (they contain real personal names). Point the config at your
local copies via the environment variables or a local configs/local.toml.
"""

from __future__ import annotations

import os
import tomllib
from dataclasses import dataclass, field
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
DEFAULT_CONFIG_PATH = REPO_ROOT / "configs" / "default.toml"
LOCAL_CONFIG_PATH = REPO_ROOT / "configs" / "local.toml"


@dataclass
class Config:
    # Data locations
    raw_data: Path            # the private ~1.18M-row .dta (not in this repo)
    gold_dir: Path            # dir holding train/val/test gold CSVs (private)
    fixture_dir: Path         # small synthetic fixture shipped for tests/demo
    output_dir: Path
    models_dir: Path
    reports_dir: Path
    # Column names
    name_col: str
    country_col: str
    label_col: str
    id_col: str
    # Thresholds / knobs
    legacy_abstain_threshold: float   # the retired hand-picked 0.72 cutoff
    conformal_alpha: float            # target per-class error rate (e.g. 0.05)
    top_n_countries: int
    random_state: int
    model_choice: str                 # "rf" (baseline) or "bge" (candidate)

    def gold_paths(self) -> dict[str, Path]:
        return {
            "train": self.gold_dir / "train_gold.csv",
            "val": self.gold_dir / "val_gold.csv",
            "test": self.gold_dir / "test_gold.csv",
        }

    def fixture_paths(self) -> dict[str, Path]:
        return {
            "train": self.fixture_dir / "train_fixture.csv",
            "val": self.fixture_dir / "val_fixture.csv",
            "test": self.fixture_dir / "test_fixture.csv",
        }


def _resolve_path(value: str) -> Path:
    p = Path(os.path.expanduser(value))
    if not p.is_absolute():
        p = REPO_ROOT / p
    return p


def load_config(overrides: dict | None = None) -> Config:
    with open(DEFAULT_CONFIG_PATH, "rb") as f:
        cfg = tomllib.load(f)
    if LOCAL_CONFIG_PATH.exists():
        with open(LOCAL_CONFIG_PATH, "rb") as f:
            _deep_update(cfg, tomllib.load(f))
    if overrides:
        _deep_update(cfg, overrides)

    paths = cfg["paths"]
    cols = cfg["columns"]
    params = cfg["params"]

    env = os.environ
    return Config(
        raw_data=_resolve_path(env.get("ORBIS_RAW_DATA", paths["raw_data"])),
        gold_dir=_resolve_path(env.get("ORBIS_GOLD_DIR", paths["gold_dir"])),
        fixture_dir=_resolve_path(env.get("ORBIS_FIXTURE_DIR", paths["fixture_dir"])),
        output_dir=_resolve_path(env.get("ORBIS_OUTPUT_DIR", paths["output_dir"])),
        models_dir=_resolve_path(env.get("ORBIS_MODELS_DIR", paths["models_dir"])),
        reports_dir=_resolve_path(env.get("ORBIS_REPORTS_DIR", paths["reports_dir"])),
        name_col=cols["name_col"],
        country_col=cols["country_col"],
        label_col=cols["label_col"],
        id_col=cols["id_col"],
        legacy_abstain_threshold=float(params["legacy_abstain_threshold"]),
        conformal_alpha=float(params["conformal_alpha"]),
        top_n_countries=int(params["top_n_countries"]),
        random_state=int(params["random_state"]),
        model_choice=str(params["model_choice"]),
    )


def _deep_update(base: dict, extra: dict) -> None:
    for k, v in extra.items():
        if isinstance(v, dict) and isinstance(base.get(k), dict):
            _deep_update(base[k], v)
        else:
            base[k] = v
