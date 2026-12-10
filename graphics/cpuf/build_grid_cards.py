#!/usr/bin/env python3
"""CPUF housing and urbanism memo grids, in the CPUF brand kit (github.com/phila-urban-future/brand).

Reads the curated rows of the T08b (housing) and T09 (urbanism) grids from the BPN graphics skill, so the
editorial calls stay in one place, and lays them out with the CPUF kit: Bricolage Grotesque Bold headings, Inter
body, black text on white, lane bars in brand colors, the full-color logo (white background only).

    python3 build_grid_cards.py <out-dir> [DATE-LABEL]
"""
import html, pathlib, re, sys
from playwright.sync_api import sync_playwright

HERE = pathlib.Path(__file__).resolve().parent
SRC = pathlib.Path.home() / ".claude/skills/bpn-social-graphics/instagram.html"
OUT = pathlib.Path(sys.argv[1]); OUT.mkdir(parents=True, exist_ok=True)
WHEN = sys.argv[2] if len(sys.argv) > 2 else "Dec. 1 to 9, 2026"

CARDS = {
    "housing": dict(block="t08b-memo-grid-pt", file="cpuf-pa-memos-housing-grid",
        title="99 housing memos, led by property taxes and renter protections",
        dek="Housing co-sponsorship memos, " + WHEN + ". The number is how many legislators signed; D+R means both parties.",
        colors=["#6A1A49", "#A74F39", "#528F6C", "#000000", "#D77A32"]),
    "urbanism": dict(block="t09-urbanism-grid-pt",
        extra=".r{font-size:19px;line-height:1.36}.lane{padding:8px 14px 6px 16px;margin-bottom:7px}.lt{font-size:21px;margin-bottom:2px}", file="cpuf-pa-memos-urbanism-grid",
        title="73 memos on housing supply, transit, streets and land use",
        dek="Co-sponsorship memos, " + WHEN + ". The number is how many legislators signed. D+R means both parties.",
        colors=["#6A1A49", "#528F6C", "#A74F39", "#000000", "#D77A32"]),
}

# Rows for memos accepted after the BPN grids were last hand-edited (Dec. 9 calls). (lane index, side 0 = Senate / 1 = House,
# label, sponsors). RENAME fixes a lane's running count in a label.
EXTRA = {
    "housing": [(0, 1, "Single-exit stairwell study", "1"), (0, 1, "Zoning enforcement notices", "3"),
                (1, 1, "Veterans’ homelessness", "1"), (1, 1, "Homeless ID card fees", "1"), (1, 1, "Lease-to-own homeownership", "1"),
                (2, 1, "Land bank liability exemption", "1")],
    "urbanism": [(0, 1, "Single-exit stairwell study", "1"), (0, 1, "Zoning enforcement notices", "3"),
                 (1, 1, "Protecting transit operators", "1"), (1, 1, "Transit local match", "1"),
                 (2, 0, "Parking-protected bike lanes", "5"), (2, 1, "E-bike safety and infrastructure", "1"), (2, 1, "Intelligent speed assistance", "1"),
                 (4, 1, "Specific plans expansion", "1"), (4, 1, "Green roof tax credit", "1")],
}
RENAME = {"housing": {"Other property tax memos (17)": "Other property tax memos (19)"}, "urbanism": {"Stormwater memos (5)": "Stormwater memos (6)"}}

def block(src, bid):
    i = src.index(f'id="{bid}"'); j = src.index("<!-- T", i) if "<!-- T" in src[i:] else len(src)
    return src[i:j]

def parse(b):
    lanes = []
    for chunk in re.split(r'<div class="lane(?: [^"]*)?">', b)[1:]:
        title = re.search(r'class="lane-title">(.*?)</div>', chunk, re.S)
        cols = re.findall(r'<div class="col">(.*?)</div></div>(?=<div class="col">|</div>\s*</div>|\s*</div>)', chunk, re.S)
        if not title: continue
        sides = []
        for col in re.split(r'<div class="col">', chunk)[1:3]:
            rows = []
            for r in re.findall(r'<div class="r">(.*?)</div></div>', col, re.S):
                n = re.search(r'<div class="n">(.*?)</div>', r, re.S)
                k = re.search(r'<div class="k">(.*)$', r, re.S)
                if not n: continue
                tags = [(c, re.sub(r"<[^>]+>", "", t)) for c, t in re.findall(r'<span class="([\w-]+)">(.*?)</span>', k.group(1) if k else "")]
                rows.append((re.sub(r"<[^>]+>", "", n.group(1)), tags))
            sides.append(rows)
        lanes.append((re.sub(r"<[^>]+>", "", title.group(1)), sides + [[]] * (2 - len(sides))))
    return lanes

def cell(rows):
    out = []
    for name, tags in rows:
        t = "".join(f'<span class="tg tg-{c}">{html.escape(x)}</span>' if c != "c" else f'<span class="ct">{html.escape(x)}</span>' for c, x in tags)
        out.append(f'<div class="r"><span class="n">{html.escape(name)}</span><span class="k">{t}</span></div>')
    return "".join(out)

