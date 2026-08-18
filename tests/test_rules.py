"""Unit tests for the Stage-1 rule engine.

Covers every keyword/suffix/prefix/title list, priority ordering, and the
provenance split between exact (score 1.0) and heuristic (score < 1.0) matches.
"""

import re

import pytest

from orbis import rules
from orbis.rules import (
    PROVENANCE_RULE_EXACT,
    PROVENANCE_RULE_HEURISTIC,
    classify_rule,
)


# --- government -----------------------------------------------------------
@pytest.mark.parametrize("name", [
    "MINISTRY OF FINANCE",
    "DEPARTMENT OF TRANSPORT",
    "MUNICIPALITY OF ROTTERDAM",
    "BUNDESMINISTERIUM FUER GESUNDHEIT",
    "MINISTERIO DE EDUCACION",
    "CENTRAL BANK OF SOMEWHERE",
    "COMUNE DI MILANO",
    "PREFEITURA DE SAO PAULO",
    "MINISTERSTVO OBORONY",
])
def test_government(name):
    cat, score, prov = classify_rule(name)
    assert cat == "government"
    assert score == 1.0
    assert prov == PROVENANCE_RULE_EXACT


def test_government_soe_prefix():
    cat, score, prov = classify_rule("FGUP KOSMOS")
    assert cat == "government"
    assert prov == PROVENANCE_RULE_EXACT


# --- family_firm ----------------------------------------------------------
@pytest.mark.parametrize("name", [
    "HARGREAVES & SONS LTD",
    "HERMANOS CASTILLO SA",
    "FRATELLI ROSSI E FIGLI",
    "DUPONT ET FILS SARL",
    "KOWALSKI I SYNOWIE",
    "THE ABERNATHY FAMILY TRUST",
    "GEBROEDERS JANSEN",
    "YILMAZ VE OGULLARI",
])
def test_family_firm(name):
    cat, score, prov = classify_rule(name)
    assert cat == "family_firm"
    assert score == 1.0


def test_family_firm_beats_company_suffix():
    # "& SONS LTD" has a company suffix but family_firm has higher priority
    cat, _, _ = classify_rule("HARGREAVES & SONS LTD")
    assert cat == "family_firm"


# --- company: suffixes ----------------------------------------------------
@pytest.mark.parametrize("name", [
    "NORTHWIND TRADING LIMITED",
    "STELLARIS TECHNOLOGIES INC",
    "CEDAR POINT LLC",
    "RHEINTAL MASCHINENBAU GMBH",
    "MERIDIAN CONSULTING SARL",
    "VERDE AGRICOLA SRL",
    "MONTE ROSA SPA",
    "SUNRISE INFOTECH PVT LTD",
    "PACIFICO COMERCIO LTDA",
    "OSLO MARITIME AS",
])
def test_company_suffix_exact(name):
    cat, score, prov = classify_rule(name)
    assert cat == "company"
    assert score == 1.0
    assert prov == PROVENANCE_RULE_EXACT


def test_company_suffix_every_entry_matches():
    # Every declared suffix must classify a name built around it. A trailing
    # comma exercises both the endswith path and the mid-string comma path, so
    # suffixes that carry trailing spaces (e.g. " AE ", " AB ") still match after
    # normalization. Some suffixes double as family keywords (e.g. " & CO."),
    # which legitimately win on priority.
    for sfx in rules.COMPANY_SUFFIXES:
        name = "GLOBALCO" + sfx + ","
        cat, _, _ = classify_rule(name)
        assert cat in {"company", "family_firm", "government"}, (
            f"suffix {sfx!r} did not classify (built {name!r})")


# --- company: prefixes ----------------------------------------------------
@pytest.mark.parametrize("name,expect", [
    ("OOO SEVERNY VETER", "company"),
    ("PAO VOLGA RESURS", "company"),
    ("PT NUSANTARA JAYA", "company"),
    ("CV MITRA SEJAHTERA", "company"),
    ("TOV DNIPRO AGRO", "company"),
    ("ZHONGGUO HAIYANG GROUP", "company"),
])
def test_company_prefix(name, expect):
    cat, _, _ = classify_rule(name)
    assert cat == expect


# --- company: asian sector keywords (heuristic) ---------------------------
def test_company_asian_keyword_is_heuristic():
    cat, score, prov = classify_rule("BEIJING KEJI YOUXIAN GONGSI")
    assert cat == "company"
    assert prov == PROVENANCE_RULE_HEURISTIC
    assert score < 1.0


# --- individual (heuristic) -----------------------------------------------
@pytest.mark.parametrize("name", [
    "MR JONAS ELDERWOOD",
    "DR PRIYA NANDAKUMAR",
    "SHEIKH RASHID AL FALASI",
    "ABDUL RAHMAN BIN OMAR",
    "RAVI S/O KRISHNAN",
])
def test_individual_title_heuristic(name):
    cat, score, prov = classify_rule(name)
    assert cat == "individual"
    assert prov == PROVENANCE_RULE_HEURISTIC
    assert score < 1.0


# --- no match -------------------------------------------------------------
@pytest.mark.parametrize("name", [
    "TATA CONSULTANCY",       # real firm but no legal suffix -> falls to ML
    "RANDOM UNLABELED THING",
    "",
])
def test_no_match_falls_through(name):
    cat, score, prov = classify_rule(name)
    assert cat == ""
    assert prov == ""


# --- provenance never conflates confidences -------------------------------
def test_heuristic_scores_are_tagged():
    # Any score < 1.0 from a rule must carry the heuristic provenance tag.
    samples = ["MR JONAS ELDERWOOD", "BEIJING KEJI YOUXIAN GONGSI",
               "GLOBAL LTD, TRADING DIVISION"]
    for nm in samples:
        cat, score, prov = classify_rule(nm)
        if cat and score < 1.0:
            assert prov == PROVENANCE_RULE_HEURISTIC
