// Hash-chained ledger. Proves a record was not altered after capture.
// It does not prove any claim in it.

export async function sha256Hex(text) {
  const digest = await crypto.subtle.digest("SHA-256", new TextEncoder().encode(text));
  return [...new Uint8Array(digest)].map((b) => b.toString(16).padStart(2, "0")).join("");
}

export const canonicalJson = (data) =>
  JSON.stringify(data, Object.keys(data).sort());

function stable(value) {
  if (Array.isArray(value)) return value.map(stable);
  if (value && typeof value === "object")
    return Object.fromEntries(Object.keys(value).sort().map((k) => [k, stable(value[k])]));
  return value;
}
export const stableJson = (data) => JSON.stringify(stable(data));

export class Ledger {
  constructor(entries = []) { this.entries = entries; }

  async append(claim) {
    const previousHash = this.entries.length ? this.entries[this.entries.length - 1].hash : "";
    const spanHash = await sha256Hex(claim.span || "");
    const body = { claim, spanHash, previousHash };
    const hash = await sha256Hex(stableJson(body));
    const entry = { ...body, hash };
    this.entries.push(entry);
    return entry;
  }

  async merkleRoot() {
    if (!this.entries.length) return "";
    let level = this.entries.map((e) => e.hash);
    while (level.length > 1) {
      const next = [];
      for (let i = 0; i < level.length; i += 2)
        next.push(await sha256Hex(level[i] + (level[i + 1] ?? level[i])));
      level = next;
    }
    return level[0];
  }

  async verify() {
    const errors = [];
    let previousHash = "";
    for (const [i, entry] of this.entries.entries()) {
      if (entry.previousHash !== previousHash) errors.push(`entry ${i}: broken chain`);
      if (entry.spanHash !== await sha256Hex(entry.claim.span || ""))
        errors.push(`entry ${i}: span hash mismatch`);
      const { hash, ...body } = entry;
      if (hash !== await sha256Hex(stableJson(body))) errors.push(`entry ${i}: hash mismatch`);
      previousHash = entry.hash;
    }
    return { ok: errors.length === 0, errors };
  }

  async export() {
    return { format: "axiom-ledger/1", entries: this.entries, merkleRoot: await this.merkleRoot() };
  }

  static async verifyExport(data) {
    if (!data || data.format !== "axiom-ledger/1" || !Array.isArray(data.entries))
      return { ok: false, errors: ["not an axiom-ledger/1 export"] };
    const ledger = new Ledger(data.entries);
    const result = await ledger.verify();
    if (data.merkleRoot !== await ledger.merkleRoot())
      result.errors.push("merkle root mismatch"), result.ok = false;
    return result;
  }
}
