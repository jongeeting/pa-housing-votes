#!/usr/bin/env python3
"""CPUF topic memo grids (energy, data centers, AI, property taxes), same look as build_grid_cards.py.

Lane assignments are Jon's editorial calls, kept in LANES below by memo id; rows come from the memo feed
(src/data/memos/memos-feed-2027.json). The page template and CSS are shared with build_grid_cards.py.

    /opt/homebrew/bin/python3.14 build_topic_cards.py <out-dir> [DATE-LABEL]
"""
import html, json, pathlib, re, sys
from playwright.sync_api import sync_playwright

HERE = pathlib.Path(__file__).resolve().parent
ROOT = HERE.parent.parent
OUT = pathlib.Path(sys.argv[1]); OUT.mkdir(parents=True, exist_ok=True)
WHEN = sys.argv[2] if len(sys.argv) > 2 else "Dec. 1 to 14, 2026"

# Shared template: take cell() and CSS from build_grid_cards.py without running its render loop.
_src = (HERE / "build_grid_cards.py").read_text()
exec(_src[_src.index("def cell(rows):"):_src.index("def page(spec, lanes):")])

feed = json.load(open(ROOT / "src/data/memos/memos-feed-2027.json")); feed = feed if isinstance(feed, list) else feed["memos"]
BY = {m["id"]: m for m in feed}

SHORT = {  # id -> row label (one line, plain words)
 # energy
 "50593":"Ban utility reconnection fees","49874":"Residents’ control of energy costs","49988":"Stop utility “slamming”","50509":"Outage alerts for medical-equipment homes",
 "50431":"Utility aid for renters","50561":"Utility exemptions, fire and EMS","49991":"Water Ratepayer Bill of Rights","49468":"Ratepayer vote on water sales",
 "49951":"PUC review of water system sales","49676":"Public record of rate increases","50179":"Public input in rate cases","49675":"Cap utility profits",
 "49815":"Fair rates for customers","49813":"Utility depreciation reform","49810":"Comprehensive utility audit","50112":"Default electric supply reforms",
 "49787":"Ratepayer protection from large loads","50379":"Solar grants, towns and responders","49483":"Small-scale energy production","49475":"Geothermal development",
 "50122":"Grid-scale batteries, lower bills","49576":"Grid-scale batteries, lower bills","49820":"Virtual power plants","49545":"Plug-in solar","49884":"Solar-ready warehouses",
 "49482":"HOA solar access","49490":"Thermal energy networks","50408":"Lightning Plan community energy","49989":"Appliance efficiency standards","49631":"Appliance efficiency standards",
 "50352":"Mechanical insulation","50580":"Energy-efficient school buses","50073":"Renewable gasoline from hardwoods","49776":"Energy Bank of Pennsylvania",
 "50527":"Grid lines on PennDOT, Turnpike land","50088":"Transmission lines on highway rights-of-way","49547":"Distribution capacity maps","50275":"Automated permits, small generation",
 "49500":"Cut unneeded transmission costs","49492":"Strengthen energy markets","49548":"Natural gas severance tax","50105":"Radiation detection at gas wells",
 "50656":"Plain language in gas leases","49466":"Gas explosion safety (NTSB)","49973":"PA Energy Independence Act","50104":"Climate and resilience study","50435":"Energy feasibility study",
 # data centers
 "50710":"Zoning review period","50736":"Curb speculative development","50613":"Local moratorium power","49786":"Statewide moratorium","50200":"No data centers on farmland",
 "50110":"Strict development controls","50095":"Setbacks for hyperscale sites","50576":"Data center bill package","50447":"Data centers","49493":"No public utility status",
 "49788":"No public utility status","50389":"Protect ratepayers from large data centers","49796":"Water recycling","49496":"Decommissioning","49494":"Emergency preparedness",
 "50111":"Community obligations and oversight","49789":"Repeal sales tax exemption","50012":"Homestead exclusion","50181":"Development transparency","49413":"Data center transparency","50332":"Ban NDAs in development",
 # ai
 "50585":"Regulate AI for children","49773":"Harmful AI chats and kids","49580":"AI chatbot safety rules","49978":"Pause AI chatbots in toys","49647":"AI nudification apps",
 "50388":"AI firms and child abuse material","49883":"No AI mental health in schools","49583":"No AI mental health in schools","49599":"Educators, not AI","49684":"No AI-led charter schools",
 "49959":"AI misuse in campaigns","49650":"Disclose AI in political ads","49601":"AI deepfakes in elections","50218":"AI deepfakes in elections","50302":"Deepfake impersonations","49444":"AI-generated images, privacy law",
 "49477":"AI in health care","50174":"People before AI in property management","50036":"AI and the workforce","49759":"AI and the workforce","49979":"“Robo-boss” safeguards","49900":"AI for licensed professionals","49571":"AI spam calls",
 "49906":"Independent checks of frontier AI","49593":"Frontier AI catastrophic risk","49844":"AI training disclosure","49441":"AI and cybersecurity records","49458":"AI and court transcripts",
 # property tax
 "50554":"Property tax reform package","49908":"Eliminate school property taxes","49629":"Eliminate school property taxes","49519":"Homestead and farmstead elimination","49716":"Table game revenue for relief",
 "50245":"Gaming expansion for relief","50622":"Limit sudden tax increases","49516":"Senior tax freeze","50634":"Senior tax freeze","50191":"Optional tax freeze","50430":"Constitutional amendment for seniors",
 "49424":"Study exempting seniors","50553":"Tax deferral for elderly owners","49543":"Expand LOOP","50723":"Circuit breakers","50475":"Installment payments",
 "49800":"Extend rebate filing deadline","49790":"Lift age limit for widows and widowers","49737":"Close loophole for retirees","49761":"Expand tax and rent relief",
 "50251":"Exclude Social Security COLA","50559":"Amend Taxpayer Relief Act","50679":"Veteran tax and rent rebate","49946":"Mental illness in vets exemption","50333":"Disabled veterans relief",
 "49666":"Expand vets exemption","50293":"Expand vets exemption","50178":"Pre-approval for vets exemption","49896":"Relief for fallen responders’ families","50444":"Periodic reassessments",
 "50294":"Pension obligation disclosure","50727":"Pay towns for exempt property","49794":"Police tax, first-class townships","49793":"Police tax, boroughs","49792":"Police tax, second-class townships",
}

