/**
 * BidBengaluru — Listings Module
 * Renders property/vehicle cards with filters, bid submission, watchlist, and modal detail view.
 */
import { api } from './api.js';
import { toast, openModal, closeModal } from './app.js';

// ── Taxonomy ──────────────────────────────────────────────────────────────────
const ZONE_META = {
  'ZONE1_MG_ROAD':           { label: 'Zone 1 — MG Road',       color: '#2ecc71', short: 'MG Road' },
  'ZONE2_ELECTRONIC_CITY':   { label: 'Zone 2 — Electronic City', color: '#e67e22', short: 'E-City' },
  'ZONE3_SARJAPUR':          { label: 'Zone 3 — Sarjapur Rd',    color: '#9b59b6', short: 'Sarjapur' },
  'ZONE4_WHITEFIELD':        { label: 'Zone 4 — Whitefield',     color: '#00bcd4', short: 'Whitefield' },
  'ZONE5_DEVANAHALLI':       { label: 'Zone 5 — Devanahalli',    color: '#34495e', short: 'Devanahalli' },
};

const ASSET_GROUP_LABEL = {
  '2_wheeler':        '2-Wheeler',
  '4_wheeler':        'Car / 4-Wheeler',
  'commercial_heavy': 'Commercial Vehicle',
  'residential':      'Residential Property',
  'commercial_land':  'Commercial / Land',
  'land':             'Land',
  'other_assets':     'Other Assets',
};

const ITEM_KIND_LABEL = {
  scooty:             'Scooter / Scooty',
  commuter_bike:      'Commuter Bike',
  sport_cruiser:      'Sport / Cruiser Bike',
  electric_2w:        'Electric Two-Wheeler',
  hatchback:          'Hatchback',
  sedan:              'Sedan',
  suv_muv:            'SUV / MUV',
  luxury_car:         'Luxury Car',
  fleet_taxi:         'Fleet / Taxi Car',
  electric_car:       'Electric Car',
  delivery_van:       'Delivery Van',
  pickup_lcv:         'Pickup / LCV',
  lorry_truck:        'Truck / Lorry',
  bus:                'Bus',
  construction:       'Construction Vehicle',
  flat_apartment:     'Flat / Apartment',
  individual_house:   'Individual House / Villa',
  residential_plot:   'Residential Plot / Site',
  farmhouse:          'Farmhouse',
  row_house:          'Row House',
  office_space:       'Office Space',
  retail_shop:        'Retail Shop / Showroom',
  commercial_building:'Commercial Building',
  industrial_plot:    'Industrial Plot / Shed',
  warehouse:          'Warehouse / Godown',
  // ── NEW land categories ───────────────────────────────────────
  agricultural_land:  'Agricultural Land 🌾',
  industrial_land:    'Industrial Land 🏭',
  land_for_lease:     'Land for Lease 📋',
  vacant_land:        'Vacant Land / Fields 🌿',
  layout_plot:        'Layout Plot / BDA Site',
  converted_land:     'DC Converted Land',
  plant_machinery:    'Plant & Machinery',
  gold_valuables:     'Gold / Valuables',
  equipment:          'Equipment / Tools',
};
// ── Corridor / Direction / Locality taxonomy (5 Bengaluru corridors) ─────────
const CORRIDOR_DATA = {
  'ZONE1_MG_ROAD': {
    label: 'CBD 1 — MG Road (Central Business District)',
    zone_key: 'ZONE1_MG_ROAD',
    directions: {
      'North': ['Cubbon Road','Shivajinagar','Tasker Town','Commercial Street','Infantry Road','Cunningham Road','Vasanth Nagar'],
      'South': ['Brigade Road','Residency Road','Ashok Nagar','Shanthala Nagar','Richmond Town','Langford Town','Shanthi Nagar'],
      'East':  ['Trinity Circle','Ulsoor','Halasuru','Victoria Layout','Austin Town','Cambridge Layout','Indiranagar'],
      'West':  ['Church Street','St. Marks Road','Lavelle Road','Vittal Mallya Road','Kasturba Road','Cubbon Park','Vidhana Soudha'],
    },
  },
  'ZONE2_ELECTRONIC_CITY': {
    label: 'Zone 2 — Electronic City (Hosur Road Corridor)',
    zone_key: 'ZONE2_ELECTRONIC_CITY',
    directions: {
      'North': ['Konappana Agrahara','Singasandra','Kudlu Gate','Bommanahalli'],
      'South': ['Bommasandra Industrial Area','Hebbagodi','Chandapura','Surya City','Attibele'],
      'East':  ['Electronic City Phase 2','Veerasandra','Huskur','Rayasandra','Anekal Road','Dommasandra'],
      'West':  ['Neeladri Nagar','Bettadasanapura','Hulimavu','Begur','Koppa Gate','Jigani'],
    },
  },
  'ZONE3_SARJAPUR': {
    label: 'Zone 3 — Sarjapur Road (ORR–Bellandur to Sarjapur Town)',
    zone_key: 'ZONE3_SARJAPUR',
    directions: {
      'North': ['Kadubeesanahalli','Panathur','Devarabeesanahalli','Marathahalli'],
      'South': ['Haralur Road','Kasavanahalli','Hadosiddapura','Choodasandra','Gattahalli','Kodathi'],
      'East':  ['Carmelaram','Doddakannelli','Kaikondrahalli','Sulikunte','Dommasandra','Sarjapur Town','Chambenahalli'],
      'West':  ['Bellandur','Iblur Junction','Agara','HSR Layout','Jakkasandra','Koramangala'],
    },
  },
  'ZONE4_WHITEFIELD': {
    label: 'Zone 4 — Whitefield (ITPL & EPIP Zone)',
    zone_key: 'ZONE4_WHITEFIELD',
    directions: {
      'North': ['Pattandur Agrahara','Nallurhalli','KR Puram'],
      'South': ['Varthur Kodi','Ramagondanahalli','Siddapura','Borewell Road','Thubarahalli','Gunjur','Varthur'],
      'East':  ['Kadugodi','Hopefarm Junction','Channasandra','Seegehalli','Kannamangala','Soukya Road','Hoskote'],
      'West':  ['Hoodi','Mahadevapura','Brookefield','AECS Layout','Kundalahalli','Doddanekkundi','Garudacharpalya'],
    },
  },
  'ZONE5_DEVANAHALLI': {
    label: 'Zone 5 — Devanahalli (Airport Corridor)',
    zone_key: 'ZONE5_DEVANAHALLI',
    directions: {
      'North': ['Avathi','Nandi Hills','Karahalli'],
      'South': ['Sadahalli Gate','Chikkajala','Bettahalsoor','Vidyanagar Cross','Bagalur','Yelahanka','Jakkur'],
      'East':  ['Devanahalli Town','Boodihal','Budigere Cross','Mandur','Sulibele','Aerospace Park (KIADB)'],
      'West':  ['Rajankunte','Doddaballapur Road','IVC Road','Hegganahalli','Meenakunte'],
    },
  },
};

