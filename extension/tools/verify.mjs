#!/usr/bin/env node
// Offline verifier: node tools/verify.mjs axiom-ledger-export.json
import { readFile } from "node:fs/promises";
import { Ledger } from "../src/ledger.js";

const path = process.argv[2];
if (!path) { console.error("usage: verify.mjs <export.json>"); process.exit(2); }
const result = await Ledger.verifyExport(JSON.parse(await readFile(path, "utf8")));
if (result.ok) console.log("OK: chain and Merkle root recompute. Record unaltered since capture.");
else { console.error("FAILED:", result.errors.join("; ")); process.exit(1); }
