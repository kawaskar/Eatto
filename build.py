#!/usr/bin/env python3
"""
Eatto — millet noodle storefront generator.

Reads  : site.config.json, data/products.json, assets/**
Writes : dist/**  (HTML pages, pack artwork, ad feeds, sitemap, robots)

Run    : python3 build.py            # build
         python3 build.py --serve    # build then serve dist/ on :8000

Positioning: wholegrain millet noodles, health-led, with a children's range.
Health copy stays descriptive (composition, fibre, protein, GI) and never makes
disease claims — that is an FSSAI requirement and it is also what keeps Google
and Meta ad accounts from being restricted.
"""

import csv
import html
import re
import json
import shutil
import sys
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent
DIST = ROOT / "dist"
CFG = json.loads((ROOT / "site.config.json").read_text(encoding="utf-8"))
DATA = json.loads((ROOT / "data" / "products.json").read_text(encoding="utf-8"))

COLLECTIONS = DATA["collections"]
PRODUCTS = DATA["products"]
MILLETS = DATA["millets"]
COL_BY_ID = {c["id"]: c for c in COLLECTIONS}
MIL_BY_ID = {m["id"]: m for m in MILLETS}

BRAND = CFG["brand"]
DOMAIN = CFG["domain"].rstrip("/")
CUR = CFG["currency"]
SYM = CFG["currencySymbol"]
COM = CFG["commerce"]
SEO = CFG["seo"]
TRK = CFG["tracking"]
FEED = CFG["feed"]
DISCLAIMER = CFG["disclaimer"]
TODAY = datetime.now(timezone.utc).strftime("%Y-%m-%d")

MISSING_IMAGES = []
KID_PRODUCTS = [p for p in PRODUCTS if p.get("kidFriendly")]
GF_PRODUCTS = [p for p in PRODUCTS if p.get("glutenFree")]


# ──────────────────────────────────────────────────────────────
# helpers
# ──────────────────────────────────────────────────────────────
def e(s):
    return html.escape(str(s), quote=True)


def money(n):
    return f"{SYM}{int(round(n)):,}"


def feed_price(n):
    return f"{float(n):.2f} {CUR}"


def url(path=""):
    return f"{DOMAIN}/{path.lstrip('/')}" if path else DOMAIN + "/"


def product_url(p):
    return url(f"p/{p['slug']}/")


def collection_url(c):
    return url(f"collections/{c['slug']}/")


def default_variant(p):
    for v in p["variants"]:
        if v.get("default"):
            return v
    return p["variants"][0]


def in_stock(p):
    return any(v.get("stock") for v in p["variants"])


def discount_pct(v):
    return round((1 - v["price"] / v["mrp"]) * 100)


def millet(p):
    return MIL_BY_ID[p["millet"]]


def image_path(p, n=1):
    rel = f"/assets/img/products/{p['slug']}-{n}.jpg"
    if not (ROOT / rel.lstrip("/")).exists():
        MISSING_IMAGES.append(rel)
    return rel


def pack_src(p):
    return f"/assets/svg/pack-{p['slug']}.svg"


def num(s):
    """'7.1 g' -> 7.1"""
    try:
        return float(str(s).split()[0])
    except (ValueError, IndexError):
        return 0.0


def write(rel_path, content):
    out = DIST / rel_path.lstrip("/")
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(content, encoding="utf-8")
    return out


def jsonld(obj):
    return ('<script type="application/ld+json">'
            + json.dumps(obj, ensure_ascii=False, separators=(",", ":")) + "</script>")


# ──────────────────────────────────────────────────────────────
# pack artwork
# ──────────────────────────────────────────────────────────────
ICONS = {
    "search": '<circle cx="11" cy="11" r="7"/><path d="m20 20-3.6-3.6"/>',
    "cart":   '<path d="M4.5 7h15l-1.3 10.4a2 2 0 0 1-2 1.6H7.8a2 2 0 0 1-2-1.6L4.5 7Z"/><path d="M9 9.5V6a3 3 0 0 1 6 0v3.5"/>',
    "arrow":  '<path d="M5 12h13M12.5 6l6 6-6 6"/>',
    "check":  '<path d="m5 12.5 4.5 4.5L19 7"/>',
    "close":  '<path d="m6 6 12 12M18 6 6 18"/>',
    "plus":   '<path d="M12 5.5v13M5.5 12h13"/>',
    "minus":  '<path d="M5.5 12h13"/>',
    "chev":   '<path d="m6 9 6 6 6-6"/>',
    "star":   '<path d="m12 3.5 2.6 5.4 5.9.8-4.3 4.2 1 5.9-5.2-2.8-5.2 2.8 1-5.9L3.5 9.7l5.9-.8Z"/>',
    "truck":  '<path d="M3 7h11v9H3zM14 10h4l3 3v3h-7z"/><circle cx="7" cy="18" r="1.8"/><circle cx="17.5" cy="18" r="1.8"/>',
    "grain":  '<path d="M12 21V9"/><path d="M12 13c0-3 2.5-5 5-5 0 3-2.5 5-5 5Z"/><path d="M12 13c0-3-2.5-5-5-5 0 3 2.5 5 5 5Z"/><path d="M12 8c0-3 2.5-5 5-5 0 3-2.5 5-5 5Z"/>',
    "leaf":   '<path d="M5 19c0-8 5-13 14-13 0 9-5 13-14 13Z"/><path d="M5 19c3-4 6-6 9-7"/>',
    "shield": '<path d="M12 3.5 19 6v6c0 4.2-2.8 7.4-7 9-4.2-1.6-7-4.8-7-9V6Z"/><path d="m9 12 2 2 4-4"/>',
    "clock":  '<circle cx="12" cy="12" r="8.5"/><path d="M12 7.5V12l3 2"/>',
    "spoon":  '<path d="M12 21v-8"/><ellipse cx="12" cy="8" rx="3.5" ry="4.5"/>',
    "no":     '<circle cx="12" cy="12" r="8.5"/><path d="m6.5 6.5 11 11"/>',
}


def icon(name, cls="i"):
    return (f'<svg class="{cls}" viewBox="0 0 24 24" fill="none" stroke="currentColor" '
            f'stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">'
            f'{ICONS[name]}</svg>')


def grams(weight):
    """'280 g' / '1.08 kg' -> grams as float."""
    w = str(weight).lower().replace(",", "").strip()
    try:
        n = float(re.findall(r"[\d.]+", w)[0])
    except (IndexError, ValueError):
        return 0.0
    return n * 1000 if "kg" in w else n


def unit_price(v):
    """Baymard: 67% of sites omit price-per-unit, which is exactly what users need
    to compare pack sizes. Returns e.g. '₹59 / 100 g'."""
    g = grams(v["weight"])
    if not g:
        return ""
    return f"{SYM}{v['price'] / g * 100:.0f} / 100 g"


def tint(hex_colour, strength=0.16):
    """Pastel wash for a product tile, mixed from the pack's own colour so the
    grid reads as one family instead of arbitrary pastels."""
    h = hex_colour.lstrip("#")
    r, g, b = (int(h[i:i + 2], 16) for i in (0, 2, 4))
    mix = lambda c: round(c * strength + 255 * (1 - strength))
    return f"#{mix(r):02x}{mix(g):02x}{mix(b):02x}"


def build_pack_svg(p):
    a = p["art"]
    top, bot = a["pack"]
    accent, noodle = a["accent"], a["noodle"]
    m = millet(p)
    col = COL_BY_ID[p["collection"]]
    weight = default_variant(p)["weight"]
    heat = p["spice"]

    dots = "".join(
        f'<rect x="{58 + i * 11}" y="196" width="7" height="12" rx="3" '
        f'fill="{"#fff" if i < heat else "rgba(255,255,255,.28)"}"/>'
        for i in range(5)
    )
    strands = "".join(
        f'<path d="M46 {104 + i * 11}c14-7 26 6 40 0s26-7 40 0 26 6 34 0" '
        f'stroke="{noodle}" stroke-width="3.4" fill="none" stroke-linecap="round" '
        f'opacity="{0.95 - i * 0.11:.2f}"/>'
        for i in range(5)
    )
    gf_flash = (
        '<g transform="translate(52 232)">'
        '<rect x="-30" y="-9" width="60" height="18" rx="9" fill="rgba(255,255,255,.16)"/>'
        '<text x="0" y="4" text-anchor="middle" font-family="Outfit, Arial, sans-serif" '
        'font-size="8" font-weight="800" fill="#fff" letter-spacing=".5">GLUTEN FREE</text></g>'
        if p.get("glutenFree") else ""
    )

    return f"""<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 200 250" width="200" height="250" role="img" aria-label="{e(p['name'])} retail pack, {e(weight)}, masala sachet included">
  <title>{e(p['name'])} — {e(weight)} pack</title>
  <defs>
    <linearGradient id="body" x1="0" y1="0" x2=".7" y2="1">
      <stop offset="0" stop-color="{top}"/><stop offset="1" stop-color="{bot}"/></linearGradient>
    <linearGradient id="seal" x1="0" y1="0" x2="1" y2="0">
      <stop offset="0" stop-color="rgba(0,0,0,.42)"/><stop offset="1" stop-color="rgba(0,0,0,.22)"/></linearGradient>
    <linearGradient id="shine" x1="0" y1="0" x2="1" y2="0">
      <stop offset="0" stop-color="#fff" stop-opacity="0"/>
      <stop offset=".5" stop-color="#fff" stop-opacity=".26"/>
      <stop offset="1" stop-color="#fff" stop-opacity="0"/></linearGradient>
    <clipPath id="pouch">
      <path d="M28 26h144c4 0 7 3 7 7v186c0 4-3 7-7 7H28c-4 0-7-3-7-7V33c0-4 3-7 7-7Z"/></clipPath>
  </defs>
  <style>
    .sweep {{ animation: sweep 4.5s ease-in-out infinite; }}
    @keyframes sweep {{ 0%,100% {{ transform: translateX(-120px); }} 55% {{ transform: translateX(220px); }} }}
    @media (prefers-reduced-motion: reduce) {{ .sweep {{ animation: none; opacity: 0; }} }}
  </style>

  <path d="M28 26h144c4 0 7 3 7 7v186c0 4-3 7-7 7H28c-4 0-7-3-7-7V33c0-4 3-7 7-7Z" fill="url(#body)"/>
  <g clip-path="url(#pouch)">
    <rect x="18" y="20" width="164" height="22" fill="url(#seal)"/>
    <path d="M18 42h164" stroke="rgba(255,255,255,.14)" stroke-width="1.5" stroke-dasharray="5 4"/>
    <rect x="18" y="212" width="164" height="18" fill="rgba(0,0,0,.30)"/>

    <text x="36" y="64" font-family="Outfit, Arial, sans-serif" font-size="20" font-weight="800"
          fill="#fff" letter-spacing="-.8">{e(BRAND)}<tspan fill="{accent}">.</tspan></text>
    <text x="36" y="76" font-family="Outfit, Arial, sans-serif" font-size="7.6" font-weight="700"
          fill="rgba(255,255,255,.7)" letter-spacing="1.6">{p['milletPercent']}% MILLET</text>

    <rect x="34" y="86" width="132" height="60" rx="10" fill="rgba(0,0,0,.34)"/>
    <g clip-path="url(#pouch)">{strands}</g>
    <rect x="34" y="86" width="132" height="60" rx="10" fill="none" stroke="rgba(255,255,255,.22)" stroke-width="1.4"/>

    <text x="34" y="166" font-family="Outfit, Arial, sans-serif" font-size="14" font-weight="700"
          fill="#fff">{e(m['name'][:18])}</text>
    <text x="34" y="180" font-family="Outfit, Arial, sans-serif" font-size="10" font-weight="600"
          fill="rgba(255,255,255,.82)">{e(col['shortName'])} Noodles</text>
    <text x="34" y="191" font-family="Outfit, Arial, sans-serif" font-size="7" font-weight="600"
          fill="rgba(255,255,255,.6)" letter-spacing="1.1">{e(p['shape'].upper()[:24])}</text>

    <text x="34" y="206" font-family="Outfit, Arial, sans-serif" font-size="8" font-weight="600"
          fill="rgba(255,255,255,.6)" letter-spacing="1">HEAT</text>
    {dots}

    <g transform="translate(139 62) rotate(-8)">
      <rect x="-32" y="-13" width="64" height="26" rx="13" fill="{accent}"/>
      <text x="0" y="1" text-anchor="middle" font-family="Outfit, Arial, sans-serif" font-size="7.4"
            font-weight="800" fill="#14100a" letter-spacing=".4">MASALA</text>
      <text x="0" y="9" text-anchor="middle" font-family="Outfit, Arial, sans-serif" font-size="6.2"
            font-weight="700" fill="rgba(20,16,10,.75)" letter-spacing=".6">SACHET INSIDE</text>
    </g>

    <text x="166" y="206" text-anchor="end" font-family="Outfit, Arial, sans-serif" font-size="11"
          font-weight="700" fill="#fff">{e(weight)}</text>
    {gf_flash}

    <g transform="translate(160 166)">
      <rect x="-8" y="-8" width="16" height="16" rx="2.5" fill="none" stroke="#2ecc71" stroke-width="2"/>
      <circle r="4" fill="#2ecc71"/>
    </g>

    <rect class="sweep" x="0" y="0" width="46" height="250" fill="url(#shine)"/>
  </g>
  <path d="M28 26h144c4 0 7 3 7 7v186c0 4-3 7-7 7H28c-4 0-7-3-7-7V33c0-4 3-7 7-7Z"
        fill="none" stroke="rgba(255,255,255,.18)" stroke-width="1.6"/>
</svg>
"""


