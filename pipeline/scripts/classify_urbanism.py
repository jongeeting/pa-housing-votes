"""Propose urbanism lanes for co-sponsorship memos, learning from PA Housing Votes' labels.

    python3 pipeline/scripts/classify_urbanism.py \
        --memos ~/projects/pa-legislature-data/memos/2027 \
        [--session 2027] [--out pipeline/data/urbanism]

Inputs
  --memos    a folder of CPUF memo records (memos/<session>/*.toml), or the harvester's
             build/ndjson/memos.ndjson. Raw data comes from CPUF; nothing here is fetched.
  labels     src/data/memos/urbanism-memos-<session>.csv   positives: memo_id, lane
             src/data/memos/urbanism-exclusions-<session>.csv   negatives: memo_id
             A row counts as Jon's label once its `reviewed` column is filled in; until then
             it is a draft label and is reported separately.

Two scorers, side by side:
  rules   readable patterns per lane (LANES below). They work with no labels at all.
  model   naive Bayes over title and text words, trained on the labels. Weak while there are
          only a few dozen labels; it is here so it improves as labels accumulate.

Each run prints how both do against the labels (leave-one-out for the model) and writes
review-queue-<session>.csv: every unlabeled memo either scorer thinks is urbanism, with the
proposed lane, for Jon to accept (add to urbanism-memos) or reject (add to exclusions).

Standard library only.
"""
from __future__ import annotations

import argparse
import collections
import csv
import glob
import json
import math
import os
import re
import tomllib

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

# lane -> patterns. Title matches count 2, text matches 1. Keep these readable: they are the
# first place to fix a wrong call.
LANES = {
    "transit": [
        r"\btransit\b", r"public transportation", r"\bSEPTA\b", r"port authority", r"\bbus(?:es)?\b",
        r"\brail\b", r"transportation projects?", r"public-private partnerships?",
    ],
    "street_safety": [
        r"speed enforcement", r"speed cameras?", r"\bRADAR\b", r"\bLIDAR\b", r"traffic calming",
        r"\bdaylighting\b", r"bicycl|\bbike lanes?\b", r"pedestrian", r"high injury network",
        r"vision zero", r"road safety", r"traffic safety",
    ],
    "roads_pricing_ev": [
        r"\bparking\b", r"mileage-based", r"user fee", r"\btolls?\b", r"congestion",
        r"electric vehicle|\bEVs?\b|charging station", r"\bPennDOT\b", r"turnback", r"highway",
    ],
    "housing_supply": [
        r"\bzoning\b", r"accessory dwelling|\bADUs?\b", r"by[- ]right", r"starter homes?", r"missing middle",
        r"duplex|triplex|fourplex", r"single[- ](?:exit|stair)", r"unrelated (?:persons|individuals|roommates)",
        r"fire sprinklers?", r"minimum lot", r"parking minimums?", r"construction code",
    ],
    "land_use_local": [
        r"land development", r"subdivision", r"planning code", r"\bTRIDs?\b",
        r"tax increment", r"redevelopment authorit", r"municipal fiscal", r"public spaces?",
        r"stormwater|\bMS4\b", r"public notice|advertis(?:e|ing) .*notice",
    ],
}
# Words that look urbanist but usually aren't: each title hit subtracts 2.
NOT = [r"emergency vehicles?", r"school vehicles?", r"recreational vehicle", r"registration",
       r"emissions inspection", r"rental", r"probation", r"unpaid .*tolls", r"data centers?"]

LANE_RX = {lane: [re.compile(p, re.I) for p in ps] for lane, ps in LANES.items()}
NOT_RX = [re.compile(p, re.I) for p in NOT]
WORD = re.compile(r"[a-z][a-z\-]{2,}")
STOP = set("""the and for with that this will would from have has are was were been their they them
into such these those which while also more than other upon over under each about after before
pennsylvania commonwealth legislation introduce introducing colleagues near future please join
cosponsor cosponsoring memo bill house senate act law state""".split())


def load_memos(path: str) -> dict[str, dict]:
    out = {}
    if path.endswith(".ndjson"):
        for line in open(path, encoding="utf-8"):
            r = json.loads(line)
            out[r["memo_id"]] = r
    else:
        for f in glob.glob(os.path.join(path, "*.toml")):
            with open(f, "rb") as fh:
                r = tomllib.load(fh)
            out[r["memo_id"]] = r
    return out


def load_labels(session: str):
    d = os.path.join(ROOT, "src", "data", "memos")
    pos, neg = {}, {}
    with open(os.path.join(d, f"urbanism-memos-{session}.csv"), newline="", encoding="utf-8") as fh:
        for r in csv.DictReader(fh):
            pos[r["memo_id"]] = (r["lane"], bool(r.get("reviewed", "").strip()))
    p = os.path.join(d, f"urbanism-exclusions-{session}.csv")
    if os.path.exists(p):
        with open(p, newline="", encoding="utf-8") as fh:
            for r in csv.DictReader(fh):
                neg[r["memo_id"]] = bool(r.get("reviewed", "").strip())
    return pos, neg