CSS = """
@import url('https://fonts.googleapis.com/css2?family=Bricolage+Grotesque:opsz,wght@12..96,500..800&family=Inter:wght@400;500;600&display=swap');
*{box-sizing:border-box;margin:0}
body{width:1080px;height:1350px;background:#fff;color:#000;font-family:'Inter',system-ui,sans-serif;display:flex;flex-direction:column}
.band{background:#6A1A49;color:#fff;padding:40px 56px 28px}
.kick{font-size:18px;font-weight:600;letter-spacing:.12em;text-transform:uppercase;color:#FFE587}
h1{font-family:'Bricolage Grotesque','Helvetica Neue',sans-serif;font-weight:700;font-size:54px;line-height:1.0;margin:10px 0 0;letter-spacing:-.015em}
.main{flex:1;display:flex;flex-direction:column;padding:16px 56px 30px}
.dek{font-size:19px;line-height:1.35;margin-bottom:10px}
.hd{display:grid;grid-template-columns:1fr 1fr;gap:20px;font-family:'Bricolage Grotesque',sans-serif;font-size:24px;font-weight:700;padding:0 4px 6px 4px}
.hd div{display:flex;justify-content:space-between;align-items:baseline;border-bottom:3px solid #000;padding-bottom:4px}.hd span+span{font-family:Inter;font-size:13px;font-weight:500;letter-spacing:.06em}
.lane{margin-bottom:8px;padding:5px 12px 4px 16px;border-left:10px solid var(--c)}
.lt{font-family:'Bricolage Grotesque',sans-serif;font-size:21px;font-weight:700;margin-bottom:1px}
.g{display:grid;grid-template-columns:1fr 1fr;gap:20px}
.r{display:flex;justify-content:space-between;align-items:center;gap:8px;font-size:17.5px;line-height:1.26;border-bottom:1px solid rgba(0,0,0,.2)}
.r:last-child{border-bottom:0}
.k{display:flex;gap:7px;align-items:center;flex:none}
.ct{font-weight:700;min-width:34px;text-align:right}
.tg{font-size:12px;font-weight:600;letter-spacing:.05em;text-transform:uppercase;padding:1px 6px;border-radius:3px;white-space:nowrap}
.tg-bi{background:#DAB51A;color:#000}.tg-tag-against{background:#000;color:#fff}
.foot{margin-top:auto;display:flex;justify-content:space-between;align-items:flex-end;padding-top:10px}
.foot p{font-size:15px;line-height:1.35;max-width:560px}
.lg svg{width:270px;height:auto}
"""

def page(spec, lanes):
    body = []
    for i, (title, (l, r)) in enumerate(lanes):
        body.append(f'<div class="lane" style="--c:{spec["colors"][i % 5]}"><div class="lt">{html.escape(title)}</div><div class="g"><div>{cell(l)}</div><div>{cell(r)}</div></div></div>')
    logo = (HERE / "assets/CPUF_Horizontal_Color.svg").read_text()
    return f"""<!doctype html><meta charset=utf-8><style>{CSS}{spec.get("extra","")}</style><body>
<div class=band><div class=kick>CPUF · Pennsylvania General Assembly record</div>
<h1>{html.escape(spec['title'])}</h1></div><div class=main><p class=dek>{html.escape(spec['dek'])}</p>
<div class=hd><div><span>Senate</span><span>Sponsors ↓</span></div><div><span>House</span><span>Sponsors ↓</span></div></div>
{''.join(body)}
<div class=foot><p>Source: palegis.us. Sponsors are the members named on the memo; colleagues who sign on aren’t listed until a bill is introduced. Issue groups are CPUF’s.</p><div class=lg>{logo}</div></div>
</div></body>"""

src = SRC.read_text()
with sync_playwright() as p:
    br = p.chromium.launch(); pg = br.new_page(viewport={"width": 1080, "height": 1350}, device_scale_factor=2)
    for key, spec in CARDS.items():
        lanes = parse(block(src, spec["block"]))
        for li, side, name, n in EXTRA[key]:
            lanes[li][1][side].append((name, [("c", n)]))
        for title_, (l_, r_) in lanes:
            for rows in (l_, r_):
                for i, (nm, tg) in enumerate(rows):
                    rows[i] = (RENAME[key].get(nm, nm), tg)
        fs = 19.0 if key == "urbanism" else 17.5
        while True:
            h = page(spec, lanes).replace("</style>", f".r{{font-size:{fs}px}}</style>", 1)
            pg.set_content(h, wait_until="networkidle"); pg.evaluate("document.fonts.ready")
            if not pg.evaluate("document.body.scrollHeight > 1350") or fs < 14: break
            fs -= 0.5
        pg.set_content(h, wait_until="networkidle"); pg.evaluate("document.fonts.ready")
        over = pg.evaluate("document.body.scrollHeight > 1350")
        dest = OUT / f"{spec['file']}.png"; pg.screenshot(path=str(dest)); print(dest, "OVERFLOW" if over else "ok", len(lanes), "lanes")
    br.close()
