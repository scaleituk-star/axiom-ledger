"""Typed claim extraction, canonicalisation and contradiction checks.

Axiom Ledger never says a claim is true or false. It only reports whether
two captured claims agree, disagree, or are not comparable.
"""
from __future__ import annotations

import hashlib
import json
import re
from dataclasses import asdict, dataclass, field
from datetime import date, datetime, timezone
from decimal import Decimal, InvalidOperation
from typing import Any, Iterable

AGREES = "agrees"
DISAGREES = "disagrees"
NOT_COMPARABLE = "not comparable"

# canonical unit -> (dimension, factor to canonical, offset)
# Temperature handled separately because of offsets.
_UNITS: dict[str, tuple[str, str, Decimal]] = {
    # mass -> kg
    "kg": ("mass", "kg", Decimal("1")), "kilogram": ("mass", "kg", Decimal("1")),
    "kilograms": ("mass", "kg", Decimal("1")), "g": ("mass", "kg", Decimal("0.001")),
    "gram": ("mass", "kg", Decimal("0.001")), "grams": ("mass", "kg", Decimal("0.001")),
    "lb": ("mass", "kg", Decimal("0.45359237")), "lbs": ("mass", "kg", Decimal("0.45359237")),
    "pound": ("mass", "kg", Decimal("0.45359237")), "pounds": ("mass", "kg", Decimal("0.45359237")),
    "tonne": ("mass", "kg", Decimal("1000")), "tonnes": ("mass", "kg", Decimal("1000")),
    # length -> m
    "m": ("length", "m", Decimal("1")), "metre": ("length", "m", Decimal("1")),
    "metres": ("length", "m", Decimal("1")), "meter": ("length", "m", Decimal("1")),
    "meters": ("length", "m", Decimal("1")), "km": ("length", "m", Decimal("1000")),
    "cm": ("length", "m", Decimal("0.01")), "mm": ("length", "m", Decimal("0.001")),
    "mile": ("length", "m", Decimal("1609.344")), "miles": ("length", "m", Decimal("1609.344")),
    "ft": ("length", "m", Decimal("0.3048")), "feet": ("length", "m", Decimal("0.3048")),
    "inch": ("length", "m", Decimal("0.0254")), "inches": ("length", "m", Decimal("0.0254")),
    # volume -> litre
    "l": ("volume", "litre", Decimal("1")), "litre": ("volume", "litre", Decimal("1")),
    "litres": ("volume", "litre", Decimal("1")), "liter": ("volume", "litre", Decimal("1")),
    "liters": ("volume", "litre", Decimal("1")), "ml": ("volume", "litre", Decimal("0.001")),
    # time duration -> seconds
    "second": ("duration", "second", Decimal("1")), "seconds": ("duration", "second", Decimal("1")),
    "minute": ("duration", "second", Decimal("60")), "minutes": ("duration", "second", Decimal("60")),
    "hour": ("duration", "second", Decimal("3600")), "hours": ("duration", "second", Decimal("3600")),
    "day": ("duration", "second", Decimal("86400")), "days": ("duration", "second", Decimal("86400")),
}
_TEMP = {"°c": "C", "celsius": "C", "°f": "F", "fahrenheit": "F", "k": "K", "kelvin": "K"}
_CURRENCIES = {"£": "GBP", "$": "USD", "€": "EUR", "gbp": "GBP", "usd": "USD", "eur": "EUR"}
_MULT = {"k": Decimal("1000"), "m": Decimal("1000000"), "bn": Decimal("1000000000"),
         "thousand": Decimal("1000"), "million": Decimal("1000000"), "billion": Decimal("1000000000")}
_MONTHS = {m: i + 1 for i, m in enumerate(
    ["january", "february", "march", "april", "may", "june", "july",
     "august", "september", "october", "november", "december"])}
_MONTHS.update({m[:3]: v for m, v in list(_MONTHS.items())})


def _dec(text: str) -> Decimal:
    return Decimal(text.replace(",", "").strip())


def _num_str(value: Decimal) -> str:
    value = value.normalize() if value == value.to_integral() or value != 0 else value
    return format(value, "f")


@dataclass(frozen=True)
class TypedClaim:
    kind: str                      # money | percent | date | quantity | count
    raw: str                       # exact text as captured
    value: str                     # canonical value (decimal string or ISO date)
    unit: str = ""                 # canonical unit / currency / dimension unit
    entity: str = ""               # empty = untagged, never compared
    attribute: str = ""
    span: str = ""                 # surrounding sentence
    source_url: str = ""
    source_title: str = ""
    captured_at: str = ""

    @property
    def tagged(self) -> bool:
        return bool(self.entity and self.attribute)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "TypedClaim":
        return cls(**{k: str(data.get(k, "")) for k in cls.__dataclass_fields__})


