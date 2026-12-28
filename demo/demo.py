"""Axiom Ledger demo. Fictional pages, no network, nothing fetched.

Run from the repository root:

    python3 demo/demo.py
"""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from axiom_ledger import Ledger, compare, extract_claims, find_disagreements

DICTIONARY = {
    "Acme Ltd": {"aliases": ["Acme"], "attributes": {
        "price": ["price", "costs"], "headcount": ["staff", "employees"],
        "launch date": ["launch", "launches"], "oven temperature": ["oven"]}},
}
PAGES = [
    ("https://example.invalid/acme-a", "Acme pricing",
     "Acme Ltd price is £1,200. Acme has 50 staff. "
     "Acme launch date is 1 March 2027. The Acme oven runs at 95°C."),
    ("https://example.invalid/acme-b", "Acme profile",
     "Acme Ltd price is £1,450. Acme has 50 staff. "
     "Acme launches on 2027-04-01. The Acme oven runs at 368.15 K."),
]


def main() -> int:
    ledger = Ledger()
    for url, title, text in PAGES:
        ledger.extend(extract_claims(text, DICTIONARY, source_url=url,
                                     source_title=title,
                                     captured_at="2026-12-22T00:00:00+00:00"))
    print(f"Captured {len(ledger.entries)} typed claims from 2 fictional pages.")
    claims = ledger.claims()
    for item in find_disagreements(claims):
        print(f"DISAGREES {item.left.entity} / {item.left.attribute}: "
              f"{item.left.raw} vs {item.right.raw} — {item.reason}")
    agreed = [compare(a, b) for i, a in enumerate(claims) for b in claims[i + 1:]]
    agreed = [c for c in agreed if c.result == "agrees"]
    for item in agreed:
        print(f"AGREES    {item.left.entity} / {item.left.attribute}: "
              f"{item.left.raw} and {item.right.raw} — {item.reason}")
    ok, errors = ledger.verify()
    print(f"Ledger chain valid: {ok}  Merkle root: {ledger.merkle_root()}")
    if errors:
        print("\n".join(errors))
        return 1
    print("This proves the record was not altered. "
          "It does not prove any claim is true.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
