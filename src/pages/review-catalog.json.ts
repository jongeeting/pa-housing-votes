// The review tool's feed of memos worth reviewing (https://review.buildphillynow.org fetches this every ~10 minutes).
// One entry per memo Jon has accepted into housing-memos-2027.csv; nothing else. The memo triage workflow commits
// new memos and each accept is a commit, so every deploy of this site refreshes the review tool's inbox.
//
// Entry shape matches bpn-review's catalog (catalogs/*.json): ref, kind, label, title, topic, facts{...}.
import type { APIRoute } from "astro";
import accepted from "@/data/memos/housing-memos-2027.csv?raw";
import areas from "@/data/memos/memo-areas-2027.csv?raw";
import feed from "@/data/memos/memos-feed-2027.json";

const SESSION = "2027-2028";

// Minimal CSV reader: quoted fields, doubled quotes, no embedded newlines (true of the triage files).
function parseCsv(text: string): Record<string, string>[] {
  const [head, ...rows] = text
    .trim()
    .split(/\r?\n/)
    .map((line) => {
      const out: string[] = [];
      let cur = "";
      let quoted = false;
      for (let i = 0; i < line.length; i++) {
        const ch = line[i];
        if (quoted) {
          if (ch === '"' && line[i + 1] === '"') {
            cur += '"';
            i++;
          } else if (ch === '"') quoted = false;
          else cur += ch;
        } else if (ch === '"') quoted = true;
        else if (ch === ",") {
          out.push(cur);
          cur = "";
        } else cur += ch;
      }
      out.push(cur);
      return out;
    });
  return rows.map((r) => Object.fromEntries(head.map((h, i) => [h, r[i] ?? ""])));
}

type FeedMemo = { id: string; ch: string; date: string; title: string; sp?: [string, string][] };
const byId = new Map((feed as FeedMemo[]).map((m) => [String(m.id), m]));
// The feed is rebuilt hourly from CPUF; a memo accepted a moment before that run is only in the areas file, which has titles.
const titles = new Map(parseCsv(areas).map((r) => [r.memo_id, r.title]));

export const GET: APIRoute = () => {
  const items = parseCsv(accepted).flatMap((a) => {
    const m = byId.get(a.memo_id);
    const title = m?.title ?? titles.get(a.memo_id);
    if (!title) return [];
    const house = (m ? m.ch === "h" : a.chamber === "house") === true;
    const chamber = house ? "House" : "Senate";
    const sponsors = (m?.sp ?? []).map(([n, p]) => `${n} (${p})`).join(", ");
    return [
      {
        ref: `${house ? "house" : "senate"}-memo-${a.memo_id}`,
        kind: "memo",
        label: `${chamber} Memo ${a.memo_id}`,
        title: `${chamber} Memo ${a.memo_id} — ${title}`,
        topic: a.lane,
        facts: {
          session: SESSION,
          chamber,
          status: "memo",
          description: title,
          ...(a.prior_bills ? { priorBills: a.prior_bills } : {}),
          ...(sponsors ? { sponsors } : {}),
          ...(m?.date ? { date: m.date } : {}),
          sourceUrl: `https://www.palegis.us/${house ? "house" : "senate"}/co-sponsorship/memo?memoID=${a.memo_id}`,
        },
      },
    ];
  });
  return new Response(JSON.stringify(items), {
    headers: { "content-type": "application/json", "access-control-allow-origin": "*" },
  });
};