// Build a flat locality → { zone_key, direction } lookup for card display
const LOCALITY_TO_ZONE = {};
Object.entries(CORRIDOR_DATA).forEach(([zk, corridor]) => {
  Object.entries(corridor.directions).forEach(([dir, locs]) => {
    locs.forEach(loc => {
      LOCALITY_TO_ZONE[loc.toLowerCase()] = { zone_key: zk, direction: dir };
    });
  });
});

const STATUS_CLASS = {
  'Live Bidding':     'live',
  'Upcoming':         'upcoming',
  'EMD Deadline Soon':'emd',
  'H1 Pending':       'h1',
  'Sold':             'sold',
  'Unsold':           'unsold',
};

// ── State ─────────────────────────────────────────────────────────────────────
let allListings = [];
let watchedIds = new Set();
let activeFilters = {};
let currentListingId = null;

// ── Init ──────────────────────────────────────────────────────────────────────
export async function initListings() {
  buildFilterDropdowns();
  _updateCorridorDropdown('');
  _updateDirectionDropdown('', '');
  _updateLocalityDropdown('', '', '');
  bindFilterEvents();
  await loadListings();
  loadWatchlist();
}

// ── Filter UI ─────────────────────────────────────────────────────────────────
function buildFilterDropdowns() {
  const moveType = document.getElementById('filter-move-type');
  const assetGroup = document.getElementById('filter-asset-group');
  const itemKind = document.getElementById('filter-item-kind');
  if (!moveType || !assetGroup || !itemKind) return;

  const moveOptions = [
    ['', 'All Types'],
    ['moveable', 'Vehicles (Moveable)'],
    ['non_moveable', 'Properties (Immovable)'],
  ];
  moveType.innerHTML = moveOptions.map(([v, l]) => `<option value="${v}">${l}</option>`).join('');

  const assetGroups = {
    '': { label: 'All Categories', move: '' },
    '2_wheeler': { label: '2-Wheelers', move: 'moveable' },
    '4_wheeler': { label: 'Cars / 4-Wheelers', move: 'moveable' },
    'commercial_heavy': { label: 'Commercial Vehicles', move: 'moveable' },
    'residential': { label: 'Residential Properties', move: 'non_moveable' },
    'commercial_land': { label: 'Commercial / Land', move: 'non_moveable' },
    'land': { label: 'Land (Agri / Industrial / Lease)', move: 'non_moveable' },
    'other_assets': { label: 'Other Assets', move: '' },
  };

  function updateAssetGroups() {
    const mt = moveType.value;
    assetGroup.innerHTML = '<option value="">All Categories</option>' +
      Object.entries(assetGroups)
        .filter(([k, v]) => k === '' || !mt || v.move === mt)
        .map(([k, v]) => `<option value="${k}">${v.label}</option>`)
        .join('');
    updateItemKinds();
  }

  const kindsByGroup = {
    '2_wheeler': ['scooty','commuter_bike','sport_cruiser','electric_2w'],
    '4_wheeler': ['hatchback','sedan','suv_muv','luxury_car','fleet_taxi','electric_car'],
    'commercial_heavy': ['delivery_van','pickup_lcv','lorry_truck','bus','construction'],
    'residential': ['flat_apartment','individual_house','residential_plot','farmhouse','row_house'],
    'commercial_land': ['office_space','retail_shop','commercial_building','industrial_plot','warehouse'],
    'land': ['agricultural_land','industrial_land','land_for_lease','vacant_land','layout_plot','converted_land'],
    'other_assets': ['plant_machinery','gold_valuables','equipment'],
  };

  function updateItemKinds() {
    const ag = assetGroup.value;
    const kinds = ag ? (kindsByGroup[ag] || []) : Object.values(kindsByGroup).flat();
    itemKind.innerHTML = '<option value="">All Sub-Types</option>' +
      kinds.map(k => `<option value="${k}">${ITEM_KIND_LABEL[k] || k}</option>`).join('');

    // Auto-set move_type when asset_group is chosen — prevents filter conflict
    if (ag && assetGroups[ag]?.move) {
      moveType.value = assetGroups[ag].move;
    } else if (!ag) {
      moveType.value = '';
    }
  }

  moveType.addEventListener('change', updateAssetGroups);
  assetGroup.addEventListener('change', updateItemKinds);

  // When zone changes, update corridor + locality dropdown
  document.getElementById('filter-zone')?.addEventListener('change', function() {
    const zk = this.value;
    _updateCorridorDropdown(zk);
    _updateDirectionDropdown(zk, '');
    _updateLocalityDropdown(zk, '', '');
    const areaInput = document.getElementById('filter-area');
    if (areaInput) areaInput.value = '';
    // Update locality datalist
    const zones = window._ZONES || {};
    const locs = zones[zk]?.localities || [];
    let dl = document.getElementById('locality-datalist');
    if (!dl) {
      dl = document.createElement('datalist');
      dl.id = 'locality-datalist';
      document.body.appendChild(dl);
      if (areaInput) areaInput.setAttribute('list', 'locality-datalist');
    }
    dl.innerHTML = locs.map(l => `<option value="${l}">`).join('');
  });

  document.getElementById('filter-corridor')?.addEventListener('change', function() {
    const zk = document.getElementById('filter-zone')?.value || '';
    _updateDirectionDropdown(zk, this.value);
    _updateLocalityDropdown(zk, this.value, '');
  });

  document.getElementById('filter-direction')?.addEventListener('change', function() {
    const zk  = document.getElementById('filter-zone')?.value || '';
    const cor = document.getElementById('filter-corridor')?.value || '';
    _updateLocalityDropdown(zk, cor, this.value);
  });

  updateAssetGroups();
}

