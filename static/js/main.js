/**
 * rumahkita.id — main.js
 * Global JavaScript: navbar, toast, cart, wishlist, UI helpers
 */

'use strict';

/* ================================================================
   1. USER DROPDOWN
   ================================================================ */
function initUserDropdown() {
  const btn      = document.getElementById('user-menu-btn');
  const dropdown = document.getElementById('user-dropdown');
  if (!btn || !dropdown) return;

  function open() {
    dropdown.classList.add('open');
    btn.setAttribute('aria-expanded', 'true');
  }
  function close() {
    dropdown.classList.remove('open');
    btn.setAttribute('aria-expanded', 'false');
  }
  function toggle() {
    dropdown.classList.contains('open') ? close() : open();
  }

  btn.addEventListener('click', (e) => { e.stopPropagation(); toggle(); });
  document.addEventListener('click', (e) => {
    if (!dropdown.contains(e.target)) close();
  });
  document.addEventListener('keydown', (e) => {
    if (e.key === 'Escape') close();
  });
}

/* ================================================================
   2. TOAST NOTIFICATIONS
   ================================================================ */
const Toast = {
  container: null,

  init() {
    this.container = document.getElementById('toast-container');
  },

  show(message, type = 'default', duration = 3500) {
    if (!this.container) return;

    const icons = {
      success: 'ti-circle-check',
      error:   'ti-alert-circle',
      default: 'ti-info-circle',
    };
    const iconClass = icons[type] || icons.default;

    const toast = document.createElement('div');
    toast.className = `toast toast-${type}`;
    toast.innerHTML = `
      <i class="ti ${iconClass}" aria-hidden="true"></i>
      <span>${message}</span>
    `;
    this.container.appendChild(toast);

    // Auto-remove
    setTimeout(() => {
      toast.classList.add('hiding');
      toast.addEventListener('animationend', () => toast.remove(), { once: true });
    }, duration);
  },
};

/* ================================================================
   3. WISHLIST (localStorage + server sync)
   ================================================================ */
const Wishlist = {
  key: 'rumahkita_wishlist',

  getAll() {
    try {
      return JSON.parse(localStorage.getItem(this.key) || '[]');
    } catch { return []; }
  },

  has(id) {
    return this.getAll().includes(String(id));
  },

  toggle(id, btn) {
    const list = this.getAll();
    const sid  = String(id);
    const idx  = list.indexOf(sid);

    if (idx === -1) {
      list.push(sid);
      if (btn) btn.classList.add('active');
      Toast.show('Ditambahkan ke wishlist ♡', 'success');
    } else {
      list.splice(idx, 1);
      if (btn) btn.classList.remove('active');
      Toast.show('Dihapus dari wishlist');
    }
    localStorage.setItem(this.key, JSON.stringify(list));

    // Sync to server (fire-and-forget)
    fetch('/api/wishlist/toggle', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ id_produk: id }),
    }).catch(() => {});
  },

  // Mark all wish buttons on current page
  syncButtons() {
    document.querySelectorAll('[data-wish]').forEach((btn) => {
      const id = btn.dataset.wish;
      if (this.has(id)) btn.classList.add('active');
    });
  },
};

/* ================================================================
   4. CART HELPERS
   ================================================================ */
const Cart = {
  pendingProducts: new Set(),

  // Update qty display in navbar without reload
  async refreshBadge() {
    try {
      const res  = await fetch('/api/cart/count');
      const data = await res.json();
      const badge = document.querySelector('.cart-badge');
      if (badge) {
        badge.textContent = data.count || 0;
        badge.style.display = data.count > 0 ? '' : 'none';
      }
    } catch { /* offline */ }
  },

  // Add to cart via API
  async add(idProduk, qty = 1) {
    const productKey = String(idProduk);
    if (this.pendingProducts.has(productKey)) return;
    this.pendingProducts.add(productKey);

    try {
      const res  = await fetch('/api/cart/add', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ id_produk: idProduk, jumlah: qty }),
      });
      const data = await res.json();
      if (data.ok) {
        Toast.show('Produk ditambahkan ke keranjang 🛍', 'success');
        this.refreshBadge();
      } else {
        Toast.show(data.msg || 'Gagal menambahkan produk', 'error');
      }
    } catch {
      Toast.show('Koneksi bermasalah, coba lagi', 'error');
    } finally {
      this.pendingProducts.delete(productKey);
    }
  },
};

/* ================================================================
   5. QUANTITY CONTROL (+/-)
   ================================================================ */
function initQtyControls() {
  document.querySelectorAll('.qty-control').forEach((ctrl) => {
    const minusBtn = ctrl.querySelector('[data-qty="minus"]');
    const plusBtn  = ctrl.querySelector('[data-qty="plus"]');
    const input    = ctrl.querySelector('.qty-val, input[type="number"]');
    if (!input) return;

    const min = parseInt(input.dataset.min || '1');
    const max = parseInt(input.dataset.max || '999');

    minusBtn?.addEventListener('click', () => {
      const cur = parseInt(input.value) || 1;
      if (cur > min) { input.value = cur - 1; input.dispatchEvent(new Event('change')); }
    });
    plusBtn?.addEventListener('click', () => {
      const cur = parseInt(input.value) || 1;
      if (cur < max) { input.value = cur + 1; input.dispatchEvent(new Event('change')); }
    });
  });
}

/* ================================================================
   6. PAYMENT METHOD SELECTION
   ================================================================ */
function initPaymentCards() {
  document.querySelectorAll('.pay-card').forEach((card) => {
    card.addEventListener('click', () => {
      document.querySelectorAll('.pay-card').forEach(c => c.classList.remove('selected'));
      card.classList.add('selected');
      const input = document.getElementById('metode_bayar');
      if (input) input.value = card.dataset.method || '';

      // Show relevant info box
      document.querySelectorAll('[data-pay-info]').forEach(el => el.classList.add('hidden'));
      const info = document.querySelector(`[data-pay-info="${card.dataset.method}"]`);
      if (info) info.classList.remove('hidden');
    });
  });
}

/* ================================================================
   7. PAYMENT CONFIRMATION
   ================================================================ */
