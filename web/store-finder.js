/**
 * "Cheapest Store in My District" Basket Optimizer (Tab 1).
 * Ranks top 5 lowest-cost outlets in the selected district for any custom
 * combination of the 15 tracked staples, using safe DOM helpers only.
 */

import { el, clearEl, fmtRM, fmtPct, fmtDate, isFiniteNum } from './tables.js';

const FRESH_PATTERNS = [
  'fresh',
  'chicken',
  'poultry',
  'ayam',
  'meat',
  'beef',
  'daging',
  'fish',
  'seafood',
  'ikan',
  'udang',
  'sotong',
  'veg',
  'sayur',
  'fruit',
  'buah',
  'egg',
  'telur',
  'produce',
  'cili',
  'tomato',
  'kangkung',
  'sawi',
  'bawang',
  'kubis',
  'timun',
  'halia',
  'lemon',
  'limau',
  'kelapa',
];

const PANTRY_EXPLICIT = ['dry', 'pantry', 'staple', 'grocery', 'ambient', 'packaged'];

function isFreshItem(item) {
  const cat = String(item?.item_category || '').toLowerCase();
  if (cat.includes('fresh')) return true;
  if (PANTRY_EXPLICIT.some((tok) => cat.includes(tok))) return false;
  const hay = `${item?.item_group || ''} ${item?.item || ''}`.toLowerCase();
  return FRESH_PATTERNS.some((tok) => hay.includes(tok));
}

function prefersReducedMotion() {
  return Boolean(
    window.matchMedia && window.matchMedia('(prefers-reduced-motion: reduce)').matches
  );
}

function shortItemName(name) {
  if (!name) return '';
  return String(name)
    .replace(/\s*\([^)]*\)\s*/g, ' ')
    .replace(/\s+/g, ' ')
    .trim();
}

function getPriceFromMap(mapObj, codeKey) {
  if (!mapObj || typeof mapObj !== 'object') return null;
  const val = mapObj[codeKey];
  return isFiniteNum(val) && val > 0 ? val : null;
}

/**
 * Compute ranked top 5 cheapest stores for a district & selected item codes.
 */
export function rankStoresForBasket(district, basketItems, selectedCodes) {
  if (!district || !Array.isArray(district.stores) || !selectedCodes.length) {
    return { ranked: [], minCoverage: 0, usedFallback: false, selectedMedianTotal: 0 };
  }

  const itemLookup = new Map(basketItems.map((it) => [String(it.item_code), it]));
  const selectedKeys = selectedCodes.map(String);
  const N = selectedKeys.length;
  const minCoverage = Math.max(1, Math.ceil(N * 0.6));

  let selectedMedianTotal = 0;
  for (const k of selectedKeys) {
    const med =
      getPriceFromMap(district.item_medians, k) ??
      getPriceFromMap({ [k]: itemLookup.get(k)?.national_median_rm }, k) ??
      0;
    selectedMedianTotal += med;
  }

  const candidates = [];
  for (const store of district.stores) {
    let matchedCount = 0;
    let matchedTotal = 0;
    let medMatchedTotal = 0;
    let maxMatchedTotal = 0;
    const lineItems = [];

    for (const k of selectedKeys) {
      const price = getPriceFromMap(store.prices, k);
      if (price === null) continue;
      const itemMeta = itemLookup.get(k);
      const med =
        getPriceFromMap(district.item_medians, k) ??
        (isFiniteNum(itemMeta?.national_median_rm) ? itemMeta.national_median_rm : price);
      const maxP = Math.max(
        med,
        getPriceFromMap(district.item_maxes, k) ?? med,
        price
      );

      matchedCount += 1;
      matchedTotal += price;
      medMatchedTotal += med;
      maxMatchedTotal += maxP;
      lineItems.push({
        code: k,
        item: itemMeta?.item || k,
        unit: itemMeta?.unit || '',
        price,
        median: med,
        delta: price - med,
      });
    }

    if (matchedCount === 0) continue;

    // Normalize relative to district matched-median basket so missing expensive
    // items never let an incomplete store falsely beat a full-basket store.
    const ratioVsMed = medMatchedTotal > 0 ? matchedTotal / medMatchedTotal : 1;
    const sortScore =
      selectedMedianTotal > 0 ? ratioVsMed * selectedMedianTotal : matchedTotal / matchedCount;

    const saveVsMedRm = medMatchedTotal - matchedTotal;
    const saveVsMedPct = medMatchedTotal > 0 ? (saveVsMedRm / medMatchedTotal) * 100 : 0;
    const saveVsMaxRm = maxMatchedTotal - matchedTotal;
    const saveVsMaxPct = maxMatchedTotal > 0 ? (saveVsMaxRm / maxMatchedTotal) * 100 : 0;

    candidates.push({
      store,
      matchedCount,
      totalSelected: N,
      matchedTotal,
      medMatchedTotal,
      maxMatchedTotal,
      ratioVsMed,
      sortScore,
      saveVsMedRm,
      saveVsMedPct,
      saveVsMaxRm,
      saveVsMaxPct,
      lineItems,
    });
  }

  if (!candidates.length) {
    return { ranked: [], minCoverage, usedFallback: false, selectedMedianTotal };
  }

  const meetsThreshold = candidates.filter((c) => c.matchedCount >= minCoverage);
  let pool = meetsThreshold;
  let usedFallback = false;

  if (!pool.length) {
    usedFallback = true;
    const maxCov = Math.max(...candidates.map((c) => c.matchedCount));
    pool = candidates.filter((c) => c.matchedCount === maxCov);
  }

  pool.sort((a, b) => {
    if (Math.abs(a.sortScore - b.sortScore) > 0.001) return a.sortScore - b.sortScore;
    if (b.matchedCount !== a.matchedCount) return b.matchedCount - a.matchedCount;
    return a.matchedTotal - b.matchedTotal;
  });

  return {
    ranked: pool.slice(0, 5),
    minCoverage,
    usedFallback,
    selectedMedianTotal,
  };
}

