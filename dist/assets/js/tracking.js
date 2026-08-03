/* ═══════════════════════════════════════════════════════════
   Eatto — measurement layer
   GA4  +  Google Ads (conversions & dynamic remarketing)  +  Meta Pixel

   Design notes
   ─────────────
   • Google Consent Mode v2 defaults to denied (set inline in <head> before
     this file loads), so Google tags load immediately but write no cookies
     until the visitor accepts. That preserves conversion modelling.
   • Meta Pixel does NOT load until consent is granted, because it has no
     equivalent cookieless mode.
   • Every commerce event fires GA4 + Google Ads + Meta in one call, with a
     shared eventID so a future Meta Conversions API server event can be
     deduplicated against the browser event.
   • Click IDs (gclid / gbraid / wbraid / fbclid) and UTMs are captured on
     first touch and attached to the order for offline attribution.
   ═══════════════════════════════════════════════════════════ */
(() => {
  'use strict';

  const CFG = window.EATTO_TRACKING || {};
  const CUR = CFG.currency || 'INR';
  const DEBUG = !!CFG.debug;
  const isPlaceholder = v => !v || /REPLACE_ME/.test(v);

  const HAS_GA4 = !isPlaceholder(CFG.ga4);
  const HAS_ADS = !isPlaceholder(CFG.ads);
  const HAS_PIXEL = !isPlaceholder(CFG.pixel);
  const HAS_GTM = !isPlaceholder(CFG.gtm);

  const log = (...a) => DEBUG && console.info('%c[eatto:track]', 'color:#ff7a2f', ...a);

  /* ── consent ─────────────────────────────────────────── */
  const CONSENT_KEY = 'eatto.consent';
  const readConsent = () => { try { return localStorage.getItem(CONSENT_KEY); } catch { return null; } };
  const storeConsent = v => { try { localStorage.setItem(CONSENT_KEY, v); } catch {} };

  let consent = readConsent();                 // 'granted' | 'denied' | null
  let pixelReady = false;
  const queue = [];                            // events held until consent resolves

  /* ── attribution capture (first touch wins) ──────────── */
  const ATTR_KEY = 'eatto.attribution';
  function captureAttribution() {
    let stored = {};
    try { stored = JSON.parse(localStorage.getItem(ATTR_KEY)) || {}; } catch {}
    const q = new URLSearchParams(location.search);
    const keys = ['gclid', 'gbraid', 'wbraid', 'fbclid', 'msclkid',
                  'utm_source', 'utm_medium', 'utm_campaign', 'utm_term', 'utm_content'];
    let touched = false;
    keys.forEach(k => {
      const v = q.get(k);
      if (v && !stored[k]) { stored[k] = v; touched = true; }
    });
    if (!stored.landing_page) { stored.landing_page = location.pathname; touched = true; }
    if (!stored.referrer) { stored.referrer = document.referrer || '(direct)'; touched = true; }
    if (!stored.first_seen) { stored.first_seen = new Date().toISOString(); touched = true; }
    if (touched) { try { localStorage.setItem(ATTR_KEY, JSON.stringify(stored)); } catch {} }
    return stored;
  }
  const attribution = captureAttribution();

  /* ── loaders ─────────────────────────────────────────── */
  function loadScript(src, attrs = {}) {
    const s = document.createElement('script');
    s.async = true; s.src = src;
    Object.entries(attrs).forEach(([k, v]) => s.setAttribute(k, v));
    document.head.appendChild(s);
    return s;
  }

  function bootGoogle() {
    if (!HAS_GA4 && !HAS_ADS && !HAS_GTM) { log('no Google IDs configured — Google tags skipped'); return; }
    window.dataLayer = window.dataLayer || [];
    window.gtag = window.gtag || function () { window.dataLayer.push(arguments); };

    if (HAS_GTM) {
      loadScript(`https://www.googletagmanager.com/gtm.js?id=${CFG.gtm}`);
      window.dataLayer.push({ 'gtm.start': Date.now(), event: 'gtm.js' });
    }

    const primary = HAS_GA4 ? CFG.ga4 : CFG.ads;
    loadScript(`https://www.googletagmanager.com/gtag/js?id=${primary}`);
    gtag('js', new Date());

    if (HAS_GA4) {
      gtag('config', CFG.ga4, { send_page_view: true, currency: CUR });
    }
    if (HAS_ADS) {
      gtag('config', CFG.ads, {
        allow_enhanced_conversions: !!CFG.enhancedConversions,
        send_page_view: false,
      });
    }
    log('google tags loaded', { ga4: CFG.ga4, ads: CFG.ads });
  }

  function bootPixel() {
    if (!HAS_PIXEL || pixelReady) return;
    /* Meta Pixel base code */
    !function (f, b, e, v, n, t, s) {
      if (f.fbq) return; n = f.fbq = function () {
        n.callMethod ? n.callMethod.apply(n, arguments) : n.queue.push(arguments);
      };
      if (!f._fbq) f._fbq = n; n.push = n; n.loaded = !0; n.version = '2.0'; n.queue = [];
      t = b.createElement(e); t.async = !0; t.src = v;
      s = b.getElementsByTagName(e)[0]; s.parentNode.insertBefore(t, s);
    }(window, document, 'script', 'https://connect.facebook.net/en_US/fbevents.js');

    const am = advancedMatching();
    Object.keys(am).length ? fbq('init', CFG.pixel, am) : fbq('init', CFG.pixel);
    fbq('track', 'PageView');
    pixelReady = true;
    log('meta pixel loaded', CFG.pixel, am);
  }

  /* Advanced matching from a stored customer record, if we have one. */
  function advancedMatching() {
    let c = {};
    try { c = JSON.parse(localStorage.getItem('eatto.customer')) || {}; } catch {}
    const out = {};
    if (c.email) out.em = String(c.email).trim().toLowerCase();
    if (c.phone) out.ph = '91' + String(c.phone).replace(/\D/g, '').slice(-10);
    if (c.firstName) out.fn = String(c.firstName).trim().toLowerCase();
    if (c.lastName) out.ln = String(c.lastName).trim().toLowerCase();
    if (c.city) out.ct = String(c.city).trim().toLowerCase().replace(/\s/g, '');
    if (c.pincode) out.zp = String(c.pincode).trim();
    if (Object.keys(out).length) out.country = 'in';
    return out;
  }

  function grantConsent() {
    consent = 'granted'; storeConsent('granted');
    if (window.gtag) {
      gtag('consent', 'update', {
        ad_storage: 'granted', ad_user_data: 'granted',
        ad_personalization: 'granted', analytics_storage: 'granted',
      });
    }
    bootPixel();
    flush();
    log('consent granted');
  }

  function denyConsent() {
    consent = 'denied'; storeConsent('denied');
    queue.length = 0;
    log('consent denied — pixel will not load');
  }

  function flush() {
    while (queue.length) { const fn = queue.shift(); try { fn(); } catch (err) { log('queued event failed', err); } }
  }

  /* Meta events queue until consent; Google events go through consent mode. */
  function metaTrack(name, params, eventID) {
    const send = () => { if (pixelReady) fbq('track', name, params, { eventID }); };
    if (consent === 'granted') send();
    else if (consent === null) queue.push(send);
  }

  /* ── helpers ─────────────────────────────────────────── */
  let eventSeq = 0;
  const eventId = name =>
    `${name}.${Date.now().toString(36)}.${(eventSeq++).toString(36)}.${Math.random().toString(36).slice(2, 8)}`;

  const ga4Items = items => items.map((i, idx) => ({
    item_id: i.item_id, item_name: i.item_name, item_brand: i.item_brand || 'Eatto',
    item_category: i.item_category, item_variant: i.item_variant,
    price: Number(i.price) || 0, quantity: i.quantity || 1, index: idx,
  }));

  const adsItems = items => items.map(i => ({
    id: i.item_id, google_business_vertical: 'retail',
    price: Number(i.price) || 0, quantity: i.quantity || 1,
  }));

  const contentIds = items => items.map(i => i.item_id);

  const sumValue = items =>
    items.reduce((s, i) => s + (Number(i.price) || 0) * (i.quantity || 1), 0);

  function dl(event, ecommerce) {
    window.dataLayer = window.dataLayer || [];
    window.dataLayer.push({ ecommerce: null });
    window.dataLayer.push({ event, ecommerce });
    log(event, ecommerce);
  }

  function adsRemarketing(pagetype, items, value) {
    if (!HAS_ADS || !window.gtag) return;
    gtag('event', 'page_view', {
      send_to: CFG.ads,
      ecomm_pagetype: pagetype,
      ecomm_prodid: contentIds(items),
      ecomm_totalvalue: value,
      value, currency: CUR,
      items: adsItems(items),
    });
  }

  function adsConversion(labelKey, params) {
    if (!HAS_ADS || !window.gtag) return;
    const label = (CFG.adsLabels || {})[labelKey];
    if (isPlaceholder(label)) { log(`ads label "${labelKey}" not configured — conversion not sent`); return; }
    gtag('event', 'conversion', { send_to: `${CFG.ads}/${label}`, currency: CUR, ...params });
  }

  /* ── public API ──────────────────────────────────────── */
  const track = {
    attribution: () => ({ ...attribution }),
    consentState: () => consent,

    pageView(pagetype, items = [], value = 0) {
      adsRemarketing(pagetype, items, value);
    },

    viewItemList(items, listName) {
      if (!items.length) return;
      dl('view_item_list', { item_list_name: listName, items: ga4Items(items) });
      adsRemarketing(listName === 'search' ? 'searchresults' : 'category', items, 0);
    },

    viewItem(item) {
      const value = Number(item.price) || 0;
      dl('view_item', { currency: CUR, value, items: ga4Items([item]) });
      adsRemarketing('product', [item], value);
      metaTrack('ViewContent', {
        content_ids: [item.item_id], content_type: 'product',
        content_name: item.item_name, content_category: item.item_category,
        value, currency: CUR,
      }, eventId('ViewContent'));
    },

    selectItem(item, listName) {
      dl('select_item', { item_list_name: listName, items: ga4Items([item]) });
    },

    addToCart(item, quantity = 1) {
      const items = [{ ...item, quantity }];
      const value = sumValue(items);
      dl('add_to_cart', { currency: CUR, value, items: ga4Items(items) });
      adsConversion('add_to_cart', { value, items: adsItems(items) });
      adsRemarketing('cart', items, value);
      metaTrack('AddToCart', {
        content_ids: contentIds(items), content_type: 'product',
        content_name: item.item_name, contents: [{ id: item.item_id, quantity }],
        value, currency: CUR,
      }, eventId('AddToCart'));
    },

    removeFromCart(item, quantity = 1) {
      const items = [{ ...item, quantity }];
      dl('remove_from_cart', { currency: CUR, value: sumValue(items), items: ga4Items(items) });
    },

    viewCart(items) {
      if (!items.length) return;
      const value = sumValue(items);
      dl('view_cart', { currency: CUR, value, items: ga4Items(items) });
      adsRemarketing('cart', items, value);
    },

    beginCheckout(items, coupon) {
      if (!items.length) return;
      const value = sumValue(items);
      dl('begin_checkout', { currency: CUR, value, coupon: coupon || undefined, items: ga4Items(items) });
      adsRemarketing('cart', items, value);
      metaTrack('InitiateCheckout', {
        content_ids: contentIds(items), content_type: 'product',
        contents: items.map(i => ({ id: i.item_id, quantity: i.quantity || 1 })),
        num_items: items.reduce((s, i) => s + (i.quantity || 1), 0),
        value, currency: CUR,
      }, eventId('InitiateCheckout'));
    },

    addPaymentInfo(items, paymentType, value) {
      dl('add_payment_info', { currency: CUR, value, payment_type: paymentType, items: ga4Items(items) });
      metaTrack('AddPaymentInfo', {
        content_ids: contentIds(items), content_type: 'product', value, currency: CUR,
      }, eventId('AddPaymentInfo'));
    },

    /* order: {id, value, tax, shipping, coupon, items[], customer{}} */
    purchase(order) {
      const items = order.items || [];
      const eid = eventId('Purchase');

      if (CFG.enhancedConversions && window.gtag && order.customer) {
        const c = order.customer;
        gtag('set', 'user_data', {
          email: c.email,
          phone_number: c.phone ? '+91' + String(c.phone).replace(/\D/g, '').slice(-10) : undefined,
          address: {
            first_name: c.firstName, last_name: c.lastName,
            street: c.address, city: c.city,
            postal_code: c.pincode, country: 'IN',
          },
        });
      }

      dl('purchase', {
        transaction_id: order.id, value: order.value, tax: order.tax,
        shipping: order.shipping, currency: CUR, coupon: order.coupon || undefined,
        items: ga4Items(items),
      });

      adsConversion('purchase', {
        value: order.value, transaction_id: order.id, items: adsItems(items),
      });
      adsRemarketing('purchase', items, order.value);

      metaTrack('Purchase', {
        content_ids: contentIds(items), content_type: 'product',
        contents: items.map(i => ({ id: i.item_id, quantity: i.quantity || 1, item_price: i.price })),
        num_items: items.reduce((s, i) => s + (i.quantity || 1), 0),
        value: order.value, currency: CUR, order_id: order.id,
      }, eid);

      log('purchase', order.id, order.value, 'eventID', eid, 'attribution', attribution);
      return eid;   // hand to your Conversions API call for deduplication
    },

    search(term, resultCount) {
      if (!term) return;
      dl('search', { search_term: term, result_count: resultCount });
      metaTrack('Search', { search_string: term, content_type: 'product' }, eventId('Search'));
    },

    lead(email, source) {
      dl('generate_lead', { currency: CUR, value: 0, method: source });
      adsConversion('lead', { value: 0 });
      metaTrack('Lead', { content_name: source }, eventId('Lead'));
      if (email) {
        try {
          const c = JSON.parse(localStorage.getItem('eatto.customer') || '{}');
          localStorage.setItem('eatto.customer', JSON.stringify({ ...c, email }));
        } catch {}
      }
    },

    /* Store customer details for enhanced conversions + advanced matching. */
    identify(customer) {
      try {
        const prev = JSON.parse(localStorage.getItem('eatto.customer') || '{}');
        localStorage.setItem('eatto.customer', JSON.stringify({ ...prev, ...customer }));
      } catch {}
    },
  };

  /* ── consent banner ──────────────────────────────────── */
  function initBanner() {
    const el = document.getElementById('consent');
    if (!el) return;
    if (!CFG.consentRequired) { grantConsent(); return; }
    if (consent === 'granted') { bootPixel(); return; }
    if (consent === 'denied') return;

    el.hidden = false;
    requestAnimationFrame(() => el.classList.add('is-in'));
    const close = () => { el.classList.remove('is-in'); setTimeout(() => (el.hidden = true), 350); };
    document.getElementById('consentAccept')?.addEventListener('click', () => { grantConsent(); close(); });
    document.getElementById('consentDecline')?.addEventListener('click', () => { denyConsent(); close(); });
  }

  /* ── page-level auto events ──────────────────────────── */
  function autoEvents() {
    const page = window.EATTO_PAGE || {};
    switch (page.type) {
      case 'home':
        track.pageView('home', page.items || [], 0);
        track.viewItemList(page.items || [], 'Bestsellers');
        break;
      case 'shop':
        track.viewItemList(page.items || [], 'All products');
        break;
      case 'collection':
        track.viewItemList(page.items || [], page.collection || 'Collection');
        break;
      case 'product':
        if (page.product) track.viewItem(page.product);
        break;
      case 'checkout':
        /* fired by store.js once the cart is read */
        break;
      case 'purchase':
        /* fired by store.js from the stored order */
        break;
      default:
        track.pageView('other', [], 0);
    }
  }

  bootGoogle();
  if (consent === 'granted') bootPixel();

  window.EattoTrack = track;

  if (document.readyState === 'loading') {
    document.addEventListener('DOMContentLoaded', () => { initBanner(); autoEvents(); });
  } else {
    initBanner(); autoEvents();
  }
})();