# ──────────────────────────────────────────────────────────────
# chrome
# ──────────────────────────────────────────────────────────────
def build_pack_back_svg(p):
    """Back-of-pack nutrition panel — gives the product gallery a genuine second
    view instead of a duplicate shot, and puts the numbers one tap away."""
    n = p["nutrition"]
    rows = [("Energy", n["energy"]), ("Protein", n["protein"]), ("Carbohydrate", n["carbs"]),
            ("— of which sugars", n["sugar"]), ("Fat", n["fat"]), ("Dietary fibre", n["fibre"]),
            ("Calcium", n["calcium"]), ("Iron", n["iron"]), ("Sodium", n["sodium"])]
    body = "".join(
        f'<text x="26" y="{112 + i * 15}" font-family="Inter, Arial, sans-serif" font-size="8.4" '
        f'fill="{"#1c1917" if not k.startswith("—") else "#8a817b"}">{e(k)}</text>'
        f'<text x="174" y="{112 + i * 15}" text-anchor="end" font-family="Inter, Arial, sans-serif" '
        f'font-size="8.4" font-weight="700" fill="#1c1917">{e(v)}</text>'
        f'<line x1="26" y1="{116 + i * 15}" x2="174" y2="{116 + i * 15}" stroke="#ece5db" stroke-width=".8"/>'
        for i, (k, v) in enumerate(rows))
    return f"""<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 200 250" width="200" height="250" role="img" aria-label="{e(p['name'])} nutrition panel">
  <title>{e(p['name'])} — nutrition panel</title>
  <rect x="21" y="26" width="158" height="200" rx="7" fill="#ffffff" stroke="#dbd1c4"/>
  <rect x="21" y="26" width="158" height="34" rx="7" fill="#F5E63C"/>
  <rect x="21" y="50" width="158" height="10" fill="#F5E63C"/>
  <text x="26" y="41" font-family="Inter, Arial, sans-serif" font-size="9" font-weight="800"
        fill="#1c1917" letter-spacing=".6">NUTRITION</text>
  <text x="26" y="54" font-family="Inter, Arial, sans-serif" font-size="7.4"
        fill="#57534e">Per {e(n['serving'])}</text>
  <text x="174" y="41" text-anchor="end" font-family="Inter, Arial, sans-serif" font-size="8"
        font-weight="700" fill="#1c1917">{p['milletPercent']}% MILLET</text>
  <text x="26" y="78" font-family="Inter, Arial, sans-serif" font-size="8.6" font-weight="700"
        fill="#B8400E">{e(p['name'][:30])}</text>
  <text x="26" y="90" font-family="Inter, Arial, sans-serif" font-size="7.2" fill="#8a817b">{e(p['masala'][:44])}</text>
  <line x1="26" y1="97" x2="174" y2="97" stroke="#1c1917" stroke-width="1.2"/>
  {body}
  <text x="26" y="252" font-family="Inter, Arial, sans-serif" font-size="6.4" fill="#8a817b">
    {'Gluten free · Vegetarian' if p['glutenFree'] else 'Contains wheat · Vegetarian'}</text>
</svg>
"""


def tracking_head():
    cfg = {
        "ga4": TRK["ga4MeasurementId"], "ads": TRK["googleAdsId"],
        "adsLabels": {"purchase": TRK["googleAdsPurchaseLabel"],
                      "add_to_cart": TRK["googleAdsAddToCartLabel"],
                      "lead": TRK["googleAdsLeadLabel"]},
        "pixel": TRK["metaPixelId"], "gtm": TRK["gtmContainerId"],
        "currency": CUR, "consentRequired": TRK["consentRequired"],
        "enhancedConversions": TRK["enhancedConversions"], "debug": TRK["debug"],
    }
    commerce = {"freeShippingOver": COM["freeShippingOver"], "shippingFlat": COM["shippingFlat"],
                "codFee": COM["codFee"], "coupons": COM["coupons"], "currency": CUR, "symbol": SYM}
    return f"""<script>
window.dataLayer=window.dataLayer||[];function gtag(){{dataLayer.push(arguments)}}
gtag('consent','default',{{ad_storage:'denied',ad_user_data:'denied',ad_personalization:'denied',analytics_storage:'denied',functionality_storage:'granted',security_storage:'granted',wait_for_update:500}});
window.EATTO_TRACKING={json.dumps(cfg, separators=(',', ':'))};
window.EATTO_COMMERCE={json.dumps(commerce, separators=(',', ':'))};
</script>"""


def head(*, title, description, canonical, og_type="website", og_image=None,
         schemas=(), robots="index,follow", page_data=None, extra_head=""):
    og_image = og_image or url(SEO["defaultOgImage"])
    verif = ""
    if TRK.get("googleSiteVerification"):
        verif += f'<meta name="google-site-verification" content="{e(TRK["googleSiteVerification"])}">'
    if TRK.get("facebookDomainVerification"):
        verif += f'<meta name="facebook-domain-verification" content="{e(TRK["facebookDomainVerification"])}">'
    page_json = (f"<script>window.EATTO_PAGE={json.dumps(page_data, ensure_ascii=False, separators=(',', ':'))};</script>"
                 if page_data else "")

    return f"""<!DOCTYPE html>
<html lang="{CFG['language']}">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>{e(title)}</title>
<meta name="description" content="{e(description)}">
<link rel="canonical" href="{e(canonical)}">
<meta name="robots" content="{robots}">
<meta name="theme-color" content="{SEO['themeColor']}">
{verif}
<meta property="og:site_name" content="{e(BRAND)}">
<meta property="og:locale" content="{CFG['locale']}">
<meta property="og:type" content="{og_type}">
<meta property="og:title" content="{e(title)}">
<meta property="og:description" content="{e(description)}">
<meta property="og:url" content="{e(canonical)}">
<meta property="og:image" content="{e(og_image)}">
<meta property="og:image:width" content="1200">
<meta property="og:image:height" content="1200">
<meta name="twitter:card" content="summary_large_image">
<meta name="twitter:site" content="{e(SEO['twitterHandle'])}">
<meta name="twitter:title" content="{e(title)}">
<meta name="twitter:description" content="{e(description)}">
<meta name="twitter:image" content="{e(og_image)}">
{extra_head}
<link rel="preconnect" href="https://fonts.googleapis.com">
<link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
<link rel="stylesheet" href="https://fonts.googleapis.com/css2?family=Fredoka:wght@400;500;600;700&family=Inter:wght@400;500;600;700&display=swap">
<link rel="stylesheet" href="/assets/css/styles.css">
<link rel="icon" href="/assets/svg/favicon.svg" type="image/svg+xml">
{''.join(jsonld(s) for s in schemas)}
{tracking_head()}
{page_json}
</head>
<body>
<a class="skip" href="#main">Skip to content</a>"""


def logo_markup(link=True):
    """Uses assets/img/logo.png (or .svg) when supplied; otherwise renders an
    on-brand wordmark in the logo's colours so the site never ships logo-less."""
    for ext in ("svg", "png"):
        f = ROOT / "assets" / "img" / f"logo.{ext}"
        if f.exists():
            inner = (f'<img class="logo__img" src="/assets/img/logo.{ext}" '
                     f'alt="{e(BRAND)}" height="38" width="auto">')
            break
    else:
        inner = (
            '<span class="logo__mark" aria-hidden="true">'
            '<svg viewBox="0 0 40 40">'
            '<circle cx="19" cy="21" r="15" fill="#F5E63C"/>'
            '<circle cx="19" cy="21" r="12.4" fill="#E8541F"/>'
            '<g stroke="#F5E63C" stroke-width="1.6" fill="none" stroke-linecap="round">'
            '<path d="M12 22.5c1-4.4 4.2-7 7.2-7s6.3 2.6 6.9 7"/>'
            '<path d="M13.2 25.6c1.6-3.7 4.2-5.3 6.3-5.3s5.2 1.6 6.3 5.3"/>'
            '<path d="M14.8 18.6c1.6-2.1 4.2-2.7 6.3-1.6"/>'
            '<path d="M13.6 28.3c2.1-2.6 8.4-2.6 11 0"/>'
            '</g>'
            '<path d="M23.5 7.4 39 4.6" stroke="#E8541F" stroke-width="2.8" stroke-linecap="round"/>'
            '</svg></span>'
            f'<span class="logo__text">{e(BRAND)}<i>.</i></span>'
        )
    if not link:
        return f'<span class="logo">{inner}</span>'
    return f'<a href="/" class="logo" aria-label="{e(BRAND)} home">{inner}</a>'


def announce_bar():
    return f"""
<div class="announce">
  <div class="shell announce__inner">
    <span>{icon('truck', 'i i--sm')} Free shipping over {SYM}{COM['freeShippingOver']}</span>
    <span>{icon('grain', 'i i--sm')} 70–100% wholegrain millet</span>
    <span>{icon('no', 'i i--sm')} No maida · No palm oil · No added MSG</span>
  </div>
</div>"""


def site_header(active=""):
    links = "".join(
        f'<a class="nav__link' + (' is-active' if active == c["id"] else '') +
        f'" href="/collections/{c["slug"]}/">{e(c["shortName"])}</a>' for c in COLLECTIONS)
    return announce_bar() + f"""
<header class="header" id="header">
  <div class="shell header__bar">
    {logo_markup()}

    <form class="hsearch" action="/shop/" method="get" role="search">
      <label class="sr-only" for="headerSearch">Search millet noodles</label>
      {icon('search')}
      <input id="headerSearch" name="q" type="search" autocomplete="off"
             placeholder="Search ragi, foxtail, gluten free…">
      <button class="hsearch__go" type="submit">Search</button>
    </form>

    <div class="header__actions">
      <button class="icon-btn is-mobile-only" id="searchToggle" aria-label="Search products">{icon('search')}</button>
      <button class="icon-btn cart-btn" id="cartToggle" aria-label="Open cart">
        {icon('cart')}<span class="cart-badge" id="cartBadge" hidden>0</span>
      </button>
      <button class="burger" id="burger" aria-label="Menu" aria-expanded="false"><span></span><span></span></button>
    </div>
  </div>

  <nav class="nav" id="nav" aria-label="Product categories">
    <div class="shell nav__inner">
      <a class="nav__link{' is-active' if active == 'shop' else ''}" href="/shop/">All noodles</a>
      {links}
      <a class="nav__link{' is-active' if active == 'kids' else ''}" href="/millet-noodles-for-kids/">For kids</a>
      <a class="nav__link{' is-active' if active == 'health' else ''}" href="/millet-health-benefits/">Why millet</a>
    </div>
  </nav>
</header>"""


def site_footer():
    cols = "".join(f'<a href="/collections/{c["slug"]}/">{e(c["name"])}</a>' for c in COLLECTIONS)
    c = CFG["contact"]
    social = "".join(f'<a href="{e(v)}" rel="noopener nofollow" target="_blank">{e(k.title())}</a>'
                     for k, v in CFG["social"].items())
    trust = [("truck", "Free shipping", f"On orders over {SYM}{COM['freeShippingOver']}"),
             ("clock", "Dispatched in 24h", "Working days, before 2 PM IST"),
             ("shield", "Damage guarantee", f"Replaced free within {COM['damageClaimHours']}h"),
             ("leaf", "FSSAI licensed", "Milled at our own Bengaluru unit")]
    trust_html = "".join(
        f'<div class="trust__item">{icon(i)}<div><b>{e(t)}</b><span>{e(s)}</span></div></div>'
        for i, t, s in trust)
    return f"""
<section class="trust">
  <div class="shell trust__grid">{trust_html}</div>
</section>
<footer class="footer">
  <div class="shell footer__grid">
    <div class="footer__brand">
      {logo_markup(link=False)}
      <p>{e(CFG['tagline'])}. Wholegrain millet noodles milled and packed in {e(c['city'])}.</p>
      <p><a href="mailto:{e(c['email'])}">{e(c['email'])}</a> · {e(c['phone'])}</p>
    </div>
    <nav aria-label="Shop"><h2>Shop</h2>{cols}<a href="/shop/">All noodles</a></nav>
    <nav aria-label="Learn"><h2>Learn</h2>
      <a href="/millet-health-benefits/">Why millet</a><a href="/millet-noodles-for-kids/">Noodles for kids</a>
      <a href="/faq/">FAQ</a><a href="/about/">About {e(BRAND)}</a></nav>
    <nav aria-label="Help"><h2>Help</h2>
      <a href="/shipping-policy/">Shipping policy</a><a href="/contact/">Contact us</a>
      <a href="/track-order/">Track order</a><a href="/privacy-policy/">Privacy policy</a>
      <a href="/terms/">Terms of sale</a></nav>
    <nav aria-label="Social"><h2>Follow</h2>{social}</nav>
  </div>
  <div class="shell footer__legal"><p>{e(DISCLAIMER)}</p></div>
  <div class="shell footer__base">
    <span>© {datetime.now().year} {e(CFG['legalName'])} · FSSAI 10020064001234 · GSTIN 29AABCE1234F1Z5</span>
    <span>{e(c['street'])}, {e(c['city'])} {e(c['postalCode'])}</span>
  </div>
</footer>"""


def cart_drawer():
    return """
<div class="overlay" id="overlay"></div>
<aside class="drawer" id="cartDrawer" aria-hidden="true" aria-label="Shopping cart">
  <header class="drawer__head">
    <h3>Your cart <span class="drawer__count" id="drawerCount">0</span></h3>
    <button class="icon-btn" id="cartClose" aria-label="Close cart">
      <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><path d="m6 6 12 12M18 6 6 18" stroke-linecap="round"/></svg>
    </button>
  </header>
  <div class="drawer__free" id="freeShip"></div>
  <div class="drawer__body" id="cartItems"></div>
  <div class="drawer__empty" id="cartEmpty">
    <div class="drawer__empty-art">🌾</div>
    <h4>Your cart is empty</h4>
    <p>Every pack is wholegrain millet, with its masala sachet inside.</p>
    <a class="btn btn--primary" href="/shop/">Shop all noodles</a>
  </div>
  <footer class="drawer__foot" id="cartFoot">
    <div class="coupon">
      <input type="text" id="couponInput" placeholder="Coupon code" autocomplete="off" aria-label="Coupon code">
      <button class="btn btn--ghost btn--sm" id="couponApply">Apply</button>
    </div>
    <dl class="totals">
      <div><dt>Subtotal</dt><dd id="sumSubtotal">₹0</dd></div>
      <div class="totals__row" id="discountRow" hidden><dt>Discount</dt><dd id="sumDiscount">−₹0</dd></div>
      <div><dt>Shipping</dt><dd id="sumDelivery">₹0</dd></div>
      <div class="totals__grand"><dt>Total</dt><dd id="sumTotal">₹0</dd></div>
    </dl>
    <a class="btn btn--primary btn--block btn--lg" id="checkoutBtn" href="/checkout/">
      <span>Checkout</span>
      <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><path d="M5 12h14M13 6l6 6-6 6" stroke-linecap="round" stroke-linejoin="round"/></svg>
    </a>
    <p class="drawer__note">Taxes included. Food packs are not returnable — see our <a href="/shipping-policy/">shipping policy</a>.</p>
  </footer>
</aside>

<div class="spotlight" id="spotlight" aria-hidden="true">
  <div class="spotlight__box">
    <div class="spotlight__field">
      <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><circle cx="11" cy="11" r="7"/><path d="m20 20-3.5-3.5" stroke-linecap="round"/></svg>
      <input type="search" id="spotlightInput" placeholder="Search ragi, foxtail, gluten free…" aria-label="Search products">
      <kbd>Esc</kbd>
    </div>
    <div class="spotlight__results" id="spotlightResults"></div>
  </div>
</div>

<div class="consent" id="consent" hidden>
  <p><b>We use cookies.</b> Analytics and advertising cookies help us measure campaigns and show relevant ads. Decline and the store still works exactly the same.</p>
  <div class="consent__btns">
    <button class="btn btn--ghost btn--sm" id="consentDecline">Decline</button>
    <button class="btn btn--primary btn--sm" id="consentAccept">Accept all</button>
  </div>
</div>

<div class="toasts" id="toasts"></div>
<button class="to-top" id="toTop" aria-label="Back to top">
  <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><path d="M12 19V5M6 11l6-6 6 6" stroke-linecap="round" stroke-linejoin="round"/></svg>
</button>"""


