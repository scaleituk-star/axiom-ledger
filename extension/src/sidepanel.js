import { extractClaims, findDisagreements } from "./claims.js";
import { Ledger } from "./ledger.js";
import { loadEntries, saveEntries, wipeAll } from "./store.js";

// Page text is untrusted data. It is only ever rendered with textContent.
const el = (id) => document.getElementById(id);
let ledger = new Ledger(await loadEntries().catch(() => []));

function render() {
  const claims = ledger.entries.map((e) => e.claim);
  const list = el("claims"); list.replaceChildren();
  for (const c of claims) {
    const li = document.createElement("li");
    li.textContent = `${c.entity || "untagged"} / ${c.attribute || "-"}: ${c.value} ${c.unit} (${c.kind})`;
    const small = document.createElement("small");
    small.textContent = ` ${c.span} — ${c.sourceUrl}`;
    li.append(small); list.append(li);
  }
  const disagreements = findDisagreements(claims);
  const dlist = el("disagreements"); dlist.replaceChildren();
  for (const d of disagreements) {
    const li = document.createElement("li"); li.className = "disagrees";
    li.textContent = `${d.left.entity} / ${d.left.attribute}: ${d.left.value} ${d.left.unit} vs ${d.right.value} ${d.right.unit}. ${d.reason}.`;
    const small = document.createElement("small");
    small.textContent = ` ${d.left.span} | ${d.right.span}`;
    li.append(small); dlist.append(li);
  }
  el("status").textContent = `${claims.length} claims captured, ${disagreements.length} disagreements.`;
}

el("capture").addEventListener("click", async () => {
  let dictionary = null;
  try { dictionary = JSON.parse(el("dictionary").value || "null"); }
  catch { el("status").textContent = "Dictionary is not valid JSON. Nothing captured."; return; }
  const [tab] = await chrome.tabs.query({ active: true, currentWindow: true });
  if (!tab?.id) return;
  const [{ result }] = await chrome.scripting.executeScript({
    target: { tabId: tab.id },
    func: () => {
      const selection = String(window.getSelection() || "").trim();
      return { text: selection || document.body.innerText.slice(0, 200000),
               url: location.href, title: document.title };
    },
  });
  const claims = extractClaims(result.text, dictionary,
    { url: result.url, title: result.title, capturedAt: new Date().toISOString() });
  for (const claim of claims) await ledger.append(claim);
  await saveEntries(ledger.entries);
  render();
});

el("export").addEventListener("click", async () => {
  const data = JSON.stringify(await ledger.export(), null, 2);
  const url = URL.createObjectURL(new Blob([data], { type: "application/json" }));
  const a = document.createElement("a");
  a.href = url; a.download = "axiom-ledger-export.json"; a.click();
  URL.revokeObjectURL(url);
});

el("wipe").addEventListener("click", async () => {
  await wipeAll();
  ledger = new Ledger();
  render();
});

render();
