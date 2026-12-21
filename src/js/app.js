/**
 * BidBengaluru — App Bootstrap
 * Initializes all modules, WebSocket, navigation, and global utilities.
 */
import { initListings, openListingModal } from './listings.js';
import { initAuth } from './auth.js';

// ── Global App State ──────────────────────────────────────────────────────────
export const AppState = {
  user: null,
  ws: null,
  wsReconnectTimer: null,
};

// ── Boot ──────────────────────────────────────────────────────────────────────
document.addEventListener('DOMContentLoaded', async () => {
  restoreSession();
  initNav();
  initWebSocket();
  initLangToggle();
  await initStats();
  // Load zone data for locality autocomplete
  fetch('/api/zones').then(r => r.json()).then(zones => {
    window._ZONES = {};
    zones.forEach(z => { window._ZONES[z.key] = z; });
  }).catch(() => {});
  initListings();
  initAuth();
  initEnquiryForm();
  initSubscriptions();
  initMyActivity();
  initHeroTicker();
});

// ── Session Restore ───────────────────────────────────────────────────────────
function restoreSession() {
  const token = localStorage.getItem('bb_token');
  const mobile = localStorage.getItem('bb_mobile');
  const role = localStorage.getItem('bb_role');
  const kyc = localStorage.getItem('bb_kyc');
  const plan = localStorage.getItem('bb_plan');
  const name = localStorage.getItem('bb_name');

  if (token && mobile) {
    AppState.user = { token, mobile, role, kyc_status: kyc, active_plan: plan, full_name: name };
    updateNavUser(AppState.user);
  }
}

export function updateNavUser(user) {
  AppState.user = user;
  const info = document.getElementById('nav-user-info');
  const loginBtn = document.getElementById('nav-login-btn');
  if (!info) return;

  if (user?.mobile) {
    info.classList.remove('hidden');
    if (loginBtn) loginBtn.classList.add('hidden');
    info.querySelector('.user-mobile-display').textContent = user.mobile;

    const kycBadge = info.querySelector('.kyc-badge');
    const kycStatus = user.kyc_status || 'not_started';
    kycBadge.textContent = {
      verified: 'KYC ✓', under_review: 'KYC ⏳', not_started: 'KYC ⭕',
      flagged: 'KYC ⚠', pending: 'KYC ⏳',
    }[kycStatus] || 'KYC ⭕';
    kycBadge.className = `kyc-badge ${kycStatus}`;

    // Show admin link
    if (['admin','staff'].includes(user.role)) {
      document.getElementById('nav-admin-link')?.classList.remove('hidden');
    }

    loadNotifications();
  } else {
    info.classList.add('hidden');
    if (loginBtn) loginBtn.classList.remove('hidden');
  }
}

// ── Navigation ────────────────────────────────────────────────────────────────
function initNav() {
  document.getElementById('hamburger')?.addEventListener('click', () => {
    document.querySelector('.nav-links')?.classList.toggle('open');
  });

  document.querySelectorAll('[data-section]').forEach(el => {
    el.addEventListener('click', (e) => {
      e.preventDefault();
      showSection(el.dataset.section);
    });
  });

  // Zone buttons and Direction buttons
  document.querySelectorAll('.zone-btn[data-zone]').forEach(btn => {
    btn.addEventListener('click', () => {
      document.querySelectorAll('.zone-btn[data-zone]').forEach(b => b.classList.remove('active'));
      btn.classList.add('active');
      const zoneEl = document.getElementById('filter-zone');
      if (zoneEl) zoneEl.value = btn.dataset.zone || '';
      zoneEl?.dispatchEvent(new Event('change'));
    });
  });

  document.querySelectorAll('.dir-btn[data-dir]').forEach(btn => {
    btn.addEventListener('click', () => {
      document.querySelectorAll('.dir-btn[data-dir]').forEach(b => b.classList.remove('active'));
      btn.classList.add('active');
      const dirEl = document.getElementById('filter-direction');
      if (dirEl) { dirEl.value = btn.dataset.dir || ''; dirEl.dispatchEvent(new Event('change')); }
    });
  });

  // Modals
  document.querySelectorAll('.modal-overlay').forEach(overlay => {
    overlay.addEventListener('click', (e) => {
      if (e.target === overlay) overlay.classList.remove('open');
    });
  });
  document.querySelectorAll('.modal-close').forEach(btn => {
    btn.addEventListener('click', () => btn.closest('.modal-overlay')?.classList.remove('open'));
  });
}

