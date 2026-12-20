/**
 * Malaysia Cost-of-Living Lab — Main Application Orchestrator
 *
 * Manages:
 * - 2-state dark/light theme toggle (meta[name="color-scheme"] + localStorage + OS sync)
 * - Accessible horizontally scrollable tabs (focusgroup + keyboard fallback + beforematch)
 * - Relative JSON data fetches (./data/*.json) compatible with GitHub Pages subpaths
 * - All 4 analytics tabs with safe DOM rendering (zero unsanitized innerHTML)
 */

import {
  el,
  clearEl,
  fmtNum,
  fmtRM,
  fmtPct,
  fmtSignedPct,
  fmtPValue,
  fmtDate,
  fmtShortMonth,
  isFiniteNum,
  initSortableTable,
  reapplyCurrentSort,
  renderEmptyRow,
} from './tables.js';

import {
  registerChartRetheme,
  rethemeAllCharts,
  resizeChartsInPanel,
  renderMacroScatter,
  renderFormatIndexChart,
  renderItemFormatChart,
  renderItemStateChart,
  renderCpiTrendChart,
  renderCpiDivisionsChart,
  renderCpiStatesChart,
  renderCpiStateTrendChart,
  renderFuelHistoryChart,
} from './charts.js';

import { initFuelCalculator } from './fuel-calc.js';

const STORAGE_KEY = 'color-scheme';
const TAB_IDS = ['tab-grocery', 'tab-cpi', 'tab-fuel', 'tab-alerts'];
const HASH_TO_TAB = {
  grocery: 'tab-grocery',
  cpi: 'tab-cpi',
  fuel: 'tab-fuel',
  alerts: 'tab-alerts',
};
const TAB_TO_HASH = {
  'tab-grocery': 'grocery',
  'tab-cpi': 'cpi',
  'tab-fuel': 'fuel',
  'tab-alerts': 'alerts',
};

const appState = {
  data: {
    metadata: null,
    districtMacro: null,
    crossStore: null,
    cpiMacro: null,
    fuelSubsidy: null,
    anomalies: null,
  },
  macroMetric: 'income_median_2024',
  macroStateFilter: 'ALL',
  selectedItemCode: null,
  districtSearch: '',
  districtTableState: 'ALL',
  cpiMode: 'yoy',
  selectedCpiState: null,
  alertSeverity: 'ALL',
  alertState: 'ALL',
  alertGroup: 'ALL',
  alertSearch: '',
  fuelCalcHandle: null,
  bound: { tab1: false, tab2: false, tab4: false },
};

/* ==========================================================================
   1. Dark Mode Toggle Controller
   ========================================================================== */
function getMetaSchemeEl() {
  return document.querySelector('meta[name="color-scheme"]');
}

function getOsScheme() {
  return window.matchMedia && window.matchMedia('(prefers-color-scheme: dark)').matches
    ? 'dark'
    : 'light';
}

function getRenderedScheme() {
  const meta = getMetaSchemeEl();
  const content = meta ? meta.getAttribute('content') : 'light dark';
  if (content === 'dark' || content === 'light') return content;
  return getOsScheme();
}

function updateThemeButtonLabel() {
  const rendered = getRenderedScheme();
  const btn = document.getElementById('theme-toggle');
  const label = document.getElementById('theme-label');
  const target = rendered === 'dark' ? 'light' : 'dark';
  if (label) label.textContent = target === 'dark' ? 'Dark' : 'Light';
  if (btn) btn.setAttribute('aria-label', `Switch to ${target} theme`);
}

function applyStoredScheme(stored) {
  const meta = getMetaSchemeEl();
  if (!meta) return;
  if (stored === 'light' || stored === 'dark') {
    meta.setAttribute('content', stored);
  } else {
    meta.setAttribute('content', 'light dark');
  }
  updateThemeButtonLabel();
  rethemeAllCharts();
}

function initThemeToggle() {
  const btn = document.getElementById('theme-toggle');
  updateThemeButtonLabel();

  if (btn) {
    btn.addEventListener('click', () => {
      const rendered = getRenderedScheme();
      const target = rendered === 'dark' ? 'light' : 'dark';
      const osScheme = getOsScheme();
      try {
        if (target === osScheme) {
          localStorage.removeItem(STORAGE_KEY);
          applyStoredScheme(null);
        } else {
          localStorage.setItem(STORAGE_KEY, target);
          applyStoredScheme(target);
        }
      } catch {
        applyStoredScheme(target);
      }
    });
  }

  // Sync across tabs without breaking OS preference rules
  window.addEventListener('storage', (event) => {
    if (event.key === STORAGE_KEY || event.key === null) {
      let stored = null;
      try {
        stored = localStorage.getItem(STORAGE_KEY);
      } catch {
        stored = null;
      }
      applyStoredScheme(stored);
    }
  });

  // Never delete localStorage on OS change; only re-render label/charts if following OS
  if (window.matchMedia) {
    const mq = window.matchMedia('(prefers-color-scheme: dark)');
    const onOsChange = () => {
      const meta = getMetaSchemeEl();
      if (meta && meta.getAttribute('content') === 'light dark') {
        updateThemeButtonLabel();
        rethemeAllCharts();
      }
    };
    if (typeof mq.addEventListener === 'function') {
      mq.addEventListener('change', onOsChange);
    }
  }
}

/* ==========================================================================
   2. Accessible Tabs Controller
   ========================================================================== */