def canonical_temperature(value: Decimal, scale: str) -> Decimal:
    """Return kelvin."""
    if scale == "K":
        return value
    if scale == "C":
        return value + Decimal("273.15")
    if scale == "F":
        return (value - Decimal("32")) * Decimal("5") / Decimal("9") + Decimal("273.15")
    raise ValueError(f"unknown temperature scale {scale!r}")


def parse_money(text: str) -> tuple[Decimal, str] | None:
    m = re.fullmatch(r"\s*([£$€])\s*([\d,]+(?:\.\d+)?)\s*(k|m|bn|thousand|million|billion)?\s*", text, re.I)
    if m:
        amount = _dec(m.group(2)) * _MULT.get((m.group(3) or "").lower(), Decimal(1))
        return amount, _CURRENCIES[m.group(1)]
    m = re.fullmatch(r"\s*([\d,]+(?:\.\d+)?)\s*(k|m|bn|thousand|million|billion)?\s*(gbp|usd|eur)\s*", text, re.I)
    if m:
        amount = _dec(m.group(1)) * _MULT.get((m.group(2) or "").lower(), Decimal(1))
        return amount, _CURRENCIES[m.group(3).lower()]
    return None


def parse_date(text: str) -> date | None:
    t = text.strip().lower().replace(",", " ")
    t = re.sub(r"\s+", " ", t)
    m = re.fullmatch(r"(\d{4})-(\d{2})-(\d{2})", t)
    if m:
        try:
            return date(int(m.group(1)), int(m.group(2)), int(m.group(3)))
        except ValueError:
            return None
    m = re.fullmatch(r"(\d{1,2})(?:st|nd|rd|th)? ([a-z]+) (\d{4})", t)
    if m and m.group(2) in _MONTHS:
        try:
            return date(int(m.group(3)), _MONTHS[m.group(2)], int(m.group(1)))
        except ValueError:
            return None
    m = re.fullmatch(r"([a-z]+) (\d{1,2})(?:st|nd|rd|th)? (\d{4})", t)
    if m and m.group(1) in _MONTHS:
        try:
            return date(int(m.group(3)), _MONTHS[m.group(1)], int(m.group(2)))
        except ValueError:
            return None
    # UK order dd/mm/yyyy only; ambiguous slash dates are not guessed at
    # beyond this documented rule.
    m = re.fullmatch(r"(\d{1,2})/(\d{1,2})/(\d{4})", t)
    if m:
        try:
            return date(int(m.group(3)), int(m.group(2)), int(m.group(1)))
        except ValueError:
            return None
    return None


_MONEY_RE = re.compile(
    r"[£$€]\s*[\d,]+(?:\.\d+)?\s*(?:k|m|bn|thousand|million|billion)?\b"
    r"|[\d,]+(?:\.\d+)?\s*(?:k|m|bn|thousand|million|billion)?\s*(?:GBP|USD|EUR)\b", re.I)
_PERCENT_RE = re.compile(r"[\d,]+(?:\.\d+)?\s*(?:%|percent\b|per cent\b)", re.I)
_DATE_RE = re.compile(
    r"\b\d{4}-\d{2}-\d{2}\b"
    r"|\b\d{1,2}(?:st|nd|rd|th)?\s+(?:January|February|March|April|May|June|July|August|September|October|November|December|Jan|Feb|Mar|Apr|Jun|Jul|Aug|Sep|Oct|Nov|Dec)\s+\d{4}\b"
    r"|\b(?:January|February|March|April|May|June|July|August|September|October|November|December|Jan|Feb|Mar|Apr|Jun|Jul|Aug|Sep|Oct|Nov|Dec)\s+\d{1,2}(?:st|nd|rd|th)?,?\s+\d{4}\b"
    r"|\b\d{1,2}/\d{1,2}/\d{4}\b", re.I)
_QTY_RE = re.compile(
    r"(-?[\d,]+(?:\.\d+)?)\s*(°C|°F|Celsius|Fahrenheit|Kelvin|(?-i:K)|"
    + "|".join(sorted((re.escape(u) for u in _UNITS), key=len, reverse=True))
    + r")\b", re.I)
_COUNT_RE = re.compile(r"\b([\d,]+)\s+(employees|staff|people|users|customers|members|students|workers|jobs|homes|units)\b", re.I)


