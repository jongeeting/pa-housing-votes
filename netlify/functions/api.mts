// One function, every rule enforced here (same pattern as the 5th Square survey).
//   Reviewer routes: Authorization: Bearer <personal token>
//   Admin routes:    x-admin-key: <ADMIN_KEY>
import type { Config, Context } from "@netlify/functions";
import { neon } from "@neondatabase/serverless";
import { createHash, randomBytes } from "node:crypto";

const sql = neon(process.env.DATABASE_URL!);
const json = (data: unknown, status = 200) =>
  new Response(JSON.stringify(data), { status, headers: { "content-type": "application/json" } });
const sha = (s: string) => createHash("sha256").update(s).digest("hex");

// Votes use the same vocabulary as decisions (plus not_sure), so a tally maps straight onto an outcome.
const POSITIONS = ["endorse", "amend", "oppose", "watch", "not_sure"];
const OUTCOMES = ["endorse", "amend", "oppose", "watch"];

async function reviewerFrom(req: Request) {
  const token = (req.headers.get("authorization") ?? "").replace(/^Bearer\s+/i, "");
  if (!token) return null;
  const rows = await sql`select id, name, email from reviewers where token_hash = ${sha(token)} and active`;
  return rows[0] ?? null;
}
const isAdmin = (req: Request) =>
  !!process.env.ADMIN_KEY && req.headers.get("x-admin-key") === process.env.ADMIN_KEY;

async function roundResults(roundId: number) {
  const totals = await sql`
    select position, count(*)::int as n from votes where round_id = ${roundId} group by position`;
  const people = await sql`
    select r.name, v.position, v.note
    from votes v join reviewers r on r.id = v.reviewer_id
    where v.round_id = ${roundId} order by r.name`;
  return { totals, people };
}

