"""Triage new co-sponsorship memos from CPUF's memos sheet into PA Housing Votes' labels.

    python3 pipeline/scripts/triage_memos.py --cpuf ~/Projects/pa-legislature-data [--session 2027]

Raw memos come from CPUF (phila-urban-future/pa-legislature-data, memos/<session>/*.toml).
Nothing here is fetched. For every memo CPUF has:

  subjects  src/data/memos/memo-areas-<session>.csv
            A memo not yet in the file gets a subject area from CPUF's rules
            (taxonomy/rules.py) and basis "rules". Rows already there are never changed,
            so hand calls ("hand", "phv") stick.

  housing   pipeline/data/memos/housing-review-queue-<session>.csv
            Memos the housing rules below think are housing, that are in neither
            housing-memos-<session>.csv (accepted) nor housing-exclusions-<session>.csv
            (rejected). Accept a memo by adding it to housing-memos with its lane; reject it
            by adding it to housing-exclusions. Either way it leaves the queue.

  urbanism  pipeline/data/urbanism/review-queue-<session>.csv, from classify_urbanism.py.

  feed      src/data/memos/memos-feed-<session>.json
            Every memo with its housing lane, urbanism lane and subject area, for the /memos page.
            Rebuilt on every run from the files above; nothing in it is hand-edited.

Run by .github/workflows/memo-triage.yml after each CPUF memo refresh. Standard library only.
"""
from __future__ import annotations

import argparse
import collections
import csv
import glob
import json
import os
import re
import subprocess
import sys
import tomllib

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
MEMOS_DIR = os.path.join(ROOT, "src", "data", "memos")

# lane -> patterns. A title hit counts 2, a hit in the first 1500 characters of text 1.
# Queued at 3 or more. These are the first place to fix a wrong call.
HOUSING = {
    "supply": [
        r"\bzoning\b", r"accessory dwelling|\bADUs?\b", r"by[- ]right", r"starter homes?", r"missing middle",
        r"duplex|triplex|fourplex", r"single[- ](?:exit|stair)", r"unrelated (?:persons|individuals|roommates)|golden girls",
        r"minimum lot", r"parking minimums?", r"construction code|building code", r"sprinklers?", r"elevators?",
        r"land development|subdivision", r"housing (?:supply|production|shortage)", r"\bdensity\b",
        r"transit[- ]oriented|\bTOD\b", r"multi[- ]?family", r"mixed[- ]use", r"homes? (?:near|within|close to)",
        r"(?:convert|conversion|repurpos)\w*.{0,50}(?:residential|housing|homes|apartments)", r"residential (?:use|development|conversion)",
    ],
    "stability": [
        r"\bevict", r"\btenants?\b", r"\blandlords?\b", r"\brenters?\b", r"\brent (?:stabiliz|control|increase|price)",
        r"security deposits?", r"manufactured homes?|mobile homes?", r"homeless", r"source of income",
        r"foreclos", r"tangled titles?", r"\bleases?\b", r"fair (?:chance )?housing", r"\bshelters?\b",
        r"rent(?:al)? (?:and utility )?(?:credit|history|reporting)",
    ],
    "subsidy": [
        r"affordable housing", r"first[- ]time home ?buyers?|homebuyers?|down ?payment", r"housing (?:trust|fund)",
        r"home (?:repair|preservation)", r"housing authorit", r"low[- ]income housing|\bLIHTC\b", r"land banks?",
        r"department of housing", r"housing (?:affordability|commissioners?)", r"codes? enforcement",
    ],
    "financing": [
        r"tax increment|\bTRIDs?\b", r"(?:housing|home|mortgage|builders?) loans?",
        r"homebuyers? savings",
    ],
    "property_tax": [
        r"property tax (?:relief|rebate|freeze)|homestead", r"property tax", r"rent rebate", r"real estate tax",
        r"reassess",
    ],
}
# Title words that look like housing but usually aren't: each hit subtracts 2.
HOUSING_NOT = [r"rental (?:car|vehicle)s?|vehicle rental", r"equipment leas", r"school buildings?",
               r"correctional|prison", r"animal|kennel|shelter animals?"]

H_RX = {lane: [re.compile(p, re.I) for p in ps] for lane, ps in HOUSING.items()}
H_NOT = [re.compile(p, re.I) for p in HOUSING_NOT]