def _tag(sentence: str, dictionary: dict | None) -> tuple[str, str]:
    """Tag from a user dictionary. No dictionary match = untagged.

    Format: {"Acme Ltd": {"aliases": ["Acme"],
             "attributes": {"price": ["price", "cost"],
                            "headcount": ["staff", "employees"]}}}
    """
    if not dictionary:
        return "", ""
    low = sentence.lower()
    best: tuple[int, str, str] = (-1, "", "")
    for entity, spec in dictionary.items():
        names = [entity] + list(spec.get("aliases", []))
        if not any(re.search(rf"\b{re.escape(n.lower())}\b", low) for n in names):
            continue
        for attribute, keywords in spec.get("attributes", {}).items():
            for kw in keywords:
                pos = low.rfind(kw.lower())
                if pos > best[0]:
                    best = (pos, entity, attribute)
        if best[1] != entity:
            best = max(best, (0, entity, ""), key=lambda x: x[0])
    return best[1], best[2]


def extract_claims(text: str, dictionary: dict | None = None, *,
                   source_url: str = "", source_title: str = "",
                   captured_at: str = "") -> list[TypedClaim]:
    """Deterministically extract typed claims from plain text.

    Overlapping matches are resolved in order money, date, percent,
    quantity, count, so a date is never also read as a count.
    """
    captured_at = captured_at or datetime.now(timezone.utc).isoformat()
    claims: list[TypedClaim] = []
    sentences = re.split(r"(?<=[.!?])\s+|\n+", text)
    for sentence in sentences:
        sentence = sentence.strip()
        if not sentence:
            continue
        entity, attribute = _tag(sentence, dictionary)
        taken: list[tuple[int, int]] = []

        def free(m: re.Match) -> bool:
            return not any(m.start() < end and start < m.end() for start, end in taken)

        def add(m: re.Match, kind: str, value: str, unit: str = "") -> None:
            taken.append((m.start(), m.end()))
            claims.append(TypedClaim(
                kind=kind, raw=m.group(0).strip(), value=value, unit=unit,
                entity=entity, attribute=attribute, span=sentence,
                source_url=source_url, source_title=source_title,
                captured_at=captured_at))

        for m in _MONEY_RE.finditer(sentence):
            parsed = parse_money(m.group(0))
            if parsed and free(m):
                add(m, "money", _num_str(parsed[0]), parsed[1])
        for m in _DATE_RE.finditer(sentence):
            parsed_d = parse_date(m.group(0))
            if parsed_d and free(m):
                add(m, "date", parsed_d.isoformat())
        for m in _PERCENT_RE.finditer(sentence):
            if free(m):
                num = re.match(r"[\d,]+(?:\.\d+)?", m.group(0))
                add(m, "percent", _num_str(_dec(num.group(0))), "%")
        for m in _QTY_RE.finditer(sentence):
            if not free(m):
                continue
            unit_raw = m.group(2).lower()
            try:
                amount = _dec(m.group(1))
            except InvalidOperation:
                continue
            if unit_raw in _TEMP:
                add(m, "quantity", _num_str(canonical_temperature(amount, _TEMP[unit_raw])), "K")
            elif unit_raw in _UNITS:
                _dim, canonical, factor = _UNITS[unit_raw]
                add(m, "quantity", _num_str(amount * factor), canonical)
        for m in _COUNT_RE.finditer(sentence):
            if free(m):
                add(m, "count", _num_str(_dec(m.group(1))), m.group(2).lower())
    return claims


@dataclass(frozen=True)
class Comparison:
    result: str            # agrees | disagrees | not comparable
    reason: str
    left: TypedClaim
    right: TypedClaim


def compare(left: TypedClaim, right: TypedClaim, *,
            relative_tolerance: Decimal = Decimal("0.005"),
            percent_tolerance: Decimal = Decimal("0.1")) -> Comparison:
    """Compare two claims. Abstains unless clearly comparable."""
    def nc(reason: str) -> Comparison:
        return Comparison(NOT_COMPARABLE, reason, left, right)

    if not (left.tagged and right.tagged):
        return nc("one or both claims are untagged")
    if left.entity.lower() != right.entity.lower():
        return nc("different entities")
    if left.attribute.lower() != right.attribute.lower():
        return nc("different attributes")
    if left.kind != right.kind:
        return nc(f"different kinds: {left.kind} vs {right.kind}")
    if left.kind == "date":
        if left.value == right.value:
            return Comparison(AGREES, f"same date {left.value}", left, right)
        return Comparison(DISAGREES, f"dates differ: {left.value} vs {right.value}", left, right)
    if left.unit != right.unit:
        # Counts of different nouns and money in different currencies are
        # not converted by guessing.
        return nc(f"different units: {left.unit or '-'} vs {right.unit or '-'}")
    try:
        a, b = Decimal(left.value), Decimal(right.value)
    except InvalidOperation:
        return nc("values are not numeric")
    if a == b:
        return Comparison(AGREES, f"same canonical value {left.value} {left.unit}".strip(), left, right)
    diff = abs(a - b)
    if left.kind == "percent":
        if diff <= percent_tolerance:
            return Comparison(AGREES, f"within {percent_tolerance} percentage points", left, right)
        return Comparison(DISAGREES, f"percentages differ by {diff} points", left, right)
    scale = max(abs(a), abs(b))
    if scale and diff / scale <= relative_tolerance:
        return Comparison(AGREES, f"within {relative_tolerance * 100}% rounding tolerance", left, right)
    return Comparison(DISAGREES,
                      f"canonical values differ: {left.value} vs {right.value} {left.unit}".strip(),
                      left, right)