def label(m):
    t = SHORT.get(m["id"]) or re.sub(r"\s*\((?:Former|Prior|former|prior)[^)]*\)?", "", m["title"]).strip()
    t = re.sub(r"\s*\(Fromer[^)]*\)", "", t)
    if len(t) > 46:
        t = t[:46].rsplit(" ", 1)[0].rstrip(",:;–-") + "…"
    return t

TOPICS = {
 "energy-bills": dict(file="cpuf-pa-memos-energy-bills-grid", colors=["#6A1A49", "#A74F39", "#528F6C", "#000000", "#D77A32"],
  title="{n} memos on utility bills, from shutoff fees to rate cases",
  dek="Co-sponsorship memos on utility bills, rates and oversight, {when}. The number is how many legislators signed; D+R means both parties.",
  lanes=[("Bills and consumer protection", "50593 49874 49988 50509 50431 50561 49991 49468 49951 49676 50179"),
         ("Rates and oversight", "49675 49815 49813 49810 50112 49787")]),
 "energy-supply": dict(file="cpuf-pa-memos-energy-supply-grid", colors=["#6A1A49", "#A74F39", "#528F6C", "#000000", "#D77A32"],
  title="{n} memos on clean energy, the grid and oil and gas",
  dek="Co-sponsorship memos on energy supply, {when}. The number is how many legislators signed; D+R means both parties.",
  lanes=[("Clean energy, solar and storage", "50379 49483 49475 50122 49576 49820 49545 49884 49482 49490 50408 49989 49631 50352 50580 50073 49776"),
         ("Grid and permitting", "50527 50088 49547 50275 49500 49492"),
         ("Oil, gas and energy policy", "49548 50105 50656 49466 49973 50104 50435")]),
 "datacenters": dict(file="cpuf-pa-memos-data-centers-grid", colors=["#6A1A49", "#A74F39", "#528F6C", "#000000", "#D77A32"],
  title="{n} memos on data centers: siting, power bills and water",
  dek="Co-sponsorship memos on data center development, {when}. The number is how many legislators signed; D+R means both parties.",
  lanes=[("Siting, zoning and moratoriums", "50710 50736 50613 49786 50200 50110 50095 50576 50447"),
         ("Ratepayers and utility status", "49493 49788 50389 49787"),
         ("Water, land and emergencies", "49796 49496 49494 50111"),
         ("Tax breaks and transparency", "49789 50012 50181 49413 50332")]),
 "ai": dict(file="cpuf-pa-memos-ai-grid", colors=["#6A1A49", "#A74F39", "#528F6C", "#000000", "#D77A32"],
  title="{n} memos on artificial intelligence, led by kids and elections",
  dek="Co-sponsorship memos on AI, {when}. The number is how many legislators signed; D+R means both parties.",
  lanes=[("Children and schools", "50585 49773 49580 49978 49647 50388 49883 49583 49599 49684"),
         ("Elections and deepfakes", "49959 49650 49601 50218 50302 49444"),
         ("Work, health and consumers", "49477 50174 50036 49759 49979 49900 49571"),
         ("Oversight and transparency", "49906 49593 49844 49441 49458")]),
 "propertytax": dict(file="cpuf-pa-memos-property-tax-grid", colors=["#6A1A49", "#A74F39", "#528F6C", "#000000", "#D77A32"],
  title="{n} property tax memos, from relief for seniors to elimination",
  dek="Co-sponsorship memos on property taxes and the Property Tax/Rent Rebate program, {when}. The number is how many legislators signed; D+R means both parties.",
  lanes=[("Eliminate or cut school property taxes", "50554 49908 49629 49519 49716 50245 50622"),
         ("Seniors and homeowners", "49516 50634 50191 50430 49424 50553 49543 50723 50475"),
         ("Property Tax/Rent Rebate program", "49800 49790 49737 49761 50251 50559 50679"),
         ("Veterans and first responders", "49946 50333 49666 50293 50178 49896"),
         ("Assessments and local taxes", "50444 50294 50727 49794 49793 49792")]),
}