CEREMONY = re.compile(
    r"^(?:resolution\s*[-–:]?\s*)?(?:designating|recognizing|honoring|commemorating|celebrating|observing|"
    r"renaming|naming)\b|awareness (?:day|week|month)|appreciation day|history month|\bday\b.*\b20\d\d\b|"
    r"\b20\d\d\b.*\b(?:day|week|month)\b|\bway$", re.I)


def load_memos(cpuf: str, session: str) -> dict[str, dict]:
    out = {}
    for f in glob.glob(os.path.join(cpuf, "memos", session, "*.toml")):
        with open(f, "rb") as fh:
            r = tomllib.load(fh)
        out[r["memo_id"]] = r
    if not out:
        sys.exit(f"no memos in {cpuf}/memos/{session}")
    return out


def parties(m: dict) -> str:
    return "".join(sorted({s.get("party", "?") for s in m.get("sponsors", [])}))


def subject_areas(cpuf: str, memos: dict, session: str) -> list[str]:
    """Append rule-based subject rows for memos not yet in memo-areas-<session>.csv."""
    sys.path.insert(0, os.path.join(cpuf, "taxonomy"))
    import rules  # CPUF's subject rules

    with open(os.path.join(cpuf, "taxonomy", "shared_areas.csv"), newline="") as fh:
        order = [r["area_id"] for r in csv.DictReader(fh)]
    title_rules = [(re.compile(p, re.I), a) for p, a in rules.TITLE_RULES]

    path = os.path.join(MEMOS_DIR, f"memo-areas-{session}.csv")
    with open(path, newline="", encoding="utf-8") as fh:
        rows = list(csv.DictReader(fh))
    fields = list(rows[0]) if rows else ["memo_id", "chamber", "area_id", "score", "title", "sponsors", "parties", "basis"]
    have = {r["memo_id"] for r in rows}
    added = []
    for i, m in memos.items():
        if i in have:
            continue
        t = m["title"]
        votes = collections.Counter()
        if CEREMONY.search(t):
            votes["ceremonial"] += 3
        for rx, a in title_rules:
            if rx.search(t):
                votes[a] += 2
        for rx, a in title_rules:
            if rx.search(m.get("text", "")[:800]):
                votes[a] += 1
        if votes:
            top = max(votes.values())
            area = next(a for a in order if votes.get(a) == top)
        else:
            area, top = "other", 0
        rows.append({"memo_id": i, "chamber": m["chamber"], "area_id": area, "score": top, "title": t,
                     "sponsors": len(m.get("sponsors", [])), "parties": parties(m), "basis": "rules"})
        added.append(i)
    if added:
        rows.sort(key=lambda r: int(r["memo_id"]))
        with open(path, "w", newline="", encoding="utf-8") as fh:
            w = csv.DictWriter(fh, fieldnames=fields)
            w.writeheader()
            w.writerows(rows)
    return added


def housing_score(m: dict) -> tuple[str | None, int]:
    title, text = m["title"], m.get("text", "")[:1500]
    votes = collections.Counter()
    for lane, rxs in H_RX.items():
        for rx in rxs:
            if rx.search(title):
                votes[lane] += 2
            if rx.search(text):
                votes[lane] += 1
    if not votes:
        return None, 0
    lane, v = votes.most_common(1)[0]
    v -= sum(2 for rx in H_NOT if rx.search(title))
    return (lane if v >= 3 else None), v


def ids_in(path: str) -> set[str]:
    if not os.path.exists(path):
        return set()
    with open(path, newline="", encoding="utf-8") as fh:
        return {r["memo_id"] for r in csv.DictReader(fh)}