function initSimulatePayment() {
  const btn = document.getElementById('btn-simulate-pay');
  if (!btn) return;

  btn.addEventListener('click', async () => {
    const idTransaksi = btn.dataset.transaksi;
    const metode      = document.getElementById('metode_bayar')?.value;

    if (!metode) { Toast.show('Pilih metode pembayaran terlebih dahulu', 'error'); return; }

    btn.disabled = true;
    btn.innerHTML = '<i class="ti ti-loader-2 ti-spin"></i> Memproses...';

    try {
      const res  = await fetch(`/api/payment/simulate`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ id_transaksi: idTransaksi, metode_bayar: metode }),
      });
      const data = await res.json();
      if (data.ok) {
        Toast.show('Pembayaran berhasil dikonfirmasi! ✓', 'success');
        setTimeout(() => { window.location.href = data.redirect || `/pembeli/pesanan/${idTransaksi}`; }, 1200);
      } else {
        Toast.show(data.msg || 'Pembayaran gagal', 'error');
        btn.disabled = false;
        btn.innerHTML = '<i class="ti ti-check"></i> Konfirmasi Pembayaran';
      }
    } catch {
      Toast.show('Koneksi bermasalah', 'error');
      btn.disabled = false;
      btn.innerHTML = '<i class="ti ti-check"></i> Konfirmasi Pembayaran';
    }
  });
}

/* ================================================================
   8. NAVBAR SCROLL SHADOW
   ================================================================ */
function initNavbarScroll() {
  const nav = document.querySelector('.navbar');
  if (!nav) return;
  const update = () => {
    nav.style.boxShadow = window.scrollY > 8
      ? '0 2px 20px rgba(92,61,46,.12)'
      : '';
  };
  window.addEventListener('scroll', update, { passive: true });
  update();
}

/* ================================================================
   9. CATEGORY CHIPS (filter navigation)
   ================================================================ */
function initCategoryChips() {
  document.querySelectorAll('.cat-chip[data-cat]').forEach((chip) => {
    chip.addEventListener('click', () => {
      const url    = new URL(window.location);
      const catVal = chip.dataset.cat;

      if (catVal === 'all') {
        url.searchParams.delete('kategori');
        url.searchParams.delete('hidden_gem');
      } else if (catVal === 'gem') {
        url.searchParams.set('hidden_gem', '1');
        url.searchParams.delete('kategori');
      } else {
        url.searchParams.set('kategori', catVal);
        url.searchParams.delete('hidden_gem');
      }
      url.searchParams.delete('page');
      window.location = url.toString();
    });
  });
}

/* ================================================================
   10. SORT SELECT (on listing pages)
   ================================================================ */
function initSortSelect() {
  const sel = document.getElementById('sort-select');
  if (!sel) return;
  sel.addEventListener('change', () => {
    const url = new URL(window.location);
    url.searchParams.set('sort', sel.value);
    url.searchParams.delete('page');
    window.location = url.toString();
  });
}

/* ================================================================
   11. PRICE RANGE SLIDER
   ================================================================ */
function initPriceRange() {
  const slider = document.getElementById('price-range');
  const label  = document.getElementById('price-range-label');
  if (!slider || !label) return;

  slider.addEventListener('input', () => {
    label.textContent = `$0 — $${slider.value}`;
  });
  slider.addEventListener('change', () => {
    const url = new URL(window.location);
    url.searchParams.set('max_price', slider.value);
    window.location = url.toString();
  });
}

/* ================================================================
   12. LAZY IMAGE LOADING (placeholder emoji fallback)
   ================================================================ */
function initImageFallback() {
  document.querySelectorAll('img[data-fallback]').forEach((img) => {
    img.addEventListener('error', () => {
      const wrap = img.closest('.product-card-img, .rec-card-img, .td-img, .detail-main-img');
      if (wrap) {
        img.remove();
        const ph = document.createElement('div');
        ph.className = 'product-card-img-placeholder';
        ph.textContent = img.dataset.fallback || '🏠';
        wrap.appendChild(ph);
      }
    });
  });
}

/* ================================================================
   13. WISH BUTTON CLICK HANDLER  (event delegation)
   ================================================================ */
function initWishButtons() {
  document.addEventListener('click', (e) => {
    const btn = e.target.closest('[data-wish]');
    if (!btn) return;
    e.preventDefault();
    e.stopPropagation();
    Wishlist.toggle(btn.dataset.wish, btn);
  });
}

/* ================================================================
   14. ADD TO CART BUTTON  (event delegation)
   ================================================================ */
function initCartButtons() {
  document.addEventListener('click', async (e) => {
    const btn = e.target.closest('[data-add-cart]');
    if (!btn) return;
    e.preventDefault();
    const id  = btn.dataset.addCart;
    const qty = parseInt(btn.dataset.qty || '1');
    await Cart.add(id, qty);
  });
}

/* ================================================================
   15. FLASH AUTO-DISMISS
   ================================================================ */
function initFlashAutoDismiss() {
  document.querySelectorAll('.flash').forEach((el) => {
    setTimeout(() => {
      el.style.transition = 'opacity .4s';
      el.style.opacity = '0';
      setTimeout(() => el.remove(), 400);
    }, 5000);
  });
}

/* ================================================================
   16. PRODUCT CARD CLICK → navigate to detail
   ================================================================ */
function initProductCardNav() {
  document.querySelectorAll('.product-card[data-href]').forEach((card) => {
    card.addEventListener('click', (e) => {
      if (e.target.closest('[data-wish], [data-add-cart], a, button')) return;
      window.location.href = card.dataset.href;
    });
  });
}

/* ================================================================
   17.SCROLL-TRIGGERED ANIMATION (Intersection Observer)
   ================================================================ */
function initScrollAnimations() {
  if (!window.IntersectionObserver) return;
  const obs = new IntersectionObserver((entries) => {
    entries.forEach(entry => {
      if (entry.isIntersecting) {
        entry.target.classList.add('animate-up');
        obs.unobserve(entry.target);
      }
    });
  }, { threshold: 0.1 });

  document.querySelectorAll('.product-card, .rec-card, .stat-card').forEach(el => {
    obs.observe(el);
  });
}

/* ================================================================
   INIT — run all on DOMContentLoaded
   ================================================================ */
document.addEventListener('DOMContentLoaded', () => {
  Toast.init();
  Wishlist.syncButtons();

  initUserDropdown();
  initNavbarScroll();
  initQtyControls();
  initPaymentCards();
  initSimulatePayment();
  initCategoryChips();
  initSortSelect();
  initPriceRange();
  initImageFallback();
  initWishButtons();
  initCartButtons();
  initFlashAutoDismiss();
  initProductCardNav();
  initScrollAnimations();
});

/* ================================================================
   EXPOSE globals (for inline use in templates)
   ================================================================ */