/**
 * Initialize Store Basket Optimizer UI inside Tab 1.
 */
export function initStoreFinder(storeData, options = {}) {
  const card = document.getElementById('store-finder-card');
  const distSelect = document.getElementById('store-district-select');
  const chipsWrap = document.getElementById('store-item-chips');
  const summaryEl = document.getElementById('store-basket-summary');
  const resultsEl = document.getElementById('store-finder-results');
  const windowLabel = document.getElementById('store-window-label');
  const presetBtns = document.querySelectorAll('#store-preset-pills [data-preset]');

  if (!card || !distSelect || !chipsWrap || !resultsEl) {
    return { setDistrict: () => {}, redraw: () => {} };
  }

  if (!storeData || !Array.isArray(storeData.districts) || !storeData.districts.length) {
    clearEl(distSelect);
    distSelect.appendChild(el('option', { value: '' }, ['Unavailable']));
    distSelect.disabled = true;
    clearEl(chipsWrap);
    clearEl(resultsEl);
    resultsEl.appendChild(
      el('div', { className: 'store-empty' }, [
        'Store-level optimizer snapshot (./data/store_optimizer.json) is not available right now. Check back after the daily refresh.',
      ])
    );
    if (summaryEl) summaryEl.textContent = 'Store optimizer snapshot unavailable.';
    return { setDistrict: () => {}, redraw: () => {} };
  }

  distSelect.disabled = false;
  const basketItems = Array.isArray(storeData.basket_items) ? storeData.basket_items : [];
  const allCodes = basketItems.map((it) => String(it.item_code));
  const freshCodes = basketItems.filter(isFreshItem).map((it) => String(it.item_code));
  const pantryCodes = basketItems.filter((it) => !isFreshItem(it)).map((it) => String(it.item_code));

  const districtsSorted = [...storeData.districts].sort((a, b) =>
    String(a.display_name || `${a.district}, ${a.state}`).localeCompare(
      String(b.display_name || `${b.district}, ${b.state}`)
    )
  );
  const districtByKey = new Map(districtsSorted.map((d) => [String(d.map_key), d]));

  if (windowLabel && storeData.window?.start) {
    windowLabel.textContent = `Window: ${fmtDate(storeData.window.start)} – ${fmtDate(storeData.window.end)}`;
  }

  // Populate district selector
  clearEl(distSelect);
  for (const d of districtsSorted) {
    const label = d.display_name || `${d.district}, ${d.state}`;
    distSelect.appendChild(
      el('option', { value: String(d.map_key) }, [`${label} (${(d.stores || []).length} stores)`])
    );
  }

  const pickDefaultKey = () => {
    if (options.initialMapKey && districtByKey.has(String(options.initialMapKey))) {
      return String(options.initialMapKey);
    }
    const petaling = districtsSorted.find((d) =>
      String(d.district || '').toLowerCase().includes('petaling')
    );
    return String((petaling || districtsSorted[0]).map_key);
  };

  const state = {
    selectedMapKey: pickDefaultKey(),
    selectedCodes: new Set(allCodes),
    activePreset: 'all',
  };
  distSelect.value = state.selectedMapKey;

  function resolveMapKey(rawKey) {
    if (!rawKey) return null;
    const key = String(rawKey);
    if (districtByKey.has(key)) return key;
    const lower = key.toLowerCase();
    const matched = districtsSorted.find(
      (d) =>
        String(d.map_key || '').toLowerCase() === lower ||
        String(d.display_name || '').toLowerCase() === lower ||
        String(d.district || '').toLowerCase() === lower
    );
    return matched ? String(matched.map_key) : null;
  }

  function syncPresetButtons() {
    presetBtns.forEach((btn) => {
      const active = btn.dataset.preset === state.activePreset;
      btn.classList.toggle('active', active);
      btn.setAttribute('aria-pressed', active ? 'true' : 'false');
    });
  }

  function renderChips() {
    clearEl(chipsWrap);
    for (const it of basketItems) {
      const code = String(it.item_code);
      const selected = state.selectedCodes.has(code);
      chipsWrap.appendChild(
        el(
          'button',
          {
            type: 'button',
            className: `item-chip${selected ? ' is-selected' : ''}`,
            'aria-pressed': selected ? 'true' : 'false',
            title: `${it.item} (${it.unit}) · Nat. median ${fmtRM(it.national_median_rm)}`,
            on: {
              click: () => {
                if (state.selectedCodes.has(code)) {
                  state.selectedCodes.delete(code);
                } else {
                  state.selectedCodes.add(code);
                }
                state.activePreset = inferPreset();
                syncPresetButtons();
                renderChips();
                renderResults();
              },
            },
          },
          [
            el('span', { className: 'item-chip-dot', 'aria-hidden': 'true' }),
            el('span', {}, [shortItemName(it.item)]),
          ]
        )
      );
    }
  }

  function inferPreset() {
    const sel = state.selectedCodes;
    if (sel.size === allCodes.length && allCodes.every((c) => sel.has(c))) return 'all';
    if (freshCodes.length && sel.size === freshCodes.length && freshCodes.every((c) => sel.has(c))) {
      return 'fresh';
    }
    if (pantryCodes.length && sel.size === pantryCodes.length && pantryCodes.every((c) => sel.has(c))) {
      return 'pantry';
    }
    return 'custom';
  }

  function renderResults() {
    clearEl(resultsEl);
    const district = districtByKey.get(state.selectedMapKey);
    const selectedArr = Array.from(state.selectedCodes);

    if (!district) {
      resultsEl.appendChild(
        el('div', { className: 'store-empty' }, ['Select a district to rank cheapest outlets.'])
      );
      return;
    }

    if (!selectedArr.length) {
      if (summaryEl) {
        summaryEl.textContent = `0/${allCodes.length} staples selected — pick at least one item chip above.`;
      }
      resultsEl.appendChild(
        el('div', { className: 'store-empty' }, ['Toggle one or more staple chips above to rank stores.'])
      );
      return;
    }

    const { ranked, minCoverage, usedFallback, selectedMedianTotal } = rankStoresForBasket(
      district,
      basketItems,
      selectedArr
    );

    const distLabel = district.display_name || `${district.district}, ${district.state}`;
    if (summaryEl) {
      summaryEl.textContent =
        `${selectedArr.length}/${allCodes.length} staples selected in ${distLabel} · ` +
        `District median basket: ${fmtRM(selectedMedianTotal)} · ` +
        `Showing top ${ranked.length} of ${(district.stores || []).length} stores`;
    }

    if (!ranked.length) {
      resultsEl.appendChild(
        el('div', { className: 'store-empty' }, [
          `No stores in ${distLabel} reported prices for the selected staples in this window.`,
        ])
      );
      return;
    }

    if (usedFallback) {
      resultsEl.appendChild(
        el('p', { className: 'store-fallback-note' }, [
          `No outlet covered ≥${minCoverage}/${selectedArr.length} selected items; showing highest-coverage stores available in ${distLabel}.`,
        ])
      );
    }

    const grid = el('div', { className: 'store-cards-grid' });
    ranked.forEach((entry, idx) => {
      const s = entry.store;
      const isTop = idx === 0;
      const isFull = entry.matchedCount === entry.totalSelected;

      const medPositive = entry.saveVsMedRm >= 0;
      const maxPositive = entry.saveVsMaxRm >= 0;

      const detailsList = el('ul', { className: 'store-item-list' });
      for (const li of entry.lineItems) {
        const deltaClass = li.delta <= -0.01 ? 'emerald-text' : li.delta >= 0.01 ? 'crimson-text' : 'muted-text';
        const deltaStr =
          Math.abs(li.delta) < 0.01
            ? 'at med'
            : `${li.delta < 0 ? '−' : '+'}${fmtRM(Math.abs(li.delta))}`;
        detailsList.appendChild(
          el('li', {}, [
            el('span', { className: 'store-item-name' }, [`${li.item} (${li.unit})`]),
            el('span', { className: 'mono store-item-price' }, [
              `${fmtRM(li.price)} `,
              el('span', { className: deltaClass }, [`(${deltaStr})`]),
            ]),
          ])
        );
      }

      grid.appendChild(
        el('article', { className: `store-card${isTop ? ' is-top' : ''}` }, [
          el('div', { className: 'store-card-top' }, [
            el('div', { className: 'store-card-badges' }, [
              el('span', { className: `store-rank-badge${isTop ? ' is-gold' : ''}` }, [`#${idx + 1}`]),
              el('span', { className: 'format-pill' }, [s.premise_type || 'Outlet']),
            ]),
            el(
              'span',
              {
                className: `cov-badge${isFull ? ' is-full' : ''}`,
                title: isFull
                  ? 'Carries every selected staple'
                  : 'Normalized vs district median of matched items for fair ranking',
              },
              [`${entry.matchedCount}/${entry.totalSelected} items`]
            ),
          ]),
          el('h4', { className: 'store-card-name' }, [s.premise || 'Unnamed Outlet']),
          el('p', { className: 'store-card-address' }, [s.address || distLabel]),
          el('div', { className: 'store-total-row' }, [
            el('div', {}, [
              el('span', { className: 'store-metric-label' }, [
                isFull ? 'Exact Basket Total' : `Matched Total (${entry.matchedCount} items)`,
              ]),
              el('strong', { className: 'store-total-rm tabular' }, [fmtRM(entry.matchedTotal)]),
            ]),
            !isFull
              ? el('div', { className: 'store-norm-box' }, [
                  el('span', { className: 'store-metric-label' }, ['Est. Full Equiv.']),
                  el('span', { className: 'mono store-norm-val' }, [fmtRM(entry.sortScore)]),
                ])
              : null,
          ]),
          el('div', { className: 'store-savings-grid' }, [
            el('div', { className: 'store-save-cell' }, [
              el('span', { className: 'store-metric-label' }, ['vs. District Median']),
              el('strong', { className: medPositive ? 'emerald-text' : 'crimson-text' }, [
                medPositive
                  ? `Save ${fmtRM(entry.saveVsMedRm)} (${fmtPct(entry.saveVsMedPct, 1)})`
                  : `+${fmtRM(Math.abs(entry.saveVsMedRm))} (${fmtPct(Math.abs(entry.saveVsMedPct), 1)})`,
              ]),
            ]),
            el('div', { className: 'store-save-cell' }, [
              el('span', { className: 'store-metric-label' }, ['vs. Priciest-per-Item']),
              el('strong', { className: maxPositive ? 'emerald-text' : 'muted-text' }, [
                maxPositive
                  ? `Save ${fmtRM(entry.saveVsMaxRm)} (${fmtPct(entry.saveVsMaxPct, 1)})`
                  : '—',
              ]),
            ]),
          ]),
          el('details', { className: 'store-breakdown' }, [
            el('summary', {}, [`Inspect ${entry.matchedCount} item price${entry.matchedCount === 1 ? '' : 's'}`]),
            detailsList,
          ]),
        ])
      );
    });

    resultsEl.appendChild(grid);
  }

  function applyPreset(preset) {
    state.activePreset = preset;
    if (preset === 'all') {
      state.selectedCodes = new Set(allCodes);
    } else if (preset === 'fresh') {
      state.selectedCodes = new Set(freshCodes.length ? freshCodes : allCodes);
    } else if (preset === 'pantry') {
      state.selectedCodes = new Set(pantryCodes.length ? pantryCodes : allCodes);
    }
    syncPresetButtons();
    renderChips();
    renderResults();
  }

  function flashHighlight() {
    card.classList.remove('is-highlighted');
    // Force reflow to re-trigger subtle border highlight
    void card.offsetWidth;
    card.classList.add('is-highlighted');
    setTimeout(() => card.classList.remove('is-highlighted'), 1600);
  }

  function setDistrict(rawKey, { scroll = false, highlight = false, emit = false } = {}) {
    const resolved = resolveMapKey(rawKey);
    if (!resolved) return false;
    state.selectedMapKey = resolved;
    distSelect.value = resolved;
    renderResults();
    if (scroll) {
      card.scrollIntoView({
        behavior: prefersReducedMotion() ? 'auto' : 'smooth',
        block: 'start',
      });
    }
    if (highlight) flashHighlight();
    if (emit && typeof options.onDistrictChange === 'function') {
      options.onDistrictChange(resolved);
    }
    return true;
  }

  // Idempotent single-assignment handlers (safe on Retry re-init)
  presetBtns.forEach((btn) => {
    btn.onclick = () => applyPreset(btn.dataset.preset);
  });
  distSelect.onchange = () => {
    state.selectedMapKey = distSelect.value;
    renderResults();
    if (typeof options.onDistrictChange === 'function') {
      options.onDistrictChange(state.selectedMapKey);
    }
  };

  syncPresetButtons();
  renderChips();
  renderResults();

  return {
    setDistrict,
    getDistrict: () => state.selectedMapKey,
    redraw: renderResults,
  };
}
