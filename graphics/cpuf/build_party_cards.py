"""Build CPUF-styled cards on the 2027-28 session’s first memos by party, and render them to PNG.

    /opt/homebrew/bin/python3.14 graphics/cpuf/build_party_cards.py

Reads the parsed memos (CPUF memos sheet / harvester NDJSON) and PA Housing Votes'
subject file (src/data/memos/memo-areas-<date>.csv). Writes party-cards.html and
three 1080x1350 PNGs to ~/Desktop.
"""
import collections
import csv
import glob
import json
import os
import tomllib

from playwright.sync_api import sync_playwright

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
# CPUF memos sheet (pull pa-legislature-data first); PA Housing Votes subject file for the same day
MEMOS = os.environ.get("CPUF_MEMOS", os.path.expanduser("~/Projects/pa-legislature-data-2027/memos/2027"))
ASOF = "2026-12-08"
SPAN = "Dec. 1–8, 2026"
AREAS = os.path.join(ROOT, "src", "data", "memos", "memo-areas-2027-12-08.csv")
OUT = os.environ.get("CARDS_OUT", os.path.expanduser("~/Desktop"))

M = {}
for f in glob.glob(os.path.join(MEMOS, "*.toml")):
    with open(f, "rb") as fh:
        r = tomllib.load(fh)
    M[r["memo_id"]] = r
A = {r["memo_id"]: r["area_id"] for r in csv.DictReader(open(AREAS))}
rows = []
for i, m in M.items():
    ps = {s.get("party") for s in m["sponsors"]}
    rows.append({"id": i, "ch": m["chamber"], "party": m["sponsors"][0].get("party"), "bi": {"D", "R"} <= ps,
                 "area": A[i], "spons": [(s["palegis_name"].split()[-1], s.get("party")) for s in m["sponsors"]]})

# ---- card 1: volume
vol = collections.Counter((r["ch"], r["party"]) for r in rows)
members = collections.defaultdict(set)
for r in rows:
    members[(r["ch"], r["party"])].add(r["spons"][0][0])
tot = collections.Counter(r["party"] for r in rows)
N = len(rows)


def chamber_block(ch, label):
    d, rr = vol[(ch, "D")], vol[(ch, "R")]
    md, mr = len(members[(ch, "D")]), len(members[(ch, "R")])
    return f'''
    <div class="ch">
      <div class="ch-head"><h3>{label}</h3><span>{d + rr} memos</span></div>
      <div class="split"><div class="d" style="flex:{d}"><b>{d}</b></div><div class="r" style="flex:{rr}"><b>{rr}</b></div></div>
      <div class="per">
        <div><span class="dot d"></span>{md} Democrats filed, <b>{d / md:.1f}</b> memos each</div>
        <div><span class="dot r"></span>{mr} Republicans filed, <b>{rr / mr:.1f}</b> memos each</div>
      </div>
    </div>'''


card1 = f'''
<section class="card" id="c1">
  <p class="kicker">PA co-sponsorship memos · {SPAN}</p>
  <h1>Democrats wrote nearly three in four memos</h1>
  <p class="dek">{N:,} memos circulated Dec. 1–8, the first days of the 2027–28 session, counted by the party of the member who circulated each one.</p>
  <div class="big">
    <div><span class="n d-t">{tot["D"]}</span><span class="l">Democratic · {tot["D"] / N:.0%}</span></div>
    <div><span class="n r-t">{tot["R"]}</span><span class="l">Republican · {tot["R"] / N:.0%}</span></div>
  </div>
  {chamber_block("house", "House")}
  {chamber_block("senate", "Senate")}
  <p class="note">Democrats now control both chambers: the House 114–89 and the Senate 26–24.</p>
  <p class="src">Source: palegis.us co-sponsorship memos.</p>
  <img class="logo" src="assets/cpuf-logomark-color.svg" alt="">
</section>'''

