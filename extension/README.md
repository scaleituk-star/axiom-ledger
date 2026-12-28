# Axiom Ledger extension

Catch pages that disagree on numbers, and keep the receipts.

A Manifest V3 Chrome extension shell for Axiom Ledger. Click the toolbar
button, capture the page you are reading, and typed claims (money,
percentages, dates, quantities with units, counts) are extracted locally,
normalised (95°C and 368.15 K are the same temperature), tagged from a
dictionary you control, and stored in a hash-chained ledger in IndexedDB.

It never says a claim is right or wrong. It says only **agrees**,
**disagrees**, or **not comparable**. Untagged claims are never compared.

## Privacy, plainly

- Permissions: `activeTab`, `scripting`, `sidePanel`, `storage`. No host
  permissions, so it can read a page only when you click capture on it.
- Zero network. No account, no telemetry, no model, no fetching.
- Page text is treated as data, never rendered as HTML.
- Export is one JSON file. Delete all wipes the local database in one click.
- The hash chain proves a record was not altered after capture. It does
  not prove any claim in it.

## Load it locally

1. Open `chrome://extensions`, turn on Developer mode.
2. Load unpacked, choose this `extension/` folder.
3. Open a page, click Axiom Ledger, then Capture this page.

## Verify an export offline

```bash
node tools/verify.mjs axiom-ledger-export.json
```

## Tests

```bash
node --test "tests/*.test.mjs"
```

Icons live in `icons/` and are wired in the manifest. Not yet
load-tested in a real Chrome profile.

MIT licence. See [../LICENSE](../LICENSE) and the repository root
for the Python core and limits.
