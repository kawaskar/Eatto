# Eatto — millet noodle storefront

Static, dependency-free e-commerce front end for a wholegrain millet noodle brand. Every page
is pre-rendered HTML, so Googlebot, AdsBot and the Facebook crawler see full product content
without executing JavaScript — which is what makes Shopping ads, dynamic remarketing and
Meta catalog ads work.

**Catalogue shape:** 3 noodle types (Instant, Hakka, Belt) × 7 millets (multi, foxtail, finger/ragi,
little, barnyard, kodo, pearl/bajra) = 14 products, 42 SKUs. Every pack includes a masala sachet.

**Positioning:** health-led — millet percentage, fibre, protein, calcium and iron are surfaced on
cards, product pages, filters and ad feeds. Children are the primary wedge, with a dedicated
`/millet-noodles-for-kids/` landing page and a Junior pack (no chilli, 40% less salt).

```
python3 build.py            # build into dist/
python3 build.py --serve    # build, then serve dist/ at http://localhost:8000
```

No Node, no npm, no framework. Python 3.9+ standard library only.

---

## Layout

```
site.config.json          brand, contact, commerce rules, tracking IDs      ← edit this
data/products.json        the entire catalogue                              ← and this
build.py                  generator: pages, feeds, sitemap, pack artwork
assets/css/styles.css     light theme, built from the logo palette
assets/js/tracking.js     GA4 + Google Ads + Meta Pixel + consent mode
assets/js/store.js        cart, variants, filters, search, checkout
assets/img/products/      YOUR PRODUCT PHOTOS GO HERE (see "Images" below)
dist/                     build output — deploy this folder
```

`dist/assets/js/catalog.js` is generated from `products.json`; never edit it by hand.

## Brand & theme

Colours are taken from the logo and defined once, at the top of `assets/css/styles.css`:

| Token | Hex | Use |
| --- | --- | --- |
| `--brand` | `#E8541F` | logo orange — **decorative only**: fills, icons, borders, spice meters |
| `--brand-ink` | `#B8400E` | orange **text** on white (5.6:1) |
| `--brand-btn` | `#C2410C` | primary **button** background, white text (5.2:1) |
| `--yellow` | `#F5E63C` | logo yellow — highlighter marks, badges, accents |
| `--ink` | `#1C1917` | headings |
| `--ink-2` | `#57534E` | body copy (7.6:1) |

The split between `--brand`, `--brand-ink` and `--brand-btn` is deliberate. Raw logo orange on
white is 3.7:1 — fine for a border or an icon, **failing for text**. Never set body or button text
in `--brand` directly; use the `-ink` / `-btn` variants. Logo yellow is ~1.2:1 on white and must
only ever carry dark ink *on top of it*, never be used as text or as a meaning-bearing line.

The `.mark` class reproduces the logo's yellow outline as a highlighter behind a word — it is the
site's main emphasis device, replacing gradient text. Ink on yellow is 13.6:1.