def foot_scripts():
    return """
<script src="/assets/js/catalog.js" defer></script>
<script src="/assets/js/tracking.js" defer></script>
<script src="/assets/js/store.js" defer></script>
</body>
</html>"""


def breadcrumbs(trail):
    nav = " ".join((f'<a href="{e(u)}">{e(n)}</a>' if u else f"<span>{e(n)}</span>") for n, u in trail)
    schema = {"@context": "https://schema.org", "@type": "BreadcrumbList",
              "itemListElement": [{"@type": "ListItem", "position": i + 1, "name": n, **({"item": u} if u else {})}
                                  for i, (n, u) in enumerate(trail)]}
    return f'<nav class="crumbs" aria-label="Breadcrumb">{nav}</nav>', schema


# ──────────────────────────────────────────────────────────────
# structured data
# ──────────────────────────────────────────────────────────────
def org_schema():
    c = CFG["contact"]
    return {
        "@context": "https://schema.org", "@type": "Organization", "@id": url("#organization"),
        "name": CFG["legalName"], "alternateName": BRAND, "url": url(),
        "logo": url("/assets/img/logo-512.png"), "email": c["email"], "telephone": c["phone"],
        "address": {"@type": "PostalAddress", "streetAddress": c["street"], "addressLocality": c["city"],
                    "addressRegion": c["region"], "postalCode": c["postalCode"], "addressCountry": c["country"]},
        "sameAs": list(CFG["social"].values()),
    }


def website_schema():
    return {
        "@context": "https://schema.org", "@type": "WebSite", "@id": url("#website"),
        "url": url(), "name": BRAND, "publisher": {"@id": url("#organization")},
        "potentialAction": {"@type": "SearchAction",
                            "target": {"@type": "EntryPoint", "urlTemplate": url("/shop/?q={search_term_string}")},
                            "query-input": "required name=search_term_string"},
    }


def return_policy_schema():
    """No returns on food packs. Stated explicitly — Merchant Center requires a
    policy, and 'not permitted' is a valid one as long as it is declared."""
    return {
        "@type": "MerchantReturnPolicy",
        "applicableCountry": CFG["country"],
        "returnPolicyCategory": "https://schema.org/MerchantReturnNotPermitted",
    }


def product_schema(p):
    m = millet(p)
    offers = [{
        "@type": "Offer", "sku": v["sku"], "name": f"{p['name']} — {v['label']}",
        "url": f"{product_url(p)}?sku={v['sku']}",
        "price": f"{v['price']:.2f}", "priceCurrency": CUR,
        "priceValidUntil": f"{datetime.now().year + 1}-12-31",
        "availability": "https://schema.org/InStock" if v.get("stock") else "https://schema.org/OutOfStock",
        "itemCondition": "https://schema.org/NewCondition",
        "seller": {"@id": url("#organization")},
        "shippingDetails": {
            "@type": "OfferShippingDetails",
            "shippingRate": {"@type": "MonetaryAmount", "value": f"{COM['shippingFlat']:.2f}", "currency": CUR},
            "shippingDestination": {"@type": "DefinedRegion", "addressCountry": CFG["country"]},
            "deliveryTime": {"@type": "ShippingDeliveryTime",
                             "handlingTime": {"@type": "QuantitativeValue", "minValue": 0,
                                              "maxValue": COM["handlingDays"], "unitCode": "DAY"},
                             "transitTime": {"@type": "QuantitativeValue", "minValue": COM["transitDaysMin"],
                                             "maxValue": COM["transitDaysMax"], "unitCode": "DAY"}},
        },
        "hasMerchantReturnPolicy": return_policy_schema(),
    } for v in p["variants"]]

    n = p["nutrition"]
    return {
        "@context": "https://schema.org", "@type": "Product",
        "@id": product_url(p) + "#product",
        "name": p["name"], "sku": default_variant(p)["sku"],
        "description": p["description"],
        "image": [url(image_path(p, 1)), url(image_path(p, 2))],
        "url": product_url(p),
        "brand": {"@type": "Brand", "name": BRAND},
        "category": COL_BY_ID[p["collection"]]["name"],
        "aggregateRating": {"@type": "AggregateRating", "ratingValue": p["rating"],
                            "reviewCount": p["reviewCount"], "bestRating": 5, "worstRating": 1},
        "offers": offers,
        "additionalProperty": [
            {"@type": "PropertyValue", "name": "Millet", "value": f"{m['name']} ({m['local']})"},
            {"@type": "PropertyValue", "name": "Millet content", "value": f"{p['milletPercent']}%"},
            {"@type": "PropertyValue", "name": "Gluten free", "value": "Yes" if p["glutenFree"] else "No"},
            {"@type": "PropertyValue", "name": "Noodle shape", "value": p["shape"]},
            {"@type": "PropertyValue", "name": "Cook time", "value": f"{p['cookMinutes']} minutes"},
            {"@type": "PropertyValue", "name": "Heat level", "value": f"{p['spice']}/5"},
            {"@type": "PropertyValue", "name": "Masala sachet", "value": p["masala"]},
            {"@type": "PropertyValue", "name": "Shelf life", "value": p["shelfLife"]},
            {"@type": "PropertyValue", "name": "Diet", "value": "Vegetarian"},
        ],
        "nutrition": {
            "@type": "NutritionInformation", "servingSize": n["serving"], "calories": n["energy"],
            "proteinContent": n["protein"], "carbohydrateContent": n["carbs"], "sugarContent": n["sugar"],
            "fatContent": n["fat"], "fiberContent": n["fibre"], "sodiumContent": n["sodium"],
        },
    }


def faq_schema(pairs):
    return {"@context": "https://schema.org", "@type": "FAQPage",
            "mainEntity": [{"@type": "Question", "name": q,
                            "acceptedAnswer": {"@type": "Answer", "text": a}} for q, a in pairs]}


def itemlist_schema(products, name):
    return {"@context": "https://schema.org", "@type": "ItemList", "name": name,
            "numberOfItems": len(products),
            "itemListElement": [{"@type": "ListItem", "position": i + 1, "url": product_url(p), "name": p["name"]}
                                for i, p in enumerate(products)]}


# ──────────────────────────────────────────────────────────────
# markup partials
# ──────────────────────────────────────────────────────────────
def spice_dots(n):
    return (f'<span class="spice" title="Heat {n}/5" aria-label="Heat level {n} of 5">'
            + "".join(f'<i class="{"on" if i < n else ""}"></i>' for i in range(5)) + "</span>")


def nutri_chips(p):
    n = p["nutrition"]
    return f"""<ul class="nchips">
      <li><b>{e(n['fibre'])}</b><span>fibre</span></li>
      <li><b>{e(n['protein'])}</b><span>protein</span></li>
      <li><b>{e(n['calcium'])}</b><span>calcium</span></li>
      <li><b>{e(n['iron'])}</b><span>iron</span></li>
    </ul>"""


def product_card(p, lazy=True):
    v = default_variant(p)
    off = discount_pct(v)
    m = millet(p)
    stock = in_stock(p)

    flag = ""
    if p.get("kidFriendly"):
        flag = '<span class="card__flag card__flag--kids">Kids</span>'
    elif p.get("glutenFree"):
        flag = '<span class="card__flag card__flag--gf">Gluten free</span>'

    cta = (f'<button class="addbtn" data-add="{e(v["sku"])}" '
           f'aria-label="Add {e(p["name"])} to cart">{icon("plus", "i i--sm")}'
           f'<span class="addbtn__label sr-only">Add to cart</span></button>'
           if stock else '<span class="addbtn is-out" aria-hidden="true">—</span>')

    return f"""
<article class="card" data-reveal data-slug="{e(p['slug'])}" data-sku="{e(v['sku'])}"
         data-name="{e(p['name'])}" data-price="{v['price']}" data-category="{e(COL_BY_ID[p['collection']]['name'])}">
  <a class="card__media" href="/p/{e(p['slug'])}/" tabindex="-1" aria-hidden="true"
     style="--tint:{tint(p['art']['pack'][0])}">
    {f'<span class="card__off">{off}% off</span>' if off >= 10 else ''}
    {flag}
    <img src="{pack_src(p)}" alt="" width="200" height="250"{' loading="lazy"' if lazy else ''} decoding="async">
  </a>
  <div class="card__body">
    <h3 class="card__name"><a href="/p/{e(p['slug'])}/">{e(p['name'])}</a></h3>
    <p class="card__sub">{p['milletPercent']}% {e(m['name'])} · {e(v['label'])}, {e(v['weight'])}</p>
    <div class="card__buy">
      <span class="card__pricing">
        <span class="price"><b>{money(v['price'])}</b>{f'<s>{money(v["mrp"])}</s>' if off >= 5 else ''}</span>
        <span class="card__unit">{unit_price(v)}</span>
      </span>
      {cta}
    </div>
  </div>
</article>"""


def grid(products, lazy_from=4):
    return "".join(product_card(p, lazy=(i >= lazy_from)) for i, p in enumerate(products))


COMPARE_ROWS = [
    ("Main flour", "Wholegrain millet (70–100%)", "Refined wheat flour (maida)"),
    ("Dietary fibre", "5.9 – 8.9 g per serving", "~2.0 g per serving"),
    ("Plant protein", "8.1 – 13.4 g per serving", "~6.5 g per serving"),
    ("Cooking method", "Air-dried in hot air", "Commonly deep-fried in palm oil"),
    ("Fat per serving", "2.2 – 4.1 g", "15 – 17 g in a fried cake"),
    ("Added MSG", "None", "Common in the masala sachet"),
    ("Glycaemic response", "Slower — wholegrain and intact fibre", "Faster — refined starch"),
    ("Masala sachet", "Ground in-house, whole spices", "Usually bought pre-blended"),
]


def compare_table():
    rows = "".join(f"<tr><th>{e(a)}</th><td class=\"good\">{e(b)}</td><td>{e(c)}</td></tr>"
                   for a, b, c in COMPARE_ROWS)
    return f"""<div class="compare">
  <table>
    <caption class="sr-only">Eatto millet noodles compared with typical refined instant noodles</caption>
    <thead><tr><th></th><th class="good">Eatto millet noodles</th><th>Typical refined noodles</th></tr></thead>
    <tbody>{rows}</tbody>
  </table>
  <p class="small">Ranges span our current catalogue. Comparison figures for refined noodles are typical
  published values for mass-market fried instant noodles, not any specific brand.</p>
</div>"""


def millet_cards():
    return "".join(f"""
      <article class="mcard" data-reveal>
        <h3>{e(m['name'])}</h3>
        <span class="mcard__local">{e(m['local'])}</span>
        <p>{e(m['note'])}</p>
      </article>""" for m in MILLETS)


# ──────────────────────────────────────────────────────────────
# pages
# ──────────────────────────────────────────────────────────────
def carousel(products, label):
    return f"""
<div class="carousel" data-carousel>
  <button class="carousel__nav carousel__nav--prev" data-dir="-1" aria-label="Previous {e(label)}">{icon('chev')}</button>
  <div class="carousel__track" role="group" aria-label="{e(label)}">{grid_items(products)}</div>
  <button class="carousel__nav carousel__nav--next" data-dir="1" aria-label="Next {e(label)}">{icon('chev')}</button>
</div>"""


def grid_items(products):
    return "".join(product_card(x, lazy=(i >= 4)) for i, x in enumerate(products))


def plp_controls(show_categories=True):
    """Baymard: only 20% of sites keep applied filters visible in the results view,
    and users lose orientation without them. #appliedFilters is populated by store.js."""
    chips = ""
    if show_categories:
        chips = ('<div class="chips" id="categoryChips" role="group" aria-label="Filter by noodle type">'
                 '<button class="chip is-active" data-cat="all">All</button>'
                 + "".join(f'<button class="chip" data-cat="{e(c["id"])}">{e(c["shortName"])}</button>'
                           for c in COLLECTIONS) + "</div>")
    millet_opts = "".join(f'<option value="{e(m["id"])}">{e(m["name"])}</option>' for m in MILLETS)
    return f"""
    {chips}
    <div class="toolbar">
      <div class="toolbar__filters">
        <button class="toggle" id="gfToggle" aria-pressed="false"><span class="toggle__box"></span>Gluten free</button>
        <button class="toggle" id="kidsToggle" aria-pressed="false"><span class="toggle__box"></span>Kid-friendly</button>
        <span class="select">
          <label for="milletFilter">Millet</label>
          <select id="milletFilter"><option value="all">Any</option>{millet_opts}</select>
        </span>
        <span class="select">
          <label for="spiceFilter">Heat</label>
          <select id="spiceFilter"><option value="all">Any</option><option value="mild">Mild (0–1)</option>
            <option value="medium">Medium (2–3)</option><option value="hot">Hot (4–5)</option></select>
        </span>
      </div>
      <span class="select select--sort">
        <label for="sortSelect">Sort</label>
        <select id="sortSelect"><option value="popular">Most popular</option><option value="rating">Top rated</option>
          <option value="fibre">Most fibre</option><option value="protein">Most protein</option>
          <option value="low">Price: low to high</option><option value="high">Price: high to low</option></select>
      </span>
    </div>
    <div class="applied" id="appliedFilters" hidden></div>
    <p class="result-count" id="resultCount" role="status" aria-live="polite"></p>"""