export function showSection(id) {
  document.querySelectorAll('.main-section').forEach(s => {
    s.classList.toggle('hidden', s.id !== `section-${id}`);
  });
  document.querySelectorAll('.nav-links a[data-section]').forEach(a => {
    a.classList.toggle('active', a.dataset.section === id);
  });
  window.scrollTo({ top: 0, behavior: 'smooth' });
}

export function openModal(id) {
  document.getElementById(id)?.classList.add('open');
}
export function closeModal(id) {
  document.getElementById(id)?.classList.remove('open');
}

// ── WebSocket ─────────────────────────────────────────────────────────────────
function initWebSocket() {
  const proto = location.protocol === 'https:' ? 'wss' : 'ws';
  const wsUrl = `${proto}://${location.host}/ws`;

  function connect() {
    const ws = new WebSocket(wsUrl);
    AppState.ws = ws;

    ws.onopen = () => {
      clearTimeout(AppState.wsReconnectTimer);
      // Keep-alive ping every 30s
      setInterval(() => ws.readyState === WebSocket.OPEN && ws.send(JSON.stringify({ type: 'ping' })), 30000);
    };

    ws.onmessage = (e) => {
      try {
        const msg = JSON.parse(e.data);

        if (msg.type === 'visitor_count') {
          document.querySelectorAll('.live-visitor-count').forEach(el => el.textContent = msg.count);
        }

        if (msg.type === 'ticker_update') {
          fetch('/api/listings/ticker').then(r => r.json()).then(items => {
            const track = document.getElementById('ticker-track');
            if (track && items.length) {
              const icons = { residential:'🏠', commercial_land:'🏢', land:'🌾', '2_wheeler':'🛵', '4_wheeler':'🚗', commercial_heavy:'🚛', other_assets:'🏷️' };
              const fmt = n => Number(n||0).toLocaleString('en-IN');
              const html = items.map(l => `<span>${icons[l.asset_group]||'🏷️'} <strong>${l.title}</strong> · ₹${fmt(l.base_price)} · ${l.bank_name} · ${l.public_area||''} 📅 ${l.auction_date||''}</span>`).join('');
              track.innerHTML = html + html;
            }
          }).catch(()=>{});
          toast(`${msg.new || 0} new + ${msg.updated || 0} updated listings synced from portal`, 'info');
        }

        if (msg.type === 'new_bid') {
          const el = document.querySelector(`#card-${msg.listing_id} .amount.highest`);
          if (el) el.textContent = `₹${Number(msg.amount).toLocaleString('en-IN')}`;
          toast(`New bid of ₹${Number(msg.amount).toLocaleString('en-IN')} on listing #${msg.listing_id}`, 'info');
        }

      } catch {}
    };

    ws.onclose = () => {
      AppState.wsReconnectTimer = setTimeout(connect, 4000);
    };
  }

  connect();
}

// ── Stats ─────────────────────────────────────────────────────────────────────
async function initStats() {
  try {
    const stats = await fetch('/api/stats').then(r => r.json());
    document.querySelectorAll('.stat-listings').forEach(el => el.textContent = stats.listings_count);
    document.querySelectorAll('.stat-live').forEach(el => el.textContent = stats.live_listings);
    document.querySelectorAll('.stat-enquiries').forEach(el => el.textContent = stats.enquiries_count);
    document.querySelectorAll('.stat-users').forEach(el => el.textContent = stats.users_count);
  } catch {}
}

// ── Toast Notifications ───────────────────────────────────────────────────────
export function toast(message, type = 'info', duration = 4500) {
  const container = document.getElementById('toast-container');
  if (!container) return;
  const el = document.createElement('div');
  el.className = `toast ${type}`;
  const icon = { success: '✅', error: '❌', warn: '⚠️', info: 'ℹ️' }[type] || 'ℹ️';
  el.innerHTML = `<div class="toast-title">${icon} ${message}</div>`;
  container.appendChild(el);
  setTimeout(() => { el.style.opacity = '0'; el.style.transform = 'translateX(40px)'; setTimeout(() => el.remove(), 300); }, duration);
}

