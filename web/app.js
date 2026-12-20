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
  fmtSignedNum,
  fmtSignedPp,
  fmtPValue,
  fmtDate,
  fmtShortMonth,
  isFiniteNum,
  initSortableTable,
  applyTableLabels,
  reapplyCurrentSort,
  renderEmptyRow,
  exportVisibleTableToCsv,
} from './tables.js';

import {
  registerChartRetheme,
  rethemeAllCharts,
  resizeChartsInPanel,
  registerMalaysiaDistrictsMap,
  renderDistrictChoropleth,
  renderMacroScatter,
  renderFormatIndexChart,
  renderItemFormatChart,
  renderItemStateChart,
  renderCpiTrendChart,
  renderDieselTransportEventChart,
  renderCpiDivisionsChart,
  renderCpiStatesChart,
  renderCpiStateTrendChart,
  renderFuelHistoryChart,
} from './charts.js';

import { initFuelCalculator } from './fuel-calc.js';
import { initStoreFinder } from './store-finder.js';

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
const VALID_METRICS = new Set([
  'basket_index',
  'residual_basket_index',
  'income_median_2024',
  'gini_2024',
  'poverty_abs_2024',
  'active_alert_count',
  'gdp_per_capita_2020_rm',
]);
const VALID_MAP_REGIONS = new Set(['all', 'peninsular', 'east']);
const VALID_SEVERITIES = new Set(['ALL', 'CRITICAL', 'HIGH', 'WATCH']);
const VALID_SEASONALITIES = new Set(['ALL', 'ABNORMAL_SHOCK', 'MONSOON_SEASONAL']);
const VALID_FUELS = new Set(['ron95', 'diesel']);
const VALID_FUEL_REGIONS = new Set(['peninsular', 'east']);
const VALID_SCENARIOS = new Set(['live', 'launch', 'custom']);

const appState = {
  data: {
    metadata: null,
    districtMacro: null,
    crossStore: null,
    cpiMacro: null,
    fuelSubsidy: null,
    anomalies: null,
    storeOptimizer: null,
    geojson: null,
  },
  geojsonReady: false,
  activeTab: 'grocery',
  mapRegion: 'all',
  mapMetric: 'basket_index',
  selectedDistrictMapKey: null,
  macroMetric: 'income_median_2024',
  macroStateFilter: 'ALL',
  selectedItemCode: null,
  districtSearch: '',
  districtTableState: 'ALL',
  cpiMode: 'yoy',
  selectedCpiState: null,
  fuelInitialState: { fuelType: 'ron95', region: 'peninsular', scenario: 'live', monthlyLiters: 200 },
  alertSeverity: 'ALL',
  alertSeasonality: 'ALL',
  alertState: 'ALL',
  alertGroup: 'ALL',
  alertSearch: '',
  fuelCalcHandle: null,
  storeFinderHandle: null,
  bound: { tab1: false, tab2: false, tab4: false, share: false },
};

/* ==========================================================================
   0. Shareable URL State Persistence
   ========================================================================== */
