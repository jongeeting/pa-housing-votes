#!/usr/bin/env python3
"""Internal: who signs which housing and urbanism memos, and with whom.

    python3 pipeline/scripts/issue_teams.py --cpuf ~/Projects/pa-legislature-data-memosite --session 2027 \
        --out exports/issue-teams.html

Reads the accepted housing and urbanism memo lists (src/data/memos/*-memos-<session>.csv) and each memo's named
sponsors from the CPUF memo records. Writes one self-contained HTML page for PA Housing Votes' own use (not served by
the site): per-lane rosters, teams (members linked by two or more shared memos), members who span lanes, and a
who-signs-with-whom grid.

Only members named on a memo count. Colleagues who sign on after the memo is posted are not listed until a bill is
introduced, so this is an early signal, not a final cosponsor list.
"""
from __future__ import annotations

import argparse
import collections
import csv
import datetime
import glob
import html
import itertools
import os
import tomllib

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
LANE_NAMES = {
    ("housing", "supply"): "Housing: supply, zoning and building rules",
    ("housing", "stability"): "Housing: stability for renters and owners",
    ("housing", "subsidy"): "Housing: subsidy",
    ("housing", "financing"): "Housing: financing",
    ("housing", "property_tax"): "Housing: property tax",
    ("urbanism", "transit"): "Urbanism: transit",
    ("urbanism", "street_safety"): "Urbanism: street safety",
    ("urbanism", "roads_pricing_ev"): "Urbanism: roads, pricing and EVs",
    ("urbanism", "land_use_local"): "Urbanism: land use and local tools",
    ("urbanism", "housing_supply"): "Urbanism: housing supply",
}
PARTY_CLASS = {"D": "d", "R": "r"}