# ---- card 2: subject diverging
names = {"business_econ": "Business and economy", "safety_justice": "Public safety and justice",
         "health_human": "Health and human services", "tax_budget": "Taxes and budget",
         "env_energy": "Environment and energy", "education": "Education and youth",
         "housing_land": "Housing and land use", "govt_ethics": "Government and elections",
         "labor": "Labor and workforce", "transport": "Transportation and streets"}
ca = collections.Counter((r["area"], r["party"]) for r in rows)
subj = []
for a, nm in names.items():
    d, rr = ca[(a, "D")] / tot["D"], ca[(a, "R")] / tot["R"]
    subj.append((rr - d, nm, d, rr, ca[(a, "D")], ca[(a, "R")]))
subj.sort(reverse=True)
scale = 500 / max(max(s[2], s[3]) for s in subj)
srows = ""
for _, nm, d, rr, nd, nr in subj:
    srows += f'''
    <div class="pb">
      <div class="pl">{nm}</div>
      <div class="pbars">
        <div class="pbar"><div class="bar d" style="width:{max(d * scale, 2):.0f}px"></div><span>{d:.0%}</span></div>
        <div class="pbar"><div class="bar r" style="width:{max(rr * scale, 2):.0f}px"></div><span>{rr:.0%}</span></div>
      </div>
    </div>'''
card2 = f'''
<section class="card" id="c2">
  <p class="kicker">PA co-sponsorship memos · {SPAN}</p>
  <h1>Republicans filed on taxes. Democrats on health and housing.</h1>
  <p class="dek">Share of each party’s memos in each subject. Democrats filed {tot["D"]} memos, Republicans {tot["R"]}.</p>
  <div class="leg"><span><i class="sw d"></i>Share of Democratic memos</span><span><i class="sw r"></i>Share of Republican memos</span></div>
  {srows}
  <p class="note">Republicans led two housing memos, both Sen. Picozzi’s (an elevator mandate and grants for homes near new jobs), plus property-tax memos counted under taxes. They joined ten Democratic housing memos as sponsors.</p>
  <p class="src">Subjects from subject-area rules applied to memo titles and text, housing checked by hand; approximate. Not shown: other, ceremonial, and parks and arts. Source: palegis.us.</p>
  <img class="logo" src="assets/cpuf-logomark-color.svg" alt="">
</section>'''

# ---- card 3: crossover
bi = [r for r in rows if r["bi"]]
bi_d = sum(1 for r in bi if r["party"] == "D")
crossR = collections.Counter(s for r in rows if r["party"] == "D" for s, p in r["spons"] if p == "R")
top = crossR.most_common(4)
mx = top[0][1]
who = "".join(f'<div class="hb"><span class="nm">{n}</span><div class="bar r" style="width:{c / mx * 200:.0f}px"></div><b>{c}</b></div>' for n, c in top)
short = {"health_human": "Health", "housing_land": "Housing", "business_econ": "Business", "safety_justice": "Public safety", "govt_ethics": "Government", "transport": "Transportation", "tax_budget": "Taxes", "env_energy": "Environment", "education": "Education", "labor": "Labor"}
bsub = collections.Counter(short[r["area"]] for r in bi if r["area"] in short).most_common(4)
mx2 = bsub[0][1]
subs = "".join(f'<div class="hb"><span class="nm">{n}</span><div class="bar m" style="width:{c / mx2 * 200:.0f}px"></div><b>{c}</b></div>' for n, c in bsub)
pairs = [
    ("Minimum wage", "Raise it to $15 · Green, Kenyatta, Khan", "A “responsible increase” · Sen. Laughlin"),
    ("Kratom", "Standards and labeling · Kosierowski", "Controlled substance · Sen. Brooks"),
    ("AI nudification apps", "Protect children · Shusterman", "Ban the apps · Sen. Brooks"),
    ("Data centers", "Moratorium · Sen. Muth; emergency plans · Sappey", "Transparency · Sen. Baker"),
    ("Medicaid integrity", "Accountability act · Boyd, Mazzocco", "Fraud · Sen. Phillips-Hill; waivers · Stambaugh"),
    ("Property tax", "End homestead and farm taxes · Sen. Boscola", "End school property tax · Sen. Gebhard, Stambaugh"),
    ("Speed enforcement", "Local speed cameras · Khan", "RADAR and LIDAR for local police · Cooper"),
]
prows = "".join(f'<div class="pr"><div class="is">{a}</div><div class="pd">{b}</div><div class="pp">{c}</div></div>' for a, b, c in pairs)
card3 = f'''
<section class="card" id="c3">
  <p class="kicker">PA co-sponsorship memos · {SPAN}</p>
  <h1>Where the parties meet</h1>
  <p class="dek"><b>{len(bi)}</b> of {N:,} memos ({len(bi) / N:.0%}) list sponsors from both parties: {bi_d} led by Democrats, {len(bi) - bi_d} by Republicans.</p>
  <div class="two">
    <div><h3>Republicans who joined Democratic memos most</h3>{who}</div>
    <div><h3>Bipartisan memos by subject</h3>{subs}</div>
  </div>
  <h3 class="sec">Same issue, separate memos</h3>
  <div class="pr head"><div class="is"></div><div class="pd d-t">Democratic</div><div class="pp r-t">Republican</div></div>
  {prows}
  <p class="note">Open primaries drew bipartisan memos in both chambers: Sen. Boscola with Sen. Laughlin (R), and Solomon with Shaffer (R).</p>
  <p class="src">Sponsors are the members named on the memo; colleagues who sign on aren’t listed until a bill is introduced. Unlabeled names are House members. Source: palegis.us.</p>
  <img class="logo" src="assets/cpuf-logomark-color.svg" alt="">
</section>'''