function readInitialUrlState() {
  try {
    const params = new URLSearchParams(window.location.search);
    const hashTab = window.location.hash.replace(/^#/, '').toLowerCase();
    const tabParam = (params.get('tab') || hashTab || '').toLowerCase();
    if (HASH_TO_TAB[tabParam]) appState.activeTab = tabParam;

    const metricParam = params.get('metric');
    if (metricParam && VALID_METRICS.has(metricParam)) {
      if (metricParam !== 'gdp_per_capita_2020_rm') appState.mapMetric = metricParam;
      if (
        ['income_median_2024', 'gini_2024', 'gdp_per_capita_2020_rm', 'poverty_abs_2024'].includes(
          metricParam
        )
      ) {
        appState.macroMetric = metricParam;
      }
    }

    const districtParam = params.get('district');
    if (districtParam) appState.selectedDistrictMapKey = districtParam;

    const stateParam = params.get('state');
    if (stateParam) {
      appState.macroStateFilter = stateParam;
      appState.districtTableState = stateParam;
      appState.alertState = stateParam;
    }

    const fuelParam = params.get('fuel');
    if (fuelParam && VALID_FUELS.has(fuelParam)) {
      appState.fuelInitialState.fuelType = fuelParam;
    }
    const regionParam = params.get('region');
    if (regionParam && VALID_FUEL_REGIONS.has(regionParam)) {
      appState.fuelInitialState.region = regionParam;
    }
    const litersParam = params.get('liters');
    if (litersParam !== null && litersParam !== '') {
      const parsedL = Number(litersParam);
      if (Number.isFinite(parsedL) && parsedL >= 0 && parsedL <= 600) {
        appState.fuelInitialState.monthlyLiters = parsedL;
      }
    }
    const scenarioParam = params.get('scenario');
    if (scenarioParam && VALID_SCENARIOS.has(scenarioParam)) {
      appState.fuelInitialState.scenario = scenarioParam;
    }

    const sevParam = (params.get('severity') || '').toUpperCase();
    if (sevParam && VALID_SEVERITIES.has(sevParam)) appState.alertSeverity = sevParam;

    const seasParam = (params.get('seasonality') || '').toUpperCase();
    if (seasParam && VALID_SEASONALITIES.has(seasParam)) appState.alertSeasonality = seasParam;
  } catch {
    // Ignore malformed query strings
  }
}

function syncUrlState() {
  try {
    const params = new URLSearchParams();
    if (appState.activeTab && appState.activeTab !== 'grocery') {
      params.set('tab', appState.activeTab);
    }
    if (appState.mapMetric && appState.mapMetric !== 'basket_index') {
      params.set('metric', appState.mapMetric);
    }
    if (appState.selectedDistrictMapKey) {
      params.set('district', appState.selectedDistrictMapKey);
    }
    const activeState =
      appState.activeTab === 'alerts'
        ? appState.alertState
        : appState.macroStateFilter !== 'ALL'
          ? appState.macroStateFilter
          : appState.districtTableState;
    if (activeState && activeState !== 'ALL') {
      params.set('state', activeState);
    }

    const fuelState = appState.fuelCalcHandle?.getState?.() || appState.fuelInitialState;
    if (fuelState) {
      if (fuelState.fuelType && fuelState.fuelType !== 'ron95') params.set('fuel', fuelState.fuelType);
      if (fuelState.region && fuelState.region !== 'peninsular') params.set('region', fuelState.region);
      if (isFiniteNum(fuelState.monthlyLiters) && fuelState.monthlyLiters !== 200) {
        params.set('liters', String(Math.round(fuelState.monthlyLiters)));
      }
      if (fuelState.scenario && fuelState.scenario !== 'live') params.set('scenario', fuelState.scenario);
    }

    if (appState.alertSeverity && appState.alertSeverity !== 'ALL') {
      params.set('severity', appState.alertSeverity);
    }
    if (appState.alertSeasonality && appState.alertSeasonality !== 'ALL') {
      params.set('seasonality', appState.alertSeasonality);
    }

    const qs = params.toString();
    const nextUrl = `${window.location.pathname}${qs ? `?${qs}` : ''}`;
    history.replaceState(null, '', nextUrl);
  } catch {
    // Ignore in restricted origins
  }
}

function initShareButton() {
  const btn = document.getElementById('share-view-btn');
  const label = document.getElementById('share-view-label');
  if (!btn || appState.bound.share) return;
  appState.bound.share = true;

  let timer = null;
  btn.addEventListener('click', async () => {
    syncUrlState();
    const url = window.location.href;
    let copied = false;
    if (navigator.clipboard && typeof navigator.clipboard.writeText === 'function') {
      try {
        await navigator.clipboard.writeText(url);
        copied = true;
      } catch {
        copied = false;
      }
    }
    if (!copied) {
      try {
        const ta = document.createElement('textarea');
        ta.value = url;
        ta.setAttribute('readonly', '');
        ta.style.position = 'fixed';
        ta.style.opacity = '0';
        document.body.appendChild(ta);
        ta.select();
        copied = document.execCommand('copy');
        document.body.removeChild(ta);
      } catch {
        copied = false;
      }
    }

    if (label) label.textContent = copied ? 'Copied!' : 'URL updated';
    btn.classList.toggle('is-copied', copied);
    const live = document.getElementById('table-sort-status');
    if (live) live.textContent = copied ? 'Shareable view link copied to clipboard.' : 'View URL updated in address bar.';
    if (timer) clearTimeout(timer);
    timer = setTimeout(() => {
      if (label) label.textContent = 'Share View';
      btn.classList.remove('is-copied');
    }, 2200);
  });
}

function wireExportButton(btnId, tableId, filename) {
  const btn = document.getElementById(btnId);
  if (!btn) return;
  let timer = null;
  btn.onclick = () => {
    const count = exportVisibleTableToCsv(tableId, filename);
    const span = btn.querySelector('span');
    if (span) span.textContent = `Exported (${count})`;
    btn.classList.add('is-exported');
    const live = document.getElementById('table-sort-status');
    if (live) live.textContent = `Exported ${count} visible rows to ${filename}.`;
    if (timer) clearTimeout(timer);
    timer = setTimeout(() => {
      if (span) span.textContent = 'Export CSV';
      btn.classList.remove('is-exported');
    }, 2000);
  };
}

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
    appState.activeTab = TAB_TO_HASH[tabId];
    syncUrlState();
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

  // Check initial URL query/hash deep link
  const initialTabKey = appState.activeTab;
  if (HASH_TO_TAB[initialTabKey] && TAB_IDS.includes(HASH_TO_TAB[initialTabKey])) {
    activateTab(HASH_TO_TAB[initialTabKey], { updateHash: false });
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

  const optionalManifest = [
    ['storeOptimizer', './data/store_optimizer.json'],
    ['geojson', './data/malaysia_districts.geojson'],
  ];

  const [results, optResults] = await Promise.all([
    Promise.allSettled(manifest.map(([, path]) => fetchJson(path))),
    Promise.allSettled(optionalManifest.map(([, path]) => fetchJson(path))),
  ]);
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

  optResults.forEach((result, i) => {
    const [key] = optionalManifest[i];
    appState.data[key] = result.status === 'fulfilled' ? result.value : null;
  });

  appState.geojsonReady = appState.data.geojson
    ? registerMalaysiaDistrictsMap(appState.data.geojson)
    : false;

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
    const abn = kpis.anomaly_abnormal_shock_count;
    setText('kpi-alerts-total', fmtNum(crit + high + watch));

    const breakdown = document.getElementById('kpi-alerts-breakdown');
    if (breakdown) {
      clearEl(breakdown);
      breakdown.append(
        el('span', { className: 'kpi-chip' }, [
          el('span', { className: 'mini-dot critical', 'aria-hidden': 'true' }),
          `${crit} Crit`,
        ]),
        el('span', { className: 'kpi-chip' }, [
          el('span', { className: 'mini-dot high', 'aria-hidden': 'true' }),
          `${high} High`,
        ]),
        el('span', { className: 'kpi-chip' }, [
          el('span', { className: 'mini-dot watch', 'aria-hidden': 'true' }),
          `${watch} Watch`,
        ]),
        isFiniteNum(abn) ? el('span', { className: 'kpi-chip' }, [`${abn} Abnormal`]) : ''
      );
    }
  }
}