window.Toast    = Toast;
window.Wishlist = Wishlist;
window.Cart     = Cart;

/* ================================================================
   MOVED PAGE SCRIPTS FROM TEMPLATES
   ================================================================ */

/* ---- keranjang.html ---- */
document.addEventListener('DOMContentLoaded', () => {

  /* ── State ────────────────────────────────────────────────── */
  const SHIP_THRESH  = 150;
  const SHIP_COST    = 8.00;
  let discountAmount = 0;
  let discountApplied = false;

  /* ── Helpers ──────────────────────────────────────────────── */
  function getItemPrice(id) {
    const input = document.getElementById(`qty-${id}`);
    return parseFloat(input?.dataset.price || 0);
  }
  function getItemQty(id) {
    return parseInt(document.getElementById(`qty-${id}`)?.value || 1);
  }

  function recalcAll() {
    let subtotal = 0;
    let count    = 0;
    document.querySelectorAll('.cart-item').forEach(item => {
      const id  = item.dataset.id;
      const qty = getItemQty(id);
      const pr  = getItemPrice(id);
      subtotal += pr * qty;
      count++;
    });

    const shipFree  = subtotal >= SHIP_THRESH;
    const ship      = shipFree ? 0 : SHIP_COST;
    const total     = subtotal - discountAmount + ship;

    // DOM updates
    el('sum-count')?.innerText !== undefined && (el('sum-count').textContent = count);
    setText('sum-subtotal', `$${subtotal.toFixed(2)}`);
    setText('sum-total',    `$${total.toFixed(2)}`);

    const shipEl = el('sum-ship');
    if (shipEl) shipEl.innerHTML = shipFree
      ? '<span style="color:var(--green)">Gratis</span>'
      : `$${SHIP_COST.toFixed(2)}`;

    // Progress bar
    const pct = Math.min(Math.round(subtotal / SHIP_THRESH * 100), 100);
    const bar = el('ship-bar');
    if (bar) bar.style.width = pct + '%';

    // Discount row
    if (discountAmount > 0) {
      el('row-discount')?.classList.remove('hidden');
      setText('sum-discount', `-$${discountAmount.toFixed(2)}`);
    }

    updateSelectedCount();
  }

  function el(id)       { return document.getElementById(id); }
  function setText(id, t) { const e = el(id); if (e) e.textContent = t; }

  /* ── Qty control ─────────────────────────────────────────── */
  function setQty(id, newQty) {
    const input = document.getElementById(`qty-${id}`);
    const mprice = document.getElementById(`mprice-${id}`);
    const dprice = document.getElementById(`price-${id}`);
    if (!input) return;

    const max = parseInt(input.max || 99);
    const n   = Math.min(Math.max(1, newQty), max);
    input.value = n;

    const unitPrice = getItemPrice(id);
    const lineTotal = (unitPrice * n).toFixed(2);
    if (dprice)  dprice.textContent  = `$${lineTotal}`;
    if (mprice)  mprice.textContent  = `$${lineTotal}`;

    // Disable/enable buttons
    const wrap   = input.closest('.qty-ctrl');
    const minus  = wrap?.querySelector('[data-action="minus"]');
    const plus   = wrap?.querySelector('[data-action="plus"]');
    if (minus) minus.disabled = n <= 1;
    if (plus)  plus.disabled  = n >= max;

    // Sync to server
    syncQty(id, n);
    recalcAll();
  }

  async function syncQty(itemId, qty) {
    try {
      await fetch('/api/cart/update', {
        method: 'PATCH',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ id_item: itemId, jumlah: qty }),
      });
    } catch { /* offline — local state still updated */ }
  }

  // Event delegation for qty buttons
  document.getElementById('cart-items-list')?.addEventListener('click', e => {
    const btn = e.target.closest('[data-action]');
    if (!btn) return;
    const id  = btn.dataset.id;
    const qty = getItemQty(id);
    setQty(id, btn.dataset.action === 'plus' ? qty + 1 : qty - 1);
  });

  // Init all qty buttons
  document.querySelectorAll('.cart-item').forEach(item => {
    const id = item.dataset.id;
    setQty(id, getItemQty(id)); // run once to set button states
  });

  /* ── Remove item ─────────────────────────────────────────── */
  window.removeItem = async (id, options = {}) => {
    const item = document.getElementById(`item-${id}`);
    if (!item) return;

    try {
      const response = await fetch('/api/cart/remove', {
        method: 'DELETE',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ id_item: id }),
      });
      const data = await response.json();
      if (!response.ok || !data.ok) {
        throw new Error(data.msg || 'Item gagal dihapus');
      }

      item.classList.add('removing');
      setTimeout(() => {
        item.remove();
        Cart.refreshBadge();
        if (!document.querySelector('.cart-item')) {
          window.location.reload();
          return;
        }
        recalcAll();
      }, 320);
      if (!options.silent) Toast.show('Produk dihapus dari keranjang');
      return true;
    } catch {
      item.classList.remove('removing');
      Toast.show('Gagal menghapus produk. Silakan coba lagi.', 'error');
      return false;
    }
  };

  /* ── Move to wishlist ────────────────────────────────────── */
  window.moveToWishlist = async (itemId, productId, name) => {
    const list = Wishlist.getAll();
    const productKey = String(productId);
    if (!list.includes(productKey)) {
      list.push(productKey);
      localStorage.setItem(Wishlist.key, JSON.stringify(list));
      fetch('/api/wishlist/toggle', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ id_produk: productId }),
      }).catch(() => {});
    }

    const removed = await removeItem(itemId, { silent: true });
    if (removed) Toast.show(`"${name}" dipindahkan ke wishlist ♡`, 'success');
  };

  /* ── Select all ──────────────────────────────────────────── */
  function updateSelectedCount() {
    const checked = document.querySelectorAll('.item-checkbox:checked').length;
    const total   = document.querySelectorAll('.item-checkbox').length;
    const countEl = el('selected-count');
    if (countEl) countEl.textContent = `${checked} dari ${total} dipilih`;
    const allChk = el('select-all');
    if (allChk) allChk.indeterminate = checked > 0 && checked < total;
    if (allChk) allChk.checked = checked === total && total > 0;
  }

  el('select-all')?.addEventListener('change', function() {
    document.querySelectorAll('.item-checkbox').forEach(cb => cb.checked = this.checked);
    updateSelectedCount();
  });
  document.querySelectorAll('.item-checkbox').forEach(cb => {
    cb.addEventListener('change', updateSelectedCount);
  });

  /* ── Coupon ──────────────────────────────────────────────── */
  const COUPONS = {
    'UMKM10': 10,
    'HIDDEN5':  5,
    'RUMAHKITA': 15,
  };

  window.applyCoupon = () => {
    const code = el('coupon-input')?.value.trim().toUpperCase();
    const errEl = el('coupon-err');
    const okEl  = el('coupon-ok');

    if (!code) { showCouponMsg(errEl, 'Masukkan kode kupon terlebih dahulu', 'error'); return; }
    if (discountApplied) { showCouponMsg(errEl, 'Kupon sudah diterapkan', 'error'); return; }

    const disc = COUPONS[code];
    if (disc) {
      discountAmount  = disc;
      discountApplied = true;
      if (el('coupon-input')) el('coupon-input').disabled = true;
      showCouponMsg(okEl, `✓ Kupon "${code}" — hemat $${disc.toFixed(2)}`, 'ok');
      recalcAll();
    } else {
      showCouponMsg(errEl, 'Kode kupon tidak valid atau sudah kadaluarsa', 'error');
    }
  };

  function showCouponMsg(targetEl, msg, type) {
    [el('coupon-err'), el('coupon-ok')].forEach(e => e?.classList.add('hidden'));
    if (!targetEl) return;
    targetEl.textContent = msg;
    targetEl.classList.remove('hidden');
    setTimeout(() => targetEl.classList.add('hidden'), 4000);
  }

  // Coupon on Enter
  el('coupon-input')?.addEventListener('keydown', e => { if (e.key === 'Enter') window.applyCoupon(); });

  /* ── Stagger animation ───────────────────────────────────── */
  document.querySelectorAll('.cart-item').forEach((item, i) => {
    item.style.opacity = '0';
    item.style.transform = 'translateY(14px)';
    item.style.transition = 'opacity .36s ease, transform .36s ease';
    setTimeout(() => {
      item.style.opacity = '1';
      item.style.transform = 'translateY(0)';
    }, 60 + i * 70);
  });

  /* ── Initial recalc ──────────────────────────────────────── */
  recalcAll();
  updateSelectedCount();

});