def page_home():
    best = sorted(PRODUCTS, key=lambda x: -x["reviewCount"])[:8]
    title = f"{BRAND} — Millet Noodles with Masala | Instant, Hakka & Belt"
    desc = ("Buy millet noodles online. Instant, Hakka and belt noodles in foxtail, ragi and multi "
            "millet, with masala sachets. No maida, no palm oil, no added MSG.")
    hero_p = next((x for x in PRODUCTS if x["slug"] == "multi-millet-instant-noodles"), PRODUCTS[0])
    fam = next((v for v in hero_p["variants"] if "12" in v["label"]), default_variant(hero_p))

    cats = ""
    for c in COLLECTIONS:
        items = [x for x in PRODUCTS if x["collection"] == c["id"]]
        lo = min(min(v["price"] for v in x["variants"]) for x in items)
        cats += f"""
      <a class="ctile" href="/collections/{e(c['slug'])}/" data-reveal
         style="--tint:{tint(items[0]['art']['pack'][0])}">
        <span class="ctile__art"><img src="{pack_src(items[0])}" alt="" width="200" height="250" loading="lazy"></span>
        <span class="ctile__body">
          <b>{e(c['shortName'])} noodles</b>
          <span class="ctile__meta">{len(items)} products · from {money(lo)}</span>
        </span>
        <span class="ctile__go">{icon('arrow')}</span>
      </a>"""

    nots = [("no", "No maida", "Not as filler, not as binder. Where whole wheat binds a strand, we print the percentage."),
            ("no", "No palm oil", "Cakes are air-dried, not fried — 3 g of fat a serving instead of 16."),
            ("no", "No added MSG", "Savouriness from roasted onion, tomato, garlic and asafoetida."),
            ("no", "No synthetic colour", "Ragi noodles are brown because ragi is brown.")]
    nots_html = "".join(f"""
      <article class="nots__item" data-reveal>
        <span class="nots__icon">{icon(i)}</span>
        <div><h3>{e(t)}</h3><p>{e(s)}</p></div>
      </article>""" for i, t, s in nots)

    faqs = [
        ("Are Eatto noodles really made of millet?",
         "Yes. Our instant range is 100% millet with no wheat flour at all. Hakka and belt noodles run 70–100% millet, "
         "with whole wheat used as a binder where a springier strand needs it. The exact percentage is printed on every "
         "pack and stated on every product page."),
        ("Are millet noodles good for children?",
         "They are a wholegrain alternative to refined noodles, with more fibre and protein and no palm oil. Our Junior "
         "pack has no chilli and 40% less salt, and the ragi packs are our mildest. Children still need variety — these "
         "are a better version of a food they already want, not a health supplement."),
        ("Are your millet noodles gluten free?",
         f"{len(GF_PRODUCTS)} of our {len(PRODUCTS)} products are 100% millet with no gluten-containing ingredient. "
         "The rest use whole wheat as a binder and are clearly marked. Filter by gluten free on the shop page."),
        ("Do the packs include masala?",
         "Yes, every pack has its own masala sachet sealed inside, ground from whole spices at our Bengaluru unit. "
         "There is nothing extra to buy."),
    ]
    faq_html = "".join(f'<details class="acc" data-reveal><summary>{e(q)}</summary><p>{e(a)}</p></details>'
                       for q, a in faqs)

    return head(title=title, description=desc, canonical=url(), og_image=url(image_path(best[0], 1)),
                schemas=[org_schema(), website_schema(),
                         itemlist_schema(best, "Bestselling millet noodles"), faq_schema(faqs)],
                page_data={"type": "home", "items": [
                    {"item_id": default_variant(x)["sku"], "item_name": x["name"],
                     "item_category": COL_BY_ID[x["collection"]]["name"], "price": default_variant(x)["price"]}
                    for x in best]},
                ) + site_header() + f"""
<main id="main">

<section class="herocard">
  <div class="shell herocard__top">
    <div class="hero__copy">
      <h1 class="hero__title">From millet<br>to your kitchen</h1>
      <p class="hero__sub">Instant, Hakka and belt noodles milled from seven wholegrain millets —
      with the masala sachet already in the pack.</p>
      <a class="btn-pill" href="/shop/">
        <span>Shop now</span>
        <span class="btn-pill__knob">{icon('cart', 'i i--sm')}</span>
      </a>
      <dl class="hero__stats">
        <div><dd>8.9 g</dd><dt>fibre per serving</dt></div>
        <div><dd>13.4 g</dd><dt>protein per serving</dt></div>
        <div><dd>0%</dd><dt>maida, ever</dt></div>
      </dl>
    </div>

    <figure class="hero__art">
      <img src="{pack_src(hero_p)}" width="200" height="250" fetchpriority="high" decoding="async"
           alt="{e(hero_p['name'])} pack with masala sachet included">
      <figcaption class="promo">
        <span class="promo__icon" style="--tint:{tint(hero_p['art']['pack'][0])}">
          <img src="{pack_src(hero_p)}" alt="" width="200" height="250" loading="lazy"></span>
        <span class="promo__text">
          <b>Save {discount_pct(fam)}%</b>
          <span>{e(fam['label'])} · {money(fam['price'])}. Code FAMILY20.</span>
        </span>
      </figcaption>
    </figure>
  </div>

  <div class="shell herocard__rail">
    <header class="rail__head">
      <h2>Bestsellers</h2>
      <a href="/shop/" class="link-more">View all {len(PRODUCTS)} {icon('arrow', 'i i--sm')}</a>
    </header>
    {carousel(best, 'bestselling noodles')}
  </div>
</section>

<section class="section section--tight">
  <div class="shell">
    <header class="section__head" data-reveal>
      <div><p class="eyebrow">Shop by shape</p><h2 class="section__title">Three shapes, one grain</h2></div>
    </header>
    <div class="ctiles">{cats}</div>
  </div>
</section>

<section class="section section--band">
  <div class="shell">
    <header class="section__head" data-reveal>
      <div><p class="eyebrow">The honest comparison</p><h2 class="section__title">What actually changes</h2></div>
      <a href="/millet-health-benefits/" class="link-more">Full breakdown {icon('arrow', 'i i--sm')}</a>
    </header>
    <div data-reveal>{compare_table()}</div>
  </div>
</section>

<section class="section section--tight">
  <div class="shell">
    <div class="kidband" data-reveal>
      <div class="kidband__copy">
        <p class="eyebrow">For children</p>
        <h2 class="section__title">An alternative that doesn't start an argument</h2>
        <p>The Junior pack has no chilli at all, 40% less salt, and strands cut short for small
        forks — on the same 100% millet flour as our bestseller.</p>
        <a href="/millet-noodles-for-kids/" class="btn btn--primary">See the kids' range {icon('arrow', 'i i--sm')}</a>
      </div>
      <div class="kidband__grid">{grid(KID_PRODUCTS[:2], lazy_from=0)}</div>
    </div>
  </div>
</section>

<section class="section section--tight">
  <div class="shell">
    <header class="section__head" data-reveal>
      <div><p class="eyebrow">What's not in it</p><h2 class="section__title">The list we're proudest of</h2></div>
    </header>
    <div class="nots">{nots_html}</div>
  </div>
</section>

<section class="section section--tight">
  <div class="shell">
    <header class="section__head" data-reveal>
      <div><p class="eyebrow">Questions</p><h2 class="section__title">Asked often</h2></div>
      <a href="/faq/" class="link-more">All questions {icon('arrow', 'i i--sm')}</a>
    </header>
    <div class="accs">{faq_html}</div>
  </div>
</section>

<section class="section section--tight">
  <div class="shell">
    <div class="cta" data-reveal>
      <h2>Get 15% off your first box</h2>
      <p>One email a month: new millets, restock alerts, and lunchbox ideas that survive contact with an actual child.</p>
      <form class="cta__form" id="newsletterForm" novalidate>
        <label class="sr-only" for="newsletterEmail">Email address</label>
        <input type="email" id="newsletterEmail" placeholder="you@example.com" required autocomplete="email">
        <button class="btn btn--primary" type="submit">Send my code</button>
      </form>
      <p class="cta__hint">Or use code <b>FIRST15</b> at checkout right now.</p>
    </div>
  </div>
</section>
</main>""" + site_footer() + cart_drawer() + foot_scripts()


def page_shop():
    title = f"Shop All Millet Noodles — {len(PRODUCTS)} Packs with Masala{SEO['titleSuffix']}"
    desc = ("Shop every Eatto millet noodle: instant, Hakka and belt in foxtail, ragi, bajra, kodo and "
            "multi millet. Filter by gluten free, millet type and heat.")
    crumb_html, crumb_schema = breadcrumbs([("Home", url()), ("Shop", None)])
    return head(title=title, description=desc, canonical=url("/shop/"),
                schemas=[crumb_schema, itemlist_schema(PRODUCTS, "All millet noodle products")],
                page_data={"type": "shop", "items": [
                    {"item_id": default_variant(x)["sku"], "item_name": x["name"],
                     "item_category": COL_BY_ID[x["collection"]]["name"], "price": default_variant(x)["price"]}
                    for x in PRODUCTS]},
                ) + site_header("shop") + f"""
<main id="main">
<section class="section section--top">
  <div class="shell">
    {crumb_html}
    <header class="plp__head">
      <h1 class="page-title">All millet noodles</h1>
      <p class="page-sub">{len(PRODUCTS)} products across {len(COLLECTIONS)} shapes and {len(MILLETS)} millets.
      Every pack includes its masala sachet.</p>
    </header>
    {plp_controls()}
    <div class="grid" id="productGrid">{grid(PRODUCTS)}</div>
    <div class="empty" id="emptyState" hidden>
      <h2>No products match those filters</h2>
      <p>Try clearing the millet or heat filter.</p>
      <button class="btn btn--ghost" id="resetFilters">Clear all filters</button>
    </div>
  </div>
</section>
</main>""" + site_footer() + cart_drawer() + foot_scripts()


def page_collection(c):
    prods = [x for x in PRODUCTS if x["collection"] == c["id"]]
    crumb_html, crumb_schema = breadcrumbs([("Home", url()), ("Shop", url("/shop/")), (c["name"], None)])
    faqs = [(q["q"], q["a"]) for q in c["faq"]]
    faq_html = "".join(f'<details class="acc" data-reveal><summary>{e(q)}</summary><p>{e(a)}</p></details>'
                       for q, a in faqs)
    lo = min(min(v["price"] for v in x["variants"]) for x in prods)
    gf = len([x for x in prods if x["glutenFree"]])

    return head(title=c["title"] + SEO["titleSuffix"], description=c["metaDescription"],
                canonical=collection_url(c), og_image=url(image_path(prods[0], 1)),
                schemas=[crumb_schema, itemlist_schema(prods, c["name"]), faq_schema(faqs)],
                page_data={"type": "collection", "collection": c["name"], "items": [
                    {"item_id": default_variant(x)["sku"], "item_name": x["name"],
                     "item_category": c["name"], "price": default_variant(x)["price"]} for x in prods]},
                ) + site_header(c["id"]) + f"""
<main id="main">
<section class="section section--top">
  <div class="shell">
    {crumb_html}
    <header class="plp__head">
      <h1 class="page-title">{e(c['h1'])}</h1>
      <p class="page-sub">{e(c['intro'])}</p>
      <p class="page-meta">{len(prods)} products · from {money(lo)} · {gf} gluten free · masala sachet included</p>
    </header>
    {plp_controls(show_categories=False)}
    <div class="grid" id="productGrid">{grid(prods, lazy_from=3)}</div>
    <div class="empty" id="emptyState" hidden>
      <h2>No products match those filters</h2>
      <p>Try clearing the millet or heat filter.</p>
      <button class="btn btn--ghost" id="resetFilters">Clear all filters</button>
    </div>
  </div>
</section>

<section class="section section--band">
  <div class="shell colcopy">
    <div class="prose" data-reveal>
      <h2>About {e(c['name'].lower())}</h2>
      <p>{e(c['copy'])}</p>
    </div>
    <div class="accs" data-reveal>
      <h2 class="colcopy__h">Common questions</h2>
      {faq_html}
    </div>
  </div>
</section>
</main>""" + site_footer() + cart_drawer() + foot_scripts()


