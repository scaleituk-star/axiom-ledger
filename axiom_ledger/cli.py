"""Command line: demo, extract, verify."""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from .core import Ledger, extract_claims, find_disagreements

DEMO_DICTIONARY = {
    "Acme Ltd": {"aliases": ["Acme"], "attributes": {
        "price": ["price", "costs"], "headcount": ["staff", "employees"],
        "launch date": ["launch", "launches"]}},
}
DEMO_PAGES = [
    ("https://example.invalid/acme-a", "Acme pricing",
     "Acme Ltd price is £1,200. Acme has 50 staff. Acme launch date is 1 March 2027."),
    ("https://example.invalid/acme-b", "Acme profile",
     "Acme Ltd price is £1,450. Acme has 50 employees. Acme launches on 2027-04-01."),
]


def demo() -> int:
    ledger = Ledger()
    for url, title, text in DEMO_PAGES:
        ledger.extend(extract_claims(text, DEMO_DICTIONARY,
                                     source_url=url, source_title=title,
                                     captured_at="2026-12-22T00:00:00+00:00"))
    print(f"Captured {len(ledger.entries)} typed claims from 2 pages.")
    for item in find_disagreements(ledger.claims()):
        print(f"DISAGREES {item.left.entity} / {item.left.attribute}: "
              f"{item.left.raw} ({item.left.source_url}) vs "
              f"{item.right.raw} ({item.right.source_url}) — {item.reason}")
    ok, errors = ledger.verify()
    print(f"Ledger chain valid: {ok}  Merkle root: {ledger.merkle_root()}")
    if errors:
        print("\n".join(errors))
        return 1
    print("This proves the record was not altered. It does not prove any claim is true.")
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="axiom-ledger")
    sub = parser.add_subparsers(dest="command")
    sub.add_parser("demo", help="run the two-page disagreement demo")
    p_extract = sub.add_parser("extract", help="extract typed claims from a text file")
    p_extract.add_argument("file")
    p_extract.add_argument("--dictionary", help="JSON entity/attribute dictionary")
    p_extract.add_argument("--out", help="write ledger export JSON here")
    p_verify = sub.add_parser("verify", help="verify an exported ledger offline")
    p_verify.add_argument("file")
    args = parser.parse_args(argv)

    if args.command in (None, "demo"):
        return demo()
    if args.command == "extract":
        dictionary = json.loads(Path(args.dictionary).read_text()) if args.dictionary else None
        claims = extract_claims(Path(args.file).read_text(), dictionary)
        ledger = Ledger()
        ledger.extend(claims)
        for claim in claims:
            tag = f"{claim.entity}/{claim.attribute}" if claim.tagged else "untagged"
            print(f"{claim.kind:8} {claim.raw!r} -> {claim.value} {claim.unit}  [{tag}]")
        for item in find_disagreements(claims):
            print(f"DISAGREES {item.left.entity}/{item.left.attribute}: {item.reason}")
        if args.out:
            Path(args.out).write_text(json.dumps(ledger.export(), indent=2))
            print(f"Wrote {args.out}  Merkle root: {ledger.merkle_root()}")
        return 0
    if args.command == "verify":
        data = json.loads(Path(args.file).read_text())
        ledger = Ledger.from_export(data)
        ok, errors = ledger.verify_export(data)
        print(f"Entries: {len(ledger.entries)}  Valid: {ok}")
        for error in errors:
            print(f"  {error}")
        return 0 if ok else 1
    return 2


if __name__ == "__main__":
    sys.exit(main())