// ── Corridor / Direction / Locality cascade helpers ───────────────────────────
function _updateCorridorDropdown(zoneKey) {
  const el = document.getElementById('filter-corridor');
  if (!el) return;
  el.innerHTML = '<option value="">All Corridors</option>';
  Object.entries(CORRIDOR_DATA).forEach(([zk, cor]) => {
    if (!zoneKey || zoneKey === zk) {
      el.innerHTML += `<option value="${zk}">${cor.label}</option>`;
    }
  });
}

function _updateDirectionDropdown(zoneKey, corridorKey) {
  const el = document.getElementById('filter-direction');
  if (!el) return;
  el.innerHTML = '<option value="">All Directions</option>';
  const dirs = new Set();
  Object.entries(CORRIDOR_DATA).forEach(([zk, cor]) => {
    if (zoneKey && zoneKey !== zk) return;
    if (corridorKey && corridorKey !== zk) return;
    Object.keys(cor.directions).forEach(d => dirs.add(d));
  });
  ['North','South','East','West'].forEach(d => {
    if (dirs.has(d)) el.innerHTML += `<option value="${d}">${d}</option>`;
  });
}

function _updateLocalityDropdown(zoneKey, corridorKey, direction) {
  const el = document.getElementById('filter-locality-select');
  if (!el) return;
  el.innerHTML = '<option value="">All Localities</option>';
  const locs = new Set();
  Object.entries(CORRIDOR_DATA).forEach(([zk, cor]) => {
    if (zoneKey && zoneKey !== zk) return;
    if (corridorKey && corridorKey !== zk) return;
    Object.entries(cor.directions).forEach(([dir, localities]) => {
      if (direction && direction !== dir) return;
      localities.forEach(l => locs.add(l));
    });
  });
  [...locs].sort().forEach(l => {
    el.innerHTML += `<option value="${l}">${l}</option>`;
  });
}

function bindFilterEvents() {
  document.getElementById('btn-apply-filters')?.addEventListener('click', applyFilters);
  document.getElementById('btn-clear-filters')?.addEventListener('click', clearFilters);
  document.getElementById('filter-search')?.addEventListener('input', debounce(applyFilters, 350));
  document.getElementById('filter-watchlist-only')?.addEventListener('change', applyFilters);
  document.getElementById('filter-corridor')?.addEventListener('change', applyFilters);
  document.getElementById('filter-direction')?.addEventListener('change', applyFilters);
  document.getElementById('filter-locality-select')?.addEventListener('change', applyFilters);

  // Zone buttons in hero — use zone_key
  document.querySelectorAll('.zone-btn').forEach((btn) => {
    btn.addEventListener('click', () => {
      document.querySelectorAll('.zone-btn').forEach(b => b.classList.remove('active'));
      btn.classList.add('active');
      const zoneEl = document.getElementById('filter-zone');
      if (zoneEl) zoneEl.value = btn.dataset.zone || '';
      applyFilters();
    });
  });
}

