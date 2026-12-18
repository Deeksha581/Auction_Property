/**
 * BidBengaluru — Centralized API Client
 * All fetch calls go through here so JWT headers and error handling are consistent.
 */

const API_BASE = '';  // Same origin; change to 'http://localhost:8000' for separate dev server

function getToken() {
  return localStorage.getItem('bb_token') || '';
}

function getHeaders(extra = {}) {
  const h = { 'Content-Type': 'application/json', ...extra };
  const token = getToken();
  if (token) h['Authorization'] = `Bearer ${token}`;
  return h;
}

async function request(method, path, body = null, extraHeaders = {}) {
  const opts = {
    method,
    headers: getHeaders(extraHeaders),
  };
  if (body !== null) opts.body = JSON.stringify(body);

  try {
    const res = await fetch(API_BASE + path, opts);
    const data = await res.json().catch(() => ({}));

    if (!res.ok) {
      const msg = data.detail || data.message || `Error ${res.status}`;
      throw new Error(typeof msg === 'string' ? msg : JSON.stringify(msg));
    }
    return data;
  } catch (err) {
    if (err.message.includes('Failed to fetch') || err.message.includes('NetworkError')) {
      throw new Error('Cannot reach server. Check your connection or try again.');
    }
    throw err;
  }
}

export const api = {
  get:    (path)         => request('GET',    path),
  post:   (path, body)   => request('POST',   path, body),
  patch:  (path, body)   => request('PATCH',  path, body),
  del:    (path)         => request('DELETE', path),

  // Auth
  sendOtp:    (mobile)                  => api.post('/api/auth/send-otp', { mobile }),
  verifyOtp:  (mobile, otp_code)        => api.post('/api/auth/verify-otp', { mobile, otp_code }),
  submitKyc:  (payload)                 => api.post('/api/kyc/submit', payload),
  kycStatus:  (mobile)                  => api.get(`/api/kyc/status/${mobile}`),
  updateProfile: (payload)              => api.patch('/api/auth/profile', payload),
  recordConsent: (mobile, type)         => api.post('/api/consents', { mobile, policy_type: type, policy_version: '1.0' }),

  // Listings
  listings:   (params = {})            => api.get('/api/listings?' + new URLSearchParams(params)),
  listing:    (id)                      => api.get(`/api/listings/${id}`),
  createListing: (body)                 => api.post('/api/listings', body),

  // Bids
  getBids:    (listing_id)              => api.get(`/api/bids/${listing_id}`),
  placeBid:   (listing_id, amount, max) => api.post('/api/bids', { listing_id, amount, max_proxy_amount: max }),
  disputeBid: (bid_id, reason)          => api.post(`/api/bids/${bid_id}/dispute`, { reason }),

  // Subscriptions
  plans:      ()                        => api.get('/api/subscriptions/plans'),
  activatePlan: (mobile, plan_key)      => api.post('/api/subscriptions/activate', { mobile, plan_key }),

  // Payments
  createOrder: (payload)               => api.post('/api/payments/order', payload),
  verifyPayment: (payload)             => api.post('/api/payments/verify', payload),
  paymentHistory: ()                   => api.get('/api/payments/history'),

  // Enquiries
  submitEnquiry: (payload)             => api.post('/api/enquiries', payload),
  bookVisit:    (payload)              => api.post('/api/enquiries/visits', payload),

  // Watchlist
  getWatchlist: ()                     => api.get('/api/watchlist'),
  toggleWatchlist: (mobile, listing_id) => api.post('/api/watchlist/toggle', { mobile, listing_id }),

  // Notifications
  notifications: ()                    => api.get('/api/notifications'),
  markRead:     (id)                   => api.post(`/api/notifications/${id}/read`, {}),
  markAllRead:  ()                     => api.post('/api/notifications/read-all', {}),

  // Stats
  stats:        ()                     => api.get('/api/stats'),
};