/* ---- wishlist.html ---- */
document.addEventListener('DOMContentLoaded', () => {
  const savedWishlist = new Set(Wishlist.getAll());
  document.querySelectorAll('.wl-card').forEach((card) => {
    card.classList.toggle('hidden', !savedWishlist.has(String(card.dataset.id)));
  });

  function updateCount() {
    const n = document.querySelectorAll('.wl-card:not(.hidden):not(.removing)').length;
    const el = document.getElementById('wl-count');
    if (el) el.textContent = `${n} produk tersimpan`;
    document.getElementById('wl-empty')?.classList.toggle('hidden', n > 0);
    document.querySelector('.wishlist-hd')?.classList.toggle('hidden', n === 0);
  }

  window.removeWishlist = function(id, e) {
    e.stopPropagation();
    const card = document.getElementById(`wl-${id}`);
    if (!card) return;
    card.classList.add('removing');
    setTimeout(() => {
      card.remove();
      updateCount();
      Wishlist.toggle(id, null);
      Toast.show('Dihapus dari wishlist');
    }, 300);
  };

  window.addAllToCart = async function() {
    const ids = [...document.querySelectorAll('.wl-card:not(.hidden):not(.removing)')]
      .map(c => c.dataset.id);
    Toast.show(`Menambahkan ${ids.length} produk ke keranjang...`);
    for (const id of ids) await Cart.add(id, 1);
    setTimeout(() => Toast.show('Semua produk ditambahkan ke keranjang! 🛍', 'success'), 500);
  };

  // Stagger animation
  document.querySelectorAll('.wl-card').forEach((c, i) => {
    c.style.opacity = '0'; c.style.transform = 'translateY(16px)';
    c.style.transition = `opacity .38s ease ${i*.06}s, transform .38s ease ${i*.06}s`;
    setTimeout(() => { c.style.opacity='1'; c.style.transform='translateY(0)'; }, 50+i*60);
  });

  updateCount();
});

/* ---- pesanan.html ---- */
document.addEventListener('DOMContentLoaded', () => {
  window.filterOrders = function(key) {
    document.querySelectorAll('.filter-tab').forEach(t => t.classList.remove('active'));
    document.getElementById(`ftab-${key}`)?.classList.add('active');
    let visible = 0;
    document.querySelectorAll('.order-card').forEach(card => {
      const match = key === 'all' || card.dataset.status === key || (key === 'batal' && card.dataset.status === 'dibatalkan');
      card.style.display = match ? 'block' : 'none';
      if (match) visible++;
    });
    document.getElementById('empty-state')?.classList.toggle('hidden', visible > 0);
  };

  document.getElementById('order-search')?.addEventListener('input', function() {
    const q = this.value.toLowerCase();
    let visible = 0;
    document.querySelectorAll('.order-card').forEach(card => {
      const text = card.textContent.toLowerCase();
      const show = !q || text.includes(q);
      card.style.display = show ? 'block' : 'none';
      if (show) visible++;
    });
    document.getElementById('empty-state')?.classList.toggle('hidden', visible > 0);
  });

  // Stagger
  document.querySelectorAll('.order-card').forEach((c, i) => {
    c.style.opacity = '0'; c.style.transform = 'translateY(14px)';
    c.style.transition = `opacity .36s ease ${i*.07}s, transform .36s ease ${i*.07}s`;
    setTimeout(() => { c.style.opacity='1'; c.style.transform='translateY(0)'; }, 50+i*70);
  });
});


/* ---- 500.html ---- */
document.addEventListener('DOMContentLoaded', () => {
  const numEl = document.getElementById('countdown-num');
  const retryBtn = document.getElementById('btn-retry');
  if (!numEl && !retryBtn) return;

  /* ── Auto-retry countdown ────────────────────────────────── */
  let secs = 15;

  const timer = setInterval(() => {
    secs--;
    if (numEl) numEl.textContent = secs;
    if (secs <= 0) {
      clearInterval(timer);
      retryNow();
    }
  }, 1000);

  window.retryNow = function() {
    clearInterval(timer);
    const btn = retryBtn;
    if (btn) {
      btn.disabled = true;
      btn.innerHTML = '<i class="ti ti-loader-2 ti-spin"></i> Memuat ulang...';
    }
    setTimeout(() => window.location.reload(), 500);
  };

  /* ── Error detail toggle ─────────────────────────────────── */
  window.toggleDetail = function() {
    const box     = document.getElementById('error-detail-box');
    const chevron = document.getElementById('detail-chevron');
    const toggle  = document.getElementById('detail-toggle');
    const open    = box.classList.toggle('show');
    chevron.style.transform = open ? 'rotate(180deg)' : '';
    toggle.setAttribute('aria-expanded', open.toString());
  };

});

