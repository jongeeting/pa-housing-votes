import { defineConfig } from "astro/config";

// A second site built from this repo: the co-sponsorship memo tracker, separate from PA Housing Votes.
// Built with `astro build --root memos-site` (see netlify.memos.toml). It reads the same memo feed,
// src/data/memos/memos-feed-2027.json, that the daily triage run rewrites.
export default defineConfig({
  site: "https://pa-memo-tracker.netlify.app",
});