function updateTablistFades() {
  const wrap = document.getElementById('tablist-wrap');
  const list = wrap ? wrap.querySelector('.tablist') : null;
  if (!wrap || !list) return;
  const maxScroll = list.scrollWidth - list.clientWidth;
  wrap.classList.toggle('can-scroll-start', list.scrollLeft > 2);
  wrap.classList.toggle('can-scroll-end', maxScroll > 2 && list.scrollLeft < maxScroll - 2);
}

function activateTab(tabId, { focus = false, updateHash = true } = {}) {
  const tabs = Array.from(document.querySelectorAll('[role="tab"]'));
  const targetTab = document.getElementById(tabId);
  if (!targetTab) return;

  for (const t of tabs) {
    const isActive = t === targetTab;
    t.setAttribute('aria-selected', isActive ? 'true' : 'false');
    t.setAttribute('tabindex', isActive ? '0' : '-1');

    const panelId = t.getAttribute('aria-controls');
    const panel = panelId ? document.getElementById(panelId) : null;
    if (panel) {
      if (isActive) {
        panel.removeAttribute('hidden');
      } else {
        panel.setAttribute('hidden', 'until-found');
      }
    }
  }

  targetTab.scrollIntoView({ behavior: 'smooth', block: 'nearest', inline: 'nearest' });
  if (focus) targetTab.focus();

  if (updateHash && TAB_TO_HASH[tabId]) {
    try {
      history.replaceState(null, '', `#${TAB_TO_HASH[tabId]}`);
    } catch {
      // Ignore in restricted origins
    }
  }

  const activePanelId = targetTab.getAttribute('aria-controls');
  const activePanel = activePanelId ? document.getElementById(activePanelId) : null;
  if (activePanel) {
    requestAnimationFrame(() => resizeChartsInPanel(activePanel));
  }
}