function fmtLocation(district, state, displayOverride) {
  if (displayOverride) return displayOverride;
  if (!district) return state || '—';
  if (!state || String(district).trim().toLowerCase() === String(state).trim().toLowerCase()) {
    return district;
  }
  return `${district}, ${state}`;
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
  const v2 = meta.v2_features;
  const v2Note = v2
    ? ` · v2.0 (${fmtNum(v2.geojson_districts_matched)} map districts, ${fmtNum(v2.store_optimizer_stores)} optimizer stores)`
    : '';
  setText(
    'global-vintage-footer',
    `Snapshot built ${fmtDate(meta.generated_at)} · ${fmtNum(meta.premises_covered)} premises · ${fmtPct(meta.crosswalk_coverage_pct, 1)} district crosswalk${v2Note}`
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
          ch ? `${ch.premise_type} · ${fmtLocation(ch.district, ch.state, ch.display_location)}` : '—',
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
          pr ? `${pr.premise_type} · ${fmtLocation(pr.district, pr.state, pr.display_location)}` : '—',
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

function selectDistrictEverywhere(mapKey, { scroll = false, highlight = false } = {}) {
  if (!mapKey) return;
  appState.selectedDistrictMapKey = String(mapKey);
  syncUrlState();

  const districts = appState.data.districtMacro?.districts || [];
  const matched = districts.find(
    (d) => String(d.map_key || `${d.state}::${d.district}`) === String(mapKey)
  );
  if (matched) {
    const label = matched.display_name || `${matched.district}, ${matched.state}`;
    const idxTxt = isFiniteNum(matched.basket_index) ? fmtNum(matched.basket_index, 1) : '—';
    setText('map-selection-bar', `Selected: ${label} (Index ${idxTxt})`);
  } else {
    setText('map-selection-bar', `Selected: ${String(mapKey).replace('::', ', ')}`);
  }

  if (appState.storeFinderHandle) {
    appState.storeFinderHandle.setDistrict(mapKey, { scroll, highlight, emit: false });
  }
  renderDistrictChoropleth('chart-district-map', {
    districtMacro: appState.data.districtMacro,
    metric: appState.mapMetric,
    region: appState.mapRegion,
    selectedMapKey: appState.selectedDistrictMapKey,
    onSelectDistrict: (key) => selectDistrictEverywhere(key, { scroll: true, highlight: true }),
  });
}

function renderOlsRegressionCard() {
  const card = document.getElementById('ols-regression-card');
  const ols = appState.data.districtMacro?.multivariate_ols;
  if (!card) return;
  if (!ols || !Array.isArray(ols.coefficients) || !ols.coefficients.length) {
    card.hidden = true;
    return;
  }
  card.hidden = false;

  setText('ols-formula', ols.formula || '');
  setText('ols-se-type', ols.se_type || 'HC3 Robust SEs');
  setText('ols-n', fmtNum(ols.n));
  setText('ols-r2', isFiniteNum(ols.r_squared) ? ols.r_squared.toFixed(3) : '—');
  setText('ols-adj-r2', isFiniteNum(ols.adj_r_squared) ? ols.adj_r_squared.toFixed(3) : '—');
  setText('ols-f', isFiniteNum(ols.f_stat) ? ols.f_stat.toFixed(2) : '—');
  setText('ols-f-p', fmtPValue(ols.f_pvalue));

  const callout = document.getElementById('ols-simpson-callout');
  if (callout) {
    clearEl(callout);
    callout.append(
      el('strong', {}, ['Simpson\u2019s Paradox Note: ']),
      ols.simpson_paradox_note ||
        'Raw bivariate income/price correlations reverse once East Malaysia geography is held constant.'
    );
  }

  const coefBody = document.getElementById('ols-coef-body');
  if (coefBody) {
    clearEl(coefBody);
    for (const c of ols.coefficients) {
      const betaClass =
        c.p_value < 0.05
          ? c.beta > 0
            ? 'crimson-text'
            : 'emerald-text'
          : '';
      coefBody.appendChild(
        el('tr', {}, [
          el('th', { scope: 'row' }, [
            c.label || c.term,
            c.sig ? el('span', { className: 'sig-tag' }, [c.sig]) : null,
          ]),
          el('td', { className: `num mono ${betaClass}` }, [fmtSignedNum(c.beta, 3)]),
          el('td', { className: 'num mono muted-text' }, [
            isFiniteNum(c.se_hc3) ? c.se_hc3.toFixed(3) : '—',
          ]),
          el('td', { className: 'num mono' }, [
            isFiniteNum(c.t_stat) ? c.t_stat.toFixed(2) : '—',
          ]),
          el('td', { className: 'num mono' }, [fmtPValue(c.p_value)]),
        ])
      );
    }
  }

  const renderResidualList = (listId, rows, isOver) => {
    const ul = document.getElementById(listId);
    if (!ul) return;
    clearEl(ul);
    for (const r of (rows || []).slice(0, 5)) {
      const name = r.display_name || `${r.district}, ${r.state}`;
      const key = r.map_key || `${r.state}::${r.district}`;
      ul.appendChild(
        el('li', {}, [
          el(
            'button',
            {
              type: 'button',
              className: 'residual-btn',
              title: `Inspect cheapest stores in ${name}`,
              on: {
                click: () => selectDistrictEverywhere(key, { scroll: true, highlight: true }),
              },
            },
            [
              el('span', { style: { 'min-inline-size': '0' } }, [
                el('span', { className: 'residual-dist-name' }, [name]),
                el('span', { className: 'residual-dist-sub' }, [
                  `Obs ${fmtNum(r.basket_index, 1)} vs Pred ${fmtNum(r.predicted_basket_index, 1)}`,
                ]),
              ]),
              el('span', { className: `residual-val ${isOver ? 'crimson-text' : 'emerald-text'}` }, [
                fmtSignedNum(r.residual_basket_index, 1),
              ]),
            ]
          ),
        ])
      );
    }
  };

  renderResidualList('ols-overpriced-list', ols.top_overpriced_residuals, true);
  renderResidualList('ols-underpriced-list', ols.top_underpriced_residuals, false);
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
      const hay = `${d.display_name || ''} ${d.district} ${d.state}`.toLowerCase();
      if (!hay.includes(q)) return false;
    }
    return true;
  });

  if (countEl) {
    countEl.textContent = `Showing ${filtered.length} of ${allDistricts.length} matched districts`;
  }

  if (!filtered.length) {
    renderEmptyRow(tbody, 12, 'No districts match your current search or state filter.');
    return;
  }

  clearEl(tbody);
  const frag = document.createDocumentFragment();
  for (const d of filtered) {
    const isFallback = d.macro_fallback_level === 'state';
    const displayName = d.display_name || `${d.district}, ${d.state}`;
    const mapKey = d.map_key || `${d.state}::${d.district}`;
    const idxClass =
      d.basket_index <= 98 ? 'emerald-text' : d.basket_index >= 102 ? 'crimson-text' : '';
    const resVal = d.residual_basket_index;
    const resClass =
      isFiniteNum(resVal) ? (resVal >= 2 ? 'crimson-text' : resVal <= -2 ? 'emerald-text' : '') : '';
    const alertCount = isFiniteNum(d.active_alert_count) ? d.active_alert_count : 0;

    frag.appendChild(
      el('tr', {}, [
        el('th', { scope: 'row', dataset: { value: displayName, csv: displayName } }, [
          el(
            'button',
            {
              type: 'button',
              className: 'link-cell-btn',
              title: `Open ${displayName} in Cheapest Store Finder`,
              on: {
                click: () => selectDistrictEverywhere(mapKey, { scroll: true, highlight: true }),
              },
            },
            [displayName]
          ),
          el('span', { className: 'cell-sub' }, [
            `${fmtNum(d.n_premises)} premises · ${fmtNum(d.n_basket_items_obs)}/15 items`,
          ]),
        ]),
        el('td', { dataset: { value: d.state, csv: d.state } }, [d.state]),
        el(
          'td',
          {
            className: `num ${idxClass}`,
            dataset: { value: d.basket_index ?? '', csv: isFiniteNum(d.basket_index) ? d.basket_index.toFixed(1) : '' },
          },
          [fmtNum(d.basket_index, 1)]
        ),
        el(
          'td',
          {
            className: `num mono ${resClass}`,
            dataset: { value: resVal ?? '', csv: isFiniteNum(resVal) ? resVal.toFixed(2) : '' },
          },
          [fmtSignedNum(resVal, 2)]
        ),
        el(
          'td',
          {
            className: 'num',
            dataset: { value: d.basket_cost_rm ?? '', csv: isFiniteNum(d.basket_cost_rm) ? d.basket_cost_rm.toFixed(2) : '' },
          },
          [fmtRM(d.basket_cost_rm)]
        ),
        el(
          'td',
          {
            className: 'num',
            dataset: { value: d.income_median_2024 ?? '', csv: isFiniteNum(d.income_median_2024) ? Math.round(d.income_median_2024) : '' },
          },
          [fmtRM(d.income_median_2024, 0)]
        ),
        el(
          'td',
          {
            className: 'num',
            dataset: { value: d.gini_2024 ?? '', csv: isFiniteNum(d.gini_2024) ? d.gini_2024.toFixed(3) : '' },
          },
          [isFiniteNum(d.gini_2024) ? d.gini_2024.toFixed(3) : '—']
        ),
        el(
          'td',
          {
            className: 'num',
            dataset: { value: d.gdp_per_capita_2020_rm ?? '', csv: isFiniteNum(d.gdp_per_capita_2020_rm) ? Math.round(d.gdp_per_capita_2020_rm) : '' },
          },
          [fmtRM(d.gdp_per_capita_2020_rm, 0)]
        ),
        el(
          'td',
          {
            className: 'num',
            dataset: { value: d.poverty_abs_2024 ?? '', csv: isFiniteNum(d.poverty_abs_2024) ? d.poverty_abs_2024.toFixed(1) : '' },
          },
          [fmtPct(d.poverty_abs_2024, 1)]
        ),
        el(
          'td',
          {
            className: 'num emerald-text',
            dataset: {
              value: d.cheapest_store_savings_pct ?? '',
              csv: isFiniteNum(d.cheapest_store_savings_pct) ? d.cheapest_store_savings_pct.toFixed(1) : '',
            },
          },
          [fmtPct(d.cheapest_store_savings_pct, 1)]
        ),
        el(
          'td',
          {
            className: 'num',
            dataset: { value: alertCount, csv: String(alertCount) },
          },
          [
            alertCount > 0
              ? el('span', { className: 'alert-count-badge' }, [fmtNum(alertCount, 0)])
              : el('span', { className: 'muted-text' }, ['0']),
          ]
        ),
        el(
          'td',
          {
            dataset: {
              value: isFallback ? 'State avg' : 'District',
              csv: isFallback ? 'State avg' : 'District',
            },
          },
          [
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
          ]
        ),
      ])
    );
  }
  tbody.appendChild(frag);
  reapplyCurrentSort(table);
}