async function applyFilters() {
  const zoneKey     = document.getElementById('filter-zone')?.value || '';
  const corridor    = document.getElementById('filter-corridor')?.value || '';
  const direction   = document.getElementById('filter-direction')?.value || '';
  const locality    = document.getElementById('filter-locality-select')?.value || '';
  const area        = document.getElementById('filter-area')?.value?.trim() || '';
  const moveType    = document.getElementById('filter-move-type')?.value || '';
  const assetGroup  = document.getElementById('filter-asset-group')?.value || '';
  const itemKind    = document.getElementById('filter-item-kind')?.value || '';
  const search      = document.getElementById('filter-search')?.value?.trim().toLowerCase() || '';
  const maxPrice    = parseInt(document.getElementById('filter-max-price')?.value) || 0;
  const watchOnly   = document.getElementById('filter-watchlist-only')?.checked;

  // Auto-derive move_type from asset_group so filter is never conflicted
  const autoMoveType = {
    '2_wheeler': 'moveable', '4_wheeler': 'moveable', 'commercial_heavy': 'moveable',
    'residential': 'non_moveable', 'commercial_land': 'non_moveable', 'land': 'non_moveable',
  }[assetGroup] || moveType;

  activeFilters = {
    zone_key:    zoneKey,
    public_area: area || locality,   // locality-select feeds into public_area search
    move_type:   autoMoveType,
    asset_group: assetGroup,
    item_kind:   itemKind,
  };
  // Remove empty keys so they don't go to backend as filters
  Object.keys(activeFilters).forEach(k => { if (!activeFilters[k]) delete activeFilters[k]; });

  try {
    const data = await api.listings(activeFilters);
    let filtered = data;

    // Client-side: apply corridor, direction, locality from CORRIDOR_DATA
    if (corridor) {
      const corData = CORRIDOR_DATA[corridor];
      if (corData) {
        const allLocsInCorridor = new Set(
          Object.values(corData.directions).flat().map(l => l.toLowerCase())
        );
        filtered = filtered.filter(l =>
          allLocsInCorridor.has((l.public_area || '').toLowerCase()) ||
          Object.values(corData.directions).flat().some(loc =>
            (l.title + ' ' + (l.public_area || '')).toLowerCase().includes(loc.toLowerCase())
          )
        );
      }
    }

    if (direction && corridor) {
      const dirLocs = CORRIDOR_DATA[corridor]?.directions[direction] || [];
      if (dirLocs.length) {
        const dirSet = new Set(dirLocs.map(l => l.toLowerCase()));
        filtered = filtered.filter(l =>
          dirSet.has((l.public_area || '').toLowerCase()) ||
          dirLocs.some(loc =>
            (l.title + ' ' + (l.public_area || '')).toLowerCase().includes(loc.toLowerCase())
          )
        );
      }
    }

    if (locality) {
      filtered = filtered.filter(l =>
        (l.public_area || '').toLowerCase().includes(locality.toLowerCase()) ||
        (l.title || '').toLowerCase().includes(locality.toLowerCase())
      );
    }

    if (search) {
      filtered = filtered.filter(l =>
        (l.title + l.bank_name + l.public_area + l.specs_summary)
          .toLowerCase().includes(search)
      );
    }
    if (maxPrice > 0) {
      filtered = filtered.filter(l => l.base_price <= maxPrice);
    }
    if (watchOnly) {
      filtered = filtered.filter(l => watchedIds.has(l.id));
    }

    allListings = filtered;
    renderListings(filtered);
  } catch (e) {

  try {
    const data = await api.listings(activeFilters);
    let filtered = data;

    if (search) {
      filtered = filtered.filter(l =>
        (l.title + l.bank_name + l.public_area + l.specs_summary)
          .toLowerCase().includes(search)
      );
    }
    if (maxPrice > 0) {
      filtered = filtered.filter(l => l.base_price <= maxPrice);
    }
    if (watchOnly) {
      filtered = filtered.filter(l => watchedIds.has(l.id));
    }

    allListings = filtered;
    renderListings(filtered);
  } catch (e) {
    toast('Could not load listings: ' + e.message, 'error');
  }
}

function clearFilters() {
  ['filter-zone','filter-corridor','filter-direction','filter-locality-select',
   'filter-area','filter-move-type','filter-asset-group','filter-item-kind',
   'filter-search','filter-max-price'].forEach(id => {
    const el = document.getElementById(id);
    if (el) el.value = '';
  });
  document.getElementById('filter-watchlist-only').checked = false;
  document.querySelectorAll('.zone-btn').forEach(b => b.classList.remove('active'));
  // Re-populate corridor/direction/locality with all options
  _updateCorridorDropdown('');
  _updateDirectionDropdown('', '');
  _updateLocalityDropdown('', '', '');
  applyFilters();
}

// ── Load Listings ─────────────────────────────────────────────────────────────
async function loadListings() {
  const grid = document.getElementById('listings-grid');
  if (!grid) return;
  grid.innerHTML = '<div class="text-center" style="padding:40px;"><div class="spinner"></div><p class="text-muted mt-2">Loading listings…</p></div>';
  try {
    allListings = await api.listings();
    renderListings(allListings);
  } catch (e) {
    grid.innerHTML = `<div class="empty-state"><div class="icon">⚠️</div><h3>Could not load listings</h3><p>${e.message}</p></div>`;
  }
}

async function loadWatchlist() {
  const token = localStorage.getItem('bb_token');
  if (!token) return;
  try {
    const items = await api.getWatchlist();
    watchedIds = new Set(items.map(i => i.listing_id));
    // Update star buttons already rendered
    document.querySelectorAll('.watchlist-btn').forEach(btn => {
      if (watchedIds.has(parseInt(btn.dataset.id))) btn.classList.add('saved');
    });
  } catch (e) {}
}

// ── Render Cards ──────────────────────────────────────────────────────────────
function renderListings(listings) {
  const grid = document.getElementById('listings-grid');
  const count = document.getElementById('listings-count');
  if (!grid) return;

  if (count) count.textContent = listings.length;

  if (!listings.length) {
    grid.innerHTML = `<div class="empty-state" style="grid-column:1/-1">
      <div class="icon">🔍</div>
      <h3>No listings found</h3>
      <p>Try different filters or check back later.</p>
    </div>`;
    return;
  }

  grid.innerHTML = listings.map(renderCard).join('');

  // Bind events on new cards
  grid.querySelectorAll('.card-detail-btn').forEach(btn => {
    btn.addEventListener('click', () => openListingModal(parseInt(btn.dataset.id)));
  });
  grid.querySelectorAll('.watchlist-btn').forEach(btn => {
    if (watchedIds.has(parseInt(btn.dataset.id))) btn.classList.add('saved');
    btn.addEventListener('click', (e) => { e.stopPropagation(); toggleWatchlist(btn); });
  });
  grid.querySelectorAll('.bid-btn').forEach(btn => {
    btn.addEventListener('click', () => {
      const id = parseInt(btn.dataset.id);
      const inp = document.getElementById(`bid-input-${id}`);
      placeBid(id, parseInt(inp?.value) || 0);
    });
  });

  // Start countdown timers
  grid.querySelectorAll('[data-countdown]').forEach(el => {
    startCountdown(el, el.dataset.countdown);
  });
}

function renderCard(l) {
  const isLocked = l.location_locked;
  const loc = isLocked
    ? `<span>📍 ${l.location_hint} <span class="chip chip-gold">🔒 Exact address — Subscribe</span></span>`
    : `<span>📍 ${l.exact_address || l.location_hint}</span>`;

  const statusClass = STATUS_CLASS[l.status] || 'upcoming';
  const imgHtml = l.img1
    ? `<img src="${l.img1}" alt="${l.title}" loading="lazy" onerror="this.parentNode.innerHTML=mediaPlaceholder('${l.asset_group}')">`
    : mediaPlaceholder(l.asset_group);

  const isWatched = watchedIds.has(l.id);
  const minBid = (l.highest_bid || l.base_price) + l.min_increment;
  const isBiddable = l.status === 'Live Bidding';

  return `
  <div class="listing-card" id="card-${l.id}">
    <div class="card-media">
      ${imgHtml}
      <span class="status-badge ${statusClass}">${l.status}</span>
      <button class="watchlist-btn ${isWatched ? 'saved' : ''}" data-id="${l.id}" title="Save to watchlist">
        ${isWatched ? '⭐' : '☆'}
      </button>
      <span class="zone-pill" style="background:${(ZONE_META[l.zone_key]?.color) || '#718096'}">
        ${ZONE_META[l.zone_key]?.short || l.public_area || l.zone}
      </span>
    </div>
    <div class="card-body">
      <div class="card-tags">
        <span class="tag tag-blue">${ASSET_GROUP_LABEL[l.asset_group] || l.asset_group}</span>
        <span class="tag tag-gray">${ITEM_KIND_LABEL[l.item_kind] || l.item_kind}</span>
        ${l.power_type === 'electric' ? '<span class="tag tag-green">⚡ Electric</span>' : ''}
        ${l.possession_type === 'Physical' ? '<span class="tag tag-gold">Physical Possession</span>' : '<span class="tag tag-orange">Symbolic</span>'}
        ${_getDirectionTag(l.public_area)}
      </div>
      <div class="card-title">${l.title}</div>
      <div class="card-bank">🏦 ${l.bank_name} &nbsp;·&nbsp; Ref: ${l.notice_code}</div>
      <div class="card-specs">${l.specs_summary}</div>
      <div class="text-muted" style="font-size:12px;">${loc}</div>
      <div class="card-pricing">
        <div class="price-item">
          <label>Reserve Price</label>
          <div class="amount">₹${fmt(l.base_price)}</div>
        </div>
        <div class="price-item">
          <label>Highest Bid</label>
          <div class="amount highest">₹${fmt(l.highest_bid || l.base_price)}</div>
        </div>
        <div class="price-item">
          <label>EMD Amount</label>
          <div class="amount">₹${fmt(l.emd_amount)}</div>
        </div>
        <div class="price-item">
          <label>Min. Increment</label>
          <div class="amount">+₹${fmt(l.min_increment)}</div>
        </div>
      </div>
      <div class="countdown-row">
        <span class="deadline-text">📅 Apply by: ${l.apply_by}</span>
        ${l.closing_at ? `<span class="countdown-box" data-countdown="${l.closing_at}">Loading…</span>` : ''}
      </div>
    </div>
    <div class="card-footer">
      ${isBiddable ? `
        <div class="bid-row">
          <input type="number" class="bid-input" id="bid-input-${l.id}"
            placeholder="₹${fmt(minBid)}+" value="${minBid}" min="${minBid}" step="${l.min_increment}">
          <button class="btn btn-primary btn-sm bid-btn" data-id="${l.id}">Bid</button>
        </div>` : `<span class="text-muted" style="font-size:13px;">${l.status}</span>`}
      <button class="btn btn-outline btn-sm card-detail-btn" data-id="${l.id}">Details</button>
    </div>
  </div>`;
}

function mediaPlaceholder(group) {
  const icon = {
    '2_wheeler': '🛵', '4_wheeler': '🚗', 'commercial_heavy': '🚛',
    'residential': '🏠', 'commercial_land': '🏢', 'other_assets': '🏷️',
  }[group] || '🏷️';
  return `<div class="card-media-placeholder"><div class="icon">${icon}</div><span>No image available</span></div>`;
}

// ── Bid ───────────────────────────────────────────────────────────────────────
async function placeBid(listingId, amount) {
  const token = localStorage.getItem('bb_token');
  if (!token) { toast('Please log in to place a bid.', 'warn'); return; }

  const kyc = localStorage.getItem('bb_kyc');
  if (kyc !== 'verified') {
    toast('KYC verification required before bidding. Go to Login / KYC to complete it.', 'warn'); return;
  }

  const plan = localStorage.getItem('bb_plan') || 'free';
  if (!['pro_auction_pass', 'investor_annual'].includes(plan)) {
    toast('Live bidding requires Pro Auction Pass or Investor Annual. Upgrade your plan.', 'warn'); return;
  }

  if (!amount || amount <= 0) { toast('Enter a valid bid amount.', 'error'); return; }

  const btn = document.querySelector(`.bid-btn[data-id="${listingId}"]`);
  if (btn) { btn.disabled = true; btn.textContent = '…'; }

  try {
    const res = await api.placeBid(listingId, amount, null);
    const msg = res.anti_sniped
      ? `Bid of ₹${fmt(res.highest_bid)} placed! ⏱ Auction extended by 5 minutes (anti-sniping).`
      : `Bid of ₹${fmt(res.highest_bid)} placed!`;
    toast(msg, 'success');

    // Update card
    const card = document.getElementById(`card-${listingId}`);
    if (card) {
      card.querySelectorAll('.amount.highest').forEach(el => el.textContent = `₹${fmt(res.highest_bid)}`);
      const inp = document.getElementById(`bid-input-${listingId}`);
      const listing = allListings.find(l => l.id === listingId);
      if (inp && listing) inp.value = res.highest_bid + listing.min_increment;
    }
  } catch (e) {
    toast(e.message, 'error');
  } finally {
    if (btn) { btn.disabled = false; btn.textContent = 'Bid'; }
  }
}

// ── Watchlist Toggle ──────────────────────────────────────────────────────────
async function toggleWatchlist(btn) {
  const mobile = localStorage.getItem('bb_mobile');
  if (!mobile) { toast('Log in to save listings.', 'warn'); return; }
  const id = parseInt(btn.dataset.id);
  try {
    const res = await api.toggleWatchlist(mobile, id);
    if (res.status === 'saved') {
      watchedIds.add(id); btn.classList.add('saved'); btn.textContent = '⭐';
      toast('Saved to watchlist!', 'success');
    } else {
      watchedIds.delete(id); btn.classList.remove('saved'); btn.textContent = '☆';
      toast('Removed from watchlist.', 'success');
    }
  } catch (e) {
    toast(e.message, 'error');
  }
}

// ── Listing Detail Modal ──────────────────────────────────────────────────────
export async function openListingModal(id) {
  currentListingId = id;
  const modal = document.getElementById('listing-modal');
  if (!modal) return;
  modal.classList.add('open');
  document.getElementById('modal-loading').classList.remove('hidden');
  document.getElementById('modal-content').classList.add('hidden');

  try {
    const [l, bids] = await Promise.all([api.listing(id), api.getBids(id)]);
    renderModal(l, bids);
  } catch (e) {
    toast(e.message, 'error');
    modal.classList.remove('open');
  }
}

function renderModal(l, bids) {
  document.getElementById('modal-loading').classList.add('hidden');
  const content = document.getElementById('modal-content');
  content.classList.remove('hidden');
  document.getElementById('modal-title').textContent = l.title;

  const isLocked = l.location_locked;

  content.innerHTML = `
    <!-- Gallery -->
    <div class="modal-gallery">
      ${l.img1 ? `<img src="${l.img1}" alt="Photo 1">` : '<div style="background:#f4f6fa;border-radius:8px;height:180px;display:flex;align-items:center;justify-content:center;font-size:36px;">📷</div>'}
      ${l.img2 ? `<img src="${l.img2}" alt="Photo 2">` : ''}
    </div>
    ${l.video ? `<video controls style="width:100%;border-radius:8px;margin-bottom:16px;" src="${l.video}"></video>` : ''}

    <!-- Tabs -->
    <div class="modal-tabs">
      <button class="modal-tab active" data-tab="overview">Overview</button>
      <button class="modal-tab" data-tab="sarfaesi">SARFAESI Details</button>
      <button class="modal-tab" data-tab="bids">Bid History</button>
    </div>

    <!-- Overview Tab -->
    <div class="modal-tab-content" id="tab-overview">
      <div class="detail-grid">
        <div class="detail-item"><label>Bank / Institution</label><div class="val">🏦 ${l.bank_name}</div></div>
        <div class="detail-item"><label>Notice Reference</label><div class="val">${l.notice_code}</div></div>
        <div class="detail-item"><label>Authorized Officer</label><div class="val">${l.authorized_officer || '—'}</div></div>
        <div class="detail-item"><label>Asset Type</label><div class="val">${ASSET_GROUP_LABEL[l.asset_group] || l.asset_group} › ${ITEM_KIND_LABEL[l.item_kind] || l.item_kind}</div></div>
        <div class="detail-item"><label>Location</label>
          <div class="val">${isLocked
            ? `${l.location_hint} <span class="chip chip-gold">🔒 Subscribe to unlock exact address</span>`
            : l.exact_address}
          </div>
        </div>
        <div class="detail-item"><label>Zone</label><div class="val">${l.zone}, Bengaluru</div></div>
        <div class="detail-item"><label>Reserve Price</label><div class="val" style="color:var(--brand-blue);font-size:18px;">₹${fmt(l.base_price)}</div></div>
        <div class="detail-item"><label>Current Highest Bid</label><div class="val" style="color:var(--brand-teal);font-size:18px;">₹${fmt(l.highest_bid || l.base_price)}</div></div>
        <div class="detail-item"><label>EMD Required</label><div class="val">₹${fmt(l.emd_amount)}</div></div>
        <div class="detail-item"><label>Min. Bid Increment</label><div class="val">+₹${fmt(l.min_increment)}</div></div>
        <div class="detail-item"><label>Apply By</label><div class="val">📅 ${l.apply_by}</div></div>
        <div class="detail-item"><label>Auction Date</label><div class="val">🗓️ ${l.auction_date}</div></div>
        <div class="detail-item"><label>Possession Type</label><div class="val">${l.possession_type}</div></div>
        <div class="detail-item"><label>e-Auction Provider</label><div class="val">${l.eauction_provider || '—'}</div></div>
      </div>
      <div style="margin-top:16px;">
        <strong>Specifications:</strong>
        <p class="text-muted mt-1">${l.specs_summary}</p>
      </div>
      <div class="mt-3 flex gap-2 flex-wrap">
        <button class="btn btn-primary modal-bid-btn" data-id="${l.id}">Place Bid</button>
        <button class="btn btn-outline watchlist-modal-btn" data-id="${l.id}">
          ${watchedIds.has(l.id) ? '⭐ Saved' : '☆ Save'}
        </button>
        <button class="btn btn-outline" onclick="document.getElementById('enquiry-listing').value=${l.id};showSection('enquiries')">
          📩 Enquire
        </button>
        <button class="btn btn-outline" onclick="bookVisitModal(${l.id})">🏠 Book Inspection</button>
      </div>
    </div>

    <!-- SARFAESI Tab -->
    <div class="modal-tab-content hidden" id="tab-sarfaesi">
      <h4 style="margin-bottom:14px;">Legal & Due-Diligence Checklist</h4>
      ${renderChecklist(l)}
      <div class="detail-grid mt-3">
        <div class="detail-item"><label>Encumbrance Notes</label><div class="val">${l.encumbrance_notes || 'Not specified'}</div></div>
        <div class="detail-item"><label>Tax / Utility Dues</label><div class="val">${l.tax_dues_status || 'Verify independently'}</div></div>
      </div>
      <p class="text-muted mt-2" style="font-size:12px;">
        ⚠️ All buyers are advised to independently verify SARFAESI notices, encumbrance certificates, 
        and title documents before bidding. BidBengaluru does not guarantee title or possession.
      </p>
    </div>

    <!-- Bids Tab -->
    <div class="modal-tab-content hidden" id="tab-bids">
      ${renderBidLog(bids, l)}
    </div>
  `;

  // Tab switching
  content.querySelectorAll('.modal-tab').forEach(tab => {
    tab.addEventListener('click', () => {
      content.querySelectorAll('.modal-tab').forEach(t => t.classList.remove('active'));
      content.querySelectorAll('.modal-tab-content').forEach(c => c.classList.add('hidden'));
      tab.classList.add('active');
      content.querySelector(`#tab-${tab.dataset.tab}`)?.classList.remove('hidden');
    });
  });

  // Bid from modal
  content.querySelector('.modal-bid-btn')?.addEventListener('click', () => {
    closeModal('listing-modal');
    const inp = document.getElementById(`bid-input-${l.id}`);
    if (inp) inp.scrollIntoView({ behavior: 'smooth', block: 'center' });
  });

  content.querySelector('.watchlist-modal-btn')?.addEventListener('click', async (e) => {
    const btn = e.currentTarget;
    const mobile = localStorage.getItem('bb_mobile');
    if (!mobile) { toast('Log in to save.', 'warn'); return; }
    try {
      const res = await api.toggleWatchlist(mobile, l.id);
      if (res.status === 'saved') {
        watchedIds.add(l.id); btn.textContent = '⭐ Saved';
      } else {
        watchedIds.delete(l.id); btn.textContent = '☆ Save';
      }
    } catch (e) { toast(e.message, 'error'); }
  });
}

function renderChecklist(l) {
  const items = [
    { icon: l.possession_type === 'Physical' ? '✅' : '⚠️', cls: l.possession_type === 'Physical' ? 'check-ok' : 'check-warn',
      label: `Possession: ${l.possession_type}`,
      note: l.possession_type === 'Physical' ? 'Bank has physical possession' : 'Symbolic possession — verify independently' },
    { icon: l.encumbrance_notes ? '⚠️' : '✅', cls: l.encumbrance_notes ? 'check-warn' : 'check-ok',
      label: 'Encumbrance / Litigation',
      note: l.encumbrance_notes || 'No encumbrance notes on file' },
    { icon: l.tax_dues_status ? '⚠️' : '✅', cls: l.tax_dues_status ? 'check-warn' : 'check-ok',
      label: 'Tax & Utility Dues',
      note: l.tax_dues_status || 'Verify BBMP / BESCOM dues before bidding' },
    { icon: '⭕', cls: 'check-warn', label: 'EC Verification', note: 'Request Encumbrance Certificate from admin' },
    { icon: '⭕', cls: 'check-warn', label: 'Title Deed / RC', note: 'Available for verified subscribers' },
  ];

  return items.map(i => `
    <div class="checklist-row">
      <span class="check-icon ${i.cls}">${i.icon}</span>
      <div><strong>${i.label}</strong><br><span class="text-muted" style="font-size:12px;">${i.note}</span></div>
    </div>`).join('');
}

function renderBidLog(bids, l) {
  if (!bids.length) {
    return `<div class="empty-state" style="padding:30px 0"><div class="icon">🔨</div><p>No bids yet. Be the first to bid!</p></div>`;
  }
  const myMobile = localStorage.getItem('bb_mobile');
  const rows = bids.map((b, i) => `
    <tr>
      <td>${i === 0 ? '👑 ' : ''}${b.bidder}</td>
      <td><strong>₹${fmt(b.amount)}</strong></td>
      <td>${b.is_proxy ? '<span class="chip chip-gold">Proxy</span>' : 'Manual'}</td>
      <td>${new Date(b.created_at).toLocaleString('en-IN')}</td>
      <td>${b.dispute_flagged
        ? '<span class="chip chip-red">Disputed</span>'
        : `<button class="btn btn-xs btn-outline" onclick="disputeBid(${b.id})">Flag</button>`
      }</td>
    </tr>`).join('');

  return `
    <div class="mb-2">
      <strong>Current Highest Bid:</strong>
      <span style="color:var(--brand-teal);font-size:18px;font-weight:700;margin-left:8px;">₹${fmt(l.highest_bid || l.base_price)}</span>
    </div>
    <table class="bid-log-table">
      <thead><tr><th>Bidder</th><th>Amount</th><th>Type</th><th>Time</th><th>Dispute</th></tr></thead>
      <tbody>${rows}</tbody>
    </table>`;
}

// ── Countdown Timers ──────────────────────────────────────────────────────────
function startCountdown(el, isoDate) {
  function update() {
    const diff = new Date(isoDate) - Date.now();
    if (diff <= 0) { el.textContent = 'ENDED'; el.style.background = '#718096'; return; }
    const h = Math.floor(diff / 3600000);
    const m = Math.floor((diff % 3600000) / 60000);
    const s = Math.floor((diff % 60000) / 1000);
    el.textContent = `${pad(h)}:${pad(m)}:${pad(s)}`;
    if (diff < 300000) el.style.background = 'var(--accent-red)'; // <5 min red
    setTimeout(update, 1000);
  }
  update();
}

// ── Helpers ───────────────────────────────────────────────────────────────────
function fmt(n) { return Number(n || 0).toLocaleString('en-IN'); }
function pad(n) { return String(n).padStart(2, '0'); }
function debounce(fn, ms) {
  let timer;
  return (...args) => { clearTimeout(timer); timer = setTimeout(() => fn(...args), ms); };
}

window.bookVisitModal = async function(listingId) {
  const mobile = localStorage.getItem('bb_mobile');
  if (!mobile) { toast('Log in to book a visit.', 'warn'); return; }
  const date = prompt('Preferred inspection date (YYYY-MM-DD):');
  if (!date) return;
  try {
    await api.bookVisit({ listing_id: listingId, mobile, preferred_date: date });
    toast('Inspection request submitted! Team will confirm.', 'success');
  } catch (e) { toast(e.message, 'error'); }
};

window.disputeBid = async function(bidId) {
  const token = localStorage.getItem('bb_token');
  if (!token) { toast('Log in to flag a dispute.', 'warn'); return; }
  const reason = prompt('Reason for flagging this bid (optional):') ?? '';
  try {
    await api.post(`/api/bids/${bidId}/dispute`, { reason });
    toast('Bid flagged for admin review.', 'success');
  } catch (e) { toast(e.message, 'error'); }
};

// ── Direction tag helper ──────────────────────────────────────────────────────
function _getDirectionTag(area) {
  if (!area) return '';
  const areaLower = area.toLowerCase();
  for (const [loc, info] of Object.entries(LOCALITY_TO_ZONE)) {
    if (areaLower.includes(loc) || loc.includes(areaLower)) {
      const dirColors = { North: 'tag-blue', South: 'tag-green', East: 'tag-gold', West: 'tag-orange' };
      const dirIcons  = { North: '↑', South: '↓', East: '→', West: '←' };
      return `<span class="tag ${dirColors[info.direction] || 'tag-gray'}">${dirIcons[info.direction] || ''} ${info.direction}</span>`;
    }
  }
  return '';
}
