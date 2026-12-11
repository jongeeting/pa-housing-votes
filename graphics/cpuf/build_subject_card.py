#!/usr/bin/env python3
"""CPUF version of the BPN "all memos by subject" card (T10): every memo, by subject area, House and Senate stacked.

    /opt/homebrew/bin/python3.14 build_subject_card.py <out-dir> [DATE-LABEL]

Counts come from the memo feed (src/data/memos/memos-feed-2027.json). Housing and transportation, the topics CPUF
follows most closely, are set in bold, as on the BPN card.
"""
import html, json, pathlib, sys, datetime
from playwright.sync_api import sync_playwright

HERE = pathlib.Path(__file__).resolve().parent
ROOT = HERE.parent.parent
OUT = pathlib.Path(sys.argv[1]); OUT.mkdir(parents=True, exist_ok=True)

_src = (HERE / "build_grid_cards.py").read_text()
exec(_src[_src.index("CSS = "):_src.index("def page(spec, lanes):")])

feed = json.load(open(ROOT / "src/data/memos/memos-feed-2027.json")); feed = feed if isinstance(feed, list) else feed["memos"]
NAMES = {"business_econ": "Business and economy", "safety_justice": "Public safety and justice", "tax_budget": "Taxes and budget",
         "env_energy": "Environment and energy", "health_human": "Health and human services", "education": "Education and youth",
         "govt_ethics": "Government and elections", "transport": "Transportation and streets", "housing_land": "Housing and land use",
         "labor": "Labor and workforce", "ceremonial": "Ceremonial", "parks_arts": "Parks, arts and culture", "other": "Other"}
LAST = {"ceremonial", "parks_arts", "other"}; HL = {"transport", "housing_land"}
rows = {}
for m in feed:
    r = rows.setdefault(m["area"], [0, 0]); r[0 if m["ch"] == "h" else 1] += 1
order = sorted(rows, key=lambda a: (a in LAST, -sum(rows[a])))
total = len(feed); nh = sum(r[0] for r in rows.values()); ns = total - nh
first = min(m["date"] for m in feed); last = max(m["date"] for m in feed)
d0, d1 = datetime.date.fromisoformat(first), datetime.date.fromisoformat(last)
fmt = lambda d: f"{d.strftime('%b.')} {d.day}"
days = (d1 - d0).days + 1
WORD = {1: "one", 2: "two", 3: "three", 4: "four", 5: "five", 6: "six", 7: "seven", 8: "eight", 9: "nine", 10: "ten", 11: "eleven", 12: "twelve"}
mx = max(sum(r) for r in rows.values())
bars = "".join(
    f'<div class="sr{" hl" if a in HL else ""}"><div class="lab">{NAMES.get(a, a)}</div><div class="bw"><div class="b"><i class="h" style="width:{rows[a][0]/mx*100:.2f}%"></i><i class="s" style="width:{rows[a][1]/mx*100:.2f}%"></i></div></div><div class="tot">{sum(rows[a]):,}</div></div>'
    for a in order)
logo = (HERE / "assets/CPUF_Horizontal_Color.svg").read_text()
extra = """
.legend{display:flex;gap:22px;font-size:17px;margin:2px 0 10px}.legend i{display:inline-block;width:14px;height:14px;border-radius:3px;margin-right:7px;vertical-align:-2px}
.sr{display:grid;grid-template-columns:350px 1fr 80px;align-items:center;gap:14px;margin:0;padding:10px 0;border-bottom:1px solid rgba(0,0,0,.15)}
.lab{font-size:25px;text-align:right}.hl .lab{font-weight:700}.b{display:flex;height:50px;background:#f3eef1}.b i{display:block;height:100%}
i.h{background:#6A1A49}i.s{background:#528F6C}.tot{font-family:'Bricolage Grotesque',sans-serif;font-weight:700;font-size:30px}
"""
page = f"""<!doctype html><meta charset=utf-8><style>{CSS}{extra}</style><body>
<div class=band><div class=kick>CPUF · Pennsylvania General Assembly record</div><h1>{total:,} memos in {WORD.get(days, days)} days</h1></div>
<div class=main><p class=dek>Every co-sponsorship memo circulated {fmt(d0)} to {fmt(d1)}, {d1.year}, the first days of the 2027–28 session, by subject. The House sent {nh:,}, the Senate {ns:,}.</p>
<div class=legend><span><i style="background:#6A1A49"></i>House</span><span><i style="background:#528F6C"></i>Senate</span></div>
{bars}
<div class=foot><p>Subjects from CPUF’s subject-area rules applied to each memo’s title and text. Approximate. Source: palegis.us.</p><div class=lg>{logo}</div></div></div></body>"""
with sync_playwright() as p:
    br = p.chromium.launch(); pg = br.new_page(viewport={"width": 1080, "height": 1350}, device_scale_factor=2)
    pg.set_content(page, wait_until="networkidle"); pg.evaluate("document.fonts.ready")
    over = pg.evaluate("document.body.scrollHeight > 1350")
    dest = OUT / "cpuf-pa-memos-subjects.png"; pg.screenshot(path=str(dest)); print(dest, "OVERFLOW" if over else "ok", total, "memos")
    br.close()
