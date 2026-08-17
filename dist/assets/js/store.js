/* ═══════════════════════════════════════════════════════════
   Eatto — storefront behaviour
   Cart · variants · filters · search · checkout · animations
   Commerce events are delegated to window.EattoTrack (tracking.js).
   ═══════════════════════════════════════════════════════════ */
(() => {
  'use strict';

  const $  = (s, r = document) => r.querySelector(s);
  const $$ = (s, r = document) => [...r.querySelectorAll(s)];
  const CAT = window.EATTO_CATALOG || [];
  const COM = window.EATTO_COMMERCE || { freeShippingOver: 499, shippingFlat: 49, codFee: 25, coupons: {}, symbol: '₹' };
  const SYM = COM.symbol || '₹';
  const T = () => window.EattoTrack || null;
  const reduced = matchMedia('(prefers-reduced-motion: reduce)').matches;

  const money = n => SYM + Math.round(n).toLocaleString('en-IN');
  const esc = s => String(s).replace(/[&<>"']/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
  const clamp = (n, a, b) => Math.min(b, Math.max(a, n));

  /* ── catalogue lookups ───────────────────────────────── */
  const bySlug = slug => CAT.find(p => p.slug === slug);
  function bySku(sku) {
    for (const p of CAT) {
      const v = p.variants.find(x => x.sku === sku);
      if (v) return { product: p, variant: v };
    }
    return null;
  }
  const defaultVariant = p => p.variants.find(v => v.default) || p.variants[0];

  /* ── cart state ──────────────────────────────────────── */
  const CART_KEY = 'eatto.cart';
  const readCart = () => { try { return JSON.parse(localStorage.getItem(CART_KEY)) || []; } catch { return []; } };
  const writeCart = c => { try { localStorage.setItem(CART_KEY, JSON.stringify(c)); } catch {} };

  let cart = readCart().filter(l => bySku(l.sku));   // drop lines whose SKU no longer exists
  let coupon = (() => { try { return localStorage.getItem('eatto.coupon') || null; } catch { return null; } })();

  const cartCount = () => cart.reduce((s, l) => s + l.qty, 0);
  const subtotal = () => cart.reduce((s, l) => s + l.price * l.qty, 0);
  const discount = () => (coupon && COM.coupons[coupon] ? subtotal() * COM.coupons[coupon] : 0);
  const shipping = () => (subtotal() === 0 || subtotal() - discount() >= COM.freeShippingOver ? 0 : COM.shippingFlat);
  const grandTotal = () => subtotal() - discount() + shipping();

  const trackItem = l => ({
    item_id: l.sku, item_name: l.name, item_brand: 'Eatto',
    item_category: l.category, item_variant: l.variant,
    price: l.price, quantity: l.qty,
  });
  const trackItems = () => cart.map(trackItem);

  /* ── toasts ──────────────────────────────────────────── */
  function toast(msg, kind = 'ok') {
    const host = $('#toasts');
    if (!host) return;
    const el = document.createElement('div');
    el.className = `toast toast--${kind}`;
    el.innerHTML = `<span class="toast__i">${kind === 'ok' ? '✓' : '!'}</span><span>${esc(msg)}</span>`;
    host.appendChild(el);
    setTimeout(() => {
      el.classList.add('is-out');
      el.addEventListener('animationend', () => el.remove(), { once: true });
    }, 2600);
  }

  /* ── cart mutations ──────────────────────────────────── */
  function addToCart(sku, qty = 1, originEl) {
    const hit = bySku(sku);
    if (!hit) return;
    const { product: p, variant: v } = hit;
    if (!v.stock) return toast('That pack is sold out', 'err');

    const line = cart.find(l => l.sku === sku);
    if (line) line.qty += qty;
    else cart.push({
      sku, slug: p.slug, name: p.name, variant: v.label, weight: v.weight,
      price: v.price, mrp: v.mrp, qty, img: p.img, category: p.collectionName,
      url: p.url,
    });

    writeCart(cart);
    renderCart();
    syncAddButtons();
    T()?.addToCart({
      item_id: sku, item_name: p.name, item_category: p.collectionName,
      item_variant: v.label, price: v.price,
    }, qty);

    if (originEl) flyToCart(originEl);
    bumpCart();
    toast(`${p.name} added to cart`);
  }

  function setQty(sku, qty) {
    const line = cart.find(l => l.sku === sku);
    if (!line) return;
    if (qty <= 0) return removeLine(sku);
    const delta = qty - line.qty;
    line.qty = qty;
    writeCart(cart);
    renderCart();
    if (delta > 0) T()?.addToCart(trackItem(line), delta);
    else T()?.removeFromCart(trackItem(line), -delta);
  }

  function removeLine(sku) {
    const line = cart.find(l => l.sku === sku);
    if (!line) return;
    T()?.removeFromCart(trackItem(line), line.qty);
    const row = $(`[data-row="${CSS.escape(sku)}"]`);
    const commit = () => {
      cart = cart.filter(l => l.sku !== sku);
      writeCart(cart);
      renderCart();
      syncAddButtons();
    };
    if (row && !reduced) {
      row.classList.add('is-leaving');
      row.addEventListener('animationend', commit, { once: true });
    } else commit();
  }

  function applyCoupon(code, inputEl) {
    const c = String(code || '').trim().toUpperCase();
    if (!c) return toast('Enter a coupon code', 'err');
    if (!COM.coupons[c]) {
      inputEl?.classList.remove('ok');
      return toast('That code is not valid', 'err');
    }
    coupon = c;
    try { localStorage.setItem('eatto.coupon', c); } catch {}
    inputEl?.classList.add('ok');
    renderCart();
    renderCheckoutSummary();
    toast(`${c} applied — ${Math.round(COM.coupons[c] * 100)}% off`);
  }

  /* ── cart rendering ──────────────────────────────────── */
  function renderCart() {
    const count = cartCount(), sub = subtotal(), disc = discount(), ship = shipping();

    const badge = $('#cartBadge');
    if (badge) { badge.textContent = count; badge.hidden = count === 0; }
    const dc = $('#drawerCount'); if (dc) dc.textContent = count;
    $('#cartDrawer')?.classList.toggle('is-empty', count === 0);

    const free = $('#freeShip');
    if (free) {
      const left = Math.max(0, COM.freeShippingOver - (sub - disc));
      const pct = clamp(((sub - disc) / COM.freeShippingOver) * 100, 0, 100);
      free.innerHTML = (left > 0
        ? `Add <b>${money(left)}</b> more for free shipping`
        : `🎉 <b>Free shipping</b> unlocked`) + `<div class="freebar"><i></i></div>`;
      requestAnimationFrame(() => { const i = $('#freeShip i'); if (i) i.style.width = pct + '%'; });
    }

    const body = $('#cartItems');
    if (body) {
      body.innerHTML = cart.map(l => `
        <div class="citem" data-row="${esc(l.sku)}">
          <a class="citem__art" href="${esc(l.url)}"><img src="${esc(l.img)}" alt="" width="200" height="250" loading="lazy"></a>
          <div>
            <a class="citem__name" href="${esc(l.url)}">${esc(l.name)}</a>
            <div class="citem__sub">${esc(l.variant)} · ${esc(l.weight)}</div>
            <div class="citem__price">${money(l.price * l.qty)}</div>
          </div>
          <div class="citem__side">
            <div class="qty-inline">
              <button data-dec="${esc(l.sku)}" aria-label="Decrease quantity">−</button>
              <b>${l.qty}</b>
              <button data-inc="${esc(l.sku)}" aria-label="Increase quantity">+</button>
            </div>
            <button class="citem__del" data-del="${esc(l.sku)}">Remove</button>
          </div>
        </div>`).join('');
    }

    const set = (id, val) => { const el = $(id); if (el) el.textContent = val; };
    set('#sumSubtotal', money(sub));
    set('#sumDelivery', ship ? money(ship) : 'FREE');
    set('#sumDiscount', '−' + money(disc));
    set('#sumTotal', money(grandTotal()));
    const dr = $('#discountRow'); if (dr) dr.hidden = disc <= 0;

    renderCheckoutSummary();
  }

  function syncAddButtons() {
    $$('[data-add]').forEach(btn => {
      const line = cart.find(l => l.sku === btn.dataset.add);
      btn.classList.toggle('is-in-cart', !!line);
      const label = btn.querySelector('.addbtn__label');
      if (label) label.textContent = line ? `In cart, ${line.qty}` : 'Add to cart';
      if (btn.classList.contains('addbtn')) {
        const name = btn.closest('.card')?.dataset.name || 'product';
        btn.setAttribute('aria-label', line ? `${name} in cart, quantity ${line.qty}. Add another` : `Add ${name} to cart`);
      }
    });
  }

  /* ── animations ──────────────────────────────────────── */
  function bumpCart() {
    const badge = $('#cartBadge'), btn = $('#cartToggle');
    if (!badge || !btn) return;
    badge.classList.remove('pop'); btn.classList.remove('shake');
    void badge.offsetWidth;
    badge.classList.add('pop'); btn.classList.add('shake');
  }

  function flyToCart(el) {
    if (reduced) return;
    const target = $('#cartToggle');
    if (!target) return;
    const from = el.getBoundingClientRect(), to = target.getBoundingClientRect();
    const dot = document.createElement('div');
    dot.className = 'fly';
    dot.style.left = from.left + from.width / 2 - 11 + 'px';
    dot.style.top = from.top + from.height / 2 - 11 + 'px';
    document.body.appendChild(dot);
    const dx = to.left + to.width / 2 - (from.left + from.width / 2);
    const dy = to.top + to.height / 2 - (from.top + from.height / 2);
    dot.animate([
      { transform: 'translate(0,0) scale(1)', opacity: 1 },
      { transform: `translate(${dx * .5}px, ${dy * .5 - 90}px) scale(1.5)`, opacity: 1, offset: .55 },
      { transform: `translate(${dx}px, ${dy}px) scale(.25)`, opacity: .2 },
    ], { duration: 760, easing: 'cubic-bezier(.5,.05,.6,1)' }).onfinish = () => dot.remove();
  }

  function ripple(btn, ev) {
    if (reduced) return;
    const r = btn.getBoundingClientRect();
    const d = Math.max(r.width, r.height);
    const s = document.createElement('span');
    s.className = 'ripple';
    s.style.cssText = `width:${d}px;height:${d}px;left:${ev.clientX - r.left - d / 2}px;top:${ev.clientY - r.top - d / 2}px`;
    btn.appendChild(s);
    s.addEventListener('animationend', () => s.remove(), { once: true });
  }

  const revealIO = new IntersectionObserver(entries => {
    entries.forEach((e, i) => {
      if (!e.isIntersecting) return;
      e.target.style.setProperty('--d', Math.min(i * 60, 360) + 'ms');
      e.target.classList.add('is-in');
      revealIO.unobserve(e.target);
    });
  }, { threshold: .1, rootMargin: '0px 0px -50px' });

  /* ── drawer / overlay ────────────────────────────────── */
  const layers = new Set();
  const lock = () => document.body.classList.toggle('is-locked', layers.size > 0);

  function openDrawer() {
    const d = $('#cartDrawer'); if (!d) return;
    d.classList.add('is-open'); d.setAttribute('aria-hidden', 'false');
    $('#overlay')?.classList.add('is-open');
    layers.add('cart'); lock();
    T()?.viewCart(trackItems());
  }
  function closeDrawer() {
    const d = $('#cartDrawer'); if (!d) return;
    d.classList.remove('is-open'); d.setAttribute('aria-hidden', 'true');
    $('#overlay')?.classList.remove('is-open');
    layers.delete('cart'); lock();
  }

  /* ── header / chrome ─────────────────────────────────── */
  function initChrome() {
    const header = $('#header'), toTop = $('#toTop');
    const onScroll = () => {
      header?.classList.toggle('is-stuck', scrollY > 24);
      toTop?.classList.toggle('is-on', scrollY > 700);
    };
    addEventListener('scroll', onScroll, { passive: true });
    onScroll();
    toTop?.addEventListener('click', () => scrollTo({ top: 0, behavior: 'smooth' }));

    const burger = $('#burger'), nav = $('#nav');
    burger?.addEventListener('click', () => {
      const open = burger.classList.toggle('is-open');
      nav?.classList.toggle('is-open', open);
      burger.setAttribute('aria-expanded', String(open));
    });

    $('#cartToggle')?.addEventListener('click', openDrawer);
    $('#cartClose')?.addEventListener('click', closeDrawer);
    $('#overlay')?.addEventListener('click', closeDrawer);

    const track = $('#marqueeTrack');
    if (track) {
      const items = ['70–100% wholegrain millet', 'No maida', 'No palm oil', 'No added MSG',
                     'Masala sachet in every pack', 'Instant · Hakka · Belt',
                     'Junior pack: zero chilli', 'Free shipping over ' + SYM + COM.freeShippingOver];
      const strip = items.map(t => `<span class="marquee__item"><b>✦</b> ${t}</span>`).join('');
      track.innerHTML = strip + strip;
    }

    $$('[data-reveal]').forEach(el => revealIO.observe(el));
    initCarousels();
  }

  /* ── horizontal product rails ────────────────────────── */
  function initCarousels() {
    $$('[data-carousel]').forEach(root => {
      const track = $('.carousel__track', root);
      const navs = $$('.carousel__nav', root);
      if (!track) return;

      const step = () => {
        const card = $('.card', track);
        return card ? card.getBoundingClientRect().width + 24 : track.clientWidth * .8;
      };
      const sync = () => {
        const max = track.scrollWidth - track.clientWidth - 2;
        navs.forEach(n => {
          const back = +n.dataset.dir < 0;
          n.disabled = back ? track.scrollLeft <= 2 : track.scrollLeft >= max;
        });
      };
      navs.forEach(n => n.addEventListener('click', () => {
        track.scrollBy({ left: +n.dataset.dir * step() * 2, behavior: reduced ? 'auto' : 'smooth' });
      }));
      track.addEventListener('scroll', sync, { passive: true });
      addEventListener('resize', sync);
      sync();
    });
  }

  /* ── product grid interactions ───────────────────────── */
  function initGrid() {
    const gridEl = $('#productGrid');

    document.addEventListener('click', ev => {
      const add = ev.target.closest('[data-add]');
      if (add && !add.classList.contains('is-out')) {
        ev.preventDefault();
        ripple(add, ev);
        addToCart(add.dataset.add, 1, add);
        return;
      }
      const inc = ev.target.closest('[data-inc]');
      if (inc) { const l = cart.find(x => x.sku === inc.dataset.inc); setQty(inc.dataset.inc, (l?.qty || 0) + 1); return; }
      const dec = ev.target.closest('[data-dec]');
      if (dec) { const l = cart.find(x => x.sku === dec.dataset.dec); setQty(dec.dataset.dec, (l?.qty || 1) - 1); return; }
      const del = ev.target.closest('[data-del]');
      if (del) { removeLine(del.dataset.del); return; }
    });

    if (!gridEl) return;

    /* pointer glow */
    gridEl.addEventListener('pointermove', ev => {
      const card = ev.target.closest('.card');
      if (!card) return;
      const r = card.getBoundingClientRect();
      card.style.setProperty('--mx', ev.clientX - r.left + 'px');
      card.style.setProperty('--my', ev.clientY - r.top + 'px');
    });

    /* select_item for list attribution */
    gridEl.addEventListener('click', ev => {
      const link = ev.target.closest('.card a[href^="/p/"]');
      if (!link) return;
      const card = link.closest('.card');
      const p = bySlug(card?.dataset.slug);
      if (!p) return;
      const v = defaultVariant(p);
      T()?.selectItem({
        item_id: v.sku, item_name: p.name, item_category: p.collectionName, price: v.price,
      }, document.title);
    });
  }

  /* ── shop filters (operate on server-rendered cards) ─── */
  function initFilters() {
    const gridEl = $('#productGrid');
    const chips = $('#categoryChips');          // absent on collection pages
    if (!gridEl) return;

    const cards = $$('.card', gridEl);
    const order = new Map(cards.map((c, i) => [c, i]));
    const state = { cat: 'all', q: '', gf: false, kids: false, millet: 'all', spice: 'all', sort: 'popular' };

    const params = new URLSearchParams(location.search);
    if (params.get('q')) state.q = params.get('q');
    if (params.get('millet')) state.millet = params.get('millet');
    if (params.get('gluten-free') === '1') state.gf = true;

    function apply() {
      const q = state.q.trim().toLowerCase();
      let shown = 0;

      cards.forEach(card => {
        const p = bySlug(card.dataset.slug);
        if (!p) return;
        let ok = true;
        if (state.cat !== 'all' && p.collection !== state.cat) ok = false;
        if (ok && state.gf && !p.glutenFree) ok = false;
        if (ok && state.kids && !p.kidFriendly) ok = false;
        if (ok && state.millet !== 'all' && p.millet !== state.millet) ok = false;
        if (ok && state.spice === 'mild' && p.spice > 1) ok = false;
        if (ok && state.spice === 'medium' && (p.spice < 2 || p.spice > 3)) ok = false;
        if (ok && state.spice === 'hot' && p.spice < 4) ok = false;
        if (ok && q) {
          const hay = [
            p.name, p.tagline, p.shape, p.collectionName, p.milletName, p.milletLocal,
            p.keywords.join(' '),
            p.glutenFree ? 'gluten free glutenfree' : 'contains gluten wheat',
            p.kidFriendly ? 'kids children mild junior' : '',
            p.spice >= 4 ? 'spicy hot' : '',
          ].join(' ').toLowerCase();
          ok = q.split(/\s+/).every(w => hay.includes(w));
        }
        card.hidden = !ok;
        if (ok) shown++;
      });

      const cmp = {
        popular: (a, b) => order.get(a) - order.get(b),
        rating: (a, b) => bySlug(b.dataset.slug).rating - bySlug(a.dataset.slug).rating,
        fibre: (a, b) => bySlug(b.dataset.slug).fibre - bySlug(a.dataset.slug).fibre,
        protein: (a, b) => bySlug(b.dataset.slug).protein - bySlug(a.dataset.slug).protein,
        low: (a, b) => +a.dataset.price - +b.dataset.price,
        high: (a, b) => +b.dataset.price - +a.dataset.price,
      }[state.sort];
      [...cards].sort(cmp).forEach(c => gridEl.appendChild(c));

      const rc = $('#resultCount');
      if (rc) rc.innerHTML = shown
        ? `Showing <b>${shown}</b> of ${cards.length} products`
        : 'No products match those filters';
      const empty = $('#emptyState');
      if (empty) empty.hidden = shown > 0;
      renderApplied();

      if (q) {
        const visible = cards.filter(c => !c.hidden).map(c => {
          const p = bySlug(c.dataset.slug), v = defaultVariant(p);
          return { item_id: v.sku, item_name: p.name, item_category: p.collectionName, price: v.price };
        });
        T()?.search(q, shown);
        T()?.viewItemList(visible.slice(0, 10), 'search');
      }
    }

    const milletName = id => (window.EATTO_MILLETS || []).find(m => m.id === id)?.name || id;
    const catName = id => (window.EATTO_COLLECTIONS || []).find(c => c.id === id)?.shortName || id;
    const HEAT = { mild: 'Mild (0–1)', medium: 'Medium (2–3)', hot: 'Hot (4–5)' };

    function renderApplied() {
      const host = $('#appliedFilters');
      if (!host) return;
      const active = [];
      if (state.cat !== 'all')    active.push(['cat', catName(state.cat)]);
      if (state.gf)               active.push(['gf', 'Gluten free']);
      if (state.kids)             active.push(['kids', 'Kid-friendly']);
      if (state.millet !== 'all') active.push(['millet', milletName(state.millet)]);
      if (state.spice !== 'all')  active.push(['spice', HEAT[state.spice]]);
      if (state.q.trim())         active.push(['q', `“${state.q.trim()}”`]);

      host.hidden = !active.length;
      if (!active.length) return;
      host.innerHTML =
        '<span class="applied__label">Filtered by</span>' +
        active.map(([k, label]) =>
          `<button class="applied__chip" data-clear="${k}">${esc(label)}` +
          `<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2" aria-hidden="true">` +
          `<path d="m6 6 12 12M18 6 6 18" stroke-linecap="round"/></svg>` +
          `<span class="sr-only">Remove filter</span></button>`).join('') +
        '<button class="applied__clear" data-clear="all">Clear all</button>';
    }

    $('#appliedFilters')?.addEventListener('click', ev => {
      const btn = ev.target.closest('[data-clear]');
      if (!btn) return;
      const k = btn.dataset.clear;
      if (k === 'all') return $('#resetFilters')?.click();
      if (k === 'cat')    { state.cat = 'all'; if (chips) $$('.chip', chips).forEach(c => c.classList.toggle('is-active', c.dataset.cat === 'all')); }
      if (k === 'gf')     { state.gf = false;   $('#gfToggle')?.setAttribute('aria-pressed', 'false'); }
      if (k === 'kids')   { state.kids = false; $('#kidsToggle')?.setAttribute('aria-pressed', 'false'); }
      if (k === 'millet') { state.millet = 'all'; const el = $('#milletFilter'); if (el) el.value = 'all'; }
      if (k === 'spice')  { state.spice = 'all';  const el = $('#spiceFilter');  if (el) el.value = 'all'; }
      if (k === 'q')      { state.q = ''; const el = $('#searchInput'); if (el) el.value = ''; const c = $('#searchClear'); if (c) c.hidden = true; }
      apply();
    });

    chips?.addEventListener('click', ev => {
      const chip = ev.target.closest('.chip');
      if (!chip) return;
      state.cat = chip.dataset.cat;
      $$('.chip', chips).forEach(c => c.classList.toggle('is-active', c === chip));
      apply();
    });

    const input = $('#searchInput'), clear = $('#searchClear');
    if (input) {
      input.value = state.q;
      if (clear) clear.hidden = !state.q;
      let t;
      input.addEventListener('input', () => {
        if (clear) clear.hidden = !input.value;
        clearTimeout(t);
        t = setTimeout(() => { state.q = input.value; apply(); }, 220);
      });
      clear?.addEventListener('click', () => {
        input.value = ''; clear.hidden = true; state.q = ''; apply(); input.focus();
      });
    }

    const gf = $('#gfToggle'), kids = $('#kidsToggle');
    gf?.addEventListener('click', () => {
      state.gf = !state.gf;
      gf.setAttribute('aria-pressed', String(state.gf));
      apply();
    });
    kids?.addEventListener('click', () => {
      state.kids = !state.kids;
      kids.setAttribute('aria-pressed', String(state.kids));
      apply();
    });

    const milletSel = $('#milletFilter');
    milletSel?.addEventListener('change', ev => { state.millet = ev.target.value; apply(); });
    $('#spiceFilter')?.addEventListener('change', ev => { state.spice = ev.target.value; apply(); });
    $('#sortSelect')?.addEventListener('change', ev => { state.sort = ev.target.value; apply(); });

    $('#resetFilters')?.addEventListener('click', () => {
      Object.assign(state, { cat: 'all', q: '', gf: false, kids: false, millet: 'all', spice: 'all', sort: 'popular' });
      if (input) input.value = '';
      if (clear) clear.hidden = true;
      gf?.setAttribute('aria-pressed', 'false');
      kids?.setAttribute('aria-pressed', 'false');
      [['#milletFilter', 'all'], ['#spiceFilter', 'all'], ['#sortSelect', 'popular']]
        .forEach(([sel, val]) => { const el = $(sel); if (el) el.value = val; });
      if (chips) $$('.chip', chips).forEach(c => c.classList.toggle('is-active', c.dataset.cat === 'all'));
      apply();
    });

    /* reflect any deep-linked filters from the URL */
    if (state.gf) gf?.setAttribute('aria-pressed', 'true');
    if (state.millet !== 'all' && milletSel) milletSel.value = state.millet;
    apply();
  }

  /* ── product detail page ─────────────────────────────── */
  function initPDP() {
    const opts = $$('.vopt');
    if (!opts.length) return;

    const page = window.EATTO_PAGE?.product || {};
    let sku = opts.find(o => o.classList.contains('is-on'))?.dataset.sku || opts[0].dataset.sku;
    let qty = 1;

    /* deep link: /p/slug/?sku=XYZ */
    const wanted = new URLSearchParams(location.search).get('sku');
    if (wanted && opts.some(o => o.dataset.sku === wanted)) sku = wanted;

    function select(nextSku, silent) {
      sku = nextSku;
      const btn = opts.find(o => o.dataset.sku === sku);
      if (!btn) return;
      opts.forEach(o => o.classList.toggle('is-on', o === btn));

      opts.forEach(o => o.setAttribute('aria-pressed', String(o === btn)));

      const price = +btn.dataset.price, mrp = +btn.dataset.mrp;
      const off = Math.round((1 - price / mrp) * 100);
      $('#pdpPrice').textContent = money(price);
      $('#pdpMrp').textContent = money(mrp);
      const save = $('#pdpSave');
      save.textContent = `Save ${off}%`;
      save.hidden = off < 5;
      const unit = $('#pdpUnit');
      if (unit) unit.textContent = `${btn.dataset.unit} · incl. all taxes`;
      const sp = $('#stickyPrice'); if (sp) sp.textContent = money(price);
      const sv = $('#stickyVariant'); if (sv) sv.textContent = `${btn.dataset.label} · ${btn.dataset.weight}`;
      $('#pdpPrice').animate?.(
        [{ transform: 'scale(1.08)' }, { transform: 'scale(1)' }],
        { duration: 280, easing: 'cubic-bezier(.34,1.56,.64,1)' });

      const u = new URL(location.href);
      u.searchParams.set('sku', sku);
      history.replaceState(null, '', u);

      if (!silent) {
        const hit = bySku(sku);
        if (hit) T()?.viewItem({
          item_id: sku, item_name: hit.product.name,
          item_category: hit.product.collectionName, item_variant: hit.variant.label,
          price: hit.variant.price,
        });
      }
    }

    opts.forEach(o => o.addEventListener('click', () => !o.disabled && select(o.dataset.sku)));
    select(sku, true);

    const qtyEl = $('#qtyValue');
    const setQtyUI = n => {
      qty = clamp(n, 1, 20);
      qtyEl.textContent = qty;
      qtyEl.animate?.([{ transform: 'scale(1.25)' }, { transform: 'scale(1)' }],
        { duration: 240, easing: 'cubic-bezier(.34,1.56,.64,1)' });
    };
    $('#qtyMinus')?.addEventListener('click', () => setQtyUI(qty - 1));
    $('#qtyPlus')?.addEventListener('click', () => setQtyUI(qty + 1));

    $('#pdpAdd')?.addEventListener('click', ev => {
      ripple(ev.currentTarget, ev);
      addToCart(sku, qty, ev.currentTarget);
      openDrawer();
    });

    $('#pdpBuyNow')?.addEventListener('click', () => {
      addToCart(sku, qty);
      T()?.beginCheckout(trackItems(), coupon);
      location.href = '/checkout/';
    });

    /* image gallery */
    const main = $('#galleryMain');
    $$('.thumb').forEach(t => t.addEventListener('click', () => {
      $$('.thumb').forEach(x => x.classList.toggle('is-on', x === t));
      if (main) main.src = t.dataset.src;
    }));

    /* sticky add-to-cart — appears once the real button scrolls away */
    const bar = $('#stickyBar'), addBtn = $('#pdpAdd');
    if (bar && addBtn && 'IntersectionObserver' in window) {
      new IntersectionObserver(([entry]) => {
        bar.hidden = entry.isIntersecting || entry.boundingClientRect.top > 0;
      }, { rootMargin: '-80px 0px 0px 0px' }).observe(addBtn);
      $('#stickyAdd')?.addEventListener('click', ev => {
        addToCart(sku, qty, ev.currentTarget);
        openDrawer();
      });
    }

    void page;
  }

  /* ── spotlight search ────────────────────────────────── */
  function initSpotlight() {
    const box = $('#spotlight'), input = $('#spotlightInput'), out = $('#spotlightResults');
    if (!box) return;

    const render = q => {
      const term = q.trim().toLowerCase();
      const list = (term
        ? CAT.filter(p => `${p.name} ${p.tagline} ${p.shape} ${p.collectionName} ${p.keywords.join(' ')}`
            .toLowerCase().includes(term))
        : CAT.slice().sort((a, b) => b.reviews - a.reviews)).slice(0, 6);

      out.innerHTML = list.length ? list.map(p => {
        const v = defaultVariant(p);
        return `<a class="sres" href="${esc(p.url)}">
          <span class="sres__art"><img src="${esc(p.img)}" alt="" width="200" height="250" loading="lazy"></span>
          <span><b>${esc(p.name)}</b><span>${esc(p.tagline)}</span></span>
          <span class="sres__price">${money(v.price)}</span></a>`;
      }).join('') : `<div class="spotlight__empty">Nothing matched “${esc(q)}”. Try “schezwan”, “atta” or “belt”.</div>`;

      if (term) T()?.search(term, list.length);
    };

    const open = () => {
      box.classList.add('is-open'); box.setAttribute('aria-hidden', 'false');
      layers.add('spotlight'); lock();
      input.value = ''; render('');
      setTimeout(() => input.focus(), 60);
    };
    const close = () => {
      box.classList.remove('is-open'); box.setAttribute('aria-hidden', 'true');
      layers.delete('spotlight'); lock();
    };

    let t;
    input.addEventListener('input', () => { clearTimeout(t); t = setTimeout(() => render(input.value), 200); });
    $('#searchToggle')?.addEventListener('click', open);
    box.addEventListener('click', ev => { if (ev.target === box) close(); });
    addEventListener('keydown', ev => {
      if ((ev.metaKey || ev.ctrlKey) && ev.key.toLowerCase() === 'k') {
        ev.preventDefault();
        box.classList.contains('is-open') ? close() : open();
      }
      if (ev.key === 'Escape') {
        if (box.classList.contains('is-open')) close();
        else closeDrawer();
      }
    });
  }

  /* ── checkout ────────────────────────────────────────── */
  function renderCheckoutSummary() {
    const host = $('#coItems');
    if (!host) return;
    host.innerHTML = cart.map(l => `
      <div class="co-item">
        <span class="co-item__art"><img src="${esc(l.img)}" alt="" width="200" height="250" loading="lazy"><i>${l.qty}</i></span>
        <span><b>${esc(l.name)}</b><small>${esc(l.variant)} · ${esc(l.weight)}</small></span>
        <span class="co-item__price">${money(l.price * l.qty)}</span>
      </div>`).join('');

    const pay = $('.pay.is-on')?.dataset.pay || 'upi';
    const cod = pay === 'cod' ? (COM.codFee || 0) : 0;
    const set = (id, v) => { const el = $(id); if (el) el.textContent = v; };
    set('#coSubtotal', money(subtotal()));
    set('#coDiscount', '−' + money(discount()));
    set('#coShipping', shipping() ? money(shipping()) : 'FREE');
    set('#coCod', money(cod));
    set('#coTotal', money(grandTotal() + cod));
    const dr = $('#coDiscountRow'); if (dr) dr.hidden = discount() <= 0;
    const cr = $('#coCodRow'); if (cr) cr.hidden = cod <= 0;
  }

  function initCheckout() {
    const form = $('#checkoutForm');
    if (!form) return;

    if (!cart.length) {
      $('.co-grid')?.insertAdjacentHTML('beforebegin',
        `<div class="notice">Your cart is empty. <a href="/shop/">Pick some noodles</a> first.</div>`);
      form.querySelector('#placeOrder').disabled = true;
    } else {
      T()?.beginCheckout(trackItems(), coupon);
    }

    const notes = {
      upi: 'You will be redirected to your UPI app to approve the payment.',
      card: 'Card details are captured on the payment gateway, never on this site.',
      cod: `Pay the courier in cash on delivery. A ${SYM}${COM.codFee} handling fee applies.`,
    };
    $$('.pay').forEach(b => b.addEventListener('click', () => {
      $$('.pay').forEach(x => {
        x.classList.toggle('is-on', x === b);
        x.setAttribute('aria-pressed', String(x === b));
      });
      const note = $('#payNote'); if (note) note.textContent = notes[b.dataset.pay];
      renderCheckoutSummary();
      T()?.addPaymentInfo(trackItems(), b.dataset.pay, grandTotal());
    }));

    $('#couponApply2')?.addEventListener('click', () => applyCoupon($('#couponInput2')?.value, $('#couponInput2')));

    form.addEventListener('input', ev => {
      const el = ev.target;
      if (!el.classList.contains('err')) return;
      el.classList.remove('err');
      el.setAttribute('aria-invalid', 'false');
      const errEl = document.getElementById(el.getAttribute('aria-describedby') || '');
      if (errEl) errEl.textContent = '';
    });

    form.addEventListener('submit', ev => {
      ev.preventDefault();
      if (!cart.length) return toast('Your cart is empty', 'err');

      const checks = [
        ['#coEmail', '#errEmail', v => /^[^\s@]+@[^\s@]+\.[a-z]{2,}$/i.test(v.trim()), 'Enter a valid email address'],
        ['#coPhone', '#errPhone', v => /^\d{10}$/.test(v.replace(/\D/g, '')), 'Enter a 10-digit mobile number'],
        ['#coFirst', '#errFirst', v => v.trim().length >= 2, 'Enter your first name'],
        ['#coLast',  '#errLast',  v => v.trim().length >= 1, 'Enter your last name'],
        ['#coAddr',  '#errAddr',  v => v.trim().length >= 8, 'Enter a full address including building and street'],
        ['#coCity',  '#errCity',  v => v.trim().length >= 2, 'Enter your city'],
        ['#coPin',   '#errPin',   v => /^\d{6}$/.test(v.trim()), 'Enter a 6-digit pincode'],
      ];
      let ok = true;
      checks.forEach(([sel, errSel, test, msg]) => {
        const el = $(sel), errEl = $(errSel);
        const good = test(el.value);
        el.classList.toggle('err', !good);
        el.setAttribute('aria-invalid', String(!good));
        if (errEl) errEl.textContent = good ? '' : msg;
        if (!good && ok) { el.focus(); ok = false; }
      });
      if (!ok) return toast('Please fix the highlighted fields', 'err');

      const customer = {
        email: $('#coEmail').value.trim(),
        phone: $('#coPhone').value.trim(),
        firstName: $('#coFirst').value.trim(),
        lastName: $('#coLast').value.trim(),
        address: $('#coAddr').value.trim(),
        city: $('#coCity').value.trim(),
        pincode: $('#coPin').value.trim(),
      };
      T()?.identify(customer);

      const pay = $('.pay.is-on')?.dataset.pay || 'upi';
      const cod = pay === 'cod' ? (COM.codFee || 0) : 0;
      const value = grandTotal() + cod;
      const gst = value - value / 1.12;

      const order = {
        id: 'EAT-' + Math.random().toString(36).slice(2, 8).toUpperCase(),
        value: Math.round(value * 100) / 100,
        tax: Math.round(gst * 100) / 100,
        shipping: shipping() + cod,
        coupon: coupon || undefined,
        payment: pay,
        items: trackItems(),
        lines: cart.map(l => ({ ...l })),
        customer,
        attribution: T()?.attribution() || {},
        placedAt: new Date().toISOString(),
      };

      /* Persist for the thank-you page. A real backend would take it from here —
         POST it to your order service, and mirror the purchase to the Meta
         Conversions API using the eventID returned by EattoTrack.purchase(). */
      try { localStorage.setItem('eatto.lastOrder', JSON.stringify(order)); } catch {}

      cart = []; writeCart(cart);
      coupon = null; try { localStorage.removeItem('eatto.coupon'); } catch {}

      location.href = '/thank-you/';
    });

    renderCheckoutSummary();
  }

  /* ── thank you ───────────────────────────────────────── */
  function initThankYou() {
    if (window.EATTO_PAGE?.type !== 'purchase') return;
    let order = null;
    try { order = JSON.parse(localStorage.getItem('eatto.lastOrder')); } catch {}

    const panel = $('#successPanel');
    if (!order) {
      if (panel) panel.innerHTML =
        `<h1>No recent order</h1><p>We could not find an order in this browser.</p>
         <a class="btn btn--primary" href="/shop/">Shop noodles</a>`;
      return;
    }

    const eta = new Date(Date.now() + 4 * 86400000)
      .toLocaleDateString('en-IN', { weekday: 'short', day: 'numeric', month: 'short' });
    $('#okOrderId').textContent = order.id;
    $('#okTotal').textContent = money(order.value);
    $('#okEta').textContent = 'by ' + eta;
    $('#okItems').innerHTML = (order.lines || []).map(l => `
      <div class="co-item">
        <span class="co-item__art"><img src="${esc(l.img)}" alt="" width="200" height="250"><i>${l.qty}</i></span>
        <span><b>${esc(l.name)}</b><small>${esc(l.variant)} · ${esc(l.weight)}</small></span>
        <span class="co-item__price">${money(l.price * l.qty)}</span>
      </div>`).join('');

    /* fire the conversion exactly once per order id */
    let fired = [];
    try { fired = JSON.parse(sessionStorage.getItem('eatto.fired') || '[]'); } catch {}
    if (!fired.includes(order.id)) {
      const eventID = T()?.purchase(order);
      fired.push(order.id);
      try { sessionStorage.setItem('eatto.fired', JSON.stringify(fired)); } catch {}
      if (eventID) console.info('[eatto] Purchase eventID for Meta CAPI dedup:', eventID);
      confetti();
    }
  }

  function confetti() {
    if (reduced) return;
    const colors = ['#ff7a2f', '#ffc93c', '#21e3a5', '#8b6cff', '#ff3b5c'];
    for (let i = 0; i < 44; i++) {
      const bit = document.createElement('div');
      const size = 6 + (i % 6);
      bit.style.cssText = `position:fixed;z-index:220;left:50%;top:34%;width:${size}px;height:${size * 1.6}px;` +
        `background:${colors[i % colors.length]};border-radius:2px;pointer-events:none`;
      document.body.appendChild(bit);
      const ang = (i / 44) * Math.PI * 2, dist = 150 + (i % 9) * 32;
      bit.animate([
        { transform: 'translate(-50%,-50%) rotate(0deg)', opacity: 1 },
        { transform: `translate(${Math.cos(ang) * dist - 50}%, ${Math.sin(ang) * dist + 240}%) rotate(${520 + i * 11}deg)`, opacity: 0 },
      ], { duration: 1200 + (i % 5) * 200, easing: 'cubic-bezier(.2,.7,.4,1)' }).onfinish = () => bit.remove();
    }
  }

  /* ── misc pages ──────────────────────────────────────── */
  function initNewsletter() {
    const form = $('#newsletterForm');
    form?.addEventListener('submit', ev => {
      ev.preventDefault();
      const input = $('#newsletterEmail');
      const ok = /^[^\s@]+@[^\s@]+\.[a-z]{2,}$/i.test(input.value.trim());
      input.classList.toggle('err', !ok);
      if (!ok) return toast('That email looks off', 'err');
      T()?.lead(input.value.trim(), 'newsletter');
      const btn = form.querySelector('button');
      btn.classList.add('is-done'); btn.textContent = 'Code sent ✓';
      input.value = '';
      toast('Use code FIRST15 at checkout');
      setTimeout(() => { btn.classList.remove('is-done'); btn.textContent = 'Send my code'; }, 3200);
    });
  }

  function initTrackOrder() {
    const form = $('#trackForm');
    form?.addEventListener('submit', ev => {
      ev.preventDefault();
      const id = $('#trackId').value.trim().toUpperCase();
      const out = $('#trackResult');
      let last = null;
      try { last = JSON.parse(localStorage.getItem('eatto.lastOrder')); } catch {}
      out.hidden = false;
      if (last && last.id === id) {
        out.innerHTML = `<h3>${esc(id)}</h3>
          <ol class="track__steps">
            <li class="is-done">Order confirmed</li>
            <li class="is-done">Packed at Peenya unit</li>
            <li class="is-now">In transit</li>
            <li>Out for delivery</li>
          </ol>
          <p class="small">Placed ${new Date(last.placedAt).toLocaleString('en-IN')} · ${money(last.value)}</p>`;
      } else {
        out.innerHTML = `<p>No order found for <b>${esc(id)}</b> in this browser. If you ordered from another device, email us and we will look it up.</p>`;
      }
    });
  }

  /* ── boot ────────────────────────────────────────────── */
  function init() {
    initChrome();
    initGrid();
    initFilters();
    initPDP();
    initSpotlight();
    initCheckout();
    initThankYou();
    initNewsletter();
    initTrackOrder();
    renderCart();
    syncAddButtons();

    $('#couponApply')?.addEventListener('click', () => applyCoupon($('#couponInput')?.value, $('#couponInput')));
    $('#checkoutBtn')?.addEventListener('click', () => {
      if (!cart.length) { toast('Your cart is empty', 'err'); return false; }
      T()?.beginCheckout(trackItems(), coupon);
    });
  }

  document.readyState === 'loading'
    ? document.addEventListener('DOMContentLoaded', init)
    : init();
})();