function redrawTab1Charts() {
  renderDistrictChoropleth('chart-district-map', {
    districtMacro: appState.data.districtMacro,
    metric: appState.mapMetric,
    region: appState.mapRegion,
    selectedMapKey: appState.selectedDistrictMapKey,
    onSelectDistrict: (key) => selectDistrictEverywhere(key, { scroll: true, highlight: true }),
  });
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
  const macroStateEl = document.getElementById('macro-state-filter');
  const distTableStateEl = document.getElementById('district-table-state');
  populateStateOptions(macroStateEl, states);
  populateStateOptions(distTableStateEl, states);
  if (macroStateEl && states.includes(appState.macroStateFilter)) {
    macroStateEl.value = appState.macroStateFilter;
  } else {
    appState.macroStateFilter = 'ALL';
  }
  if (distTableStateEl && states.includes(appState.districtTableState)) {
    distTableStateEl.value = appState.districtTableState;
  } else {
    appState.districtTableState = 'ALL';
  }

  // Sync pill active states from URL state on load
  const mapRegionPills = document.querySelectorAll('#map-region-pills [data-map-region]');
  const mapMetricPills = document.querySelectorAll('#map-metric-pills [data-map-metric]');
  const metricPills = document.querySelectorAll('#macro-metric-pills [data-metric]');

  const syncPillGroup = (nodes, attr, val) => {
    nodes.forEach((b) => {
      const active = b.getAttribute(attr) === val;
      b.classList.toggle('active', active);
      b.setAttribute('aria-pressed', active ? 'true' : 'false');
    });
  };
  syncPillGroup(mapRegionPills, 'data-map-region', appState.mapRegion);
  syncPillGroup(mapMetricPills, 'data-map-metric', appState.mapMetric);
  syncPillGroup(metricPills, 'data-metric', appState.macroMetric);

  // Metric & map selector pills (bind once so Retry is idempotent)
  if (!appState.bound.tab1) {
    appState.bound.tab1 = true;

    mapRegionPills.forEach((btn) => {
      btn.addEventListener('click', () => {
        const reg = btn.dataset.mapRegion;
        appState.mapRegion = VALID_MAP_REGIONS.has(reg) ? reg : 'all';
        syncPillGroup(mapRegionPills, 'data-map-region', appState.mapRegion);
        renderDistrictChoropleth('chart-district-map', {
          districtMacro: appState.data.districtMacro,
          metric: appState.mapMetric,
          region: appState.mapRegion,
          selectedMapKey: appState.selectedDistrictMapKey,
          onSelectDistrict: (key) => selectDistrictEverywhere(key, { scroll: true, highlight: true }),
        });
      });
    });

    mapMetricPills.forEach((btn) => {
      btn.addEventListener('click', () => {
        appState.mapMetric = btn.dataset.mapMetric;
        syncPillGroup(mapMetricPills, 'data-map-metric', appState.mapMetric);
        syncUrlState();
        renderDistrictChoropleth('chart-district-map', {
          districtMacro: appState.data.districtMacro,
          metric: appState.mapMetric,
          region: appState.mapRegion,
          selectedMapKey: appState.selectedDistrictMapKey,
          onSelectDistrict: (key) => selectDistrictEverywhere(key, { scroll: true, highlight: true }),
        });
      });
    });

    metricPills.forEach((btn) => {
      btn.addEventListener('click', () => {
        appState.macroMetric = btn.dataset.metric;
        syncPillGroup(metricPills, 'data-metric', appState.macroMetric);
        syncUrlState();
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
        syncUrlState();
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
        syncUrlState();
        renderDistrictTable();
      });
    }
  }

  wireExportButton('export-district-csv', 'district-table', 'malaysia-district-cost-of-living.csv');

  // Store Basket Optimizer (v2.0)
  appState.storeFinderHandle = initStoreFinder(appState.data.storeOptimizer, {
    initialMapKey: appState.selectedDistrictMapKey,
    onDistrictChange: (mapKey) => {
      appState.selectedDistrictMapKey = mapKey;
      syncUrlState();
      const matched = (dm?.districts || []).find(
        (d) => String(d.map_key || `${d.state}::${d.district}`) === String(mapKey)
      );
      if (matched) {
        setText(
          'map-selection-bar',
          `Selected: ${matched.display_name || `${matched.district}, ${matched.state}`} (Index ${fmtNum(matched.basket_index, 1)})`
        );
      }
      renderDistrictChoropleth('chart-district-map', {
        districtMacro: appState.data.districtMacro,
        metric: appState.mapMetric,
        region: appState.mapRegion,
        selectedMapKey: appState.selectedDistrictMapKey,
        onSelectDistrict: (key) => selectDistrictEverywhere(key, { scroll: true, highlight: true }),
      });
    },
  });
  if (!appState.selectedDistrictMapKey && appState.storeFinderHandle?.getDistrict) {
    appState.selectedDistrictMapKey = appState.storeFinderHandle.getDistrict();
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
  renderOlsRegressionCard();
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

function renderDieselEventStudySummary() {
  const es = appState.data.cpiMacro?.event_study_diesel_transport;
  const s = es?.summary;
  if (!s) return;

  if (s.pre_window && s.post_window) {
    setText('did-window-note', `Pre: ${s.pre_window} · Post: ${s.post_window}`);
  }
  setText(
    'did-sabah-pre-post',
    `${fmtSignedPct(s.sabah_pre_mean_yoy, 1)} → ${fmtSignedPct(s.sabah_post_mean_yoy, 1)}`
  );
  setText(
    'did-sabah-peak',
    `${fmtSignedPct(s.sabah_peak_yoy, 1)}${s.sabah_peak_date ? ` (${fmtShortMonth(s.sabah_peak_date)})` : ''}`
  );
  const sabDid = document.getElementById('did-sabah-vs-pen');
  if (sabDid) {
    sabDid.textContent = fmtSignedPp(s.did_sabah_vs_peninsular_pp, 1);
    sabDid.className = `tabular ${(s.did_sabah_vs_peninsular_pp || 0) > 0.2 ? 'crimson-text' : ''}`;
  }
  const emDid = document.getElementById('did-east-vs-pen');
  if (emDid) {
    emDid.textContent = fmtSignedPp(s.did_east_vs_peninsular_pp, 1);
    emDid.className = `tabular ${(s.did_east_vs_peninsular_pp || 0) > 0.2 ? 'crimson-text' : ''}`;
  }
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
  renderDieselEventStudySummary();
  renderDieselTransportEventChart('chart-diesel-transport-event', cpi.event_study_diesel_transport);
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
  appState.fuelCalcHandle = initFuelCalculator(fuel, districts, {
    initialState: appState.fuelInitialState,
    onStateChange: () => syncUrlState(),
  });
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

function seasonMeta(flag) {
  const f = String(flag || '').toUpperCase();
  if (f === 'ABNORMAL_SHOCK') return { label: 'Abnormal Shock', cls: 'abnormal', rank: 3 };
  if (f === 'MONSOON_SEASONAL') return { label: 'Monsoon Seasonal', cls: 'monsoon', rank: 2 };
  return { label: 'No Prior Year', cls: 'none', rank: 1 };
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
    const sm = seasonMeta(a.seasonality_flag);
    const loc = a.display_location || `${a.district}, ${a.state}`;
    const savings =
      isFiniteNum(a.recent_median_rm) && isFiniteNum(a.cheapest_local_price_rm)
        ? a.recent_median_rm - a.cheapest_local_price_rm
        : null;

    grid.appendChild(
      el('article', { className: `alert-feature-card sev-${sc}` }, [
        el('div', { className: 'alert-feature-top' }, [
          el('div', { className: 'alert-badge-pair' }, [
            el('span', { className: `sev-badge ${sc}` }, [String(a.severity).toUpperCase()]),
            el('span', { className: `season-badge ${sm.cls}` }, [sm.label]),
          ]),
          el('span', { className: 'mono muted-text' }, [
            `Z: ${isFiniteNum(a.modified_z) ? a.modified_z.toFixed(1) : '—'}`,
          ]),
        ]),
        el('h4', { className: 'alert-feature-title' }, [`${a.item} (${a.unit})`]),
        el('div', { className: 'alert-feature-loc' }, [
          `${loc} · ${fmtNum(a.n_premises_recent)} premises`,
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
    const seas = String(a.seasonality_flag || 'NO_PRIOR_BENCHMARK').toUpperCase();
    if (appState.alertSeverity !== 'ALL' && sev !== appState.alertSeverity) return false;
    if (appState.alertSeasonality !== 'ALL' && seas !== appState.alertSeasonality) return false;
    if (appState.alertState !== 'ALL' && a.state !== appState.alertState) return false;
    if (appState.alertGroup !== 'ALL' && a.item_group !== appState.alertGroup) return false;
    if (q) {
      const loc = a.display_location || `${a.district} ${a.state}`;
      const hay = `${a.item} ${loc} ${a.district} ${a.state} ${a.item_group} ${a.cheapest_local_premise || ''}`.toLowerCase();
      if (!hay.includes(q)) return false;
    }
    return true;
  });

  if (countEl) {
    countEl.textContent = `Showing ${filtered.length} of ${allAlerts.length} active alerts`;
  }

  if (!filtered.length) {
    renderEmptyRow(tbody, 12, 'No local spike alerts match the active filters.');
    return;
  }

  clearEl(tbody);
  const frag = document.createDocumentFragment();
  for (const a of filtered) {
    const sc = sevClass(a.severity);
    const sm = seasonMeta(a.seasonality_flag);
    const sevRank = SEV_ORDER[String(a.severity).toUpperCase()] || 0;
    const loc = a.display_location || `${a.district}, ${a.state}`;
    const excessVal = a.excess_above_seasonal_pct;
    const excessClass =
      isFiniteNum(excessVal) ? (excessVal > 5 ? 'crimson-text' : excessVal < 0 ? 'emerald-text' : '') : '';
    const yoyVal = a.pct_vs_prior_year;
    const yoyClass =
      isFiniteNum(yoyVal) ? (yoyVal > 5 ? 'crimson-text' : yoyVal < -2 ? 'emerald-text' : '') : '';

    frag.appendChild(
      el('tr', {}, [
        el('th', { scope: 'row', dataset: { value: a.item, csv: `${a.item} (${a.unit})` } }, [
          a.item,
          el('span', { className: 'cell-sub' }, [`${a.unit} · ${a.item_group || ''}`]),
        ]),
        el(
          'td',
          { dataset: { value: `${sevRank}-${a.severity}`, csv: String(a.severity).toUpperCase() } },
          [el('span', { className: `sev-badge ${sc}` }, [String(a.severity).toUpperCase()])]
        ),
        el(
          'td',
          { dataset: { value: `${sm.rank}-${sm.label}`, csv: sm.label } },
          [el('span', { className: `season-badge ${sm.cls}` }, [sm.label])]
        ),
        el('td', { dataset: { value: loc, csv: loc } }, [
          loc,
          el('span', { className: 'cell-sub' }, [`${fmtNum(a.n_premises_recent)} outlets`]),
        ]),
        el(
          'td',
          {
            className: 'num',
            dataset: {
              value: a.recent_median_rm ?? '',
              csv: isFiniteNum(a.recent_median_rm) ? a.recent_median_rm.toFixed(2) : '',
            },
          },
          [
            fmtRM(a.recent_median_rm),
            el('span', { className: 'cell-sub' }, [`Base ${fmtRM(a.baseline_median_rm)}`]),
          ]
        ),
        el(
          'td',
          {
            className: 'num crimson-text',
            dataset: {
              value: a.pct_vs_baseline ?? '',
              csv: isFiniteNum(a.pct_vs_baseline) ? a.pct_vs_baseline.toFixed(1) : '',
            },
          },
          [fmtSignedPct(a.pct_vs_baseline, 1)]
        ),
        el(
          'td',
          {
            className: `num ${yoyClass}`,
            dataset: {
              value: yoyVal ?? '',
              csv: isFiniteNum(yoyVal) ? yoyVal.toFixed(1) : '',
            },
          },
          [
            fmtSignedPct(yoyVal, 1),
            isFiniteNum(a.prior_year_recent_median_rm)
              ? el('span', { className: 'cell-sub' }, [`PY ${fmtRM(a.prior_year_recent_median_rm)}`])
              : null,
          ]
        ),
        el(
          'td',
          {
            className: `num ${excessClass}`,
            dataset: {
              value: excessVal ?? '',
              csv: isFiniteNum(excessVal) ? excessVal.toFixed(1) : '',
            },
          },
          [
            fmtSignedPct(excessVal, 1),
            isFiniteNum(a.prior_year_seasonal_pct)
              ? el('span', { className: 'cell-sub' }, [
                  `Seas ${fmtSignedPct(a.prior_year_seasonal_pct, 1)}`,
                ])
              : null,
          ]
        ),
        el(
          'td',
          {
            className: 'num',
            dataset: {
              value: a.pct_vs_national ?? '',
              csv: isFiniteNum(a.pct_vs_national) ? a.pct_vs_national.toFixed(1) : '',
            },
          },
          [fmtSignedPct(a.pct_vs_national, 1)]
        ),
        el(
          'td',
          {
            className: 'num',
            dataset: {
              value: a.modified_z ?? '',
              csv: isFiniteNum(a.modified_z) ? a.modified_z.toFixed(1) : '',
            },
          },
          [isFiniteNum(a.modified_z) ? a.modified_z.toFixed(1) : '—']
        ),
        el(
          'td',
          {
            className: 'num',
            dataset: {
              value: a.local_spread_pct ?? '',
              csv: isFiniteNum(a.local_spread_pct) ? a.local_spread_pct.toFixed(1) : '',
            },
          },
          [fmtPct(a.local_spread_pct, 1)]
        ),
        el(
          'td',
          {
            dataset: {
              value: a.cheapest_local_premise || '',
              csv: a.cheapest_local_premise
                ? `${a.cheapest_local_premise} (${fmtRM(a.cheapest_local_price_rm)})`
                : '',
            },
          },
          [
            a.cheapest_local_premise || '—',
            el('span', { className: 'cell-sub emerald-text' }, [
              isFiniteNum(a.cheapest_local_price_rm) ? fmtRM(a.cheapest_local_price_rm) : '—',
            ]),
          ]
        ),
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
            `${s.premise_type || ''} · ${fmtLocation(s.district, s.state, s.display_location)}`,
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
  setText('sum-abnormal', fmtNum(sum.abnormal_shock));
  setText('sum-monsoon', fmtNum(sum.monsoon_seasonal));
  setText('sum-items', fmtNum(sum.items_scanned));
  setText('sum-quarantined', fmtNum(sum.quarantined_count));

  if (anom.prior_year_window?.recent_start) {
    setText('th-prior-year-label', `vs. ${fmtShortMonth(anom.prior_year_window.recent_start)}`);
    applyTableLabels(document.getElementById('alert-table'));
  }

  const alerts = anom.alerts || [];
  const states = Array.from(new Set(alerts.map((a) => a.state).filter(Boolean))).sort();
  const groups = Array.from(new Set(alerts.map((a) => a.item_group).filter(Boolean))).sort();

  const alertStateEl = document.getElementById('alert-state-filter');
  populateStateOptions(alertStateEl, states);
  if (alertStateEl && states.includes(appState.alertState)) {
    alertStateEl.value = appState.alertState;
  } else {
    appState.alertState = 'ALL';
  }

  const grpSel = document.getElementById('alert-group-filter');
  if (grpSel) {
    clearEl(grpSel);
    grpSel.appendChild(el('option', { value: 'ALL' }, ['All Item Groups']));
    for (const g of groups) {
      grpSel.appendChild(el('option', { value: g }, [g]));
    }
  }

  const sevPills = document.querySelectorAll('#severity-filter-pills [data-severity]');
  const seasPills = document.querySelectorAll('#seasonality-filter-pills [data-seasonality]');
  const syncFilterPills = (nodes, attr, val) => {
    nodes.forEach((b) => {
      const active = b.getAttribute(attr) === val;
      b.classList.toggle('active', active);
      b.setAttribute('aria-pressed', active ? 'true' : 'false');
    });
  };
  syncFilterPills(sevPills, 'data-severity', appState.alertSeverity);
  syncFilterPills(seasPills, 'data-seasonality', appState.alertSeasonality);

  if (!appState.bound.tab4) {
    appState.bound.tab4 = true;
    sevPills.forEach((btn) => {
      btn.addEventListener('click', () => {
        appState.alertSeverity = btn.dataset.severity;
        syncFilterPills(sevPills, 'data-severity', appState.alertSeverity);
        syncUrlState();
        renderAlertsTable();
      });
    });

    seasPills.forEach((btn) => {
      btn.addEventListener('click', () => {
        appState.alertSeasonality = btn.dataset.seasonality;
        syncFilterPills(seasPills, 'data-seasonality', appState.alertSeasonality);
        syncUrlState();
        renderAlertsTable();
      });
    });

    const aState = document.getElementById('alert-state-filter');
    if (aState) {
      aState.addEventListener('change', () => {
        appState.alertState = aState.value;
        syncUrlState();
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

  wireExportButton('export-alerts-csv', 'alert-table', 'malaysia-spike-alerts.csv');

  initSortableTable('alert-table', { defaultCol: 5, defaultDir: 'descending' });
  initSortableTable('quarantine-table', { defaultCol: 5, defaultDir: 'descending' });

  renderFeaturedAlerts();
  renderAlertsTable();
  renderQuarantineTable();
}

/* ==========================================================================
   Bootstrap
   ========================================================================== */
function bootstrap() {
  readInitialUrlState();
  initThemeToggle();
  initShareButton();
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
