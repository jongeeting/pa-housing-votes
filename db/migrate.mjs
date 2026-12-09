// Apply db/schema.sql to the Neon database in DATABASE_URL. Safe to re-run.
//   DATABASE_URL=postgres://... node db/migrate.mjs
import { readFileSync } from "node:fs";
import { neon } from "@neondatabase/serverless";

const url = process.env.DATABASE_URL;
if (!url) {
  console.error("Set DATABASE_URL to the Neon connection string.");
  process.exit(1);
}
const sql = neon(url);
const schema = readFileSync(new URL("./schema.sql", import.meta.url), "utf8");
// neon() runs one statement per call; split on the semicolons that end statements.
for (const stmt of schema.split(/;\s*\n/).map((s) => s.trim()).filter(Boolean)) {
  await sql.query(stmt);
}
console.log("Schema applied.");