// ── Language Toggle ───────────────────────────────────────────────────────────
const LANG = {
  en: {
    'hero-title': 'Bank Auction Properties & Assets — <span>Bengaluru</span>',
    'hero-sub': 'Verified SARFAESI notices · Live bidding · Properties, Cars & Two-Wheelers across all Bengaluru zones',
  },
  kn: {
    'hero-title': 'ಬ್ಯಾಂಕ್ ಹರಾಜು ಆಸ್ತಿ ಮತ್ತು ವಾಹನ — <span>ಬೆಂಗಳೂರು</span>',
    'hero-sub': 'ಎಲ್ಲ ವಲಯಗಳ SARFAESI ನೋಟೀಸ್ · ನೇರ ಬಿಡ್ · ಮನೆ, ಕಾರು, ದ್ವಿಚಕ್ರ ವಾಹನ',
  },
};

function initLangToggle() {
  document.querySelectorAll('.lang-btn').forEach(btn => {
    btn.addEventListener('click', () => {
      const lang = btn.dataset.lang;
      document.querySelectorAll('.lang-btn').forEach(b => b.classList.toggle('active', b.dataset.lang === lang));
      applyLang(lang);
      localStorage.setItem('bb_lang', lang);
    });
  });
  applyLang(localStorage.getItem('bb_lang') || 'en');
}

function applyLang(lang) {
  const data = LANG[lang];
  if (!data) return;
  for (const [id, html] of Object.entries(data)) {
    const el = document.getElementById(id);
    if (el) el.innerHTML = html;
  }
}

// ── Enquiry Form ──────────────────────────────────────────────────────────────
function initEnquiryForm() {
  const form = document.getElementById('enquiry-form');
  if (!form) return;
  form.addEventListener('submit', async (e) => {
    e.preventDefault();
    const btn = form.querySelector('[type=submit]');
    btn.disabled = true; btn.textContent = 'Sending…';
    const payload = {
      listing_id: parseInt(document.getElementById('enquiry-listing')?.value) || null,
      buyer_name: document.getElementById('enq-name').value.trim(),
      buyer_phone: document.getElementById('enq-phone').value.trim(),
      buyer_email: document.getElementById('enq-email').value.trim(),
      lead_source: document.getElementById('enq-source').value,
      needs_loan: document.getElementById('enq-loan').checked ? 1 : 0,
      note: document.getElementById('enq-note').value.trim(),
    };
    try {
      await fetch('/api/enquiries', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(payload),
      }).then(r => { if (!r.ok) throw new Error('Submission failed'); return r.json(); });
      toast('Enquiry submitted! Our team will contact you soon.', 'success');
      form.reset();
    } catch (err) {
      toast(err.message, 'error');
    } finally {
      btn.disabled = false; btn.textContent = 'Submit Enquiry';
    }
  });
}

// ── Subscriptions & EMD Payment ───────────────────────────────────────────────
async function initSubscriptions() {
  // Plan subscription buttons
  document.querySelectorAll('.plan-subscribe-btn').forEach(btn => {
    btn.addEventListener('click', async () => {
      const mobile = localStorage.getItem('bb_mobile');
      if (!mobile) { toast('Log in first to subscribe.', 'warn'); return; }
      const planKey = btn.dataset.plan;
      const price = parseInt(btn.dataset.price);

      btn.disabled = true; btn.textContent = 'Processing…';
      try {
        const orderRes = await fetch('/api/payments/order', {
          method: 'POST',
          headers: { 'Content-Type': 'application/json', 'Authorization': `Bearer ${localStorage.getItem('bb_token')}` },
          body: JSON.stringify({ mobile, purpose: 'subscription', plan_key: planKey, amount_inr: price, method: 'Razorpay' }),
        }).then(r => r.json());

        if (orderRes.demo_mode) {
          localStorage.setItem('bb_plan', planKey);
          toast(`${planKey.replace(/_/g,' ')} plan activated! (Demo mode)`, 'success');
          btn.textContent = '✓ Active';
        } else {
          launchRazorpay(orderRes, mobile, planKey);
          btn.disabled = false; btn.textContent = 'Subscribe';
        }
      } catch (e) {
        toast(e.message, 'error');
        btn.disabled = false; btn.textContent = 'Subscribe';
      }
    });
  });

  // EMD / Registration fee payment button
  document.getElementById('btn-pay-emd')?.addEventListener('click', async () => {
    const mobile = localStorage.getItem('bb_mobile');
    if (!mobile) { toast('Log in first to pay EMD.', 'warn'); return; }

    const noticeCode = document.getElementById('emd-notice-code')?.value?.trim();
    const purpose    = document.getElementById('emd-purpose')?.value || 'emd';
    const amount     = parseInt(document.getElementById('emd-amount')?.value);

    if (!noticeCode) { toast('Enter the listing notice / reference code.', 'error'); return; }
    if (!amount || amount < 1000) { toast('Enter a valid amount (minimum ₹1,000).', 'error'); return; }

    const btn = document.getElementById('btn-pay-emd');
    btn.disabled = true; btn.textContent = 'Processing…';

    try {
      const orderRes = await fetch('/api/payments/order', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json', 'Authorization': `Bearer ${localStorage.getItem('bb_token')}` },
        body: JSON.stringify({
          mobile, purpose, plan_key: '', amount_inr: amount, method: 'Razorpay',
          listing_id: null,  // notice_code is for reference; listing_id resolved if needed
        }),
      }).then(r => r.json());

      if (orderRes.demo_mode) {
        toast(`${purpose.toUpperCase()} payment of ₹${amount.toLocaleString('en-IN')} recorded for ${noticeCode} (Demo mode)`, 'success');
        document.getElementById('emd-notice-code').value = '';
        document.getElementById('emd-amount').value = '';
      } else {
        launchRazorpay(orderRes, mobile, purpose);
      }
    } catch (e) {
      toast(e.message, 'error');
    } finally {
      btn.disabled = false; btn.textContent = 'Pay Now';
    }
  });
}

