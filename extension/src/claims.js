// Typed claim extraction and comparison. Deterministic, no network,
// no model. Output states only: agrees, disagrees, not comparable.

export const AGREES = "agrees";
export const DISAGREES = "disagrees";
export const NOT_COMPARABLE = "not comparable";

const MONEY = { "£": "GBP", "$": "USD", "€": "EUR" };
const UNITS = {
  kg: ["mass", "g", 1000], g: ["mass", "g", 1], mg: ["mass", "g", 0.001],
  km: ["length", "m", 1000], m: ["length", "m", 1], cm: ["length", "m", 0.01],
  mm: ["length", "m", 0.001], l: ["volume", "ml", 1000], ml: ["volume", "ml", 1],
};
const MONTHS = { jan:1,feb:2,mar:3,apr:4,may:5,jun:6,jul:7,aug:8,sep:9,oct:10,nov:11,dec:12 };

const num = (s) => Number(s.replace(/,/g, ""));
const round = (v) => Math.round(v * 1e6) / 1e6;

export function canonicalTemperature(value, scale) {
  if (scale === "K") return round(value);
  if (scale === "F") return round((value - 32) * 5 / 9 + 273.15);
  return round(value + 273.15); // C
}

function isoDate(y, m, d) {
  const dt = new Date(Date.UTC(y, m - 1, d));
  if (dt.getUTCFullYear() !== y || dt.getUTCMonth() !== m - 1 || dt.getUTCDate() !== d) return null;
  return dt.toISOString().slice(0, 10);
}

function tagFor(sentence, dictionary) {
  if (!dictionary) return { entity: "", attribute: "" };
  const lower = sentence.toLowerCase();
  for (const [entity, attrs] of Object.entries(dictionary)) {
    if (!lower.includes(entity.toLowerCase())) continue;
    for (const [attribute, keywords] of Object.entries(attrs || {})) {
      if ((keywords || []).some((k) => lower.includes(String(k).toLowerCase()))) {
        return { entity, attribute };
      }
    }
    return { entity, attribute: "" };
  }
  return { entity: "", attribute: "" };
}

export function extractClaims(text, dictionary = null, source = {}) {
  const claims = [];
  const taken = [];
  const free = (start, end) => !taken.some(([a, b]) => start < b && end > a);
  const sentenceAt = (i) => {
    const start = Math.max(text.lastIndexOf(".", i), text.lastIndexOf("\n", i)) + 1;
    let end = text.indexOf(".", i); if (end < 0) end = text.length;
    return text.slice(start, end).trim();
  };
  const add = (m, kind, value, unit = "") => {
    const start = m.index, end = m.index + m[0].length;
    if (!free(start, end)) return;
    taken.push([start, end]);
    const span = sentenceAt(start) || m[0];
    const { entity, attribute } = tagFor(span, dictionary);
    claims.push({ kind, value: String(value), unit, entity, attribute,
      span, raw: m[0], sourceUrl: source.url || "", sourceTitle: source.title || "",
      capturedAt: source.capturedAt || new Date().toISOString() });
  };

  for (const m of text.matchAll(/([£$€])\s?([\d,]+(?:\.\d{1,2})?)/g))
    add(m, "money", round(num(m[2])), MONEY[m[1]]);
  for (const m of text.matchAll(/(-?[\d,]+(?:\.\d+)?)\s?°?\s?([CFK])\b/g))
    add(m, "quantity", canonicalTemperature(num(m[1]), m[2]), "K");
  for (const m of text.matchAll(/\b(\d{4})-(\d{2})-(\d{2})\b/g)) {
    const iso = isoDate(+m[1], +m[2], +m[3]); if (iso) add(m, "date", iso);
  }
  for (const m of text.matchAll(/\b(\d{1,2})\s+(Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)[a-z]*\s+(\d{4})\b/gi)) {
    const iso = isoDate(+m[3], MONTHS[m[2].slice(0, 3).toLowerCase()], +m[1]);
    if (iso) add(m, "date", iso);
  }
  for (const m of text.matchAll(/([\d,]+(?:\.\d+)?)\s?%/g))
    add(m, "percent", round(num(m[1])), "%");
  for (const m of text.matchAll(/([\d,]+(?:\.\d+)?)\s?(kg|mg|g|km|cm|mm|m|ml|l)\b/gi)) {
    const [, , base, factor] = UNITS[m[2].toLowerCase()];
    add(m, "quantity", round(num(m[1]) * factor), base);
  }
  for (const m of text.matchAll(/([\d,]+)\s+(employees|staff|people|users|customers|members)\b/gi))
    add(m, "count", num(m[1]), m[2].toLowerCase());

  return claims.sort((a, b) => text.indexOf(a.raw) - text.indexOf(b.raw));
}

export function compare(left, right, { relativeTolerance = 0.005, percentTolerance = 0.1 } = {}) {
  const nc = (reason) => ({ state: NOT_COMPARABLE, reason, left, right });
  if (!left.entity || !left.attribute || !right.entity || !right.attribute)
    return nc("untagged claims are never compared");
  if (left.entity !== right.entity || left.attribute !== right.attribute)
    return nc("different entity or attribute");
  if (left.kind !== right.kind) return nc("different claim kind");
  if (left.unit !== right.unit)
    return nc(`different units (${left.unit || "none"} vs ${right.unit || "none"}), not converted by guessing`);
  if (left.kind === "date")
    return left.value === right.value
      ? { state: AGREES, reason: "same date", left, right }
      : { state: DISAGREES, reason: "different dates", left, right };
  const a = Number(left.value), b = Number(right.value), diff = Math.abs(a - b);
  if (left.kind === "percent" && diff <= percentTolerance)
    return { state: AGREES, reason: `within ${percentTolerance} percentage points`, left, right };
  const scale = Math.max(Math.abs(a), Math.abs(b));
  if (scale === 0 || diff / scale <= relativeTolerance)
    return { state: AGREES, reason: `within ${relativeTolerance * 100}% rounding tolerance`, left, right };
  return { state: DISAGREES, reason: "values differ beyond tolerance", left, right };
}

export function findDisagreements(claims) {
  const out = [];
  for (let i = 0; i < claims.length; i++)
    for (let j = i + 1; j < claims.length; j++) {
      const c = compare(claims[i], claims[j]);
      if (c.state === DISAGREES) out.push(c);
    }
  return out;
}