Fonts: **Fredoka** for headings (rounded, matches the logo's lettering), **Inter** for UI and body.

### Your logo file

Drop the artwork at `assets/img/logo.png` (or `.svg`) and re-run the build — `logo_markup()` in
`build.py` picks it up automatically for the header and footer. Until then the site renders an
on-brand SVG wordmark in the same colours, so it is never logo-less. Supply a transparent PNG at
roughly 600×250 for a crisp 38px-tall header lockup.

## Adding or changing a product

Everything flows from `data/products.json`. Add an object to `products[]` and re-run the
build — you automatically get a product page, a collection listing, sitemap entries,
JSON-LD, both ad feeds, and pack artwork.

Each variant is a separate purchasable SKU with its own price, weight and stock flag.
Variants of one product share an `item_group_id` (the product slug) in both feeds, which is
what lets Google and Meta group pack sizes into a single shopping listing.

---

## Health claims — read this before editing copy

Health copy across the site is deliberately **descriptive, never therapeutic**. It states
composition (millet %, fibre, protein, calcium, iron, fat) and comparative facts, and never says
or implies that the product treats, prevents, manages or cures anything.

Two reasons, both expensive to get wrong:

1. **FSSAI** advertising rules prohibit disease claims on packaged food in India.
2. **Google Ads and Meta** restrict or ban ad accounts that make health claims on food. A single
   "helps control diabetes" on a landing page can take down a whole campaign.

The phrasing to keep: *"lower glycaemic index than refined wheat"*, *"8.9 g dietary fibre per
serving"*, *"among the richest plant sources of calcium"*. The phrasing to never introduce:
*"good for diabetics"*, *"aids weight loss"*, *"boosts immunity"*.

`site.config.json → disclaimer` renders on every product page, the kids page, the health page
and in the footer. Leave it in place.

## Returns

`commerce.returnsAccepted: false`. Food packs are **not returnable** — this is stated on
`/shipping-policy/`, in the terms, in the cart drawer, at checkout, and emitted as
`MerchantReturnNotPermitted` in every product offer's structured data.

Damaged, wrong or missing items are still replaced free within `commerce.damageClaimHours`.
That is a fulfilment guarantee rather than a return, and you want it: Merchant Center requires a
stated policy (a no-returns policy is valid), and Indian consumer law expects remedy for goods
that arrive defective. Flipping `returnsAccepted` back to `true` would require re-adding a
`merchantReturnDays` value in `return_policy_schema()`.

## UX decisions (and the research behind them)

The UI is deliberately minimal — one accent colour, one highlight colour, hairline borders,
an 8px spacing scale, shadows only on overlays. Structure carries the hierarchy, not decoration.

| Decision | Why |
| --- | --- |
| Search is a **persistent field** in the header, not an icon | Icon-only search is a well-documented conversion leak; the field also degrades to a plain `GET /shop/?q=` with JS off |
| **Price per 100 g** on every card, PDP and pack-size option | Baymard: 67% of sites omit unit price, which is exactly what buyers need to compare pack sizes |
| **Applied filters stay visible** as removable chips above results | Baymard: only 20% of sites do this; without it users lose track of what's filtered |
| **Max 4 products per row** desktop, 2 on mobile | Baymard: >4 per row causes cognitive overload |
| **Add to cart always visible** on cards (never hover-only) | Hover actions are invisible on touch and to keyboard users |
| **Sticky add-to-cart bar** on the product page | Keeps price + CTA reachable through long product content |
| Product gallery has a **real second view** (nutrition panel) | A duplicate shot adds nothing; the numbers are what this category is bought on |
| Delivery, dispatch and damage terms sit **next to the CTA** | Unexpected cost/timing at checkout is the top cart-abandonment cause |
| Checkout: single column, numbered steps, **inline error text** per field | A red border alone doesn't say what's wrong, and fails screen readers |
| `role="status"` live region on result counts, `aria-pressed` on toggles | Filter changes are announced instead of happening silently |

Sources: [Baymard — Product List & Filtering UX](https://baymard.com/research/ecommerce-product-lists),
[Baymard — Product Page UX Best Practices 2026](https://baymard.com/blog/current-state-ecommerce-product-page-ux),
[Baymard — Ecommerce Filter UI](https://baymard.com/learn/ecommerce-filter-ui).

## SEO

| Feature | Where |
| --- | --- |
| One indexable URL per product | `/p/<slug>/` |
| Collection landing pages with unique long-form copy | `/collections/<slug>/` |
| Kids landing page (ad destination + informational query capture) | `/millet-noodles-for-kids/` |
| Millet nutrition explainer with comparison table | `/millet-health-benefits/` |
| Canonical, robots, OG, Twitter cards | every page |
| `Product` schema — offers, price, availability, GTIN slot, shipping, return policy | product pages |
| `AggregateRating`, `NutritionInformation`, `additionalProperty` | product pages |
| `FAQPage` schema, visibly rendered | product, collection, FAQ pages |
| `BreadcrumbList` | every page except home |
| `Organization` + `WebSite` with `SearchAction` | home |
| `ItemList` | home, shop, collections |
| `sitemap.xml`, `robots.txt` | generated |
| Titles ≤65 chars, descriptions ≤160 chars | enforced at build |
| Checkout / thank-you / track-order noindexed | generated |

The build fails loudly rather than silently shipping a broken feed: missing product photos
and unreplaced tracking IDs are both reported on every run.

## Google Ads

`assets/js/tracking.js` wires up:

- **Consent Mode v2** — `ad_storage`, `ad_user_data`, `ad_personalization`, `analytics_storage`
  default to `denied` in the `<head>` before any tag loads. Google tags still load, so
  conversion modelling works; cookies are only written after the visitor accepts.
- **GA4 ecommerce** — `view_item_list`, `view_item`, `select_item`, `add_to_cart`,
  `remove_from_cart`, `view_cart`, `begin_checkout`, `add_payment_info`, `purchase`, `search`,
  `generate_lead`, pushed to `dataLayer` in the standard GA4 shape.
- **Dynamic remarketing** — every page sends `ecomm_prodid`, `ecomm_pagetype`,
  `ecomm_totalvalue` plus `items[]` with `google_business_vertical: 'retail'`. The product
  IDs match the feed IDs exactly, which is the usual reason remarketing audiences come back
  empty.
- **Conversion tracking** — purchase, add-to-cart and lead conversions with `transaction_id`
  for deduplication.
- **Enhanced conversions** — hashed-at-tag customer data set from the checkout form before
  the purchase event fires.

### Merchant Center

`dist/feeds/google-merchant.xml` — RSS 2.0 with the `g:` namespace, one item per SKU.
Submit at Merchant Center → Products → Feeds → scheduled fetch of
`https://yourdomain/feeds/google-merchant.xml`.

Merchant Center also requires policy pages, all of which are generated and linked in the
footer: shipping policy (including the no-returns statement), privacy policy, terms of sale, and
a contact page with a real address and phone number.

Feed segmentation is set up for campaign structure out of the box:
`custom_label_0` = noodle type, `custom_label_1` = millet, `custom_label_2` = gluten-free status,
`custom_label_3` = `kids` or heat level, `custom_label_4` = pack size. Millet content and fibre
per serving also ship as `g:product_detail` attributes.

**GTINs**: the feed currently sends `<g:identifier_exists>no</g:identifier_exists>`. Once you
have real barcodes, add a `gtin` to each variant, emit it in `build_google_feed()`, and flip
`feed.identifierExists` to `true` — products with valid GTINs get materially better Shopping
placement.

## Meta Ads

- **Pixel** loads only after consent is granted (it has no cookieless mode).
- **Standard events** — `ViewContent`, `AddToCart`, `InitiateCheckout`, `AddPaymentInfo`,
  `Purchase`, `Search`, `Lead`, each with `content_ids` matching the catalog feed and a
  `content_type` of `product`.
- **Advanced matching** from the checkout form (email, phone, name, city, pincode).
- **Deduplication** — every event carries an `eventID`. `EattoTrack.purchase()` returns it;
  send the same ID from your server's Conversions API call and Meta will not double-count.
- **Catalog feed** — `dist/feeds/meta-catalog.csv`, upload in Commerce Manager → Catalog →
  Data sources → Scheduled feed.
- **`og:type=product`** with `product:price:amount`, `product:retailer_item_id` and
  `product:item_group_id` on every product page, so link shares and Advantage+ catalog ads
  resolve to the right SKU.

---

## Before going live

1. **`site.config.json` → `tracking`** — replace every `REPLACE_ME`. Any ID left as a
   placeholder is skipped rather than sent, so a half-configured site never fires garbage.
2. **`site.config.json` → `domain`** — set your real domain. Canonicals, feeds, sitemap and
   OG tags are all built from it.
3. **Product photos** — see below. Both ad platforms reject SVG.
4. **Checkout is a front end only.** `store.js` validates the form, stores the order in
   `localStorage` and redirects to `/thank-you/`. Wire the marked handoff point in
   `initCheckout()` to your payment gateway and order service before taking real money.
5. **Ratings and review counts in `products.json` are placeholder values.** Google's policy
   requires `aggregateRating` to reflect genuine reviews — replace them with real data or
   remove the block from `product_schema()` in `build.py`.
6. **Nutrition figures are illustrative.** Every value in `products.json` — energy, protein,
   fibre, calcium, iron, sodium — must be replaced with your own batch lab report figures before
   launch. These numbers appear on product pages, in filters, in structured data and in ad feeds,
   and printing wrong ones on food is an FSSAI matter, not a typo.
7. **Millet percentages must match what you actually mill.** They are printed on the pack art,
   stated on every product page, and shipped as a `g:product_detail` attribute in the Google feed.
8. **FSSAI licence, GSTIN and CIN** in `build.py`'s footer and contact page are placeholders.

### Images

Feeds and OG tags point at `/assets/img/products/<slug>-1.jpg` and `-2.jpg`. Drop your
photography in `assets/img/products/` using exactly those names and re-run the build; the
build prints a checklist of what is still missing to `dist/feeds/_image-checklist.txt`.

Requirements: 1200×1200 minimum, JPG or PNG, plain background, product filling roughly 80%
of the frame, no promotional text or watermarks overlaid — Merchant Center rejects those.

The animated SVG pack illustrations generated into `dist/assets/svg/` are for on-site display
only. They keep the store looking finished with zero image assets, but neither ad platform
accepts them.

## Deploying

`dist/` is a plain static folder — Netlify, Vercel, Cloudflare Pages, S3 + CloudFront, or
nginx all work as-is. URLs are directory-style (`/p/slug/index.html`), so clean URLs need no
rewrite rules. Point 404s at `/404.html`.