function launchRazorpay(order, mobile, planKey) {
  const options = {
    key: order.razorpay_key,
    amount: order.amount_inr * 100,
    currency: 'INR',
    name: 'BidBengaluru',
    description: `${planKey} Subscription`,
    order_id: order.order_id,
    prefill: { contact: mobile },
    theme: { color: '#1a3a6b' },
    handler: async (response) => {
      try {
        await fetch('/api/payments/verify', {
          method: 'POST',
          headers: { 'Content-Type': 'application/json', 'Authorization': `Bearer ${localStorage.getItem('bb_token')}` },
          body: JSON.stringify({
            razorpay_order_id: response.razorpay_order_id,
            razorpay_payment_id: response.razorpay_payment_id,
            razorpay_signature: response.razorpay_signature,
          }),
        });
        localStorage.setItem('bb_plan', planKey);
        toast('Payment successful! Plan activated.', 'success');
      } catch (e) { toast('Payment verification failed. Contact support.', 'error'); }
    },
  };
  if (window.Razorpay) new window.Razorpay(options).open();
  else toast('Razorpay not loaded. Try refreshing.', 'error');
}

// ── My Activity ───────────────────────────────────────────────────────────────
function initMyActivity() {
  document.getElementById('btn-load-activity')?.addEventListener('click', loadMyActivity);
}

async function loadMyActivity() {
  const mobile = localStorage.getItem('bb_mobile');
  if (!mobile) { toast('Log in first.', 'warn'); return; }
  try {
    const [watchlist, payments] = await Promise.all([
      fetch('/api/watchlist', { headers: { 'Authorization': `Bearer ${localStorage.getItem('bb_token')}` } }).then(r => r.json()),
      fetch('/api/payments/history', { headers: { 'Authorization': `Bearer ${localStorage.getItem('bb_token')}` } }).then(r => r.json()),
    ]);

    const wl = document.getElementById('activity-watchlist');
    if (wl) {
      wl.innerHTML = watchlist.length
        ? watchlist.map(l => `<div class="flex gap-2 mb-2 p-2" style="border:1px solid var(--border);border-radius:8px;">
            <div class="flex-col flex-1">
              <strong>${l.title}</strong>
              <span class="text-muted" style="font-size:12px;">₹${Number(l.base_price).toLocaleString('en-IN')} · ${l.status}</span>
            </div>
            <button class="btn btn-sm btn-outline" onclick="openListingModal(${l.listing_id})">View</button>
          </div>`).join('')
        : '<p class="text-muted">No saved listings.</p>';
    }

    const ph = document.getElementById('activity-payments');
    if (ph) {
      ph.innerHTML = payments.length
        ? payments.map(p => `<div class="flex gap-2 mb-2 p-2" style="border:1px solid var(--border);border-radius:8px;">
            <div class="flex-col flex-1">
              <strong>${p.purpose}</strong> — ₹${Number(p.amount_inr).toLocaleString('en-IN')}
              <span class="chip ${p.status === 'paid' || p.status === 'paid_demo' ? 'chip-green' : 'chip-gray'}">${p.status}</span>
              <span class="text-muted" style="font-size:12px;">${new Date(p.created_at).toLocaleString('en-IN')}</span>
            </div>
          </div>`).join('')
        : '<p class="text-muted">No payment history.</p>';
    }

    // Populate KYC & legal status from stored session + live API
    const kycStatusEl  = document.getElementById('activity-kyc-status');
    const legalStatusEl = document.getElementById('activity-legal-status');
    if (kycStatusEl)  kycStatusEl.textContent  = localStorage.getItem('bb_kyc') || 'not_started';
    if (legalStatusEl) legalStatusEl.textContent = '—';

    // Refresh from server
    try {
      const kycData = await fetch(`/api/kyc/status/${mobile}`).then(r => r.json());
      if (kycStatusEl)  kycStatusEl.textContent  = kycData.kyc_status || 'not_started';
      if (legalStatusEl) legalStatusEl.textContent = kycData.legal_check_status || 'not_started';
    } catch {}

  } catch (e) { toast(e.message, 'error'); }
}