css = '''
@font-face { font-family: "Unbounded"; src: url("assets/Unbounded.ttf"); font-weight: 200 900; }
:root { --ink:#1c1419; --muted:#6e6168; --line:#e3d9ce; --bg:#f7f2ec; --panel:#efe8e0; --card:#fbf8f4;
  --mul:#6a1a49; --dem:#1d4ed8; --rep:#b91c1c; }
* { box-sizing: border-box; margin: 0; padding: 0; }
body { background: #333; font-family: Roboto, system-ui, -apple-system, "Segoe UI", sans-serif; color: var(--ink); padding: 20px; display: flex; gap: 20px; flex-wrap: wrap; }
.card { width: 1080px; height: 1350px; background: var(--bg); position: relative; padding: 76px 80px 150px; display: flex; flex-direction: column; overflow: hidden; border-top: 18px solid var(--mul); }
.kicker { font-family: "Unbounded"; font-weight: 600; font-size: 22px; color: var(--mul); text-transform: uppercase; letter-spacing: 0.06em; margin-bottom: 20px; }
h1 { font-family: "Unbounded"; font-weight: 600; font-size: 58px; line-height: 1.12; letter-spacing: 0; color: var(--ink); margin-bottom: 20px; }
h3 { font-family: "Unbounded"; font-weight: 600; font-size: 22px; line-height: 1.25; color: var(--mul); margin-bottom: 12px; }
.dek { font-size: 26px; line-height: 1.35; color: var(--ink); margin-bottom: 28px; }
.d-t { color: var(--dem); } .r-t { color: var(--rep); }
.note { font-size: 23px; line-height: 1.35; background: var(--card); border-left: 6px solid var(--mul); padding: 14px 18px; margin-top: auto; }
.src { position: absolute; left: 80px; bottom: 52px; width: 640px; font-size: 17px; line-height: 1.35; color: var(--muted); }
.logo { position: absolute; right: 64px; bottom: 44px; width: 96px; }
/* card 1 */
.big { display: flex; gap: 60px; margin-bottom: 30px; }
.big div { display: flex; flex-direction: column; }
.big .n { font-family: "Unbounded"; font-weight: 600; font-size: 110px; line-height: 1; }
.big .l { font-size: 24px; font-weight: 600; color: var(--muted); margin-top: 6px; }
.ch { background: var(--card); border: 1px solid var(--line); padding: 22px 26px; margin-bottom: 18px; }
.ch-head { display: flex; justify-content: space-between; align-items: baseline; margin-bottom: 12px; }
.ch-head h3 { margin: 0; font-size: 28px; color: var(--ink); }
.ch-head span { font-size: 22px; color: var(--muted); font-weight: 600; }
.split { display: flex; height: 64px; margin-bottom: 14px; }
.split div { display: flex; align-items: center; padding: 0 14px; color: #fff; font-size: 26px; }
.split .d { background: var(--dem); } .split .r { background: var(--rep); justify-content: flex-end; }
.per { display: flex; flex-direction: column; gap: 6px; font-size: 22px; }
.dot { display: inline-block; width: 16px; height: 16px; border-radius: 50%; margin-right: 10px; vertical-align: -1px; }
.dot.d { background: var(--dem); } .dot.r { background: var(--rep); }
/* card 2 */
.dv-head { display: grid; grid-template-columns: 1fr 1fr; font-family: "Unbounded"; font-weight: 600; font-size: 20px; margin-bottom: 10px; }
.dv-head span:first-child { text-align: left; } .dv-head span:last-child { text-align: right; }
.dv { display: grid; grid-template-columns: 1fr 250px 1fr; align-items: center; height: 54px; border-top: 1px solid var(--line); }
.side { display: flex; align-items: center; gap: 10px; }
.side.left { justify-content: flex-end; } .side.right { justify-content: flex-start; }
.bar { height: 30px; } .bar.d { background: var(--dem); } .bar.r { background: var(--rep); } .bar.m { background: var(--mul); }
.pct { font-size: 21px; font-weight: 700; min-width: 46px; }
.side.left .pct { text-align: right; }
.mid { text-align: center; font-size: 20px; font-weight: 600; line-height: 1.15; padding: 0 10px; }
/* card 2 paired bars */
.leg { display: flex; gap: 28px; font-size: 21px; font-weight: 600; margin-bottom: 14px; }
.leg span { display: inline-flex; align-items: center; gap: 8px; }
.sw { display: inline-block; width: 20px; height: 20px; } .sw.d { background: var(--dem); } .sw.r { background: var(--rep); }
.pb { display: grid; grid-template-columns: 300px 1fr; gap: 18px; align-items: center; padding: 5px 0; border-top: 1px solid var(--line); }
.pl { font-size: 22px; font-weight: 600; line-height: 1.2; }
.pbars { display: flex; flex-direction: column; gap: 3px; }
.pbar { display: flex; align-items: center; gap: 10px; height: 20px; }
.pbar .bar { height: 20px; }
.pbar span { font-size: 19px; font-weight: 700; }
/* card 3 */
.two { display: grid; grid-template-columns: 1fr 1fr; gap: 36px; margin-bottom: 26px; }
.hb { display: flex; align-items: center; gap: 10px; height: 38px; font-size: 21px; }
.hb .nm { width: 190px; font-weight: 600; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
.hb .bar { height: 22px; }
.sec { margin-top: 4px; }
.pr { display: grid; grid-template-columns: 200px 1fr 1fr; gap: 18px; padding: 9px 0; border-top: 1px solid var(--line); font-size: 19px; line-height: 1.3; align-items: start; }
.pr.head { border-top: none; padding-top: 0; font-family: "Unbounded"; font-weight: 600; font-size: 18px; }
.pr .is { font-weight: 700; }
#c3 .note { margin-top: 18px; }
'''

html = f'<!doctype html><html><head><meta charset="utf-8"><style>{css}</style></head><body>{card1}{card2}{card3}</body></html>'
path = os.path.join(HERE, "party-cards.html")
open(path, "w").write(html)

with sync_playwright() as p:
    b = p.chromium.launch()
    pg = b.new_page(viewport={"width": 3400, "height": 1450}, device_scale_factor=1)
    pg.goto("file://" + path)
    pg.wait_for_timeout(600)
    for cid, name in [("c1", "pa-memos-by-party-volume"), ("c2", "pa-memos-by-party-subjects"), ("c3", "pa-memos-party-crossover")]:
        pg.locator(f"#{cid}").screenshot(path=os.path.join(OUT, f"{name}-{ASOF}.png"))
    b.close()
print("rendered to", OUT)