def find_disagreements(claims: Iterable[TypedClaim]) -> list[Comparison]:
    claims = list(claims)
    out: list[Comparison] = []
    for i, left in enumerate(claims):
        for right in claims[i + 1:]:
            result = compare(left, right)
            if result.result == DISAGREES:
                out.append(result)
    return out


# ---------------------------------------------------------------- ledger

GENESIS = "0" * 64


def _canonical_json(data: Any) -> str:
    return json.dumps(data, sort_keys=True, separators=(",", ":"), ensure_ascii=False)


def _sha(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


@dataclass
class LedgerEntry:
    index: int
    claim: dict[str, Any]
    span_hash: str
    previous_hash: str
    entry_hash: str

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


class Ledger:
    """Append-only hash-chained record of captured claims.

    The chain proves a record matches what was captured and was not
    altered since. It does not prove any claim is true.
    """

    def __init__(self, entries: list[LedgerEntry] | None = None):
        self.entries: list[LedgerEntry] = entries or []

    def append(self, claim: TypedClaim) -> LedgerEntry:
        previous = self.entries[-1].entry_hash if self.entries else GENESIS
        claim_dict = claim.to_dict()
        span_hash = _sha(claim.span or claim.raw)
        entry_hash = _sha(_canonical_json({
            "index": len(self.entries), "claim": claim_dict,
            "span_hash": span_hash, "previous_hash": previous}))
        entry = LedgerEntry(len(self.entries), claim_dict, span_hash, previous, entry_hash)
        self.entries.append(entry)
        return entry

    def extend(self, claims: Iterable[TypedClaim]) -> None:
        for claim in claims:
            self.append(claim)

    def merkle_root(self) -> str:
        if not self.entries:
            return GENESIS
        level = [e.entry_hash for e in self.entries]
        while len(level) > 1:
            if len(level) % 2:
                level.append(level[-1])
            level = [_sha(level[i] + level[i + 1]) for i in range(0, len(level), 2)]
        return level[0]

    def verify(self) -> tuple[bool, list[str]]:
        errors: list[str] = []
        previous = GENESIS
        for position, entry in enumerate(self.entries):
            if entry.index != position:
                errors.append(f"entry {position}: index is {entry.index}")
            if entry.previous_hash != previous:
                errors.append(f"entry {position}: previous_hash does not match chain")
            claim = TypedClaim.from_dict(entry.claim)
            if entry.span_hash != _sha(claim.span or claim.raw):
                errors.append(f"entry {position}: span_hash mismatch")
            expected = _sha(_canonical_json({
                "index": entry.index, "claim": entry.claim,
                "span_hash": entry.span_hash, "previous_hash": entry.previous_hash}))
            if entry.entry_hash != expected:
                errors.append(f"entry {position}: entry_hash mismatch (record altered)")
            previous = entry.entry_hash
        return (not errors), errors

    def claims(self) -> list[TypedClaim]:
        return [TypedClaim.from_dict(e.claim) for e in self.entries]

    def export(self) -> dict[str, Any]:
        return {"format": "axiom-ledger/1",
                "entries": [e.to_dict() for e in self.entries],
                "merkle_root": self.merkle_root()}

    @classmethod
    def from_export(cls, data: dict[str, Any]) -> "Ledger":
        if data.get("format") != "axiom-ledger/1":
            raise ValueError("not an axiom-ledger/1 export")
        return cls([LedgerEntry(**e) for e in data.get("entries", [])])

    def verify_export(self, data: dict[str, Any]) -> tuple[bool, list[str]]:
        ok, errors = self.verify()
        if data.get("merkle_root") != self.merkle_root():
            errors.append("merkle_root mismatch")
            ok = False
        return ok, errors