/* ---- cari.html ---- */
const urlParams = () => new URLSearchParams(window.location.search);
const goTo = (params) => window.location.href = '/cari?' + params.toString();

function doSearch() {
  const p = urlParams(); p.set('q', document.getElementById('search-q').value.trim()); p.delete('page'); goTo(p);
}
function filterCat(btn) {
  const p = urlParams();
  btn.dataset.cat === 'Semua' ? p.delete('kategori') : p.set('kategori', btn.dataset.cat);
  p.delete('sub');
  p.delete('page'); goTo(p);
}
function filterSub(cb) {
  const p = urlParams(); cb.checked ? p.set('sub', cb.value) : p.delete('sub'); p.delete('page'); goTo(p);
}
function filterGem(cb)   { const p = urlParams(); cb.checked ? p.set('hidden_gem','1') : p.delete('hidden_gem'); p.delete('page'); goTo(p); }
function filterPromo(cb) { const p = urlParams(); cb.checked ? p.set('promo','1') : p.delete('promo'); p.delete('page'); goTo(p); }
function filterStok(cb)  { const p = urlParams(); cb.checked ? p.set('stok','1') : p.delete('stok'); p.delete('page'); goTo(p); }
function applyPrice() {
  const p = urlParams();
  const mn = document.getElementById('price-min').value;
  const mx = document.getElementById('price-max').value;
  mn ? p.set('min_price', mn) : p.delete('min_price');
  mx ? p.set('max_price', mx) : p.delete('max_price');
  p.delete('page'); goTo(p);
}
function removeFilter(key) { const p = urlParams(); p.delete(key); p.delete('page'); goTo(p); }
function resetFilters() { window.location.href = '/cari'; }

document.addEventListener('DOMContentLoaded', () => {
  // Search on Enter
  document.getElementById('search-q')?.addEventListener('keydown', e => { if (e.key === 'Enter') doSearch(); });

  // Sort select
  document.getElementById('sort-select')?.addEventListener('change', function() {
    const p = urlParams(); p.set('sort', this.value); p.delete('page'); goTo(p);
  });

  // View toggle
  const grid = document.getElementById('product-grid');
  document.getElementById('btn-grid')?.addEventListener('click', () => {
    grid.classList.remove('list-view');
    document.getElementById('btn-grid').classList.add('active'); document.getElementById('btn-grid').setAttribute('aria-pressed','true');
    document.getElementById('btn-list').classList.remove('active'); document.getElementById('btn-list').setAttribute('aria-pressed','false');
    localStorage.setItem('cari_view','grid');
  });
  document.getElementById('btn-list')?.addEventListener('click', () => {
    grid.classList.add('list-view');
    document.getElementById('btn-list').classList.add('active'); document.getElementById('btn-list').setAttribute('aria-pressed','true');
    document.getElementById('btn-grid').classList.remove('active'); document.getElementById('btn-grid').setAttribute('aria-pressed','false');
    localStorage.setItem('cari_view','list');
  });
  if (localStorage.getItem('cari_view') === 'list' && grid) {
    grid.classList.add('list-view');
    document.getElementById('btn-list')?.classList.add('active');
    document.getElementById('btn-grid')?.classList.remove('active');
  }

  // Mobile sidebar
  const sidebar  = document.getElementById('cari-sidebar');
  const overlay  = document.getElementById('sidebar-overlay');
  const mobileBtn = document.getElementById('mobile-filter-btn');
  function openSidebar()  { sidebar.classList.add('mobile-open'); overlay.classList.add('open'); document.body.style.overflow='hidden'; }
  function closeSidebar() { sidebar.classList.remove('mobile-open'); overlay.classList.remove('open'); document.body.style.overflow=''; }
  mobileBtn?.addEventListener('click', openSidebar);
  overlay?.addEventListener('click', closeSidebar);

  // Card navigation
  document.querySelectorAll('.pc[data-href]').forEach(card => {
    card.addEventListener('click', e => { if (e.target.closest('button')) return; window.location.href = card.dataset.href; });
  });

  // Pagination
  document.querySelectorAll('.page-btn[data-page]').forEach(btn => {
    btn.addEventListener('click', () => { const p = urlParams(); p.set('page', btn.dataset.page); goTo(p); });
  });

  // Stagger animation
  document.querySelectorAll('.pc').forEach((card, i) => {
    card.style.opacity = '0'; card.style.transform = 'translateY(16px)';
    card.style.transition = 'opacity .38s ease, transform .38s ease';
    setTimeout(() => { card.style.opacity='1'; card.style.transform='translateY(0)'; }, 40 + i * 35);
  });
});