def page_product(p):
    c = COL_BY_ID[p["collection"]]
    m = millet(p)
    v = default_variant(p)
    n = p["nutrition"]
    crumb_html, crumb_schema = breadcrumbs(
        [("Home", url()), ("Shop", url("/shop/")), (c["name"], collection_url(c)), (p["name"], None)])

    title = f"{p['name']} — Buy Online{SEO['titleSuffix']}"
    desc = f"{p['tagline'][:108]} {money(v['price'])} for {v['label'].lower()}, {v['weight']}. Masala sachet included."

    variants_html = "".join(f"""
      <button class="vopt{' is-on' if vv is v else ''}" data-sku="{e(vv['sku'])}"
              data-price="{vv['price']}" data-mrp="{vv['mrp']}" data-unit="{e(unit_price(vv))}"
              data-label="{e(vv['label'])}" data-weight="{e(vv['weight'])}"
              aria-pressed="{'true' if vv is v else 'false'}" {'disabled' if not vv.get('stock') else ''}>
        <span class="vopt__top">
          <span class="vopt__label">{e(vv['label'])}</span>
          {f'<span class="vopt__save">Save {discount_pct(vv)}%</span>' if discount_pct(vv) >= 15 else ''}
        </span>
        <span class="vopt__weight">{e(vv['weight'])}</span>
        <span class="vopt__price">{money(vv['price'])}</span>
        <span class="vopt__unit">{e(unit_price(vv))}{'' if vv.get('stock') else ' · sold out'}</span>
      </button>""" for vv in p["variants"])

    facts = [(f"{p['milletPercent']}% {m['name']}", "grain"),
             ("Gluten free" if p["glutenFree"] else "Contains wheat binder", "leaf"),
             (f"{p['cookMinutes']} min to cook", "clock"),
             ("No chilli" if p["spice"] == 0 else f"Heat {p['spice']}/5", "spoon")]
    facts_html = "".join(f'<li>{icon(i, "i i--sm")}{e(t)}</li>' for t, i in facts)

    benefits = "".join(f"<li>{e(b)}</li>" for b in p["healthBenefits"])
    steps = "".join(f"<li>{e(s)}</li>" for s in p["cooking"])
    nutri = "".join(f"<tr><th>{k}</th><td>{e(val)}</td></tr>" for k, val in [
        ("Serving", n["serving"]), ("Energy", n["energy"]), ("Protein", n["protein"]),
        ("Carbohydrate", n["carbs"]), ("— of which sugars", n["sugar"]), ("Fat", n["fat"]),
        ("Dietary fibre", n["fibre"]), ("Calcium", n["calcium"]), ("Iron", n["iron"]), ("Sodium", n["sodium"])])

    pfaqs = [
        (f"Is {p['name']} really made of millet?",
         f"It is {p['milletPercent']}% {m['name'].lower()}"
         + (". There is no wheat flour, no maida and no rice filler in it."
            if p["milletPercent"] == 100 else
            ", with whole wheat used as the binder for the remainder. There is no maida in it. The percentage is printed on the pack.")),
        (f"Is {p['name']} gluten free?",
         "Yes — it contains no gluten-containing cereal. " + p["allergens"] if p["glutenFree"]
         else "No. It uses whole wheat as a binder and contains gluten. " + p["allergens"]),
        (f"How long does {p['name']} take to cook?",
         f"{p['cookMinutes']} minutes. {p['cooking'][0]} {p['cooking'][1] if len(p['cooking']) > 1 else ''}".strip()),
        ("Is the masala sachet included?",
         f"Yes — {p['masala']}. It is sealed inside the pack and ground at our own unit. There is nothing extra to buy."),
        (f"Is {p['name']} suitable for children?",
         "Yes. Heat is " + str(p["spice"]) + "/5"
         + (", which is mild enough for young children, and the wholegrain flour means more fibre and protein than a refined noodle."
            if p["spice"] <= 1 else
            ". That is on the spicier side for young children — split the masala sachet in half, or look at our Junior and Ragi packs instead.")),
        (f"What is the shelf life of {p['name']}?",
         f"{p['shelfLife']} from packing, stored below 25°C away from direct sunlight. Batch and expiry are printed on the back seam."),
    ]
    pfaq_html = "".join(f'<details class="acc"><summary>{e(q)}</summary><p>{e(a)}</p></details>' for q, a in pfaqs)

    related = [x for x in PRODUCTS if x["collection"] == p["collection"] and x is not p][:4]
    if len(related) < 4:
        related += [x for x in PRODUCTS if x not in related and x is not p][: 4 - len(related)]

    front, back = pack_src(p), pack_src(p).replace(".svg", "-back.svg")

    return head(title=title, description=desc, canonical=product_url(p), og_type="product",
                og_image=url(image_path(p, 1)),
                schemas=[crumb_schema, product_schema(p), faq_schema(pfaqs)],
                extra_head=f"""
<meta property="product:brand" content="{e(BRAND)}">
<meta property="product:availability" content="{'in stock' if in_stock(p) else 'out of stock'}">
<meta property="product:condition" content="new">
<meta property="product:price:amount" content="{v['price']:.2f}">
<meta property="product:price:currency" content="{CUR}">
<meta property="product:retailer_item_id" content="{e(v['sku'])}">
<meta property="product:item_group_id" content="{e(p['slug'])}">""",
                page_data={"type": "product", "product": {
                    "item_id": v["sku"], "item_name": p["name"], "item_brand": BRAND,
                    "item_category": c["name"], "item_variant": v["label"],
                    "price": v["price"], "slug": p["slug"]}},
                ) + site_header(c["id"]) + f"""
<main id="main">
<section class="section section--top">
  <div class="shell">
    {crumb_html}
    <div class="pdp">

      <div class="pdp__gallery">
        <figure class="gallery__main">
          <img id="galleryMain" src="{front}" width="200" height="250" fetchpriority="high" decoding="async"
               alt="{e(p['name'])} {e(v['weight'])} pack, {p['milletPercent']}% millet, masala sachet included">
        </figure>
        <div class="gallery__thumbs" role="group" aria-label="Product images">
          <button class="thumb is-on" data-src="{front}" aria-label="Pack front">
            <img src="{front}" alt="" width="200" height="250" loading="lazy"></button>
          <button class="thumb" data-src="{back}" aria-label="Nutrition panel">
            <img src="{back}" alt="" width="200" height="250" loading="lazy"></button>
        </div>
      </div>

      <div class="pdp__buy">
        <p class="pdp__eyebrow"><a href="{collection_url(c)}">{e(c['name'])}</a> · {e(m['local'])}</p>
        <h1 class="pdp__title">{e(p['name'])}</h1>

        <a class="pdp__rating" href="#pdp-faq">
          <span class="stars" aria-hidden="true">{icon('star', 'i i--xs')}</span>
          <b>{p['rating']}</b><span>({p['reviewCount']:,} ratings)</span>
        </a>

        <p class="pdp__tagline">{e(p['tagline'])}</p>

        <div class="pdp__price">
          <b id="pdpPrice">{money(v['price'])}</b>
          <s id="pdpMrp">{money(v['mrp'])}</s>
          <span class="pdp__save" id="pdpSave">Save {discount_pct(v)}%</span>
          <span class="pdp__unit" id="pdpUnit">{e(unit_price(v))} · incl. all taxes</span>
        </div>

        <fieldset class="vopts">
          <legend>Pack size</legend>
          <div class="vopts__grid">{variants_html}</div>
        </fieldset>

        <div class="pdp__actions">
          <div class="qty">
            <button type="button" id="qtyMinus" aria-label="Decrease quantity">{icon('minus', 'i i--sm')}</button>
            <b id="qtyValue" aria-live="polite">1</b>
            <button type="button" id="qtyPlus" aria-label="Increase quantity">{icon('plus', 'i i--sm')}</button>
          </div>
          <button class="btn btn--primary btn--lg btn--grow" id="pdpAdd" {'disabled' if not in_stock(p) else ''}>
            <span>{'Add to cart' if in_stock(p) else 'Sold out'}</span></button>
        </div>
        <button class="btn btn--ghost btn--block" id="pdpBuyNow" {'disabled' if not in_stock(p) else ''}>Buy it now</button>

        <ul class="pdp__facts">{facts_html}</ul>

        <ul class="pdp__delivery">
          <li>{icon('truck', 'i i--sm')}<span><b>Free shipping over {SYM}{COM['freeShippingOver']}</b> — otherwise {SYM}{COM['shippingFlat']} flat</span></li>
          <li>{icon('clock', 'i i--sm')}<span>Dispatched in {COM['handlingDays']} working day · delivered in {COM['transitDaysMin']}–{COM['transitDaysMax']} days</span></li>
          <li>{icon('shield', 'i i--sm')}<span>Damaged or wrong pack replaced free within {COM['damageClaimHours']} hours</span></li>
        </ul>
      </div>
    </div>
  </div>
</section>

<section class="section section--tight">
  <div class="shell pdp__detail">
    <div class="pdp__panels">
      <details class="acc" open>
        <summary>Description</summary>
        <div class="acc__body">
          <p>{e(p['description'])}</p>
          <h3>Why this pack</h3>
          <ul class="ticks">{benefits}</ul>
          <h3>About {e(m['name'])} ({e(m['local'])})</h3>
          <p>{e(m['note'])}</p>
        </div>
      </details>
      <details class="acc">
        <summary>How to cook</summary>
        <div class="acc__body"><ol class="steps">{steps}</ol></div>
      </details>
      <details class="acc">
        <summary>Ingredients &amp; allergens</summary>
        <div class="acc__body">
          <p>{e(p['ingredients'])}</p>
          <p class="small"><b>Allergens:</b> {e(p['allergens'])}</p>
        </div>
      </details>
      <details class="acc" id="pdp-faq">
        <summary>Questions about this pack</summary>
        <div class="acc__body accs accs--nested">{pfaq_html}</div>
      </details>
    </div>

    <aside class="nutri">
      <h2>Nutrition</h2>
      <p class="small">Per {e(n['serving'])}</p>
      <table><tbody>{nutri}</tbody></table>
      <dl class="nutri__meta">
        <div><dt>Millet content</dt><dd>{p['milletPercent']}%</dd></div>
        <div><dt>Shape</dt><dd>{e(p['shape'])}</dd></div>
        <div><dt>Shelf life</dt><dd>{e(p['shelfLife'])}</dd></div>
        <div><dt>Origin</dt><dd>India</dd></div>
      </dl>
      <p class="disclaimer">{e(DISCLAIMER)}</p>
    </aside>
  </div>
</section>

<section class="section section--tight">
  <div class="shell">
    <header class="section__head">
      <div><p class="eyebrow">You might also like</p><h2 class="section__title">Goes well with this</h2></div>
    </header>
    <div class="grid">{grid(related, lazy_from=0)}</div>
  </div>
</section>
</main>

<div class="stickybar" id="stickyBar" hidden>
  <div class="shell stickybar__inner">
    <img src="{front}" alt="" width="200" height="250">
    <div class="stickybar__info">
      <b>{e(p['name'])}</b>
      <span id="stickyVariant">{e(v['label'])} · {e(v['weight'])}</span>
    </div>
    <span class="stickybar__price" id="stickyPrice">{money(v['price'])}</span>
    <button class="btn btn--primary" id="stickyAdd" {'disabled' if not in_stock(p) else ''}>
      {'Add to cart' if in_stock(p) else 'Sold out'}</button>
  </div>
</div>""" + site_footer() + cart_drawer() + foot_scripts()


def page_kids():
    crumb_html, crumb_schema = breadcrumbs([("Home", url()), ("Millet noodles for kids", None)])
    mild = sorted([p for p in PRODUCTS if p["spice"] <= 2], key=lambda p: p["spice"])[:6]
    faqs = [
        ("Are millet noodles healthy for children?",
         "They are a wholegrain version of a food most children already eat. Compared with refined instant noodles "
         "they carry roughly three times the dietary fibre, more plant protein, and a fraction of the fat, because "
         "the cake is air-dried rather than fried in palm oil. They are still noodles — a good weeknight option in a "
         "varied diet, not a substitute for one."),
        ("What age can children eat these from?",
         "Our Junior pack is designed for ages two and up: no chilli, 40% less salt, and short-cut strands sized for "
         "a small fork. Cut the cooked strands once or twice across the bowl for under-fives, and always check the "
         "temperature before it reaches the table."),
        ("My child refuses anything that looks healthy. Will they notice?",
         "Ragi noodles are visibly brown and taste distinctly nutty — a sceptical child will notice. Start with the "
         "Junior pack or the Multi Millet instant, which are closest in colour and taste to what they already accept, "
         "and move to ragi once millet stops being novel."),
        ("How much salt is in the children's pack?",
         "340 mg of sodium per pack in the Junior Millet Noodles, which is 40% below our standard instant masala. "
         "The full nutrition panel is on the product page and printed on every pack."),
        ("Are these safe for a child with a gluten intolerance?",
         f"{len(GF_PRODUCTS)} of our products contain no gluten-containing cereal, including the entire instant range. "
         "They are produced on a dedicated millet line, but we do not hold third-party gluten-free certification — "
         "families managing coeliac disease should judge accordingly and speak to their doctor."),
        ("Can I make the spicier packs child-friendly?",
         "Yes. Every masala sachet can be split: use a third to half, taste, and keep the rest sealed for the next "
         "cook. That works well for the Multi Millet and Ragi packs. It does not really rescue the 4/5 packs."),
    ]
    faq_html = "".join(f'<details class="acc" data-reveal><summary>{e(q)}</summary><p>{e(a)}</p></details>'
                       for q, a in faqs)

    return head(
        title="Millet Noodles for Kids — No Chilli, Less Salt" + SEO["titleSuffix"],
        description=("Millet noodles for children: no chilli, 40% less salt, short strands for small forks. "
                     "A wholegrain alternative to refined instant noodles."),
        canonical=url("/millet-noodles-for-kids/"), og_image=url(image_path(KID_PRODUCTS[0], 1)),
        schemas=[crumb_schema, itemlist_schema(mild, "Millet noodles for children"), faq_schema(faqs)],
        page_data={"type": "collection", "collection": "For kids", "items": [
            {"item_id": default_variant(p)["sku"], "item_name": p["name"],
             "item_category": COL_BY_ID[p["collection"]]["name"], "price": default_variant(p)["price"]}
            for p in mild]},
    ) + site_header("kids") + f"""
<main id="main">
<section class="section section--top">
  <div class="shell">
    {crumb_html}
    <header class="chead" data-reveal>
      <span class="chead__icon" aria-hidden="true">👧</span>
      <h1 class="section__title">Millet noodles for <em class="mark">children</em>.</h1>
      <p class="chead__intro">Children are going to eat noodles. The only real question is which ones.
      These are built to be the version you don't have to argue about — wholegrain, no chilli in the
      Junior pack, and 40% less salt.</p>
    </header>

    <div class="kfacts" data-reveal>
      <div class="kfact"><b>0</b><span>chilli in the Junior masala</span></div>
      <div class="kfact"><b>40%</b><span>less salt than our standard masala</span></div>
      <div class="kfact"><b>3×</b><span>the fibre of refined instant noodles</span></div>
      <div class="kfact"><b>2+</b><span>years, the age the Junior pack is built for</span></div>
    </div>
  </div>
</section>

<section class="section section--tight">
  <div class="shell">
    <header class="section__head" data-reveal>
      <div><span class="eyebrow">Start here</span>
      <h2 class="section__title">The mild end of the <em class="mark">range</em>.</h2></div>
      <p class="section__note">Sorted from no heat upwards. Every pack below is 2/5 or milder.</p>
    </header>
    <div class="grid">{grid(mild, lazy_from=3)}</div>
  </div>
</section>

<section class="section section--band">
  <div class="shell prose" data-reveal>
    <h2>What actually changes when you switch</h2>
    <p>A standard fried instant noodle is refined wheat flour cooked in palm oil, carrying around 2 grams
    of fibre and 15 to 17 grams of fat a serving, with most of its savouriness coming from added flavour
    enhancer. A wholegrain millet noodle that has been air-dried instead of fried carries three to four
    times the fibre, more plant protein, and a fraction of the fat. For a child eating noodles once or
    twice a week, that is a meaningful swap made without asking them to eat something different.</p>
    <p>What it is not is a health food. It is a carbohydrate-led meal that happens to be built from
    wholegrain rather than refined flour, and it works best next to a vegetable and a source of protein —
    an egg stirred through at the end, or paneer, or whatever your household actually eats.</p>
    <h2>Three things that make it easier at the table</h2>
    <ul>
      <li>Cut the cooked strands once across the bowl. Under-fives manage short pieces far better than long ones — the Junior pack is extruded short for exactly this reason.</li>
      <li>Split the masala sachet. Half is plenty for a first bowl, and it lets you dial heat up over weeks rather than in one jump.</li>
      <li>Start with the closest thing to what they know. Junior and Multi Millet look and taste nearest to a conventional noodle; ragi is visibly brown and nuttier, and lands better once millet is familiar.</li>
    </ul>
    <p class="small disclaimer">{e(DISCLAIMER)}</p>
  </div>
</section>

<section class="section section--tight">
  <div class="shell">
    <h2 class="section__title" data-reveal style="margin-bottom:22px">Questions parents ask</h2>
    <div class="accs">{faq_html}</div>
  </div>
</section>
</main>""" + site_footer() + cart_drawer() + foot_scripts()


