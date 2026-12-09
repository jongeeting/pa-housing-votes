// Everything the review tool can offer to track: our bills and housing memos from the repo.
// Public bill data only; nothing about reviews lives here.
import type { APIRoute } from "astro";
import { ALL_BILLS } from "@/data/bills/all-bills";
import feed from "@/data/memos/memos-feed-2027.json";

interface FeedMemo {
  id: string;
  ch: string;
  date: string;
  title: string;
  sp: [string, string][];
  housing: string;
}

export const GET: APIRoute = () => {
  const bills = ALL_BILLS.map((b) => ({
    ref: b.id,
    kind: b.kind === "memo" ? "memo" : "bill",
    label: b.label,
    title: `${b.label} — ${b.shortTitle}`,
    topic: b.topics[0] ?? "other",
    facts: {
      session: b.session,
      chamber: b.chamber,
      status: b.status,
      committee: b.committee,
      lastAction: b.lastActionNote,
      description: b.description,
      sourceUrl: b.sourceUrl,
      billTextUrl: b.billTextUrl,
      prior: b.priorVersions,
    },
  }));
  const known = new Set(bills.map((b) => b.ref));
  const memos = (feed as FeedMemo[])
    .filter((m) => m.housing)
    .map((m) => {
      const chamber = m.ch === "s" ? "Senate" : "House";
      return {
        ref: `${chamber.toLowerCase()}-memo-${m.id}`,
        kind: "memo",
        label: `${chamber} Memo ${m.id}`,
        title: m.title,
        topic: m.housing,
        facts: {
          session: "2027-2028",
          chamber,
          status: "memo",
          description: m.title,
          sponsors: m.sp.map(([name, party]) => `${name} (${party})`).join(", "),
          date: m.date,
        },
      };
    })
    .filter((m) => !known.has(m.ref));
  return new Response(JSON.stringify([...bills, ...memos]), { headers: { "content-type": "application/json" } });
};