/* ---- admin/dashboard.html ---- */
document.addEventListener('DOMContentLoaded', () => {
  if (!document.querySelector('.admin-wrap')) return;

  /* ── Section navigation ─────────────────────────────────── */
  const adminSections = ['overview','pengguna','pedagang','produk','pesanan','gem','model','laporan','kategori'];

  window.adminSection = function(name) {
    adminSections.forEach(s => {
      const el = document.getElementById(`admin-${s}`);
      if (el) el.style.display = s === name ? 'block' : 'none';
    });
    document.querySelectorAll('.admin-nav-item').forEach(btn => {
      btn.classList.remove('active');
      btn.removeAttribute('aria-current');
    });
    const activeTrigger = window.event?.currentTarget;
    activeTrigger?.classList.add('active');
    activeTrigger?.setAttribute('aria-current','page');
    window.scrollTo({ top: 0, behavior: 'smooth' });
  };

  /* ── Live clock ─────────────────────────────────────────── */
  function updateClock() {
    const now = new Date();
    const t = [now.getHours(), now.getMinutes(), now.getSeconds()]
      .map(n => String(n).padStart(2,'0')).join(':');
    const el = document.getElementById('live-clock');
    if (el) el.textContent = t;
  }
  updateClock();
  setInterval(updateClock, 1000);

  /* ── Gem threshold ──────────────────────────────────────── */
  window.updateThreshold = function(val) {
    const v = (val / 100).toFixed(2);
    const d = document.getElementById('threshold-display');
    const l = document.getElementById('threshold-label');
    if (d) d.textContent = v;
    if (l) l.textContent = v;
  };
  window.applyThreshold = function() {
    const val = document.getElementById('gem-threshold').value;
    Toast.show(`Kriteria produk pilihan diperbarui ke ${(val/100).toFixed(2)} ✓`, 'success');
  };

  /* ── Run ML model ───────────────────────────────────────── */
  window.runModel = function() {
    const btn = document.getElementById('btn-run-model');
    if (btn) {
      btn.disabled = true;
      btn.innerHTML = '<i class="ti ti-loader-2 ti-spin"></i> Berjalan...';
    }
    Toast.show('Rekomendasi produk sedang diperbarui...', 'default');
    setTimeout(() => {
      Toast.show('Rekomendasi produk berhasil diperbarui ✓', 'success');
      if (btn) {
        btn.disabled = false;
        btn.innerHTML = '<i class="ti ti-refresh"></i> Perbarui Rekomendasi';
      }
    }, 3000);
  };

  /* ── Cat bar animation ──────────────────────────────────── */
  const catObs = new IntersectionObserver(entries => {
    entries.forEach(e => {
      if (e.isIntersecting) {
        const target = e.target.style.width;
        e.target.style.width = '0';
        setTimeout(() => { e.target.style.width = target; }, 100);
        catObs.unobserve(e.target);
      }
    });
  }, { threshold: 0.3 });
  document.querySelectorAll('.cat-bar-fill').forEach(b => catObs.observe(b));

  /* ── Stat card stagger ──────────────────────────────────── */
  document.querySelectorAll('.stat-card').forEach((c, i) => {
    c.style.opacity = '0';
    c.style.transform = 'translateY(14px)';
    c.style.transition = `opacity .36s ease ${i*.06}s, transform .36s ease ${i*.06}s`;
    setTimeout(() => { c.style.opacity='1'; c.style.transform='translateY(0)'; }, 50+i*60);
  });

  /* ── Period buttons ─────────────────────────────────────── */
  document.querySelectorAll('.admin-nav-item').forEach(btn => {
    if (!btn.onclick) {
      btn.addEventListener('click', function() {
        document.querySelectorAll('.admin-nav-item').forEach(b => {
          b.classList.remove('active');
          b.removeAttribute('aria-current');
        });
        this.classList.add('active');
        this.setAttribute('aria-current','page');
      });
    }
  });

});

/* ---- auth/daftar.html ---- */
document.addEventListener('DOMContentLoaded', () => {
  // Role card toggle
  document.querySelectorAll('.role-card').forEach(card => {
    card.addEventListener('click', () => {
      document.querySelectorAll('.role-card').forEach(c => c.classList.remove('selected'));
      card.classList.add('selected');
      card.querySelector('input[type=radio]').checked = true;
    });
  });

  // Toggle password
  const pwInput = document.getElementById('kata_sandi');
  const pwIcon  = document.getElementById('pw-icon');
  document.getElementById('toggle-pw')?.addEventListener('click', () => {
    const show = pwInput.type === 'password';
    pwInput.type = show ? 'text' : 'password';
    pwIcon.className = show ? 'ti ti-eye-off' : 'ti ti-eye';
  });

  // Password strength
  const bar   = document.getElementById('pw-bar');
  const label = document.getElementById('pw-label');
  pwInput?.addEventListener('input', () => {
    const v = pwInput.value;
    let score = 0;
    if (v.length >= 8)                      score++;
    if (/[A-Z]/.test(v))                   score++;
    if (/[0-9]/.test(v))                   score++;
    if (/[^A-Za-z0-9]/.test(v))            score++;
    const levels = [
      { w:'0%',   bg:'var(--border)',     t:'Masukkan kata sandi' },
      { w:'25%',  bg:'var(--red)',        t:'Lemah' },
      { w:'50%',  bg:'var(--gem)',        t:'Cukup' },
      { w:'75%',  bg:'var(--green-mid)', t:'Baik' },
      { w:'100%', bg:'var(--green)',      t:'Kuat ✓' },
    ];
    const l = levels[v.length === 0 ? 0 : score] || levels[0];
    bar.style.width = l.w; bar.style.background = l.bg; label.textContent = l.t;
    label.style.color = l.bg;
  });

  // Password match
  const konfirm = document.getElementById('konfirmasi');
  const matchErr = document.getElementById('pw-match-err');
  konfirm?.addEventListener('input', () => {
    if (konfirm.value && konfirm.value !== pwInput.value) {
      matchErr.classList.remove('hidden');
      konfirm.style.borderColor = 'var(--red)';
    } else {
      matchErr.classList.add('hidden');
      konfirm.style.borderColor = '';
    }
  });

  // Submit
  document.getElementById('daftar-form')?.addEventListener('submit', function(e) {
    if (konfirm.value !== pwInput.value) {
      e.preventDefault();
      Toast.show('Kata sandi tidak cocok', 'error');
      return;
    }
    const btn = document.getElementById('btn-daftar');
    btn.disabled = true;
    btn.innerHTML = '<i class="ti ti-loader-2 ti-spin"></i> Membuat akun...';
  });
});

/* ---- auth/login.html ---- */
document.addEventListener('DOMContentLoaded', () => {
  // Toggle password visibility
  const input  = document.getElementById('kata_sandi');
  const icon   = document.getElementById('pw-icon');
  document.getElementById('toggle-pw')?.addEventListener('click', () => {
    const show = input.type === 'password';
    input.type = show ? 'text' : 'password';
    icon.className = show ? 'ti ti-eye-off' : 'ti ti-eye';
  });

  // Submit loading state
  document.getElementById('login-form')?.addEventListener('submit', function() {
    const btn = document.getElementById('btn-login');
    btn.disabled = true;
    btn.innerHTML = '<i class="ti ti-loader-2 ti-spin"></i> Memproses...';
  });
});