def housing_queue(memos: dict, session: str) -> tuple[list[dict], str]:
    accepted = ids_in(os.path.join(MEMOS_DIR, f"housing-memos-{session}.csv"))
    rejected = ids_in(os.path.join(MEMOS_DIR, f"housing-exclusions-{session}.csv"))
    hit = sum(1 for i in accepted if i in memos and housing_score(memos[i])[0])
    check = f"housing rules catch {hit} of {len(accepted & memos.keys())} accepted housing memos"
    queue = []
    for i, m in memos.items():
        if i in accepted or i in rejected:
            continue
        lane, score = housing_score(m)
        if lane:
            queue.append({"memo_id": i, "chamber": m["chamber"], "proposed_lane": lane, "score": score,
                          "circulated": m.get("circulated_date", ""), "parties": parties(m),
                          "sponsors": len(m.get("sponsors", [])), "title": m["title"], "url": m.get("url", "")})
    queue.sort(key=lambda r: (-r["score"], r["memo_id"]))
    out = os.path.join(ROOT, "pipeline", "data", "memos", f"housing-review-queue-{session}.csv")
    os.makedirs(os.path.dirname(out), exist_ok=True)
    with open(out, "w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=["memo_id", "chamber", "proposed_lane", "score", "circulated",
                                           "parties", "sponsors", "title", "url"])
        w.writeheader()
        w.writerows(queue)
    return queue, check


def read_rows(path: str) -> dict[str, dict]:
    if not os.path.exists(path):
        return {}
    with open(path, newline="", encoding="utf-8") as fh:
        return {r["memo_id"]: r for r in csv.DictReader(fh)}


def build_feed(cpuf: str, memos: dict, session: str) -> int:
    """Write the memo list the /memos page filters: one row per memo, newest first."""
    with open(os.path.join(cpuf, "taxonomy", "shared_areas.csv"), newline="", encoding="utf-8") as fh:
        area_name = {r["area_id"]: r["area"] for r in csv.DictReader(fh)}
    areas = read_rows(os.path.join(MEMOS_DIR, f"memo-areas-{session}.csv"))
    housing = read_rows(os.path.join(MEMOS_DIR, f"housing-memos-{session}.csv"))
    urbanism = read_rows(os.path.join(MEMOS_DIR, f"urbanism-memos-{session}.csv"))
    rows = []
    for i, m in memos.items():
        sp = sorted(m.get("sponsors", []), key=lambda s: s.get("seq", 0))
        area = areas.get(i, {}).get("area_id", "other")
        rows.append({
            "id": i, "ch": m["chamber"][0], "date": m.get("circulated_date", ""), "title": m["title"],
            "sp": [[s.get("palegis_name", ""), s.get("party", "?")] for s in sp],
            "area": area, "areaName": area_name.get(area, area),
            "housing": housing[i]["lane"] if i in housing else "",
            "urb": urbanism[i]["lane"] if i in urbanism else "",
        })
    rows.sort(key=lambda r: (r["date"], int(r["id"])), reverse=True)
    out = os.path.join(MEMOS_DIR, f"memos-feed-{session}.json")
    with open(out, "w", encoding="utf-8") as fh:
        json.dump(rows, fh, ensure_ascii=False, separators=(",", ":"))
        fh.write("\n")
    return len(rows)


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--cpuf", required=True, help="a checkout of phila-urban-future/pa-legislature-data")
    ap.add_argument("--session", default="2027")
    a = ap.parse_args()
    memos = load_memos(a.cpuf, a.session)

    added = subject_areas(a.cpuf, memos, a.session)
    queue, check = housing_queue(memos, a.session)
    n_feed = build_feed(a.cpuf, memos, a.session)
    urb = subprocess.run([sys.executable, os.path.join(ROOT, "pipeline", "scripts", "classify_urbanism.py"),
                          "--memos", os.path.join(a.cpuf, "memos", a.session), "--session", a.session],
                         capture_output=True, text=True, check=True).stdout

    lines = [f"## Memo triage, session {a.session}", "",
             f"- {len(memos)} memos in CPUF; {len(added)} new, given a subject by rule",
             f"- memo feed for the site: {n_feed} memos",
             f"- housing review queue: {len(queue)} memos ({check})",
             f"- urbanism: {next((l.strip() for l in urb.splitlines() if l.startswith("review queue")), "no output")}"]
    if queue:
        lines += ["", "| memo | chamber | lane | title |", "|---|---|---|---|"]
        lines += [f"| [{r['memo_id']}]({r['url']}) | {r['chamber']} | {r['proposed_lane']} | {r['title']} |"
                  for r in queue[:25]]
    summary = "\n".join(lines)
    print(summary)
    if os.environ.get("GITHUB_STEP_SUMMARY"):
        with open(os.environ["GITHUB_STEP_SUMMARY"], "a") as fh:
            fh.write(summary + "\n")


if __name__ == "__main__":
    main()
