"""Regression test for the UAB / SIA prefix bug documented in the audit.

The audit (AUDIT_REPORT.md, "Real bug found") recorded 92 Lithuanian UAB-prefix
company names misclassified as individual because "UAB " was present only as a
suffix, not as a prefix. The v2 rule engine already lists "UAB " and "SIA " in
COMPANY_PREFIXES; this test pins that fix so it can never silently regress.
"""

from orbis import rules
from orbis.rules import classify_rule


def test_uab_prefix_is_company():
    # "UAB COMPANY" -- Lithuanian LLC in prefix form -- must be company, not individual.
    cat, _, _ = classify_rule("UAB VILNIUS LOGISTIKA")
    assert cat == "company", "UAB prefix regressed to non-company"


def test_sia_prefix_is_company():
    # "SIA COMPANY" -- Latvian LLC in prefix form.
    cat, _, _ = classify_rule("SIA RIGA TRADE")
    assert cat == "company", "SIA prefix regressed to non-company"


def test_uab_and_sia_are_registered_prefixes():
    assert "UAB " in rules.COMPANY_PREFIXES
    assert "SIA " in rules.COMPANY_PREFIXES


def test_uab_prefix_not_swallowed_by_individual_titles():
    # The specific failure mode from the audit: prefix-form UAB names slipping
    # through to the individual title path. Assert it lands as company first.
    for name in ["UAB ALFA", "UAB BETA STATYBOS", "SIA GAMMA SERVISS"]:
        cat, score, prov = classify_rule(name)
        assert cat == "company"
        assert score == 1.0