/* ---- pedagang/dashboard.html ---- */
document.addEventListener('DOMContentLoaded', () => {
  if (!document.querySelector('.dash-wrap')) return;

  /* ── Section navigation ─────────────────────────────────── */
  const sections = ['dashboard','produk','pesanan','gem','tambah','laporan'];

  window.showSection = function(name) {
    sections.forEach(s => {
      const el = document.getElementById(`section-${s}`);
      if (el) el.style.display = s === name ? 'block' : 'none';
    });
    document.querySelectorAll('.dash-nav-item').forEach(btn => {
      btn.classList.remove('active');
      btn.removeAttribute('aria-current');
    });
    const activeBtn = document.querySelector(`.dash-nav-item[data-section="${name}"]`);
    activeBtn?.classList.add('active');
    activeBtn?.setAttribute('aria-current','page');
    window.scrollTo({ top: 0, behavior: 'smooth' });
  };

  /* ── Period buttons (chart) ─────────────────────────────── */
  document.querySelectorAll('.chart-period-btns').forEach(wrap => {
    wrap.querySelectorAll('.period-btn').forEach(btn => {
      btn.addEventListener('click', () => {
        wrap.querySelectorAll('.period-btn').forEach(b => b.classList.remove('active'));
        btn.classList.add('active');
        Toast.show(`Menampilkan data ${btn.textContent}`, 'default');
      });
    });
  });

  /* ── Update order status ────────────────────────────────── */
  window.updateStatus = async function(no, newStatus) {
    Toast.show(`Pesanan ${no} ditandai "${newStatus}" ✓`, 'success');
    // In real app: PATCH /api/pesanan/update
  };

  /* ── Subkategori dynamic load ────────────────────────────── */
  const subMap = {
    '1': ['Cleaning Supplies','Home Fragrance','Waste Management','Cleaning Tools','Paper Products'],
    '2': ['Electrical Supplies','Home Appliances','Household Items'],
    '3': ['Garden Equipment','Gardening Supplies','Garden Tools'],
    '4': ['Cooking Essentials'],
  };
  window.loadSubkategori = function(catId) {
    const sel  = document.getElementById('sel-subkategori');
    const subs = subMap[catId] || [];
    sel.innerHTML = subs.length
      ? subs.map(s => `<option value="${s}">${s}</option>`).join('')
      : '<option value="">Pilih kategori dulu...</option>';
  };

  /* ── Form tambah produk ──────────────────────────────────── */
  document.getElementById('form-tambah')?.addEventListener('submit', function(e) {
    e.preventDefault();
    Toast.show('Produk berhasil ditambahkan! 🎉', 'success');
    setTimeout(() => showSection('produk'), 1000);
  });

  /* ── Bar chart animate ───────────────────────────────────── */
  const bars = document.querySelectorAll('.bar-fill');
  const barObs = new IntersectionObserver(entries => {
    entries.forEach(entry => {
      if (entry.isIntersecting) {
        const h = entry.target.style.height;
        entry.target.style.height = '0';
        requestAnimationFrame(() => {
          setTimeout(() => { entry.target.style.height = h; }, 80);
        });
        barObs.unobserve(entry.target);
      }
    });
  }, { threshold: 0.3 });
  bars.forEach(b => barObs.observe(b));

  /* ── Stagger stat cards ──────────────────────────────────── */
  document.querySelectorAll('.stat-card').forEach((c, i) => {
    c.style.opacity = '0'; c.style.transform = 'translateY(16px)';
    c.style.transition = `opacity .38s ease ${i*.07}s, transform .38s ease ${i*.07}s`;
    setTimeout(() => { c.style.opacity='1'; c.style.transform='translateY(0)'; }, 60 + i*70);
  });

});

/* ---- pembeli/profil.html ---- */
document.addEventListener('DOMContentLoaded', () => {
  window.switchTab = function(name) {
    ['info','security','activity','pref'].forEach(t => {
      document.getElementById(`tab-content-${t}`)?.style && (document.getElementById(`tab-content-${t}`).style.display = t === name ? 'block' : 'none');
      document.getElementById(`tab-${t}`)?.classList.toggle('active', t === name);
    });
  };
  document.getElementById('form-profil')?.addEventListener('submit', e => {
    e.preventDefault();
    Toast.show('Profil berhasil diperbarui ✓', 'success');
  });
  window.gantiSandi = function(e) {
    e.preventDefault();
    const baru = document.getElementById('sandi_baru')?.value;
    const konfirm = document.getElementById('sandi_konfirm')?.value;
    if (baru !== konfirm) { Toast.show('Kata sandi tidak cocok', 'error'); return; }
    if (baru.length < 8)  { Toast.show('Minimal 8 karakter', 'error'); return; }
    Toast.show('Kata sandi berhasil diperbarui ✓', 'success');
  };
  window.konfirmasiHapus = function() {
    if (confirm('Apakah kamu yakin ingin menghapus akun? Tindakan ini tidak bisa dibatalkan.')) {
      Toast.show('Fitur hapus akun memerlukan konfirmasi email', 'error');
    }
  };
});


