// One function; every rule is enforced here, not in the page.
//   Sign-in: email one-time code (Resend) -> session cookie. Only emails on the reviewers list can sign in.
//   Reviewer routes need a session. /api/admin/* needs a session whose reviewer is_admin.
import type { Config } from "@netlify/functions";
import { neon } from "@neondatabase/serverless";
import { createHash, randomBytes, randomInt, timingSafeEqual } from "node:crypto";

const sql = neon(process.env.DATABASE_URL!);
const json = (data: unknown, status = 200, headers: Record<string, string> = {}) =>
  new Response(JSON.stringify(data), { status, headers: { "content-type": "application/json", ...headers } });
const sha = (s: string) => createHash("sha256").update(s).digest("hex");
const sameHash = (a: string, b: string) => a.length === b.length && timingSafeEqual(Buffer.from(a), Buffer.from(b));

// Votes use the same vocabulary as decisions (plus not_sure), so a tally maps straight onto an outcome.
const POSITIONS = ["endorse", "amend", "oppose", "watch", "not_sure"];
const OUTCOMES = ["endorse", "amend", "oppose", "watch"];
const SESSION_DAYS = 30;

const sessionCookie = (value: string, maxAgeSeconds: number) =>
  `session=${value}; HttpOnly; Secure; SameSite=Lax; Path=/; Max-Age=${maxAgeSeconds}`;

async function reviewerFrom(req: Request) {
  const m = (req.headers.get("cookie") ?? "").match(/(?:^|;\s*)session=([a-f0-9]+)/);
  if (!m) return null;
  const rows = await sql`
    select r.id, r.name, r.email, r.is_admin
    from sessions s join reviewers r on r.id = s.reviewer_id
    where s.token_hash = ${sha(m[1])} and s.expires_at > now() and r.active`;
  return rows[0] ?? null;
}

async function sendCode(email: string, code: string) {
  const res = await fetch("https://api.resend.com/emails", {
    method: "POST",
    headers: { authorization: `Bearer ${process.env.RESEND_API_KEY}`, "content-type": "application/json" },
    body: JSON.stringify({
      from: process.env.EMAIL_FROM,
      to: [email],
      subject: `Your PA Housing review sign-in code: ${code}`,
      text: `Your sign-in code is ${code}. It expires in 10 minutes.\n\nIf you didn't ask for it, you can ignore this email.`,
    }),
  });
  if (!res.ok) console.error("Resend failed", res.status); // never log the code or the response body
}

async function roundResults(roundId: number) {
  const totals = await sql`
    select position, count(*)::int as n from votes where round_id = ${roundId} group by position`;
  const people = await sql`
    select r.name, v.position, v.note
    from votes v join reviewers r on r.id = v.reviewer_id
    where v.round_id = ${roundId} order by r.name`;
  return { totals, people };
}

