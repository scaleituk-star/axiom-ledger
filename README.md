# Axiom Ledger

Catch pages that disagree on numbers, and keep the receipts.

Axiom Ledger extracts typed claims from text you give it — money,
percentages, dates, quantities with units, and counts — normalises them
(95°C and 368.15 K are recognised as the same temperature), and compares
claims about the same entity and attribute across pages. Every capture
goes into a hash-chained ledger you can export and anyone can re-verify
offline.

It never says a claim is true or false. It says only:

- **agrees** — the canonical values match, within a stated tolerance
- **disagrees** — same entity, same attribute, incompatible values
- **not comparable** — untagged, different entity, different kind, or
  different units it will not guess-convert (for example £ vs $)

## Quickstart

```bash
pip install .
axiom-ledger demo
```

The demo captures claims from two fictional pages about the same company
and flags the price and launch-date disagreements, while the headcount
agrees.

Extract from your own text, with a dictionary you control:

```bash
axiom-ledger extract examples/page-a.txt --dictionary examples/dictionary.json --out ledger.json
axiom-ledger verify ledger.json
```

Claims with no entity/attribute tag from your dictionary are stored as
untagged and are never compared. There is no silent guessing.

## What the ledger proves, and what it does not

Each entry holds the normalised claim, the exact span text, source URL
and title, capture time, a span hash, the previous entry hash, and its
own hash. The export carries a Merkle root over the session.

This proves the record matches what was captured and was not altered
since. It does not prove any claim is true.

## Limits, plainly

- Deterministic parsers only. No model, no network, no accounts.
- Slash dates are read in UK order (dd/mm/yyyy). Use ISO dates where
  you can.
- Currencies are never converted. £10 and $10 are not comparable.
- Rounding tolerance is 0.5% by default; percentage tolerance is
  0.1 points. Both are shown in the comparison reason.
- Extraction precision depends on your dictionary. Untagged claims
  abstain by design.

## Python API

```python
from axiom_ledger import Ledger, extract_claims, find_disagreements

dictionary = {"Acme Ltd": {"aliases": ["Acme"], "attributes": {
    "price": ["price"], "headcount": ["staff", "employees"]}}}
ledger = Ledger()
ledger.extend(extract_claims(page_a_text, dictionary, source_url=url_a))
ledger.extend(extract_claims(page_b_text, dictionary, source_url=url_b))
for item in find_disagreements(ledger.claims()):
    print(item.left.entity, item.left.attribute, item.reason)
print(ledger.verify(), ledger.merkle_root())
```

## Demo

```bash
python3 demo/demo.py
```

Two fictional pages, no network. Price and launch date disagree,
headcount agrees, and 95°C agrees with 368.15 K. The ledger chain
verifies at the end.

## Browser extension

`extension/` is a Manifest V3 shell with the same rules: capture on
click only, zero network, agrees / disagrees / not comparable, export
and offline verify. It has not yet been load-tested in a real Chrome
profile.

## Licence

MIT. See [LICENSE](LICENSE).
