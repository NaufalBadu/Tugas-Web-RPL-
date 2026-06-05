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
   7. SIMULATE PAYMENT  (dummy — changes status via PATCH)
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
        Toast.show('Pembayaran berhasil disimulasikan! ✓', 'success');
        setTimeout(() => { window.location.href = data.redirect || '/status-pesanan'; }, 1200);
      } else {
        Toast.show(data.msg || 'Pembayaran gagal', 'error');
        btn.disabled = false;
        btn.innerHTML = '<i class="ti ti-player-play"></i> Simulasikan Pembayaran';
      }
    } catch {
      Toast.show('Koneksi bermasalah', 'error');
      btn.disabled = false;
      btn.innerHTML = '<i class="ti ti-player-play"></i> Simulasikan Pembayaran';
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