export default async (req: Request, _ctx: Context) => {
  const url = new URL(req.url);
  const path = url.pathname.replace(/^\/api\/?/, "").split("/").filter(Boolean);
  const method = req.method;
  const body = method === "GET" ? {} : await req.json().catch(() => ({}));

  try {
    // GET /api/health -> are the env vars present, and can we reach the database? (no values)
    if (path[0] === "health") {
      let db = "unreachable";
      try { await sql`select 1`; db = "ok"; } catch { /* leave as unreachable */ }
      return json({ database_url_set: !!process.env.DATABASE_URL, admin_key_set: !!process.env.ADMIN_KEY, db });
    }

    // ---- admin ----
    if (path[0] === "admin") {
      if (!isAdmin(req)) {
        // Diagnostic (no secret values): why was the key refused?
        const want = process.env.ADMIN_KEY ?? "";
        const got = req.headers.get("x-admin-key") ?? "";
        return json({ error: "admin key required", configured: want.length > 0, sent: got.length > 0, same_length: got.length === want.length }, 401);
      }

      // POST /api/admin/reviewers {name, email} -> personal link token (shown once)
      if (path[1] === "reviewers" && method === "POST") {
        const token = randomBytes(24).toString("hex");
        const [r] = await sql`
          insert into reviewers (name, email, token_hash)
          values (${body.name}, ${String(body.email).toLowerCase()}, ${sha(token)})
          on conflict (email) do update set name = excluded.name,
            token_hash = excluded.token_hash, active = true
          returning id, name, email`;
        return json({ reviewer: r, link: `${url.origin}/review/?t=${token}` });
      }
      // POST /api/admin/track {kind, ref, topic, title, doc_url?, compare_ref?}
      if (path[1] === "track" && method === "POST") {
        const [it] = await sql`
          insert into tracked_items (kind, ref, topic, title, doc_url, compare_ref)
          values (${body.kind}, ${body.ref}, ${body.topic}, ${body.title}, ${body.doc_url ?? null}, ${body.compare_ref ?? null})
          on conflict (ref) do update set topic = excluded.topic, title = excluded.title,
            doc_url = coalesce(excluded.doc_url, tracked_items.doc_url),
            compare_ref = coalesce(excluded.compare_ref, tracked_items.compare_ref)
          returning *`;
        return json({ item: it });
      }
      // POST /api/admin/rounds {item_id, closes_at, question?}
      if (path[1] === "rounds" && method === "POST") {
        const [rd] = await sql`
          insert into rounds (item_id, closes_at, question)
          values (${body.item_id}, ${body.closes_at}, ${body.question ?? null})
          returning *`;
        await sql`update tracked_items set status = 'in_review' where id = ${body.item_id}`;
        return json({ round: rd });
      }
      // POST /api/admin/rounds/:id/close   |   POST /api/admin/rounds/:id/decide {outcome, rationale?, amendments?}
      if (path[1] === "rounds" && path[2] && method === "POST") {
        const id = Number(path[2]);
        if (path[3] === "close") {
          await sql`update rounds set status = 'closed' where id = ${id} and status = 'open'`;
          return json({ ok: true });
        }
        if (path[3] === "decide") {
          if (!OUTCOMES.includes(body.outcome)) return json({ error: "bad outcome" }, 400);
          await sql`
            insert into decisions (round_id, outcome, rationale, amendments)
            values (${id}, ${body.outcome}, ${body.rationale ?? null}, ${body.amendments ?? null})
            on conflict (round_id) do update set outcome = excluded.outcome,
              rationale = excluded.rationale, amendments = excluded.amendments, decided_at = now()`;
          await sql`update rounds set status = 'decided' where id = ${id}`;
          await sql`update tracked_items set status = 'decided'
                    where id = (select item_id from rounds where id = ${id})`;
          return json({ ok: true });
        }
      }
      // GET /api/admin/export -> everything, for the nightly write-back to git
      if (path[1] === "export" && method === "GET") {
        return json({
          items: await sql`select * from tracked_items order by id`,
          rounds: await sql`select * from rounds order by id`,
          votes: await sql`select v.*, r.name from votes v join reviewers r on r.id = v.reviewer_id`,
          decisions: await sql`select * from decisions order by round_id`,
        });
      }
      return json({ error: "not found" }, 404);
    }

    // ---- reviewer ----
    const me = await reviewerFrom(req);
    if (!me) return json({ error: "sign in with your personal link" }, 401);

    // GET /api/tracker -> tracked items with their latest round and decision
    if (path[0] === "tracker" && method === "GET") {
      const items = await sql`
        select t.*, lr.id as round_id, lr.status as round_status, lr.closes_at, lr.question,
               d.outcome, d.rationale,
               (select count(*)::int from votes v where v.round_id = lr.id) as votes
        from tracked_items t
        left join lateral (select * from rounds where item_id = t.id order by id desc limit 1) lr on true
        left join decisions d on d.round_id = lr.id
        where t.status <> 'dropped'
        order by t.topic, t.ref`;
      return json({ me, items });
    }

    // GET /api/rounds/:id -> round, my vote, live results
    if (path[0] === "rounds" && path[1] && method === "GET") {
      const id = Number(path[1]);
      const [round] = await sql`
        select r.*, t.ref, t.title, t.topic, t.doc_url, t.compare_ref, d.outcome, d.rationale, d.amendments
        from rounds r join tracked_items t on t.id = r.item_id
        left join decisions d on d.round_id = r.id where r.id = ${id}`;
      if (!round) return json({ error: "not found" }, 404);
      const [mine] = await sql`select position, note from votes where round_id = ${id} and reviewer_id = ${me.id}`;
      return json({ round, mine: mine ?? null, results: await roundResults(id) });
    }

    // POST /api/rounds/:id/vote {position, note?}  (autosave, one row per reviewer)
    if (path[0] === "rounds" && path[1] && path[2] === "vote" && method === "POST") {
      const id = Number(path[1]);
      if (!POSITIONS.includes(body.position)) return json({ error: "bad position" }, 400);
      const [rd] = await sql`select status, closes_at from rounds where id = ${id}`;
      if (!rd) return json({ error: "not found" }, 404);
      if (rd.status !== "open" || new Date(rd.closes_at) < new Date()) return json({ error: "round closed" }, 409);
      await sql`
        insert into votes (round_id, reviewer_id, position, note)
        values (${id}, ${me.id}, ${body.position}, ${body.note ?? null})
        on conflict (round_id, reviewer_id) do update set position = excluded.position,
          note = excluded.note, updated_at = now()`;
      return json({ saved: true });
    }


    return json({ error: "not found" }, 404);
  } catch (e) {
    console.error(e);
    return json({ error: "server error" }, 500);
  }
};

export const config: Config = { path: "/api/*" };