def load(cpuf: str, session: str):
    memos = {}
    for f in glob.glob(os.path.join(cpuf, "memos", session, "*.toml")):
        with open(f, "rb") as fh:
            t = tomllib.load(fh)
        memos[t["memo_id"]] = t
    entries = []  # (memo_id, family, lane)
    for fam in ("housing", "urbanism"):
        path = os.path.join(ROOT, "src", "data", "memos", f"{fam}-memos-{session}.csv")
        with open(path, newline="", encoding="utf-8") as fh:
            for r in csv.DictReader(fh):
                if r["memo_id"] in memos:
                    entries.append((r["memo_id"], fam, r["lane"]))
    return memos, entries


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--cpuf", required=True)
    ap.add_argument("--session", default="2027")
    ap.add_argument("--out", default=os.path.join(ROOT, "exports", "issue-teams.html"))
    a = ap.parse_args()
    memos, entries = load(os.path.expanduser(a.cpuf), a.session)

    info: dict[str, dict] = {}          # member name -> {party, chamber, district}
    lane_memos = collections.defaultdict(set)   # lane key -> memo ids
    per_lane = collections.defaultdict(lambda: collections.defaultdict(lambda: [0, 0]))  # lane -> name -> [signed, led]
    member_lanes = collections.defaultdict(set)
    pair = collections.Counter()
    member_memos = collections.Counter()
    seen: set[tuple[str, str]] = set()
    memo_people: dict[str, list[str]] = {}
    for mid, fam, lane in entries:
        m = memos[mid]
        names = []
        for s in m["sponsors"]:
            n = s.get("palegis_name")
            if not n:
                continue
            names.append(n)
            info.setdefault(n, {"party": s.get("party", "?"), "chamber": m["chamber"], "district": s.get("district", "")})
            c = per_lane[(fam, lane)][n]
            c[0] += 1
            if s.get("seq") == 0:
                c[1] += 1
            member_lanes[n].add((fam, lane))
        lane_memos[(fam, lane)].add(mid)
        memo_people[mid] = names
        if (mid, "x") in seen:
            continue
        seen.add((mid, "x"))
        for n in set(names):
            member_memos[n] += 1
        for x, y in itertools.combinations(sorted(set(names)), 2):
            pair[(x, y)] += 1

    # teams: members connected by pairs that share two or more memos
    adj = collections.defaultdict(set)
    for (x, y), w in pair.items():
        if w >= 2:
            adj[x].add(y)
            adj[y].add(x)
    teams, done = [], set()
    for n in sorted(adj):
        if n in done:
            continue
        comp, stack = set(), [n]
        while stack:
            k = stack.pop()
            if k in comp:
                continue
            comp.add(k)
            stack.extend(adj[k] - comp)
        done |= comp
        if len(comp) >= 3:
            teams.append(comp)
    teams.sort(key=len, reverse=True)

    def chip(n: str, k: int | None = None) -> str:
        i = info[n]
        cnt = f' <b class=n>{k}</b>' if k is not None else ""
        return f'<span class="p {PARTY_CLASS.get(i["party"], "")}">{html.escape(n)} <i>{i["party"]}-{"S" if i["chamber"] == "senate" else "H"}{html.escape(i["district"])}</i>{cnt}</span>'

    out = [f"""<!doctype html><meta charset=utf-8><title>Issue teams, internal</title>
<style>
body{{font:15px/1.45 Inter,system-ui,sans-serif;max-width:1100px;margin:24px auto;padding:0 16px;color:#111}}
h1{{font-size:26px;margin:0 0 4px}}h2{{margin:32px 0 6px;font-size:20px;border-top:2px solid #111;padding-top:12px}}h3{{margin:14px 0 4px;font-size:16px}}
.muted{{color:#555}}.small{{font-size:13px}}
.p{{display:inline-block;margin:2px 4px 2px 0;padding:1px 7px;border-radius:10px;border:1px solid #bbb;white-space:nowrap}}
.p i{{font-style:normal;color:#555;font-size:12px}}.d{{border-color:#6A8FC5;background:#eef3fb}}.r{{border-color:#C56A6A;background:#fbeeee}}
.n{{font-weight:700;margin-left:3px}}.lane{{margin:10px 0 18px}}.grid td,.grid th{{font-size:11px;padding:1px 4px;text-align:center;border:1px solid #ddd}}
.grid th.row{{text-align:right;white-space:nowrap}}.grid th.col{{writing-mode:vertical-rl;white-space:nowrap;vertical-align:bottom}}
table.t{{border-collapse:collapse;width:100%}}table.t td,table.t th{{border-bottom:1px solid #ddd;padding:3px 6px;text-align:left;font-size:13px}}
input{{padding:6px 8px;width:280px}}
</style>
<h1>Issue teams</h1>
<p class=muted>Internal to PA Housing Votes. As of {datetime.date.today().isoformat()}: {len(entries)} memo placements ({len({e[0] for e in entries})} memos) in housing and urbanism lanes, session {a.session}.
Only members <b>named on the memo</b> count; colleagues who sign on later aren't listed until a bill is introduced. Treat clusters as an early signal.</p>"""]

    out.append("<h2>Teams</h2><p class=small muted>Members linked by two or more shared memos. A person on one memo with a team isn't in it yet.</p>")
    for ti, comp in enumerate(teams, 1):
        lanes = collections.Counter()
        mids = set()
        for mid, fam, lane in entries:
            if len(set(memo_people[mid]) & comp) >= 2:
                lanes[LANE_NAMES.get((fam, lane), lane)] += 1
                mids.add(mid)
        parties = collections.Counter(info[n]["party"] for n in comp)
        out.append(f"<h3>Team {ti}: {len(comp)} members ({', '.join(f'{v} {k}' for k, v in parties.most_common())}), {len(mids)} shared memos</h3>")
        out.append("<div>" + "".join(chip(n) + "" for n in sorted(comp, key=lambda x: -member_memos[x])) + "</div>")
        out.append("<p class='small muted'>Shared memos by lane: " + "; ".join(f"{html.escape(k)} {v}" for k, v in lanes.most_common()) + "</p>")

    out.append("<h2>Lane by lane</h2>")
    for key in LANE_NAMES:
        if key not in per_lane:
            continue
        rows = sorted(per_lane[key].items(), key=lambda kv: (-kv[1][1], -kv[1][0], kv[0]))
        leads = [(n, c) for n, c in rows if c[1] > 0]
        out.append(f'<div class=lane><h3>{html.escape(LANE_NAMES[key])} <span class="muted small">{len(lane_memos[key])} memos, {len(rows)} members named</span></h3>')
        out.append("<div><b class=small>Leads:</b> " + "".join(f'{chip(n, c[1])}' for n, c in leads[:14]) + "</div>")
        sig = [(n, c) for n, c in rows if c[1] == 0 and c[0] >= 1]
        out.append("<div><b class=small>Also sign:</b> " + "".join(f'{chip(n, c[0])}' for n, c in sig[:24]) + (f' <span class="muted small">+{len(sig) - 24} more</span>' if len(sig) > 24 else "") + "</div></div>")

    out.append("<h2>Bridges: members across three or more lanes</h2>")
    br = sorted(((n, ls) for n, ls in member_lanes.items() if len(ls) >= 3), key=lambda x: (-len(x[1]), x[0]))
    out.append('<table class=t><tr><th>Member<th>Lanes<th>Memos</tr>' + "".join(
        f"<tr><td>{chip(n)}<td>{html.escape('; '.join(sorted(LANE_NAMES.get(k, k[1]).split(': ')[-1] + ('' if k[0] == 'housing' else ' (urb)') for k in ls)))}<td>{member_memos[n]}</tr>" for n, ls in br) + "</table>")

    top = [n for n, _ in member_memos.most_common(28)]
    mx = max([pair.get(tuple(sorted(p)), 0) for p in itertools.combinations(top, 2)] + [1])
    out.append("<h2>Who signs with whom</h2><p class='small muted'>The 28 members named on the most housing or urbanism memos. Cell = memos they share; darker = more.</p><table class=grid><tr><th>")
    out.append("".join(f"<th class=col>{html.escape(n)}" for n in top) + "</tr>")
    for x in top:
        cells = []
        for y in top:
            v = member_memos[x] if x == y else pair.get(tuple(sorted((x, y))), 0)
            shade = 0 if x == y else v / mx
            bg = "#eee" if x == y else f"rgba(106,26,73,{0.12 + 0.88 * shade:.2f})" if v else "#fff"
            cells.append(f'<td style="background:{bg};color:{"#fff" if shade > .55 else "#111"}">{v if v else ""}')
        out.append(f"<tr><th class=row>{html.escape(x)} <span class=muted>{info[x]['party']}</span>{''.join(cells)}</tr>")
    out.append("</table>")

    out.append("<h2>Every member</h2><input id=q placeholder='Filter by name' oninput=\"for(const r of document.querySelectorAll('#all tr.m'))r.style.display=r.textContent.toLowerCase().includes(this.value.toLowerCase())?'':'none'\">")
    out.append("<table class=t id=all><tr><th>Member<th>Memos<th>Led<th>Lanes</tr>")
    led = collections.Counter()
    for mid, fam, lane in {(m, f, l) for m, f, l in entries}:
        pass
    for n in sorted(info, key=lambda x: (-member_memos[x], x)):
        led_n = sum(c[1] for lane_c in per_lane.values() for k, c in lane_c.items() if k == n)
        out.append(f"<tr class=m><td>{chip(n)}<td>{member_memos[n]}<td>{led_n}<td class=small>{html.escape('; '.join(sorted(LANE_NAMES.get(k, k[1]).split(': ')[-1] + ('' if k[0] == 'housing' else ' (urb)') for k in member_lanes[n])))}</tr>")
    out.append("</table>")
    os.makedirs(os.path.dirname(a.out), exist_ok=True)
    with open(a.out, "w", encoding="utf-8") as fh:
        fh.write("\n".join(out))
    print(f"wrote {a.out}: {len(info)} members, {len(teams)} teams")


if __name__ == "__main__":
    main()
