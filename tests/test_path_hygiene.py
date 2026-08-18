"""No hardcoded absolute home-directory paths in the consolidated package source.

Phase-0 acceptance criterion: paths live in configs/, never in source. The
retired Copy-A pipeline under legacy/ is excluded on purpose (it is archived,
not maintained, and its hardcoded paths are part of the record of what was wrong).
"""

from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
SCAN_DIRS = ["orbis", "configs", "app", "tests", "scripts"]
HOME_PREFIX = "/" + "Users/"  # split so this file is not its own false positive
SELF = Path(__file__).name


def test_no_hardcoded_user_paths():
    offenders = []
    for d in SCAN_DIRS:
        for p in (REPO / d).rglob("*"):
            if p.suffix not in {".py", ".toml", ".yml", ".yaml", ".cfg"}:
                continue
            if p.name == SELF:
                continue
            text = p.read_text(encoding="utf-8", errors="ignore")
            for line in text.splitlines():
                stripped = line.lstrip()
                # skip comment / docstring prose mentioning the prefix
                if stripped.startswith("#") or stripped.startswith('"'):
                    continue
                if HOME_PREFIX in line:
                    offenders.append(f"{p.relative_to(REPO)}: {line.strip()}")
    assert not offenders, f"hardcoded home paths found: {offenders}"