def page_health():
    crumb_html, crumb_schema = breadcrumbs([("Home", url()), ("Why millet", None)])
    faqs = [
        ("Are millet noodles better than regular noodles?",
         "On composition, measurably: more dietary fibre, more plant protein, and far less fat when the noodle is "
         "air-dried rather than fried in palm oil. Whether that matters depends on how often you eat them. Swapping "
         "a weekly bowl of refined noodles for a wholegrain one is a small, real improvement, not a transformation."),
        ("Do millet noodles help with weight management?",
         "Fibre and protein both increase satiety, so a wholegrain bowl tends to hold you longer than a refined one "
         "of the same calorie count. That is a property of the food, not a promise about your body — weight depends "
         "on total diet and activity."),
        ("Are millet noodles good for diabetics?",
         "Wholegrain millets have a lower glycaemic index than refined wheat, so the carbohydrate is released more "
         "gradually. They remain a carbohydrate-dense food. Anyone managing diabetes should treat them as a better "
         "version of the same food and follow their doctor's or dietitian's advice."),
        ("Which millet is the healthiest?",
         "There is no single winner — they differ. Foxtail leads on protein, barnyard on fibre and lowest calories, "
         "finger millet (ragi) on calcium by a wide margin, and pearl millet (bajra) on iron. Our Multi Millet blend "
         "exists precisely so you do not have to choose."),
        ("Are millet noodles gluten free?",
         f"Millet grain itself contains no gluten. {len(GF_PRODUCTS)} of our {len(PRODUCTS)} products are 100% millet "
         "with no gluten-containing ingredient. The rest use whole wheat as a binder to get a springier strand and are "
         "clearly labelled as containing gluten."),
        ("Is millet hard to digest?",
         "Millets are high in fibre, and people who eat very little fibre day to day sometimes notice a difference "
         "when they increase it quickly. Introducing them gradually, a couple of meals a week, is the usual advice."),
    ]
    faq_html = "".join(f'<details class="acc" data-reveal><summary>{e(q)}</summary><p>{e(a)}</p></details>'
                       for q, a in faqs)

    leaders = [
        ("Most fibre", max(PRODUCTS, key=lambda p: num(p["nutrition"]["fibre"]))),
        ("Most protein", max(PRODUCTS, key=lambda p: num(p["nutrition"]["protein"]))),
        ("Most calcium", max(PRODUCTS, key=lambda p: num(p["nutrition"]["calcium"]))),
        ("Most iron", max(PRODUCTS, key=lambda p: num(p["nutrition"]["iron"]))),
    ]
    leader_html = "".join(f"""
      <a class="lead-card" href="/p/{e(p['slug'])}/" data-reveal>
        <span class="lead-card__label">{e(label)}</span>
        <img src="{pack_src(p)}" alt="{e(p['name'])}" width="200" height="250" loading="lazy">
        <b>{e(p['name'])}</b>
        <span class="lead-card__stat">{e(p['nutrition'][{'Most fibre': 'fibre', 'Most protein': 'protein', 'Most calcium': 'calcium', 'Most iron': 'iron'}[label]])} per serving</span>
      </a>""" for label, p in leaders)

    return head(
        title="Why Millet? Nutrition, Fibre & Protein Compared" + SEO["titleSuffix"],
        description=("How millet noodles compare with refined instant noodles on fibre, protein, fat and "
                     "glycaemic response — plus what each of the seven millets actually offers."),
        canonical=url("/millet-health-benefits/"),
        schemas=[crumb_schema, faq_schema(faqs)],
    ) + site_header("health") + f"""
<main id="main">
<section class="section section--top">
  <div class="shell">
    {crumb_html}
    <header class="chead" data-reveal>
      <span class="chead__icon" aria-hidden="true">🌾</span>
      <h1 class="section__title">Why <em class="mark">millet</em>, specifically.</h1>
      <p class="chead__intro">Millets are wholegrains that were the staple of most of India before refined
      wheat and rice displaced them. Here is what changes when a noodle is made from them — stated as
      composition, not as promises.</p>
    </header>
  </div>
</section>

<section class="section section--tight">
  <div class="shell" data-reveal>{compare_table()}</div>
</section>

<section class="section section--band">
  <div class="shell">
    <header class="section__head" data-reveal>
      <div><span class="eyebrow">The seven grains</span>
      <h2 class="section__title">Each millet is <em class="mark">good at something different</em>.</h2></div>
      <p class="section__note">This is why our blend exists — and why single-millet packs are worth choosing deliberately.</p>
    </header>
    <div class="mcards">{millet_cards()}</div>
  </div>
</section>

<section class="section section--tight">
  <div class="shell">
    <header class="section__head" data-reveal>
      <div><span class="eyebrow">Leaders in our range</span>
      <h2 class="section__title">If you're optimising for <em class="mark">one thing</em>.</h2></div>
    </header>
    <div class="lead-cards">{leader_html}</div>
  </div>
</section>

<section class="section section--tight">
  <div class="shell prose" data-reveal>
    <h2>Why the cooking method matters as much as the grain</h2>
    <p>A wholegrain noodle deep-fried in palm oil is still a deep-fried noodle. Conventional instant noodle
    cakes are flash-fried to drive off moisture, which is fast, cheap and leaves 15 to 17 grams of fat in a
    single serving. We dry ours in a hot-air tunnel instead. It takes longer and costs more, and it is the
    single biggest reason a serving of our instant noodles carries 3 to 4 grams of fat rather than 16.</p>
    <h2>Why we print the millet percentage</h2>
    <p>"Millet noodles" is not a regulated term. A pack can carry the word on the front while the first
    ingredient on the back is refined wheat flour. We print the exact percentage on the front of every pack
    and repeat it on every product page: 100% for our entire instant range, 70 to 100% for Hakka and belt,
    where a small amount of whole wheat is sometimes needed to bind a strand that has to survive a wok.</p>
    <h2>What we are not claiming</h2>
    <p>Nothing on this site says millet noodles treat, prevent or cure anything, because that would be both
    untrue and illegal to print on food in India. What we will say is what is measurable: the fibre, the
    protein, the calcium, the iron and the fat, per serving, from batch lab reports, printed on the pack.</p>
    <p class="small disclaimer">{e(DISCLAIMER)}</p>
  </div>
</section>

<section class="section section--tight">
  <div class="shell">
    <h2 class="section__title" data-reveal style="margin-bottom:22px">Millet nutrition — common questions</h2>
    <div class="accs">{faq_html}</div>
  </div>
</section>

<section class="section">
  <div class="shell" style="text-align:center">
    <a class="btn btn--primary btn--lg" href="/shop/">Shop all {len(PRODUCTS)} millet noodles</a>
  </div>
</section>
</main>""" + site_footer() + cart_drawer() + foot_scripts()


def page_checkout():
    crumb_html, crumb_schema = breadcrumbs([("Home", url()), ("Checkout", None)])
    return head(title="Checkout" + SEO["titleSuffix"], description="Secure checkout for your Eatto millet noodle order.",
                canonical=url("/checkout/"), robots="noindex,follow", schemas=[crumb_schema],
                page_data={"type": "checkout"}) + site_header() + f"""
<main id="main">
<section class="section section--top">
  <div class="shell">
    {crumb_html}
    <h1 class="page-title">Checkout</h1>
    <div class="co-grid">
      <form class="co-form" id="checkoutForm" novalidate>
        <fieldset>
          <legend><span class="co-step">1</span> Contact</legend>
          <div class="field">
            <label for="coEmail">Email address</label>
            <input id="coEmail" type="email" autocomplete="email" placeholder="you@example.com"
                   aria-describedby="errEmail" required>
            <p class="field__err" id="errEmail" role="alert"></p>
            <p class="field__hint">Order confirmation and tracking link go here.</p>
          </div>
          <div class="field">
            <label for="coPhone">Phone</label>
            <input id="coPhone" type="tel" inputmode="numeric" autocomplete="tel"
                   placeholder="10-digit mobile" aria-describedby="errPhone" required>
            <p class="field__err" id="errPhone" role="alert"></p>
          </div>
        </fieldset>

        <fieldset>
          <legend><span class="co-step">2</span> Delivery address</legend>
          <div class="co__two">
            <div class="field"><label for="coFirst">First name</label>
              <input id="coFirst" autocomplete="given-name" aria-describedby="errFirst" required>
              <p class="field__err" id="errFirst" role="alert"></p></div>
            <div class="field"><label for="coLast">Last name</label>
              <input id="coLast" autocomplete="family-name" aria-describedby="errLast" required>
              <p class="field__err" id="errLast" role="alert"></p></div>
          </div>
          <div class="field"><label for="coAddr">Address</label>
            <input id="coAddr" autocomplete="street-address" placeholder="Flat, building, street"
                   aria-describedby="errAddr" required>
            <p class="field__err" id="errAddr" role="alert"></p></div>
          <div class="co__two">
            <div class="field"><label for="coCity">City</label>
              <input id="coCity" autocomplete="address-level2" aria-describedby="errCity" required>
              <p class="field__err" id="errCity" role="alert"></p></div>
            <div class="field"><label for="coPin">Pincode</label>
              <input id="coPin" inputmode="numeric" autocomplete="postal-code" aria-describedby="errPin" required>
              <p class="field__err" id="errPin" role="alert"></p></div>
          </div>
        </fieldset>

        <fieldset>
          <legend><span class="co-step">3</span> Payment</legend>
          <div class="pays" role="group" aria-label="Payment method">
            <button type="button" class="pay is-on" data-pay="upi" aria-pressed="true">
              <b>UPI</b><small>GPay, PhonePe, Paytm</small></button>
            <button type="button" class="pay" data-pay="card" aria-pressed="false">
              <b>Card</b><small>Credit or debit</small></button>
            <button type="button" class="pay" data-pay="cod" aria-pressed="false">
              <b>Cash on delivery</b><small>+{SYM}{COM['codFee']} fee</small></button>
          </div>
          <p class="field__hint" id="payNote">You will be redirected to your UPI app to approve the payment.</p>
        </fieldset>

        <button class="btn btn--primary btn--block btn--lg" type="submit" id="placeOrder">
          <span>Place order</span></button>
        <p class="co-legal">Food packs are not returnable once dispatched. Damaged, wrong or missing items are
        replaced free — see our <a href="/shipping-policy/">shipping policy</a>. By ordering you agree to our
        <a href="/terms/">terms of sale</a> and <a href="/privacy-policy/">privacy policy</a>.</p>
      </form>

      <aside class="co-summary">
        <h2>Order summary</h2>
        <div id="coItems" class="co-items"></div>
        <div class="coupon">
          <label class="sr-only" for="couponInput2">Coupon code</label>
          <input type="text" id="couponInput2" placeholder="Coupon code">
          <button class="btn btn--ghost btn--sm" id="couponApply2">Apply</button>
        </div>
        <dl class="totals">
          <div><dt>Subtotal</dt><dd id="coSubtotal">₹0</dd></div>
          <div class="totals__row" id="coDiscountRow" hidden><dt>Discount</dt><dd id="coDiscount">−₹0</dd></div>
          <div><dt>Shipping</dt><dd id="coShipping">₹0</dd></div>
          <div class="totals__row" id="coCodRow" hidden><dt>COD fee</dt><dd id="coCod">₹0</dd></div>
          <div class="totals__grand"><dt>Total</dt><dd id="coTotal">₹0</dd></div>
        </dl>
        <p class="small">Prices include {COM['gstPercent']}% GST. No hidden fees at the last step.</p>
      </aside>
    </div>
  </div>
</section>
</main>""" + site_footer() + cart_drawer() + foot_scripts()


def page_thank_you():
    return head(title="Order confirmed" + SEO["titleSuffix"], description="Your Eatto order is confirmed.",
                canonical=url("/thank-you/"), robots="noindex,nofollow",
                page_data={"type": "purchase"}) + site_header() + """
<main id="main">
<section class="section section--top">
  <div class="shell">
    <div class="success" id="successPanel">
      <div class="success__ring">
        <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.6"><path d="m5 13 4.5 4.5L19 7" stroke-linecap="round" stroke-linejoin="round"/></svg>
      </div>
      <h1>Order confirmed</h1>
      <p>Thanks — your packs are being picked now. A confirmation email is on its way.</p>
      <dl class="success__meta">
        <div><dt>Order number</dt><dd id="okOrderId">—</dd></div>
        <div><dt>Amount paid</dt><dd id="okTotal">—</dd></div>
        <div><dt>Estimated delivery</dt><dd id="okEta">—</dd></div>
      </dl>
      <div id="okItems" class="success__items"></div>
      <a class="btn btn--primary" href="/shop/">Continue shopping</a>
    </div>
  </div>
</section>
</main>""" + site_footer() + cart_drawer() + foot_scripts()


def simple_page(*, slug, title, h1, description, body, robots="index,follow", schemas=()):
    crumb_html, crumb_schema = breadcrumbs([("Home", url()), (h1, None)])
    return head(title=title + SEO["titleSuffix"], description=description, canonical=url(f"/{slug}/"),
                robots=robots, schemas=[crumb_schema, *schemas]) + site_header() + f"""
<main id="main">
<section class="section section--top">
  <div class="shell">
    {crumb_html}
    <h1 class="section__title" style="margin-bottom:20px">{e(h1)}</h1>
    <div class="prose prose--page">{body}</div>
  </div>
</section>
</main>""" + site_footer() + cart_drawer() + foot_scripts()


