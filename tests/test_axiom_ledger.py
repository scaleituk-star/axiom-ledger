import copy
import json
from decimal import Decimal

import pytest

from axiom_ledger import (AGREES, DISAGREES, NOT_COMPARABLE, Ledger, TypedClaim,
                          canonical_temperature, compare, extract_claims,
                          find_disagreements, parse_date, parse_money)
from axiom_ledger.cli import main

DICT = {"Acme Ltd": {"aliases": ["Acme"], "attributes": {
    "price": ["price", "costs"], "headcount": ["staff", "employees"],
    "temperature": ["temperature", "heated to"],
    "launch date": ["launch", "launches"], "share": ["share"]}}}


def claim(kind, value, unit="", entity="Acme Ltd", attribute="price", raw="x"):
    return TypedClaim(kind=kind, raw=raw, value=value, unit=unit,
                      entity=entity, attribute=attribute, span="s")


# parsing / canonicalisation -------------------------------------------------
def test_money_multipliers_and_currencies():
    assert parse_money("£1,200") == (Decimal("1200"), "GBP")
    assert parse_money("£1.2k") == (Decimal("1200.0"), "GBP")
    assert parse_money("$2 million") == (Decimal("2000000"), "USD")
    assert parse_money("500 EUR") == (Decimal("500"), "EUR")
    assert parse_money("not money") is None


def test_dates_all_formats_agree():
    assert parse_date("1 March 2027").isoformat() == "2027-03-01"
    assert parse_date("March 1, 2027").isoformat() == "2027-03-01"
    assert parse_date("2027-03-01").isoformat() == "2027-03-01"
    assert parse_date("01/03/2027").isoformat() == "2027-03-01"  # UK order
    assert parse_date("31 February 2027") is None


def test_temperature_unit_trap_agrees():
    # 95C and 368.15K are the same temperature; neural checkers fail here.
    assert canonical_temperature(Decimal("95"), "C") == Decimal("368.15")
    a = extract_claims("Acme temperature heated to 95°C.", DICT)[0]
    b = extract_claims("Acme temperature heated to 368.15 K.", DICT)[0]
    assert compare(a, b).result == AGREES
    f = extract_claims("Acme temperature heated to 212°F.", DICT)[0]
    c = extract_claims("Acme temperature heated to 100°C.", DICT)[0]
    assert compare(f, c).result == AGREES


def test_mass_and_length_canonicalisation():
    a = extract_claims("Acme price weight 1 kg.", DICT)
    kg = [x for x in a if x.kind == "quantity"][0]
    g = [x for x in extract_claims("Acme price weight 1000 g.", DICT)
         if x.kind == "quantity"][0]
    assert compare(kg, g).result == AGREES


def test_extraction_kinds_and_tagging():
    claims = extract_claims(
        "Acme Ltd price is £1,200. Acme has 50 staff. "
        "Acme share is 25%. Acme launch date is 1 March 2027.", DICT)
    kinds = {c.kind for c in claims}
    assert kinds == {"money", "count", "percent", "date"}
    assert all(c.tagged for c in claims)


def test_untagged_claims_never_compared():
    claims = extract_claims("The price is £10. The price is £99.")
    assert claims and all(not c.tagged for c in claims)
    assert find_disagreements(claims) == []
    assert compare(claims[0], claims[1]).result == NOT_COMPARABLE


# comparison -----------------------------------------------------------------
def test_disagreement_price_date_headcount():
    a = extract_claims("Acme Ltd price is £1,200. Acme has 50 staff. "
                       "Acme launch date is 1 March 2027.", DICT)
    b = extract_claims("Acme Ltd price is £1,450. Acme has 50 employees. "
                       "Acme launches on 2027-04-01.", DICT)
    disagreements = find_disagreements(a + b)
    attributes = {d.left.attribute for d in disagreements}
    assert attributes == {"price", "launch date"}  # headcount agrees


def test_rounding_tolerance_and_percent_tolerance():
    assert compare(claim("money", "1000", "GBP"),
                   claim("money", "1004", "GBP")).result == AGREES
    assert compare(claim("money", "1000", "GBP"),
                   claim("money", "1100", "GBP")).result == DISAGREES
    assert compare(claim("percent", "25", "%", attribute="share"),
                   claim("percent", "25.05", "%", attribute="share")).result == AGREES
    assert compare(claim("percent", "25", "%", attribute="share"),
                   claim("percent", "30", "%", attribute="share")).result == DISAGREES


def test_not_comparable_cases():
    assert compare(claim("money", "10", "GBP"),
                    claim("money", "10", "USD")).result == NOT_COMPARABLE
    assert compare(claim("money", "10", "GBP"),
                    claim("count", "10", "staff")).result == NOT_COMPARABLE
    assert compare(claim("money", "10", "GBP", entity="Other Ltd"),
                    claim("money", "10", "GBP")).result == NOT_COMPARABLE
    assert compare(claim("count", "10", "staff", attribute="headcount"),
                    claim("count", "10", "users", attribute="headcount")).result == NOT_COMPARABLE


def test_never_true_or_false():
    results = {compare(claim("money", "1", "GBP"), claim("money", "2", "GBP")).result,
               compare(claim("money", "1", "GBP"), claim("money", "1", "GBP")).result}
    assert results <= {AGREES, DISAGREES, NOT_COMPARABLE}


# ledger ---------------------------------------------------------------------
def make_ledger():
    ledger = Ledger()
    ledger.extend(extract_claims(
        "Acme Ltd price is £1,200. Acme has 50 staff.", DICT,
        source_url="https://example.invalid/a", captured_at="2026-12-22T00:00:00+00:00"))
    return ledger


def test_hash_chain_and_merkle_verify():
    ledger = make_ledger()
    ok, errors = ledger.verify()
    assert ok and errors == []
    exported = ledger.export()
    restored = Ledger.from_export(copy.deepcopy(exported))
    ok, errors = restored.verify_export(exported)
    assert ok and errors == []
    assert restored.merkle_root() == ledger.merkle_root()


def test_tampering_is_detected():
    exported = make_ledger().export()
    tampered = copy.deepcopy(exported)
    tampered["entries"][0]["claim"]["value"] = "1"
    ok, errors = Ledger.from_export(tampered).verify_export(tampered)
    assert not ok and errors


def test_reordering_is_detected():
    exported = make_ledger().export()
    exported["entries"].reverse()
    ok, _ = Ledger.from_export(exported).verify()
    assert not ok


def test_empty_ledger():
    ledger = Ledger()
    assert ledger.verify() == (True, [])
    assert ledger.merkle_root() == "0" * 64


def test_cli_demo_and_verify(tmp_path, capsys):
    assert main(["demo"]) == 0
    out = capsys.readouterr().out
    assert "DISAGREES" in out and "does not prove any claim is true" in out
    path = tmp_path / "ledger.json"
    path.write_text(json.dumps(make_ledger().export()))
    assert main(["verify", str(path)]) == 0
    bad = json.loads(path.read_text())
    bad["entries"][0]["claim"]["raw"] = "£1"
    path.write_text(json.dumps(bad))
    assert main(["verify", str(path)]) == 1