export default async (req: Request) => {
  const url = new URL(req.url);
  const path = url.pathname.replace(/^\/api\/?/, "").split("/").filter(Boolean);
  const method = req.method;

  if (method !== "GET" && !(req.headers.get("content-type") ?? "").includes("application/json")) {
    return json({ error: "json required" }, 415);
  }
  const body = method === "GET" ? {} : await req.json().catch(() => ({}));

  try {
    // ---- sign-in (no session needed) ----
    // POST /api/auth/request {email} -> always {ok:true}, so it can't be used to find out who is on the list
    if (path[0] === "auth" && path[1] === "request" && method === "POST") {
      const email = String(body.email ?? "").trim().toLowerCase();
      const [rv] = await sql`select id from reviewers where email = ${email} and active`;
      if (rv) {
        const [{ n }] = await sql`
          select count(*)::int as n from login_codes
          where email = ${email} and created_at > now() - interval '15 minutes'`;
        if (n < 5) {
          const code = String(randomInt(0, 1_000_000)).padStart(6, "0");
          await sql`
            insert into login_codes (email, code_hash, expires_at)
            values (${email}, ${sha(`${email}:${code}`)}, now() + interval '10 minutes')`;
          // Local development only (db/dev-server.ts sets this; Netlify never does): print instead of emailing.
          if (process.env.DEV_PRINT_CODES === "1") console.log(`[dev] sign-in code for ${email}: ${code}`);
          else await sendCode(email, code);
        }
      }
      return json({ ok: true });
    }
    // POST /api/auth/verify {email, code} -> sets the session cookie
    if (path[0] === "auth" && path[1] === "verify" && method === "POST") {
      const email = String(body.email ?? "").trim().toLowerCase();
      const code = String(body.code ?? "").replace(/\s/g, "");
      const fail = () => json({ error: "That code didn't work. Check it, or ask for a new one." }, 400);
      const [lc] = await sql`
        select id, code_hash, attempts from login_codes
        where email = ${email} and used_at is null and expires_at > now()
        order by id desc limit 1`;
      if (!lc || lc.attempts >= 5) return fail();
      await sql`update login_codes set attempts = attempts + 1 where id = ${lc.id}`;
      if (!sameHash(lc.code_hash, sha(`${email}:${code}`))) return fail();
      await sql`update login_codes set used_at = now() where id = ${lc.id}`;
      const [rv] = await sql`select id from reviewers where email = ${email} and active`;
      if (!rv) return fail();
      const token = randomBytes(32).toString("hex");
      await sql`
        insert into sessions (token_hash, reviewer_id, expires_at)
        values (${sha(token)}, ${rv.id}, now() + ${SESSION_DAYS + " days"}::interval)`;
      return json({ ok: true }, 200, { "set-cookie": sessionCookie(token, SESSION_DAYS * 86400) });
    }
    // POST /api/auth/logout
    if (path[0] === "auth" && path[1] === "logout" && method === "POST") {
      const m = (req.headers.get("cookie") ?? "").match(/(?:^|;\s*)session=([a-f0-9]+)/);
      if (m) await sql`delete from sessions where token_hash = ${sha(m[1])}`;
      return json({ ok: true }, 200, { "set-cookie": sessionCookie("", 0) });
    }

    // ---- everything below needs a session ----
    const me = await reviewerFrom(req);
    if (!me) return json({ error: "sign in" }, 401);

    // ---- admin ----
    if (path[0] === "admin") {
      if (!me.is_admin) return json({ error: "admins only" }, 403);

      // GET /api/admin/reviewers
      if (path[1] === "reviewers" && !path[2] && method === "GET") {
        return json({ reviewers: await sql`select id, name, email, is_admin, active from reviewers order by name` });
      }
      // POST /api/admin/reviewers {name, email, is_admin?}  (adds, or updates an existing email)
      if (path[1] === "reviewers" && !path[2] && method === "POST") {
        const email = String(body.email ?? "").trim().toLowerCase();
        if (!body.name || !email.includes("@")) return json({ error: "name and a valid email are required" }, 400);
        const [r] = await sql`
          insert into reviewers (name, email, is_admin)
          values (${String(body.name).trim()}, ${email}, ${!!body.is_admin})
          on conflict (email) do update set name = excluded.name, is_admin = excluded.is_admin, active = true
          returning id, name, email, is_admin, active`;
        return json({ reviewer: r });
      }
      // POST /api/admin/reviewers/:id/active {active}
      if (path[1] === "reviewers" && path[2] && path[3] === "active" && method === "POST") {
        const id = Number(path[2]);
        if (id === me.id && !body.active) return json({ error: "you can't deactivate yourself" }, 400);
        await sql`update reviewers set active = ${!!body.active} where id = ${id}`;
        if (!body.active) await sql`delete from sessions where reviewer_id = ${id}`;
        return json({ ok: true });
      }
      // POST /api/admin/track {kind, ref, topic, title, doc_url?, compare_ref?}
      if (path[1] === "track" && method === "POST") {
        const [it] = await sql`
          insert into tracked_items (kind, ref, topic, title, doc_url, compare_ref)
          values (${body.kind ?? "bill"}, ${body.ref}, ${body.topic}, ${body.title}, ${body.doc_url || null}, ${body.compare_ref || null})
          on conflict (ref) do update set topic = excluded.topic, title = excluded.title,
            doc_url = coalesce(excluded.doc_url, tracked_items.doc_url),
            compare_ref = coalesce(excluded.compare_ref, tracked_items.compare_ref)
          returning *`;
        return json({ item: it });
      }
      // POST /api/admin/rounds {item_id, closes_at, question?}
      if (path[1] === "rounds" && !path[2] && method === "POST") {
        const [rd] = await sql`
          insert into rounds (item_id, closes_at, question)
          values (${body.item_id}, ${body.closes_at}, ${body.question || null})
          returning *`;
        await sql`update tracked_items set status = 'in_review' where id = ${body.item_id}`;
        return json({ round: rd });
      }
      // POST /api/admin/rounds/:id/close  |  POST /api/admin/rounds/:id/decide {outcome, rationale?, amendments?}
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
            values (${id}, ${body.outcome}, ${body.rationale || null}, ${body.amendments || null})
            on conflict (round_id) do update set outcome = excluded.outcome,
              rationale = excluded.rationale, amendments = excluded.amendments, decided_at = now()`;
          await sql`update rounds set status = 'decided' where id = ${id}`;
          await sql`update tracked_items set status = 'decided'
                    where id = (select item_id from rounds where id = ${id})`;
          return json({ ok: true });
        }
      }
      // GET /api/admin/export -> everything, for a write-back to git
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
    // GET /api/tracker -> who I am, plus tracked items with their latest round and decision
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
    if (path[0] === "rounds" && path[1] && !path[2] && method === "GET") {
      const id = Number(path[1]);
      const [round] = await sql`
        select r.*, t.ref, t.title, t.topic, t.doc_url, t.compare_ref, d.outcome, d.rationale, d.amendments
        from rounds r join tracked_items t on t.id = r.item_id
        left join decisions d on d.round_id = r.id where r.id = ${id}`;
      if (!round) return json({ error: "not found" }, 404);
      const [mine] = await sql`select position, note from votes where round_id = ${id} and reviewer_id = ${me.id}`;
      return json({ me, round, mine: mine ?? null, results: await roundResults(id) });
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