def page_faq():
    faqs = [(q["q"], q["a"]) for c in COLLECTIONS for q in c["faq"]]
    faqs += [
        ("Do all packs include a masala sachet?",
         "Yes, every single one. The sachet is sealed inside the pack and ground from whole spices at our "
         "Bengaluru unit. Nothing extra to buy."),
        ("How much millet is actually in the noodles?",
         "100% across the entire instant range. Hakka and belt run 70–100% depending on whether the strand needs "
         "whole wheat as a binder. The percentage is printed on the front of every pack."),
        ("Can I return a pack if I don't like it?",
         "No. We do not accept returns or refunds on food products — once a pack has left our warehouse we cannot "
         "verify how it has been stored, and reselling returned food is not something we are willing to do. If a "
         "pack arrives damaged, wrong or missing, that is a different matter and we replace it free."),
        ("What if my order arrives damaged or something is missing?",
         f"Send a photo within {COM['damageClaimHours']} hours of delivery and we ship a replacement free, or refund "
         "that item in full — your choice. You do not need to send anything back."),
        ("How long does delivery take?",
         f"Dispatched within {COM['handlingDays']} working day, delivered in {COM['transitDaysMin']}–"
         f"{COM['transitDaysMax']} working days depending on your pincode. Tracking link by email and SMS."),
        ("What is the shipping charge?",
         f"{SYM}{COM['shippingFlat']} flat across India, free over {SYM}{COM['freeShippingOver']}. "
         f"Cash on delivery adds {SYM}{COM['codFee']}."),
        ("Are the noodles vegetarian?",
         "Every product we make is vegetarian and carries the green mark. There are no egg or meat ingredients "
         "anywhere in the range."),
        ("Do you ship outside India?",
         "Not yet. We currently ship to serviceable pincodes within India only."),
        ("How should I store the packs?",
         "Below 25°C, away from direct sunlight, in the sealed pack. Once opened, use within a few days — "
         "wholegrain millet flour picks up moisture faster than refined flour."),
    ]
    body = "".join(f'<details class="acc"><summary>{e(q)}</summary><p>{e(a)}</p></details>' for q, a in faqs)
    return simple_page(slug="faq", title="Frequently Asked Questions", h1="Frequently asked questions",
                       description=("Answers on millet content, gluten, children, masala sachets, cooking, "
                                    "shipping and our no-returns policy on food packs."),
                       body=f'<div class="accs">{body}</div>', schemas=[faq_schema(faqs)])


def page_shipping():
    body = f"""
<h2>Dispatch</h2>
<p>Orders placed before 2 PM IST on a working day are picked, packed and handed to the courier the same day.
Everything else goes out the next working day. We do not dispatch on Sundays or national holidays.</p>
<h2>Delivery time</h2>
<p>{COM['transitDaysMin']}–{COM['transitDaysMax']} working days after dispatch for most Indian pincodes. Metro
addresses are usually at the shorter end; North-East, Jammu &amp; Kashmir, Andaman &amp; Nicobar and remote
pincodes can take 2–3 days longer.</p>
<h2>Shipping charges</h2>
<ul>
  <li>Flat {SYM}{COM['shippingFlat']} on orders under {SYM}{COM['freeShippingOver']}</li>
  <li>Free on orders of {SYM}{COM['freeShippingOver']} and above</li>
  <li>Cash on delivery adds {SYM}{COM['codFee']} per order</li>
</ul>
<h2>Tracking</h2>
<p>You get an email and SMS with a tracking link the moment the courier scans your parcel. Tracking usually
goes live within 12 hours of dispatch.</p>

<h2>Returns — please read before ordering</h2>
<p><b>We do not accept returns or refunds on our products.</b> These are sealed food packs. Once a pack has
left our warehouse we have no way to verify how it has been stored or handled, and we are not willing to
resell food that has been out of our control. This applies to every product on this site, including
unopened packs, and it applies whether or not the pack has been opened.</p>
<p>Please use the product pages before ordering — every pack lists its millet percentage, full ingredient
panel, allergen declaration, nutrition table and heat level, and the heat scale is calibrated consistently
across the range. If you are unsure whether a flavour will suit you, buy a single pack rather than a family
pack.</p>

<h2>What we do fix, free</h2>
<p>A no-returns policy is not a no-responsibility policy. If any of the following happens, we replace the
item free or refund it in full — your choice, and you do not need to send anything back:</p>
<ul>
  <li>The pack arrives torn, crushed, leaking or with a broken seal</li>
  <li>You receive the wrong product or the wrong pack size</li>
  <li>An item from your order is missing</li>
  <li>The pack is within date on arrival but shows a manufacturing defect</li>
</ul>
<p>Send a photo of the item and the outer carton to
<a href="mailto:{e(CFG['contact']['email'])}">{e(CFG['contact']['email'])}</a> within
{COM['damageClaimHours']} hours of delivery, with your order number in the subject line. We aim to resolve
these within one working day.</p>

<h2>Cancellation</h2>
<p>You can cancel any order before it is dispatched for a full refund — email us with your order number.
Once the courier has collected the parcel we cannot recall it.</p>

<h2>Refund timelines</h2>
<p>Where a refund is due — a pre-dispatch cancellation, or an approved damage or missing-item claim — it is
issued to the original payment method within 3–5 working days. Cash-on-delivery orders are refunded by bank
transfer to an account you nominate.</p>"""
    return simple_page(slug="shipping-policy", title="Shipping Policy & No-Returns Policy",
                       h1="Shipping & returns policy",
                       description=("Eatto shipping charges, delivery timelines and our no-returns policy on "
                                    "sealed food packs, plus free replacement for damaged or wrong items."),
                       body=body)


def page_privacy():
    c = CFG["contact"]
    body = f"""
<p class="small">Last updated {TODAY}</p>
<h2>Who we are</h2>
<p>{e(CFG['legalName'])}, {e(c['street'])}, {e(c['city'])} {e(c['postalCode'])}, India. Questions about your data
go to <a href="mailto:{e(c['email'])}">{e(c['email'])}</a>.</p>
<h2>What we collect</h2>
<ul>
  <li><b>Order data</b> — name, email, phone, delivery address, order contents and payment status. Needed to fulfil your order.</li>
  <li><b>Usage data</b> — pages viewed, products viewed, items added to cart, device and browser type, and the campaign that brought you here.</li>
  <li><b>Marketing consent</b> — whether you agreed to analytics and advertising cookies, and when.</li>
</ul>
<h2>Cookies and advertising</h2>
<p>We load Google Analytics 4, Google Ads and the Meta Pixel only after you accept cookies. Until then, Google
Consent Mode keeps <code>ad_storage</code>, <code>ad_user_data</code>, <code>ad_personalization</code> and
<code>analytics_storage</code> denied, and no advertising cookie is written. If you decline, the store works
exactly the same — we simply stop measuring.</p>
<p>These partners may use the data to show you Eatto ads on Google, YouTube, Facebook and Instagram. You can
opt out of personalised Google ads at <a href="https://adssettings.google.com" rel="noopener nofollow" target="_blank">adssettings.google.com</a>
and Meta ads in your Meta account settings.</p>
<h2>How long we keep it</h2>
<p>Order records for 8 years, as required by Indian tax law. Analytics data for 14 months. Marketing consent
records for 3 years.</p>
<h2>Your rights</h2>
<p>Under the Digital Personal Data Protection Act, 2023 you can ask us for a copy of your data, ask us to
correct it, or ask us to erase it where we are not legally required to keep it. Email us and we will respond
within 30 days.</p>
<h2>Sharing</h2>
<p>We share what is necessary with our payment gateway, our courier partners, and the advertising platforms
named above. We do not sell personal data.</p>"""
    return simple_page(slug="privacy-policy", title="Privacy Policy", h1="Privacy policy",
                       description=("How Eatto collects, uses and protects your personal data, including cookies, "
                                    "advertising partners and your rights under the DPDP Act 2023."),
                       body=body)


def page_terms():
    body = f"""
<p class="small">Last updated {TODAY}</p>
<h2>These terms</h2>
<p>Buying from {e(DOMAIN)} means you accept these terms. {e(CFG['legalName'])} is the seller of record for
every order.</p>
<h2>Products</h2>
<p>All products are packaged food. Pack illustrations on this site are representations; the printed pack is
the authoritative source for ingredients, allergens, nutrition, millet percentage, batch and expiry. Read the
pack before eating, particularly if you manage an allergy or intolerance.</p>
<h2>Health information</h2>
<p>Nutritional figures shown on this site are per the stated serving and come from batch lab reports.
Our products are wholegrain foods, not medical products, and nothing on this site is intended to diagnose,
treat, cure or prevent any disease. If you are managing a medical condition, take advice from your doctor or
a registered dietitian.</p>
<h2>Prices</h2>
<p>Prices are in Indian Rupees and include {COM['gstPercent']}% GST. We can change prices at any time, but
never after you have placed an order. If a price is listed in obvious error we will cancel and refund rather
than fulfil.</p>
<h2>Orders</h2>
<p>Your order is an offer to buy. It is accepted when we dispatch it. We may decline an order for suspected
fraud, an unserviceable pincode, or stock we cannot honour, and will refund in full within 5 working days.</p>
<h2>No returns on food</h2>
<p>We do not accept returns or refunds on our products once dispatched. This is stated in full on our
<a href="/shipping-policy/">shipping policy</a> page and shown at checkout before you pay. Damaged, wrong or
missing items are replaced or refunded free — that is a fulfilment guarantee, not a return.</p>
<h2>Cancellation</h2>
<p>You may cancel any order before dispatch for a full refund by emailing us with the order number.</p>
<h2>Liability</h2>
<p>Our liability for any order is limited to the amount you paid for it. Nothing here limits liability for
death, personal injury or anything else that cannot be limited under Indian law.</p>
<h2>Governing law</h2>
<p>These terms are governed by Indian law. Courts in {e(CFG['contact']['city'])} have exclusive jurisdiction.</p>"""
    return simple_page(slug="terms", title="Terms of Sale", h1="Terms of sale",
                       description=("Terms of sale for Eatto millet noodles: orders, prices, GST, health "
                                    "information, our no-returns policy, cancellation and governing law."),
                       body=body)


def page_about():
    body = f"""
<p class="lead">{e(BRAND)} makes one thing: wholegrain millet noodles with a masala sachet good enough that
nobody at the table treats it as a compromise.</p>
<h2>Where this started</h2>
<p>Millets were the everyday grain across most of India until refined wheat and rice pushed them to the
margins in a couple of generations. They came back into fashion as an ingredient for adults who read
nutrition panels — and stayed almost entirely absent from the one category children actually ask for.
That gap is the whole reason this company exists.</p>
<h2>The hard part</h2>
<p>Extruding a noodle from wholegrain millet is genuinely difficult. Millet has no gluten network, so a thin
strand wants to fall apart in boiling water and a wide ribbon wants to snap. Almost every product on the
shelf that says "millet noodles" solves this by making the noodle mostly refined wheat flour and putting the
word millet on the front anyway. We solved it by hydrothermally treating the millet starch itself, which is
slower and costs more, and it is why our entire instant range is 100% millet with no wheat in it at all.</p>
<h2>What we print</h2>
<p>The exact millet percentage on the front of every pack. The full ingredient panel, the allergen
declaration and the nutrition table with fibre, calcium and iron broken out. A heat scale calibrated by the
same tasting panel across every product, so a 4 means the same thing on a belt pack as on an instant pack.</p>
<h2>What we won't do</h2>
<p>No maida hiding behind a millet name. No palm oil — cakes are air-dried, which costs us time and money and
saves you about 13 grams of fat a serving. No added MSG. No synthetic colour. And no health claims we cannot
put a number against: we will tell you the fibre, protein, calcium and iron per serving, and we will not tell
you what that does to your body, because that is between you and your doctor.</p>
<h2>Where we are</h2>
<p>{e(CFG['contact']['street'])}, {e(CFG['contact']['city'])} — an FSSAI-licensed unit (Lic. 10020064001234)
that we run ourselves rather than contracting out. Everything on this site ships from there.</p>"""
    return simple_page(slug="about", title=f"About {BRAND}", h1=f"About {BRAND}",
                       description=(f"{BRAND} makes wholegrain millet noodles with in-house ground masala. "
                                    "No maida, no palm oil, no added MSG. Made in Bengaluru."),
                       body=body, schemas=[org_schema()])


def page_contact():
    c = CFG["contact"]
    body = f"""
<div class="contact-grid">
  <div>
    <h2>Customer support</h2>
    <p><a href="mailto:{e(c['email'])}">{e(c['email'])}</a><br>{e(c['phone'])}<br>
    <a href="https://wa.me/{e(c['whatsapp'].lstrip('+'))}" rel="noopener" target="_blank">WhatsApp us</a></p>
    <p class="small">Monday to Saturday, 9 AM – 7 PM IST. We answer email within one working day.</p>
    <h2>Damaged or wrong order</h2>
    <p>Email a photo of the item and the outer carton within {COM['damageClaimHours']} hours of delivery, with
    your order number in the subject. We replace or refund free — see the
    <a href="/shipping-policy/">shipping policy</a>.</p>
    <h2>Wholesale &amp; distribution</h2>
    <p>Retailers, quick-commerce platforms and school canteens: email
    <a href="mailto:{e(c['email'])}">{e(c['email'])}</a> with "Wholesale" in the subject and your GSTIN.</p>
  </div>
  <div>
    <h2>Registered office</h2>
    <address>{e(CFG['legalName'])}<br>{e(c['street'])}<br>{e(c['city'])}, {e(c['region'])} {e(c['postalCode'])}<br>India</address>
    <p class="small">FSSAI Lic. 10020064001234<br>GSTIN 29AABCE1234F1Z5<br>CIN U15400KA2021PTC148920</p>
    <h2>Grievance officer</h2>
    <p class="small">As required under the Consumer Protection (E-Commerce) Rules, 2020:<br>
    Priya Raghavan · <a href="mailto:grievance@eatto.in">grievance@eatto.in</a> · {e(c['phone'])}<br>
    Response within 48 hours, resolution within 30 days.</p>
  </div>
</div>"""
    return simple_page(slug="contact", title="Contact Us", h1="Contact us",
                       description=(f"Contact {BRAND} customer support, damage claims, wholesale enquiries and "
                                    "grievance officer. Email, phone and WhatsApp, Monday to Saturday."),
                       body=body, schemas=[org_schema()])


