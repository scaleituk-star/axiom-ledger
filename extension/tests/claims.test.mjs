import { test } from "node:test";
import assert from "node:assert/strict";
import { extractClaims, compare, findDisagreements } from "../src/claims.js";
import { Ledger } from "../src/ledger.js";

const dict = { "Acme Ltd": { price: ["price"], "launch date": ["launch"], headcount: ["employees"] } };
const page = (text) => extractClaims(text, dict, { url: "https://example.test", title: "t" });

test("unit equivalence trap: 95C agrees with 368.15K", () => {
  const [a] = page("Acme Ltd price sensor reads 95°C.");
  const [b] = page("Acme Ltd price sensor reads 368.15 K.");
  assert.equal(compare(a, b).state, "agrees");
});

test("money, date and headcount extraction with tags", () => {
  const claims = page("Acme Ltd price is £1,200. Acme Ltd launch is 12 Jan 2027. Acme Ltd has 120 employees.");
  assert.deepEqual(claims.map((c) => [c.kind, c.value, c.unit]),
    [["money", "1200", "GBP"], ["date", "2027-01-12", ""], ["count", "120", "employees"]]);
});

test("disagreement flagged, untagged never compared", () => {
  const a = page("Acme Ltd price is £1,200.");
  const b = page("Acme Ltd price is £1,450.");
  assert.equal(findDisagreements([...a, ...b]).length, 1);
  const untagged = extractClaims("The price is £9,999.");
  assert.equal(compare(a[0], untagged[0]).state, "not comparable");
});

test("currency mismatch is not comparable, percent tolerance holds", () => {
  const [gbp] = page("Acme Ltd price is £100.");
  const [usd] = page("Acme Ltd price is $100.");
  assert.equal(compare(gbp, usd).state, "not comparable");
  const [p1] = extractClaims("Acme Ltd price rose 10.0%.", { "Acme Ltd": { price: ["price"] } });
  const [p2] = extractClaims("Acme Ltd price rose 10.05%.", { "Acme Ltd": { price: ["price"] } });
  assert.equal(compare(p1, p2).state, "agrees");
});

test("ledger chain verifies and tampering is caught", async () => {
  const ledger = new Ledger();
  for (const c of page("Acme Ltd price is £1,200. Acme Ltd launch is 2027-01-12."))
    await ledger.append(c);
  const exported = await ledger.export();
  assert.equal((await Ledger.verifyExport(exported)).ok, true);
  exported.entries[0].claim.value = "1";
  assert.equal((await Ledger.verifyExport(exported)).ok, false);
});