def lanes_for(t):
    out, n = [], 0
    for title, ids in t["lanes"]:
        sides = [[], []]
        for i in ids.split():
            m = BY.get(i)
            if not m: print("MISSING", i); continue
            ps = {p for _, p in m["sp"]}
            tags = [("c", str(len(m["sp"])))]
            if len(ps) > 1: tags.insert(0, ("bi", "D+R"))
            sides[0 if m["ch"] == "s" else 1].append((len(m["sp"]), label(m), tags)); n += 1
        for s in sides: s.sort(key=lambda r: -r[0])
        out.append((title, ([(a, b) for _, a, b in sides[0]], [(a, b) for _, a, b in sides[1]]))); 
    return out, n

def page(spec, lanes):
    body = "".join(f'<div class="lane" style="--c:{spec["colors"][i % 5]}"><div class="lt">{html.escape(t)}</div><div class="g"><div>{cell(l)}</div><div>{cell(r)}</div></div></div>' for i, (t, (l, r)) in enumerate(lanes))
    logo = (HERE / "assets/CPUF_Horizontal_Color.svg").read_text()
    return f"""<!doctype html><meta charset=utf-8><style>{CSS}</style><body>
<div class=band><div class=kick>CPUF · Pennsylvania General Assembly record</div><h1>{html.escape(spec['h'])}</h1></div><div class=main><p class=dek>{html.escape(spec['d'])}</p>
<div class=hd><div><span>Senate</span><span>Sponsors ↓</span></div><div><span>House</span><span>Sponsors ↓</span></div></div>
{body}
<div class=foot><p>Source: palegis.us. Sponsors are the members named on the memo; colleagues who sign on aren’t listed until a bill is introduced. Topic groups are CPUF’s.</p><div class=lg>{logo}</div></div></div></body>"""

with sync_playwright() as p:
    br = p.chromium.launch(); pg = br.new_page(viewport={"width": 1080, "height": 1350}, device_scale_factor=2)
    for key, t in TOPICS.items():
        lanes, n = lanes_for(t)
        spec = dict(colors=t["colors"], h=t["title"].format(n=n), d=t["dek"].format(when=WHEN))
        fs = 24.0
        while True:
            h = page(spec, lanes).replace("</style>", f".r{{font-size:{fs}px}}</style>", 1)
            pg.set_content(h, wait_until="networkidle"); pg.evaluate("document.fonts.ready")
            if not pg.evaluate("document.body.scrollHeight > 1350") or fs < 13: break
            fs -= 0.5
        dest = OUT / f"{t['file']}.png"; pg.screenshot(path=str(dest)); print(dest, n, "memos", fs, "px")
    br.close()