def page_track():
    body = """
<p>Enter the order number from your confirmation email to see where your parcel is.</p>
<form class="track" id="trackForm" novalidate>
  <input id="trackId" placeholder="e.g. EAT-4K19QB" aria-label="Order number" required>
  <button class="btn btn--primary" type="submit">Track</button>
</form>
<div id="trackResult" class="track__result" hidden></div>
<p class="small">Tracking usually goes live within 12 hours of dispatch. If nothing shows after 24 hours,
email us and we will chase the courier.</p>"""
    return simple_page(slug="track-order", title="Track Your Order", h1="Track your order",
                       description="Track your Eatto millet noodle order with your order number.",
                       body=body, robots="noindex,follow")


def page_404():
    return head(title="Page not found" + SEO["titleSuffix"], description="That page does not exist.",
                canonical=url("/404.html"), robots="noindex,nofollow") + site_header() + """
<main id="main">
<section class="section section--top">
  <div class="shell" style="text-align:center">
    <div class="empty__art" style="font-size:64px">🌾</div>
    <h1 class="section__title">That page went off the mill.</h1>
    <p class="section__note" style="margin:12px auto 26px">The link is broken or the page has moved. The noodles are all still here.</p>
    <a class="btn btn--primary btn--lg" href="/shop/">Shop millet noodles</a>
  </div>
</section>
</main>""" + site_footer() + cart_drawer() + foot_scripts()


# ──────────────────────────────────────────────────────────────
# client catalogue
# ──────────────────────────────────────────────────────────────
def build_catalog_js():
    items = []
    for p in PRODUCTS:
        c = COL_BY_ID[p["collection"]]
        m = millet(p)
        items.append({
            "slug": p["slug"], "name": p["name"], "collection": p["collection"],
            "collectionName": c["name"], "tagline": p["tagline"], "shape": p["shape"],
            "millet": p["millet"], "milletName": m["name"], "milletLocal": m["local"],
            "milletPercent": p["milletPercent"], "glutenFree": p["glutenFree"],
            "kidFriendly": bool(p.get("kidFriendly")), "spice": p["spice"],
            "cook": p["cookMinutes"], "rating": p["rating"], "reviews": p["reviewCount"],
            "badge": p.get("badge"), "url": f"/p/{p['slug']}/", "img": pack_src(p),
            "fibre": num(p["nutrition"]["fibre"]), "protein": num(p["nutrition"]["protein"]),
            "keywords": p["keywords"],
            "variants": [{"sku": v["sku"], "label": v["label"], "weight": v["weight"],
                          "price": v["price"], "mrp": v["mrp"], "stock": bool(v.get("stock")),
                          "default": bool(v.get("default"))} for v in p["variants"]],
        })
    return ("/* Generated by build.py — do not edit. Source: data/products.json */\n"
            "window.EATTO_CATALOG=" + json.dumps(items, ensure_ascii=False, separators=(",", ":")) + ";\n"
            "window.EATTO_COLLECTIONS=" + json.dumps(
                [{"id": c["id"], "name": c["name"], "shortName": c["shortName"], "slug": c["slug"], "icon": c["icon"]}
                 for c in COLLECTIONS], ensure_ascii=False, separators=(",", ":")) + ";\n"
            "window.EATTO_MILLETS=" + json.dumps(MILLETS, ensure_ascii=False, separators=(",", ":")) + ";\n")


# ──────────────────────────────────────────────────────────────
# feeds / sitemap / robots
# ──────────────────────────────────────────────────────────────
def build_google_feed():
    items = []
    for p in PRODUCTS:
        c = COL_BY_ID[p["collection"]]
        m = millet(p)
        for v in p["variants"]:
            sale = f"<g:sale_price>{feed_price(v['price'])}</g:sale_price>" if v["price"] < v["mrp"] else ""
            ident = "" if FEED["identifierExists"] else "<g:identifier_exists>no</g:identifier_exists>"
            items.append(f"""    <item>
      <g:id>{e(v['sku'])}</g:id>
      <g:item_group_id>{e(p['slug'])}</g:item_group_id>
      <g:title>{e(f"{p['name']} — {v['label']}, {v['weight']}")}</g:title>
      <g:description>{e(p['description'][:4900])}</g:description>
      <g:link>{e(product_url(p))}?sku={e(v['sku'])}</g:link>
      <g:image_link>{e(url(image_path(p, 1)))}</g:image_link>
      <g:additional_image_link>{e(url(image_path(p, 2)))}</g:additional_image_link>
      <g:availability>{'in_stock' if v.get('stock') else 'out_of_stock'}</g:availability>
      <g:condition>{FEED['condition']}</g:condition>
      <g:price>{feed_price(v['mrp'])}</g:price>
      {sale}
      <g:brand>{e(BRAND)}</g:brand>
      <g:mpn>{e(v['sku'])}</g:mpn>
      {ident}
      <g:google_product_category>{e(FEED['googleProductCategory'])}</g:google_product_category>
      <g:product_type>{e(f"Millet Noodles &gt; {c['shortName']} &gt; {m['name']}")}</g:product_type>
      <g:shipping>
        <g:country>{CFG['country']}</g:country>
        <g:service>Standard</g:service>
        <g:price>{feed_price(COM['shippingFlat'])}</g:price>
      </g:shipping>
      <g:shipping_label>{e(FEED['shippingLabel'])}</g:shipping_label>
      <g:shipping_weight>{e(v['weight'])}</g:shipping_weight>
      <g:product_detail>
        <g:section_name>Composition</g:section_name>
        <g:attribute_name>Millet content</g:attribute_name>
        <g:attribute_value>{p['milletPercent']}%</g:attribute_value>
      </g:product_detail>
      <g:product_detail>
        <g:section_name>Composition</g:section_name>
        <g:attribute_name>Dietary fibre per serving</g:attribute_name>
        <g:attribute_value>{e(p['nutrition']['fibre'])}</g:attribute_value>
      </g:product_detail>
      <g:custom_label_0>{e(c['shortName'])}</g:custom_label_0>
      <g:custom_label_1>{e(m['id'])}</g:custom_label_1>
      <g:custom_label_2>{'gluten-free' if p['glutenFree'] else 'contains-gluten'}</g:custom_label_2>
      <g:custom_label_3>{'kids' if p.get('kidFriendly') else f"heat-{p['spice']}"}</g:custom_label_3>
      <g:custom_label_4>{e(v['label'].lower().replace(' ', '-'))}</g:custom_label_4>
    </item>""")

    return f"""<?xml version="1.0" encoding="UTF-8"?>
<rss version="2.0" xmlns:g="http://base.google.com/ns/1.0">
  <channel>
    <title>{e(BRAND)} — Millet Noodle Product Feed</title>
    <link>{e(url())}</link>
    <description>{e(CFG['tagline'])}</description>
    <lastBuildDate>{datetime.now(timezone.utc).strftime('%a, %d %b %Y %H:%M:%S +0000')}</lastBuildDate>
{chr(10).join(items)}
  </channel>
</rss>
"""


def build_meta_feed():
    rows = [["id", "item_group_id", "title", "description", "availability", "condition", "price", "sale_price",
             "link", "image_link", "additional_image_link", "brand", "google_product_category",
             "fb_product_category", "product_type", "quantity_to_sell_on_facebook", "shipping",
             "shipping_weight", "custom_label_0", "custom_label_1", "custom_label_2", "custom_label_3"]]
    for p in PRODUCTS:
        c = COL_BY_ID[p["collection"]]
        m = millet(p)
        for v in p["variants"]:
            rows.append([
                v["sku"], p["slug"], f"{p['name']} — {v['label']}, {v['weight']}", p["description"][:9000],
                "in stock" if v.get("stock") else "out of stock", "new",
                feed_price(v["mrp"]), feed_price(v["price"]) if v["price"] < v["mrp"] else "",
                f"{product_url(p)}?sku={v['sku']}", url(image_path(p, 1)), url(image_path(p, 2)), BRAND,
                FEED["googleProductCategory"], FEED["fbProductCategory"],
                f"Millet Noodles > {c['shortName']} > {m['name']}",
                120 if v.get("stock") else 0,
                f"{CFG['country']}::Standard:{COM['shippingFlat']:.2f} {CUR}", v["weight"],
                c["shortName"], m["id"],
                "gluten-free" if p["glutenFree"] else "contains-gluten",
                "kids" if p.get("kidFriendly") else f"heat-{p['spice']}",
            ])
    out = DIST / "feeds" / "meta-catalog.csv"
    out.parent.mkdir(parents=True, exist_ok=True)
    with out.open("w", newline="", encoding="utf-8") as f:
        csv.writer(f).writerows(rows)
    return len(rows) - 1


def build_sitemap():
    entries = [(url(), "1.0", "daily"), (url("/shop/"), "0.9", "daily"),
               (url("/millet-noodles-for-kids/"), "0.9", "weekly"),
               (url("/millet-health-benefits/"), "0.8", "monthly")]
    entries += [(collection_url(c), "0.8", "weekly") for c in COLLECTIONS]
    entries += [(product_url(p), "0.9", "weekly") for p in PRODUCTS]
    entries += [(url(f"/{s}/"), "0.4", "monthly") for s in
                ("about", "faq", "shipping-policy", "contact", "privacy-policy", "terms")]
    body = "".join(f"""
  <url><loc>{e(u)}</loc><lastmod>{TODAY}</lastmod>
  <changefreq>{cf}</changefreq><priority>{pr}</priority></url>""" for u, pr, cf in entries)
    return f"""<?xml version="1.0" encoding="UTF-8"?>
<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">{body}
</urlset>
"""


def build_robots():
    return f"""User-agent: *
Allow: /
Disallow: /checkout/
Disallow: /thank-you/
Disallow: /track-order/
Disallow: /*?sku=

User-agent: Googlebot
Allow: /

User-agent: AdsBot-Google
Allow: /

User-agent: facebookexternalhit
Allow: /

Sitemap: {url('/sitemap.xml')}
"""


def favicon_svg():
    """The logo's noodle-bowl 'o', standalone."""
    return """<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 40 40">
<rect width="40" height="40" rx="10" fill="#ffffff"/>
<circle cx="20" cy="21" r="14" fill="#F5E63C"/>
<circle cx="20" cy="21" r="11.5" fill="#E8541F"/>
<g stroke="#F5E63C" stroke-width="1.5" fill="none" stroke-linecap="round">
  <path d="M13.5 22c1-4 4-6.5 7-6.5s6 2.5 6.5 6.5"/>
  <path d="M14.5 25c1.5-3.5 4-5 6-5s5 1.5 6 5"/>
  <path d="M16 18.5c1.5-2 4-2.5 6-1.5"/>
  <path d="M15 27.5c2-2.5 8-2.5 10.5 0"/>
</g>
<path d="M24 8.5 36 6" stroke="#E8541F" stroke-width="2.6" stroke-linecap="round"/>
</svg>
"""


# ──────────────────────────────────────────────────────────────
# main
# ──────────────────────────────────────────────────────────────
def main():
    if DIST.exists():
        shutil.rmtree(DIST)
    DIST.mkdir(parents=True)
    shutil.copytree(ROOT / "assets", DIST / "assets", dirs_exist_ok=True)

    for p in PRODUCTS:
        write(f"assets/svg/pack-{p['slug']}.svg", build_pack_svg(p))
        write(f"assets/svg/pack-{p['slug']}-back.svg", build_pack_back_svg(p))
    write("assets/svg/favicon.svg", favicon_svg())
    write("assets/js/catalog.js", build_catalog_js())

    pages = 0
    for path, fn in [
        ("index.html", page_home),
        ("shop/index.html", page_shop),
        ("millet-noodles-for-kids/index.html", page_kids),
        ("millet-health-benefits/index.html", page_health),
        ("checkout/index.html", page_checkout),
        ("thank-you/index.html", page_thank_you),
        ("faq/index.html", page_faq),
        ("shipping-policy/index.html", page_shipping),
        ("privacy-policy/index.html", page_privacy),
        ("terms/index.html", page_terms),
        ("about/index.html", page_about),
        ("contact/index.html", page_contact),
        ("track-order/index.html", page_track),
        ("404.html", page_404),
    ]:
        write(path, fn())
        pages += 1

    for c in COLLECTIONS:
        write(f"collections/{c['slug']}/index.html", page_collection(c)); pages += 1
    for p in PRODUCTS:
        write(f"p/{p['slug']}/index.html", page_product(p)); pages += 1

    write("feeds/google-merchant.xml", build_google_feed())
    meta_rows = build_meta_feed()
    write("sitemap.xml", build_sitemap())
    write("robots.txt", build_robots())

    variants = sum(len(p["variants"]) for p in PRODUCTS)
    missing = sorted(set(MISSING_IMAGES))
    if missing:
        write("feeds/_image-checklist.txt",
              "Product photos required before submitting feeds to Google Merchant Center or\n"
              "Meta Commerce Manager. Both platforms reject SVG — supply 1200x1200 JPG or PNG,\n"
              "plain background, product filling ~80% of the frame, no overlaid text.\n\n"
              "Place these in assets/img/products/ and re-run build.py:\n\n"
              + "\n".join(m.replace("/assets/img/products/", "  ") for m in missing) + "\n")

    print(f"✓ {pages} pages")
    print(f"✓ {len(PRODUCTS)} products / {variants} SKUs / {len(COLLECTIONS)} shapes / {len(MILLETS)} millets")
    print(f"✓ {len(GF_PRODUCTS)} gluten-free products, {len(KID_PRODUCTS)} kid-friendly")
    print(f"✓ feeds: google-merchant.xml ({variants} items), meta-catalog.csv ({meta_rows} rows)")
    print(f"✓ sitemap.xml, robots.txt, {len(PRODUCTS)} pack SVGs")
    print(f"→ output: {DIST}")

    if missing:
        print(f"\n⚠  {len(missing)} product photos missing — feed image_link URLs 404 today.")
        print("   Checklist: dist/feeds/_image-checklist.txt")
    placeholders = [k for k, v in TRK.items() if isinstance(v, str) and "REPLACE_ME" in v]
    if placeholders:
        print(f"⚠  tracking IDs still placeholders: {', '.join(placeholders)}")

    if "--serve" in sys.argv:
        import http.server, socketserver, functools
        handler = functools.partial(http.server.SimpleHTTPRequestHandler, directory=str(DIST))
        with socketserver.TCPServer(("", 8000), handler) as httpd:
            print("\nServing dist/ at http://localhost:8000  (Ctrl-C to stop)")
            httpd.serve_forever()


if __name__ == "__main__":
    main()