def rule_score(m: dict) -> tuple[str | None, int]:
    title, text = m["title"], m.get("text", "")[:1500]
    votes = collections.Counter()
    for lane, rxs in LANE_RX.items():
        for rx in rxs:
            if rx.search(title):
                votes[lane] += 2
            if rx.search(text):
                votes[lane] += 1
    penalty = sum(2 for rx in NOT_RX if rx.search(title))
    if not votes:
        return None, 0
    lane, v = votes.most_common(1)[0]
    v -= penalty
    return (lane if v >= 3 else None), v


def words(m: dict) -> list[str]:
    s = (m["title"] + " ") * 3 + m.get("text", "")[:1500]
    return [w for w in WORD.findall(s.lower()) if w not in STOP]


class NB:
    """Multinomial naive Bayes, classes = lanes + 'none'. Laplace smoothing."""

    def fit(self, docs: list[tuple[list[str], str]]):
        self.classes = collections.Counter(c for _, c in docs)
        self.counts = {c: collections.Counter() for c in self.classes}
        for ws, c in docs:
            self.counts[c].update(ws)
        self.vocab = set(w for ws, _ in docs for w in ws)
        self.totals = {c: sum(cnt.values()) for c, cnt in self.counts.items()}
        return self

    def predict(self, ws: list[str]) -> tuple[str, float]:
        n = sum(self.classes.values())
        V = len(self.vocab) + 1
        logp = {}
        for c in self.classes:
            lp = math.log(self.classes[c] / n)
            for w in ws:
                lp += math.log((self.counts[c][w] + 1) / (self.totals[c] + V))
            logp[c] = lp
        best = max(logp, key=logp.get)
        mx = logp[best]
        z = sum(math.exp(v - mx) for v in logp.values())
        return best, 1 / z


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--memos", required=True)
    ap.add_argument("--session", default="2027")
    ap.add_argument("--out", default=os.path.join(ROOT, "pipeline", "data", "urbanism"))
    a = ap.parse_args()
    memos = load_memos(a.memos)
    pos, neg = load_labels(a.session)
    labeled = {i: lane for i, (lane, _) in pos.items()} | {i: "none" for i in neg}
    missing = [i for i in labeled if i not in memos]
    if missing:
        print(f"labels for memos not in --memos (skipped): {missing}")
    labeled = {i: c for i, c in labeled.items() if i in memos}
    reviewed = sum(1 for _, r in pos.values() if r) + sum(1 for r in neg.values() if r)
    print(f"{len(memos)} memos; {len(labeled)} labeled ({sum(c != 'none' for c in labeled.values())} urbanism, "
          f"{sum(c == 'none' for c in labeled.values())} not); {reviewed} reviewed by Jon")

    # rules against labels
    tp = fp = fn = lane_ok = 0
    for i, c in labeled.items():
        lane, _ = rule_score(memos[i])
        if c != "none" and lane:
            tp += 1
            lane_ok += lane == c
        elif c != "none":
            fn += 1
        elif lane:
            fp += 1
    print(f"rules:  precision {tp / max(tp + fp, 1):.2f}  recall {tp / max(tp + fn, 1):.2f}  "
          f"right lane {lane_ok}/{tp}")

    # model, leave-one-out
    docs = {i: (words(memos[i]), c) for i, c in labeled.items()}
    tp = fp = fn = 0
    for i, (ws, c) in docs.items():
        nb = NB().fit([d for j, d in docs.items() if j != i])
        guess, _ = nb.predict(ws)
        if c != "none" and guess != "none":
            tp += 1
        elif c != "none":
            fn += 1
        elif guess != "none":
            fp += 1
    print(f"model:  precision {tp / max(tp + fp, 1):.2f}  recall {tp / max(tp + fn, 1):.2f}  (leave-one-out)")

    # review queue: unlabeled memos either scorer calls urbanism
    nb = NB().fit(list(docs.values()))
    queue = []
    for i, m in memos.items():
        if i in labeled:
            continue
        lane, score = rule_score(m)
        guess, p = nb.predict(words(m))
        # The model alone is noise until it has a few hundred labels (most memos are not
        # urbanism, and few negatives are labeled yet): queue its picks only when the rules
        # also saw at least one urbanism word.
        if lane or (guess != "none" and p >= 0.9 and score > 0):
            queue.append({"memo_id": i, "chamber": m["chamber"], "rules_lane": lane or "",
                          "rules_score": score, "model_lane": guess if guess != "none" else "",
                          "model_p": f"{p:.2f}", "title": m["title"]})
    queue.sort(key=lambda r: (-(r["rules_score"]), r["memo_id"]))
    os.makedirs(a.out, exist_ok=True)
    path = os.path.join(a.out, f"review-queue-{a.session}.csv")
    with open(path, "w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=["memo_id", "chamber", "rules_lane", "rules_score",
                                           "model_lane", "model_p", "title"])
        w.writeheader()
        w.writerows(queue)
    print(f"review queue: {len(queue)} unlabeled memos -> {os.path.relpath(path, ROOT)}")
    for r in queue[:15]:
        print(f"  {r['memo_id']} {r['rules_lane'] or '-':<17} {r['model_lane'] or '-':<17} {r['title'][:70]}")


if __name__ == "__main__":
    main()