/* ---- pedagang/tambah_produk.html ---- */
document.addEventListener('DOMContentLoaded', () => {
  if (!document.querySelector('.tp-page')) return;

  /* ── Subkategori map ─────────────────────────────────────── */
  const SUB_MAP = {
    '1': ['Cleaning Supplies','Waste Management','Cleaning Tools','Paper Products','Home Fragrance'],
    '2': ['Electrical Supplies','Home Appliances','Household Items'],
    '3': ['Garden Equipment','Gardening Supplies','Garden Tools'],
    '4': ['Cooking Essentials'],
  };
  window.loadSub = function(catId) {
    const sel  = document.getElementById('id_subkategori');
    const subs = SUB_MAP[catId] || [];
    sel.innerHTML = subs.length
      ? subs.map(s => `<option value="${s}">${s}</option>`).join('')
      : '<option value="">Pilih kategori dulu...</option>';
    updatePreview();
  };

  /* ── Live preview update ─────────────────────────────────── */
  window.updatePreview = function() {
    const nama  = document.getElementById('nama_produk')?.value || 'Nama produk...';
    const harga = parseFloat(document.getElementById('harga_usd')?.value) || 0;
    const sub   = document.getElementById('id_subkategori');
    const subNama = sub?.options[sub.selectedIndex]?.text || 'Subkategori';
    const kat   = document.getElementById('id_kategori');
    const katNama = kat?.options[kat.selectedIndex]?.text || 'Kategori';

    document.getElementById('prev-name').textContent  = nama || 'Nama produk...';
    document.getElementById('prev-price').textContent = `$${harga.toFixed(2)}`;
    document.getElementById('prev-sub').textContent   =
      catNama !== 'Pilih kategori...' ? `${katNama} · ${subNama}` : 'Kategori · Subkategori';

    document.getElementById('prev-img').textContent = '📦';

    // Badges
    const diskon = document.getElementById('diskon')?.value === '1';
    const promo  = document.getElementById('promosi')?.value;
    const badges = document.getElementById('prev-badges');
    let html = '<span class="badge badge-new">Baru</span>';
    if (diskon || promo !== 'Tidak Ada') html += '<span class="badge badge-promo">🏷 Promo</span>';
    badges.innerHTML = html;
  };

  window.updateStockPreview = function(val) {
    const n  = parseInt(val) || 0;
    const el = document.getElementById('prev-stock');
    if (!el) return;
    el.innerHTML = n > 0
      ? `<i class="ti ti-package"></i> Stok: <strong>${n}</strong> unit`
      : `<span style="color:var(--red)"><i class="ti ti-alert-circle"></i> Stok habis</span>`;
  };

  /* ── Char counter ────────────────────────────────────────── */
  window.countChar = function(el, counterId, max) {
    const n   = el.value.length;
    const cnt = document.getElementById(counterId);
    if (!cnt) return;
    cnt.textContent = `${n} / ${max}`;
    cnt.className   = 'field-counter' + (n > max ? ' over' : n > max * .85 ? ' warn' : '');
  };

  /* ── Drag and drop upload ────────────────────────────────── */
  window.handleDrag = function(e, over) {
    e.preventDefault();
    document.getElementById('upload-area')?.classList.toggle('drag-over', over);
  };
  window.handleDrop = function(e) {
    e.preventDefault();
    document.getElementById('upload-area')?.classList.remove('drag-over');
    const files = e.dataTransfer.files;
    if (files.length) previewImages({ files });
  };

  /* ── Image preview ───────────────────────────────────────── */
  window.previewImages = function(input) {
    const grid  = document.getElementById('preview-grid');
    const files = Array.from(input.files || []).slice(0, 5);
    grid.innerHTML = '';
    files.forEach((file, i) => {
      const reader = new FileReader();
      reader.onload = (e) => {
        const item = document.createElement('div');
        item.className = 'preview-item';
        item.innerHTML = `
          <img src="${e.target.result}" alt="Foto ${i+1}"
               style="width:100%;height:100%;object-fit:cover;" />
          <button class="preview-remove" onclick="this.parentElement.remove()"
                  aria-label="Hapus foto ${i+1}" type="button">×</button>
        `;
        grid.appendChild(item);
        if (i === 0) document.getElementById('prev-img').innerHTML =
          `<img src="${e.target.result}" alt="Preview" style="width:100%;height:100%;object-fit:cover;" />`;
      };
      reader.readAsDataURL(file);
    });
  };

  /* ── Shipping option toggle ──────────────────────────────── */
  window.selectShip = function(val, label) {
    label.classList.toggle('checked');
  };

  /* ── Form validation ─────────────────────────────────────── */
  function showErr(id, show) {
    document.getElementById(id)?.classList.toggle('show', show);
    const input = document.getElementById(id.replace('err-',''));
    input?.classList.toggle('error', show);
  }

  function validate() {
    let ok = true;
    const nama  = document.getElementById('nama_produk')?.value.trim();
    const kat   = document.getElementById('id_kategori')?.value;
    const sub   = document.getElementById('id_subkategori')?.value;
    const harga = parseFloat(document.getElementById('harga_usd')?.value);
    const stok  = document.getElementById('stok')?.value;

    if (!nama || nama.length < 3) { showErr('err-nama',  true); ok = false; }
    else showErr('err-nama', false);
    if (!kat)   { showErr('err-kat',   true); ok = false; }
    else showErr('err-kat', false);
    if (!sub)   { showErr('err-sub',   true); ok = false; }
    else showErr('err-sub', false);
    if (!harga || harga <= 0) { showErr('err-harga', true); ok = false; }
    else showErr('err-harga', false);
    if (stok === '' || parseInt(stok) < 0) { showErr('err-stok', true); ok = false; }
    else showErr('err-stok', false);

    return ok;
  }

  document.getElementById('form-tambah')?.addEventListener('submit', function(e) {
    e.preventDefault();
    if (!validate()) {
      Toast.show('Lengkapi semua kolom yang wajib diisi', 'error');
      document.querySelector('.field-error.show')
              ?.closest('.field-group')
              ?.scrollIntoView({ behavior:'smooth', block:'center' });
      return;
    }
    const btn = document.getElementById('btn-save');
    btn.disabled = true;
    btn.innerHTML = '<i class="ti ti-loader-2 ti-spin"></i> Menyimpan...';
    Toast.show('Produk berhasil dipublikasikan! 🎉', 'success');
    setTimeout(() => {
      const dashboardUrl = document.querySelector('.tp-page')?.dataset.dashboardUrl || '/pedagang/dashboard';
      window.location.href = dashboardUrl;
    }, 1200);
  });

  /* ── Save draft ──────────────────────────────────────────── */
  window.saveDraft = function() {
    const nama = document.getElementById('nama_produk')?.value || 'Draft';
    localStorage.setItem('draft_produk', JSON.stringify({
      nama,
      harga:  document.getElementById('harga_usd')?.value,
      stok:   document.getElementById('stok')?.value,
      kat:    document.getElementById('id_kategori')?.value,
      sub:    document.getElementById('id_subkategori')?.value,
      desk:   document.getElementById('deskripsi')?.value,
    }));
    Toast.show(`Draft "${nama}" tersimpan di browser`, 'success');
  };

  /* ── Restore draft ───────────────────────────────────────── */
  const draft = localStorage.getItem('draft_produk');
  if (draft) {
    try {
      const d = JSON.parse(draft);
      if (d.nama) document.getElementById('nama_produk').value = d.nama;
      if (d.harga) document.getElementById('harga_usd').value  = d.harga;
      if (d.stok)  document.getElementById('stok').value       = d.stok;
      if (d.desk)  document.getElementById('deskripsi').value  = d.desk;
      if (d.kat) {
        document.getElementById('id_kategori').value = d.kat;
        loadSub(d.kat);
        if (d.sub) setTimeout(() => {
          document.getElementById('id_subkategori').value = d.sub;
        }, 50);
      }
      updatePreview();
      Toast.show('Draft sebelumnya dipulihkan', 'info');
    } catch { localStorage.removeItem('draft_produk'); }
  }

  /* ── Keyboard shortcut ───────────────────────────────────── */
  document.addEventListener('keydown', e => {
    if ((e.ctrlKey || e.metaKey) && e.key === 's') {
      e.preventDefault();
      saveDraft();
    }
  });

  // Inisialisasi preview
  updatePreview();
});