// Make openListingModal accessible to inline onclick handlers
window.openListingModal = openListingModal;
// Make showSection accessible to inline onclick handlers (used in listing modal Enquire button)
window.showSection = showSection;

// ── Notifications ─────────────────────────────────────────────────────────────
async function loadNotifications() {
  try {
    const items = await fetch('/api/notifications', {
      headers: { 'Authorization': `Bearer ${localStorage.getItem('bb_token')}` },
    }).then(r => r.json());

    const unread = items.filter(n => !n.read_at).length;
    const badge = document.getElementById('notif-count');
    if (badge) {
      badge.textContent = unread;
      badge.style.display = unread > 0 ? 'flex' : 'none';
    }

    const list = document.getElementById('notif-list');
    if (list) {
      list.innerHTML = items.length
        ? items.map(n => `
            <div class="notif-item ${n.read_at ? '' : 'unread'}" data-id="${n.id}">
              <div class="notif-title">${n.title}</div>
              <div class="notif-body">${n.body}</div>
              <div class="notif-time">${new Date(n.created_at).toLocaleString('en-IN')}</div>
            </div>`).join('')
        : '<div class="notif-item text-muted">No notifications.</div>';

      list.querySelectorAll('.notif-item[data-id]').forEach(el => {
        el.addEventListener('click', async () => {
          if (!el.classList.contains('unread')) return;
          el.classList.remove('unread');
          await fetch(`/api/notifications/${el.dataset.id}/read`, {
            method: 'POST',
            headers: { 'Authorization': `Bearer ${localStorage.getItem('bb_token')}` },
          });
          if (badge) badge.textContent = Math.max(0, parseInt(badge.textContent) - 1);
        });
      });
    }
  } catch {}
}

// ── Hero Ticker ───────────────────────────────────────────────────────────────
async function initHeroTicker() {
  await _loadTicker();
}

async function _loadTicker() {
  const track = document.getElementById('ticker-track');
  if (!track) return;

  let items = [];
  try {
    items = await fetch('/api/listings/ticker').then(r => r.json());
  } catch {}

  // Fallback static items if API not ready
  if (!items.length) {
    items = [
      { title: 'Swaghat Layout G+2 House', bank_name: 'Canara Bank', area: 'Vidyaranyapura', base_price: 16200000, auction_date: '02 Jan 2027', asset_group: 'residential' },
      { title: 'Scooty (Petrol)', bank_name: 'ICICI Bank', area: 'Hebbal', base_price: 48000, auction_date: '24 Dec 2026', asset_group: '2_wheeler' },
      { title: 'Agricultural Land', bank_name: 'SBI', area: 'Devanahalli', base_price: 4200000, auction_date: '20 Jan 2027', asset_group: 'land' },
    ];
  }

  _renderTicker(track, items);
}

function _renderTicker(track, items) {
  const icons = {
    residential: '🏠', commercial_land: '🏢', land: '🌾',
    '2_wheeler': '🛵', '4_wheeler': '🚗', commercial_heavy: '🚛', other_assets: '🏷️',
  };
  const fmt = n => Number(n || 0).toLocaleString('en-IN');

  const html = items.map(l => {
    const icon = icons[l.asset_group] || '🏷️';
    const price = l.base_price ? `₹${fmt(l.base_price)}` : '';
    const date = l.auction_date ? `📅 ${l.auction_date}` : '';
    const area = l.public_area || l.area || '';
    return `<span>${icon} <strong>${l.title}</strong> ${price ? '· ' + price : ''} · ${l.bank_name} · ${area} ${date}</span>`;
  }).join('');

  // Duplicate for seamless loop
  track.innerHTML = html + html;
}

// Listen for WebSocket ticker_update — handled inline in initWebSocket above