function initTabs() {
  const tablist = document.querySelector('[role="tablist"]');
  const tabs = Array.from(document.querySelectorAll('[role="tab"]'));
  if (!tablist || !tabs.length) return;

  const supportsFocusGroup = 'focusgroup' in HTMLElement.prototype;

  tabs.forEach((tab, idx) => {
    tab.addEventListener('click', () => activateTab(tab.id));

    // Keyboard fallback strictly when native focusgroup isn't supported
    if (!supportsFocusGroup) {
      tab.addEventListener('keydown', (e) => {
        let nextIdx = null;
        if (e.key === 'ArrowRight') nextIdx = (idx + 1) % tabs.length;
        else if (e.key === 'ArrowLeft') nextIdx = (idx - 1 + tabs.length) % tabs.length;
        else if (e.key === 'Home') nextIdx = 0;
        else if (e.key === 'End') nextIdx = tabs.length - 1;
        if (nextIdx !== null) {
          e.preventDefault();
          activateTab(tabs[nextIdx].id, { focus: true });
        }
      });
    }

    // Sync tab selection when find-in-page matches text inside hidden="until-found" panel
    const panelId = tab.getAttribute('aria-controls');
    const panel = panelId ? document.getElementById(panelId) : null;
    if (panel) {
      panel.addEventListener('beforematch', () => {
        activateTab(tab.id, { updateHash: true });
      });
    }
  });

  tablist.addEventListener('scroll', updateTablistFades, { passive: true });
  window.addEventListener('resize', updateTablistFades, { passive: true });
  updateTablistFades();

  // Check initial URL hash deep link
  const initialHash = window.location.hash.replace(/^#/, '').toLowerCase();
  if (HASH_TO_TAB[initialHash] && TAB_IDS.includes(HASH_TO_TAB[initialHash])) {
    activateTab(HASH_TO_TAB[initialHash], { updateHash: false });
  }
}

/* ==========================================================================
   3. Data Fetching
   ========================================================================== */
async function fetchJson(relativePath) {
  const res = await fetch(relativePath, { cache: 'no-cache' });
  if (!res.ok) {
    throw new Error(`${relativePath} returned HTTP ${res.status}`);
  }
  return res.json();
}

async function loadAllSnapshots() {
  const errorBox = document.getElementById('global-error');
  const errorDetail = document.getElementById('global-error-detail');
  const freshnessPill = document.getElementById('freshness-pill');
  const freshnessText = document.getElementById('freshness-text');

  if (errorBox) errorBox.hidden = true;
  if (freshnessPill) freshnessPill.classList.remove('is-error');
  if (freshnessText) freshnessText.textContent = 'Loading snapshot…';

  const manifest = [
    ['metadata', './data/metadata.json'],
    ['districtMacro', './data/district_macro.json'],
    ['crossStore', './data/cross_store.json'],
    ['cpiMacro', './data/cpi_macro.json'],
    ['fuelSubsidy', './data/fuel_subsidy.json'],
    ['anomalies', './data/anomalies.json'],
  ];

  const results = await Promise.allSettled(manifest.map(([, path]) => fetchJson(path)));
  const failures = [];

  results.forEach((result, i) => {
    const [key, path] = manifest[i];
    if (result.status === 'fulfilled') {
      appState.data[key] = result.value;
    } else {
      appState.data[key] = null;
      failures.push(`${path} (${result.reason?.message || 'fetch failed'})`);
    }
  });

  if (failures.length > 0 && errorBox && errorDetail) {
    errorBox.hidden = false;
    errorDetail.textContent = `Failed: ${failures.join('; ')}`;
    if (freshnessPill) freshnessPill.classList.add('is-error');
    if (freshnessText && failures.length === manifest.length) {
      freshnessText.textContent = 'Snapshot unavailable';
    }
  }

  renderHeaderAndKpis();
  renderFooters();
  initAndRenderTab1();
  initAndRenderTab2();
  initAndRenderTab3();
  initAndRenderTab4();

  // Re-ensure charts in currently visible tab match container size
  const activePanel = document.querySelector('[role="tabpanel"]:not([hidden])');
  if (activePanel) {
    requestAnimationFrame(() => resizeChartsInPanel(activePanel));
  }
}

/* ==========================================================================
   4. Header, Freshness Pill, KPIs & Footers
   ========================================================================== */
function setText(id, text) {
  const node = document.getElementById(id);
  if (node) node.textContent = text;
}

function renderHeaderAndKpis() {
  const meta = appState.data.metadata;
  const kpis = meta?.headline_kpis;

  if (meta) {
    const updated = meta.pricecatcher_date_max
      ? `Data through ${fmtDate(meta.pricecatcher_date_max)}`
      : `Generated ${fmtDate(meta.generated_at)}`;
    setText('freshness-text', updated);
  }

  if (kpis) {
    setText('kpi-cpi-yoy', fmtPct(kpis.latest_cpi_yoy_pct, 1));
    setText(
      'kpi-cpi-meta',
      `DOSM official · Food: ${fmtPct(kpis.latest_food_cpi_yoy_pct, 1)}`
    );
    setText('kpi-core-yoy', fmtPct(kpis.latest_core_cpi_yoy_pct, 1));
    setText(
      'kpi-core-meta',
      `CPI vintage: ${meta.vintages?.cpi || '—'}`
    );
    setText('kpi-basket-rm', fmtRM(kpis.national_basket_rm, 2));
    setText(
      'kpi-basket-meta',
      `KPDN median · ${fmtNum(meta.districts_covered)} districts`
    );
    setText('kpi-budi-saving', fmtRM(kpis.ron95_savings_300l_rm, 2));
    setText(
      'kpi-budi-meta',
      `300 L/mo · ${fmtRM(kpis.ron95_budi95_rm)} vs ${fmtRM(kpis.ron95_market_rm)}`
    );

    const crit = kpis.anomaly_critical_count || 0;
    const high = kpis.anomaly_high_count || 0;
    const watch = kpis.anomaly_watch_count || 0;
    setText('kpi-alerts-total', fmtNum(crit + high + watch));

    const breakdown = document.getElementById('kpi-alerts-breakdown');
    if (breakdown) {
      clearEl(breakdown);
      breakdown.append(
        el('span', { className: 'mini-dot critical', 'aria-hidden': 'true' }),
        ` ${crit} Crit · `,
        el('span', { className: 'mini-dot high', 'aria-hidden': 'true' }),
        ` ${high} High · `,
        el('span', { className: 'mini-dot watch', 'aria-hidden': 'true' }),
        ` ${watch} Watch`
      );
    }
  }
}

function renderFooters() {
  const meta = appState.data.metadata;
  if (!meta) return;
  const v = meta.vintages || {};

  setText(
    'footer-tab-grocery',
    `Sources: KPDN PriceCatcher (${meta.pricecatcher_date_min || '—'} to ${meta.pricecatcher_date_max || '—'}, ${fmtNum(meta.pricecatcher_rows_clean)} clean obs, ${fmtNum(meta.quarantined_rows)} quarantined) · OpenDOSM HIES (${v.hies_income_gini || '2024'}), District GDP (${v.district_gdp || '2020'}), Population (${v.population || '2026'}). Crosswalk coverage: ${fmtPct(meta.crosswalk_coverage_pct, 1)}.`
  );
  setText(
    'footer-tab-cpi',
    `Sources: DOSM Official CPI Headline (${v.cpi || 'latest'}), CPI Core, and State Inflation (${v.state_cpi || 'latest'}). Strictly separate from PriceCatcher retail snapshots.`
  );
  setText(
    'footer-tab-fuel',
    `Sources: data.gov.my weekly retail fuel price (${v.fuel || 'latest'}) · Policy parameters: BUDI 95 (300 L/mo cap, RM1.99/L vs pre-Sep 2025 RM2.05/L), East MY BUDI Diesel (RM2.10/L post-Jul 2026), BUDI MADANI cash aid (RM200/mo).`
  );
  setText(
    'footer-tab-alerts',
    `Sources: KPDN PriceCatcher surveillance (${fmtNum(meta.anomaly_item_count)} staple items scanned across ${fmtNum(meta.districts_covered)} districts). Outlier quarantine filter: >4.0× or <0.2× national item median.`
  );
  setText(
    'global-vintage-footer',
    `Snapshot built ${fmtDate(meta.generated_at)} · ${fmtNum(meta.premises_covered)} premises · ${fmtPct(meta.crosswalk_coverage_pct, 1)} district crosswalk`
  );
}

/* ==========================================================================
   5. Tab 1: Grocery Gaps & Macro
   ========================================================================== */
function populateStateOptions(selectEl, states) {
  if (!selectEl) return;
  const current = selectEl.value || 'ALL';
  clearEl(selectEl);
  selectEl.appendChild(el('option', { value: 'ALL' }, ['All States & FTs']));
  for (const st of states) {
    selectEl.appendChild(el('option', { value: st }, [st]));
  }
  if (states.includes(current)) selectEl.value = current;
}

function updateMacroStatsCallout() {
  const corr = appState.data.districtMacro?.correlations?.[appState.macroMetric];
  if (!corr) return;
  setText('stat-pearson-r', isFiniteNum(corr.pearson_r) ? corr.pearson_r.toFixed(3) : '—');
  setText('stat-pearson-p', fmtPValue(corr.pearson_p));
  setText('stat-spearman-r', isFiniteNum(corr.spearman_r) ? corr.spearman_r.toFixed(3) : '—');
  setText('stat-r2', isFiniteNum(corr.r_squared) ? corr.r_squared.toFixed(3) : '—');
  setText('stat-n', fmtNum(corr.n));

  const scopeNote =
    appState.macroStateFilter === 'ALL'
      ? 'National OLS fit across all matched districts'
      : `National stats (n=${corr.n}) · highlighting ${appState.macroStateFilter}`;
  setText('stat-scope-note', scopeNote);
}

function renderFormatSummaryStrip() {
  const strip = document.getElementById('format-summary-strip');
  const summary = appState.data.crossStore?.format_summary || [];
  if (!strip) return;
  clearEl(strip);
  const sorted = [...summary].sort(
    (a, b) => (a.avg_relative_price_index || 100) - (b.avg_relative_price_index || 100)
  );
  for (const f of sorted.slice(0, 6)) {
    const deltaClass =
      (f.median_delta_vs_national_pct || 0) <= 0 ? 'emerald-text' : 'crimson-text';
    strip.appendChild(
      el('div', { className: 'format-mini-card' }, [
        el('div', { className: 'muted-text' }, [f.premise_type]),
        el('strong', { className: 'tabular' }, [
          `${fmtNum(f.avg_relative_price_index, 1)} `,
          el('span', { className: deltaClass }, [
            `(${fmtSignedPct(f.median_delta_vs_national_pct, 1)})`,
          ]),
        ]),
      ])
    );
  }
}

function renderSelectedItemExplorer() {
  const items = appState.data.crossStore?.items || [];
  const item =
    items.find((it) => String(it.item_code) === String(appState.selectedItemCode)) || items[0];
  if (!item) return;

  const extremes = document.getElementById('item-extremes-cards');
  if (extremes) {
    clearEl(extremes);
    const ch = item.cheapest_premise;
    const pr = item.priciest_premise;

    extremes.appendChild(
      el('div', { className: 'extreme-box cheap' }, [
        el('span', { className: 'extreme-kicker' }, ['Cheapest Observed Premise']),
        el('strong', { className: 'extreme-price emerald-text' }, [
          ch ? fmtRM(ch.price_rm) : fmtRM(item.min_rm),
        ]),
        el('span', { className: 'extreme-name' }, [ch?.premise || '—']),
        el('span', { className: 'extreme-loc' }, [
          ch ? `${ch.premise_type} · ${ch.district}, ${ch.state}` : '—',
        ]),
      ])
    );
    extremes.appendChild(
      el('div', { className: 'extreme-box pricy' }, [
        el('span', { className: 'extreme-kicker' }, ['Priciest Observed Premise']),
        el('strong', { className: 'extreme-price crimson-text' }, [
          pr ? fmtRM(pr.price_rm) : fmtRM(item.max_rm),
        ]),
        el('span', { className: 'extreme-name' }, [pr?.premise || '—']),
        el('span', { className: 'extreme-loc' }, [
          pr ? `${pr.premise_type} · ${pr.district}, ${pr.state}` : '—',
        ]),
      ])
    );
  }

  setText(
    'item-state-chart-title',
    `State-Level Price Dispersion — ${item.item} (${item.unit})`
  );
  renderItemFormatChart('chart-item-format', item);
  renderItemStateChart('chart-item-state', item);
}

function renderDistrictTable() {
  const tbody = document.getElementById('district-table-body');
  const table = document.getElementById('district-table');
  const countEl = document.getElementById('district-table-count');
  const allDistricts = appState.data.districtMacro?.districts || [];
  if (!tbody || !table) return;

  const q = appState.districtSearch.trim().toLowerCase();
  const st = appState.districtTableState;

  const filtered = allDistricts.filter((d) => {
    if (st !== 'ALL' && d.state !== st) return false;
    if (q) {
      const hay = `${d.district} ${d.state}`.toLowerCase();
      if (!hay.includes(q)) return false;
    }
    return true;
  });

  if (countEl) {
    countEl.textContent = `Showing ${filtered.length} of ${allDistricts.length} matched districts`;
  }

  if (!filtered.length) {
    renderEmptyRow(tbody, 10, 'No districts match your current search or state filter.');
    return;
  }

  clearEl(tbody);
  const frag = document.createDocumentFragment();
  for (const d of filtered) {
    const isFallback = d.macro_fallback_level === 'state';
    const idxClass =
      d.basket_index <= 98 ? 'emerald-text' : d.basket_index >= 102 ? 'crimson-text' : '';

    frag.appendChild(
      el('tr', {}, [
        el('th', { scope: 'row', dataset: { value: d.district } }, [
          d.district,
          el('span', { className: 'cell-sub' }, [
            `${fmtNum(d.n_premises)} premises · ${fmtNum(d.n_basket_items_obs)}/15 items`,
          ]),
        ]),
        el('td', { dataset: { value: d.state } }, [d.state]),
        el('td', { className: `num ${idxClass}`, dataset: { value: d.basket_index ?? '' } }, [
          fmtNum(d.basket_index, 1),
        ]),
        el('td', { className: 'num', dataset: { value: d.basket_cost_rm ?? '' } }, [
          fmtRM(d.basket_cost_rm),
        ]),
        el('td', { className: 'num', dataset: { value: d.income_median_2024 ?? '' } }, [
          fmtRM(d.income_median_2024, 0),
        ]),
        el('td', { className: 'num', dataset: { value: d.gini_2024 ?? '' } }, [
          isFiniteNum(d.gini_2024) ? d.gini_2024.toFixed(3) : '—',
        ]),
        el('td', { className: 'num', dataset: { value: d.gdp_per_capita_2020_rm ?? '' } }, [
          fmtRM(d.gdp_per_capita_2020_rm, 0),
        ]),
        el('td', { className: 'num', dataset: { value: d.poverty_abs_2024 ?? '' } }, [
          fmtPct(d.poverty_abs_2024, 1),
        ]),
        el(
          'td',
          { className: 'num emerald-text', dataset: { value: d.cheapest_store_savings_pct ?? '' } },
          [fmtPct(d.cheapest_store_savings_pct, 1)]
        ),
        el('td', { dataset: { value: isFallback ? 'State avg' : 'District' } }, [
          isFallback
            ? el(
                'span',
                {
                  className: 'note-badge',
                  title: 'State-level HIES/GDP fallback (Perlis, W.P. KL, W.P. Labuan, or W.P. Putrajaya)',
                },
                ['State avg']
              )
            : el('span', { className: 'muted-text' }, ['District']),
        ]),
      ])
    );
  }
  tbody.appendChild(frag);
  reapplyCurrentSort(table);
}

function redrawTab1Charts() {
  if (appState.data.districtMacro) {
    renderMacroScatter(
      'chart-macro-scatter',
      appState.data.districtMacro,
      appState.macroMetric,
      appState.macroStateFilter
    );
  }
  if (appState.data.crossStore) {
    renderFormatIndexChart('chart-format-index', appState.data.crossStore.format_summary);
    renderSelectedItemExplorer();
  }
}

function initAndRenderTab1() {
  const dm = appState.data.districtMacro;
  const cs = appState.data.crossStore;

  if (dm?.window) {
    setText(
      'grocery-window-label',
      `Window: ${fmtDate(dm.window.start)} – ${fmtDate(dm.window.end)}`
    );
  }

  const states = Array.from(new Set((dm?.districts || []).map((d) => d.state))).sort();
  populateStateOptions(document.getElementById('macro-state-filter'), states);
  populateStateOptions(document.getElementById('district-table-state'), states);

  // Metric selector pills (bind once so Retry is idempotent)
  const metricPills = document.querySelectorAll('#macro-metric-pills [data-metric]');
  if (!appState.bound.tab1) {
    appState.bound.tab1 = true;
    metricPills.forEach((btn) => {
      btn.addEventListener('click', () => {
        appState.macroMetric = btn.dataset.metric;
        metricPills.forEach((b) => {
          const active = b === btn;
          b.classList.toggle('active', active);
          b.setAttribute('aria-pressed', active ? 'true' : 'false');
        });
        updateMacroStatsCallout();
        renderMacroScatter(
          'chart-macro-scatter',
          appState.data.districtMacro,
          appState.macroMetric,
          appState.macroStateFilter
        );
      });
    });

    const scatterState = document.getElementById('macro-state-filter');
    if (scatterState) {
      scatterState.addEventListener('change', () => {
        appState.macroStateFilter = scatterState.value;
        updateMacroStatsCallout();
        renderMacroScatter(
          'chart-macro-scatter',
          appState.data.districtMacro,
          appState.macroMetric,
          appState.macroStateFilter
        );
      });
    }

    const itemSelectEl = document.getElementById('item-explorer-select');
    if (itemSelectEl) {
      itemSelectEl.addEventListener('change', () => {
        appState.selectedItemCode = itemSelectEl.value;
        renderSelectedItemExplorer();
      });
    }

    const dSearch = document.getElementById('district-search');
    if (dSearch) {
      dSearch.addEventListener('input', () => {
        appState.districtSearch = dSearch.value;
        renderDistrictTable();
      });
    }
    const dState = document.getElementById('district-table-state');
    if (dState) {
      dState.addEventListener('change', () => {
        appState.districtTableState = dState.value;
        renderDistrictTable();
      });
    }
  }

  // Item explorer dropdown options
  const itemSelect = document.getElementById('item-explorer-select');
  if (itemSelect && cs?.items?.length) {
    clearEl(itemSelect);
    for (const it of cs.items) {
      const coreTag = it.is_core_basket ? '★ ' : '';
      itemSelect.appendChild(
        el('option', { value: String(it.item_code) }, [`${coreTag}${it.item} (${it.unit})`])
      );
    }
    appState.selectedItemCode = cs.items[0].item_code;
    itemSelect.value = String(appState.selectedItemCode);
  }

  initSortableTable('district-table', { defaultCol: 2, defaultDir: 'descending' });
  updateMacroStatsCallout();
  renderFormatSummaryStrip();
  renderDistrictTable();
  redrawTab1Charts();
}

/* ==========================================================================
   6. Tab 2: Official CPI Trends
   ========================================================================== */
function updateSelectedCpiState(stateName) {
  const cpi = appState.data.cpiMacro;
  if (!cpi || !stateName) return;
  appState.selectedCpiState = stateName;
  const sel = document.getElementById('cpi-state-select');
  if (sel && sel.value !== stateName) sel.value = stateName;
  setText('cpi-state-trend-title', `${stateName} — 36-Month YoY Trend`);

  renderCpiStatesChart(
    'chart-cpi-states',
    cpi.state_inflation_latest,
    appState.selectedCpiState,
    updateSelectedCpiState
  );
  renderCpiStateTrendChart(
    'chart-cpi-state-trend',
    stateName,
    cpi.state_inflation_history?.[stateName] || []
  );
}

function redrawTab2Charts() {
  const cpi = appState.data.cpiMacro;
  if (!cpi) return;
  setText(
    'cpi-trend-title',
    appState.cpiMode === 'yoy'
      ? 'National CPI Year-on-Year Inflation (2018–Present)'
      : 'National CPI Index Level (2010 = 100, 2018–Present)'
  );
  renderCpiTrendChart('chart-cpi-trend', cpi.monthly_series, appState.cpiMode);
  renderCpiDivisionsChart('chart-cpi-divisions', cpi.divisions_latest);
  if (appState.selectedCpiState) {
    renderCpiStatesChart(
      'chart-cpi-states',
      cpi.state_inflation_latest,
      appState.selectedCpiState,
      updateSelectedCpiState
    );
    renderCpiStateTrendChart(
      'chart-cpi-state-trend',
      appState.selectedCpiState,
      cpi.state_inflation_history?.[appState.selectedCpiState] || []
    );
  }
}

function initAndRenderTab2() {
  const cpi = appState.data.cpiMacro;
  if (!cpi) return;

  if (cpi.latest_date) {
    setText('cpi-latest-label', `Latest DOSM release: ${fmtShortMonth(cpi.latest_date)}`);
  }

  const modePills = document.querySelectorAll('#cpi-mode-pills [data-mode]');
  const stateSel = document.getElementById('cpi-state-select');
  if (!appState.bound.tab2) {
    appState.bound.tab2 = true;
    modePills.forEach((btn) => {
      btn.addEventListener('click', () => {
        appState.cpiMode = btn.dataset.mode;
        modePills.forEach((b) => {
          const active = b === btn;
          b.classList.toggle('active', active);
          b.setAttribute('aria-pressed', active ? 'true' : 'false');
        });
        redrawTab2Charts();
      });
    });
    if (stateSel) {
      stateSel.addEventListener('change', () => updateSelectedCpiState(stateSel.value));
    }
  }

  const statesLatest = cpi.state_inflation_latest || [];
  if (stateSel && statesLatest.length) {
    const names = statesLatest.map((s) => s.state).sort();
    clearEl(stateSel);
    for (const name of names) {
      stateSel.appendChild(el('option', { value: name }, [name]));
    }
    const defaultState = names.includes('Selangor') ? 'Selangor' : names[0];
    appState.selectedCpiState = defaultState;
    stateSel.value = defaultState;
  }

  redrawTab2Charts();
}

/* ==========================================================================
   7. Tab 3: Fuel Subsidy Lab
   ========================================================================== */
function redrawTab3Charts() {
  if (appState.fuelCalcHandle) {
    appState.fuelCalcHandle.redraw();
  }
  if (appState.data.fuelSubsidy) {
    renderFuelHistoryChart(
      'chart-fuel-history',
      appState.data.fuelSubsidy.weekly_series,
      appState.data.fuelSubsidy.milestones
    );
  }
}

function initAndRenderTab3() {
  const fuel = appState.data.fuelSubsidy;
  if (!fuel) return;
  const districts = appState.data.districtMacro?.districts || [];
  appState.fuelCalcHandle = initFuelCalculator(fuel, districts);
  renderFuelHistoryChart('chart-fuel-history', fuel.weekly_series, fuel.milestones);
}

/* ==========================================================================
   8. Tab 4: Local Spike Alerts & Quarantine Log
   ========================================================================== */
const SEV_ORDER = { CRITICAL: 3, HIGH: 2, WATCH: 1 };

function sevClass(sev) {
  const s = String(sev || '').toUpperCase();
  if (s === 'CRITICAL') return 'critical';
  if (s === 'HIGH') return 'high';
  return 'watch';
}

function renderFeaturedAlerts() {
  const grid = document.getElementById('featured-alerts-grid');
  const section = document.getElementById('featured-alerts-section');
  const alerts = appState.data.anomalies?.alerts || [];
  if (!grid || !section) return;

  const top = [...alerts]
    .sort((a, b) => {
      const sa = SEV_ORDER[String(a.severity).toUpperCase()] || 0;
      const sb = SEV_ORDER[String(b.severity).toUpperCase()] || 0;
      if (sb !== sa) return sb - sa;
      return (b.pct_vs_baseline || 0) - (a.pct_vs_baseline || 0);
    })
    .slice(0, 3);

  if (!top.length) {
    section.hidden = true;
    return;
  }
  section.hidden = false;
  clearEl(grid);

  for (const a of top) {
    const sc = sevClass(a.severity);
    const savings =
      isFiniteNum(a.recent_median_rm) && isFiniteNum(a.cheapest_local_price_rm)
        ? a.recent_median_rm - a.cheapest_local_price_rm
        : null;

    grid.appendChild(
      el('article', { className: `alert-feature-card sev-${sc}` }, [
        el('div', { className: 'alert-feature-top' }, [
          el('span', { className: `sev-badge ${sc}` }, [String(a.severity).toUpperCase()]),
          el('span', { className: 'mono muted-text' }, [
            `Mod. Z: ${isFiniteNum(a.modified_z) ? a.modified_z.toFixed(1) : '—'}`,
          ]),
        ]),
        el('h4', { className: 'alert-feature-title' }, [`${a.item} (${a.unit})`]),
        el('div', { className: 'alert-feature-loc' }, [
          `${a.district}, ${a.state} · ${fmtNum(a.n_premises_recent)} premises`,
        ]),
        el('div', { className: 'alert-feature-prices' }, [
          el('div', {}, [
            el('span', { className: 'muted-text' }, ['Recent']),
            el('strong', { className: 'crimson-text' }, [fmtRM(a.recent_median_rm)]),
          ]),
          el('div', {}, [
            el('span', { className: 'muted-text' }, ['Baseline']),
            el('strong', {}, [fmtRM(a.baseline_median_rm)]),
          ]),
          el('div', {}, [
            el('span', { className: 'muted-text' }, ['vs. Base']),
            el('strong', { className: 'crimson-text' }, [fmtSignedPct(a.pct_vs_baseline, 1)]),
          ]),
        ]),
        el('div', { className: 'alert-feature-action' }, [
          'Cheapest nearby: ',
          el('strong', {}, [
            a.cheapest_local_premise
              ? `${a.cheapest_local_premise} (${fmtRM(a.cheapest_local_price_rm)})`
              : '—',
          ]),
          savings && savings > 0.05
            ? ` — save ${fmtRM(savings)} vs district median`
            : '',
        ]),
      ])
    );
  }
}

function renderAlertsTable() {
  const tbody = document.getElementById('alert-table-body');
  const table = document.getElementById('alert-table');
  const countEl = document.getElementById('alert-table-count');
  const allAlerts = appState.data.anomalies?.alerts || [];
  if (!tbody || !table) return;

  const q = appState.alertSearch.trim().toLowerCase();
  const filtered = allAlerts.filter((a) => {
    const sev = String(a.severity || '').toUpperCase();
    if (appState.alertSeverity !== 'ALL' && sev !== appState.alertSeverity) return false;
    if (appState.alertState !== 'ALL' && a.state !== appState.alertState) return false;
    if (appState.alertGroup !== 'ALL' && a.item_group !== appState.alertGroup) return false;
    if (q) {
      const hay = `${a.item} ${a.district} ${a.state} ${a.item_group} ${a.cheapest_local_premise || ''}`.toLowerCase();
      if (!hay.includes(q)) return false;
    }
    return true;
  });

  if (countEl) {
    countEl.textContent = `Showing ${filtered.length} of ${allAlerts.length} active alerts`;
  }

  if (!filtered.length) {
    renderEmptyRow(tbody, 9, 'No local spike alerts match the active filters.');
    return;
  }

  clearEl(tbody);
  const frag = document.createDocumentFragment();
  for (const a of filtered) {
    const sc = sevClass(a.severity);
    const sevRank = SEV_ORDER[String(a.severity).toUpperCase()] || 0;
    frag.appendChild(
      el('tr', {}, [
        el('th', { scope: 'row', dataset: { value: a.item } }, [
          a.item,
          el('span', { className: 'cell-sub' }, [`${a.unit} · ${a.item_group || ''}`]),
        ]),
        el('td', { dataset: { value: `${sevRank}-${a.severity}` } }, [
          el('span', { className: `sev-badge ${sc}` }, [String(a.severity).toUpperCase()]),
        ]),
        el('td', { dataset: { value: `${a.district}, ${a.state}` } }, [
          a.district,
          el('span', { className: 'cell-sub' }, [
            `${a.state} · ${fmtNum(a.n_premises_recent)} outlets`,
          ]),
        ]),
        el('td', { className: 'num', dataset: { value: a.recent_median_rm ?? '' } }, [
          fmtRM(a.recent_median_rm),
          el('span', { className: 'cell-sub' }, [`Base ${fmtRM(a.baseline_median_rm)}`]),
        ]),
        el('td', { className: 'num crimson-text', dataset: { value: a.pct_vs_baseline ?? '' } }, [
          fmtSignedPct(a.pct_vs_baseline, 1),
        ]),
        el('td', { className: 'num', dataset: { value: a.pct_vs_national ?? '' } }, [
          fmtSignedPct(a.pct_vs_national, 1),
        ]),
        el('td', { className: 'num', dataset: { value: a.modified_z ?? '' } }, [
          isFiniteNum(a.modified_z) ? a.modified_z.toFixed(1) : '—',
        ]),
        el('td', { className: 'num', dataset: { value: a.local_spread_pct ?? '' } }, [
          fmtPct(a.local_spread_pct, 1),
        ]),
        el('td', { dataset: { value: a.cheapest_local_premise || '' } }, [
          a.cheapest_local_premise || '—',
          el('span', { className: 'cell-sub emerald-text' }, [
            isFiniteNum(a.cheapest_local_price_rm) ? fmtRM(a.cheapest_local_price_rm) : '—',
          ]),
        ]),
      ])
    );
  }
  tbody.appendChild(frag);
  reapplyCurrentSort(table);
}

function renderQuarantineTable() {
  const tbody = document.getElementById('quarantine-table-body');
  const table = document.getElementById('quarantine-table');
  const samples = appState.data.anomalies?.quarantined_samples || [];
  if (!tbody || !table) return;

  setText(
    'quarantine-summary-count',
    `${fmtNum(appState.data.anomalies?.summary?.quarantined_count || samples.length)} total quarantined rows (${samples.length} extreme samples shown)`
  );

  if (!samples.length) {
    renderEmptyRow(tbody, 7, 'No quarantined outlier samples in current snapshot.');
    return;
  }

  clearEl(tbody);
  const frag = document.createDocumentFragment();
  for (const s of samples) {
    frag.appendChild(
      el('tr', {}, [
        el('th', { scope: 'row', dataset: { value: s.item } }, [
          s.item,
          el('span', { className: 'cell-sub' }, [s.unit || '']),
        ]),
        el('td', { className: 'mono', dataset: { value: s.date } }, [fmtDate(s.date)]),
        el('td', { dataset: { value: `${s.premise || ''} ${s.district || ''}` } }, [
          s.premise || '—',
          el('span', { className: 'cell-sub' }, [
            `${s.premise_type || ''} · ${s.district || ''}, ${s.state || ''}`,
          ]),
        ]),
        el('td', { className: 'num crimson-text', dataset: { value: s.price_rm ?? '' } }, [
          fmtRM(s.price_rm),
        ]),
        el('td', { className: 'num', dataset: { value: s.national_median_rm ?? '' } }, [
          fmtRM(s.national_median_rm),
        ]),
        el('td', { className: 'num mono', dataset: { value: s.ratio_to_median ?? '' } }, [
          isFiniteNum(s.ratio_to_median) ? `${s.ratio_to_median.toFixed(1)}×` : '—',
        ]),
        el('td', { dataset: { value: s.reason || '' } }, [
          el('span', { className: 'note-badge' }, [s.reason || 'Outlier ratio']),
        ]),
      ])
    );
  }
  tbody.appendChild(frag);
  reapplyCurrentSort(table);
}

function initAndRenderTab4() {
  const anom = appState.data.anomalies;
  if (!anom) return;

  if (anom.recent_window && anom.baseline_window) {
    setText(
      'alerts-window-label',
      `Recent: ${fmtDate(anom.recent_window.start)}–${fmtDate(anom.recent_window.end)} vs. Baseline: ${fmtDate(anom.baseline_window.start)}–${fmtDate(anom.baseline_window.end)}`
    );
  }

  const sum = anom.summary || {};
  setText('sum-total', fmtNum(sum.total_alerts));
  setText('sum-critical', fmtNum(sum.critical));
  setText('sum-high', fmtNum(sum.high));
  setText('sum-watch', fmtNum(sum.watch));
  setText('sum-items', fmtNum(sum.items_scanned));
  setText('sum-quarantined', fmtNum(sum.quarantined_count));

  const alerts = anom.alerts || [];
  const states = Array.from(new Set(alerts.map((a) => a.state).filter(Boolean))).sort();
  const groups = Array.from(new Set(alerts.map((a) => a.item_group).filter(Boolean))).sort();

  populateStateOptions(document.getElementById('alert-state-filter'), states);

  const grpSel = document.getElementById('alert-group-filter');
  if (grpSel) {
    clearEl(grpSel);
    grpSel.appendChild(el('option', { value: 'ALL' }, ['All Item Groups']));
    for (const g of groups) {
      grpSel.appendChild(el('option', { value: g }, [g]));
    }
  }

  const sevPills = document.querySelectorAll('#severity-filter-pills [data-severity]');
  if (!appState.bound.tab4) {
    appState.bound.tab4 = true;
    sevPills.forEach((btn) => {
      btn.addEventListener('click', () => {
        appState.alertSeverity = btn.dataset.severity;
        sevPills.forEach((b) => {
          const active = b === btn;
          b.classList.toggle('active', active);
          b.setAttribute('aria-pressed', active ? 'true' : 'false');
        });
        renderAlertsTable();
      });
    });

    const aState = document.getElementById('alert-state-filter');
    if (aState) {
      aState.addEventListener('change', () => {
        appState.alertState = aState.value;
        renderAlertsTable();
      });
    }
    const aGroup = document.getElementById('alert-group-filter');
    if (aGroup) {
      aGroup.addEventListener('change', () => {
        appState.alertGroup = aGroup.value;
        renderAlertsTable();
      });
    }
    const aSearch = document.getElementById('alert-search');
    if (aSearch) {
      aSearch.addEventListener('input', () => {
        appState.alertSearch = aSearch.value;
        renderAlertsTable();
      });
    }
  }

  initSortableTable('alert-table', { defaultCol: 4, defaultDir: 'descending' });
  initSortableTable('quarantine-table', { defaultCol: 5, defaultDir: 'descending' });

  renderFeaturedAlerts();
  renderAlertsTable();
  renderQuarantineTable();
}

/* ==========================================================================
   Bootstrap
   ========================================================================== */
function bootstrap() {
  initThemeToggle();
  initTabs();

  registerChartRetheme(() => {
    redrawTab1Charts();
    redrawTab2Charts();
    redrawTab3Charts();
  });

  const retryBtn = document.getElementById('retry-load-btn');
  if (retryBtn) {
    retryBtn.addEventListener('click', () => {
      loadAllSnapshots();
    });
  }

  loadAllSnapshots();
}

if (document.readyState === 'loading') {
  document.addEventListener('DOMContentLoaded', bootstrap);
} else {
  bootstrap();
}
