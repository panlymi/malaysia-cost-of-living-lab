/**
 * Apache ECharts 5 visualization suite with live light/dark re-theming,
 * ResizeObserver responsiveness, and HTML-escaped editorial tooltips.
 */

import {
  escapeHtml,
  fmtNum,
  fmtRM,
  fmtPct,
  fmtSignedPct,
  fmtSignedNum,
  fmtSignedPp,
  fmtDate,
  isFiniteNum,
} from './tables.js';

let registeredDistrictProps = new Map();
let districtsMapRegistered = false;

const chartRegistry = new Map();
const resizeObservers = new Map();
const rethemeCallbacks = new Set();

function isDarkMode() {
  const meta = document.querySelector('meta[name="color-scheme"]');
  const content = meta ? meta.getAttribute('content') : 'light dark';
  if (content === 'dark') return true;
  if (content === 'light') return false;
  return window.matchMedia && window.matchMedia('(prefers-color-scheme: dark)').matches;
}

export function getChartTheme() {
  const dark = isDarkMode();
  return {
    dark,
    bg: 'transparent',
    surface: dark ? '#141a22' : '#ffffff',
    text: dark ? '#edf1f6' : '#151c24',
    textSecondary: dark ? '#9ba8b8' : '#44505f',
    textMuted: dark ? '#768395' : '#677280',
    gridLine: dark ? 'rgba(155, 168, 184, 0.14)' : 'rgba(68, 80, 95, 0.12)',
    axisLine: dark ? '#3a4759' : '#c5bcaa',
    tooltipBg: dark ? '#1b232e' : '#ffffff',
    tooltipBorder: dark ? '#3a4759' : '#d6cebe',
    accent: dark ? '#34b8a0' : '#0e6b5e',
    accentBlue: dark ? '#60a5fa' : '#1e4e79',
    emerald: dark ? '#34d399' : '#0d7a5f',
    amber: dark ? '#f59e0b' : '#b45309',
    crimson: dark ? '#f87171' : '#b42318',
    violet: dark ? '#a78bfa' : '#6d28d9',
    slate: dark ? '#94a3b8' : '#64748b',
    fontSans: '"Inter", -apple-system, BlinkMacSystemFont, "Segoe UI", sans-serif',
    fontMono: '"JetBrains Mono", ui-monospace, Menlo, Consolas, monospace',
  };
}

function getOrCreateChart(containerId) {
  const dom = document.getElementById(containerId);
  if (!dom) return null;
  if (typeof window.echarts === 'undefined') {
    dom.textContent = '';
    const msg = document.createElement('div');
    msg.className = 'chart-fallback';
    msg.textContent = 'Chart library failed to load. Check network access to jsDelivr CDN.';
    dom.appendChild(msg);
    return null;
  }

  let chart = window.echarts.getInstanceByDom(dom);
  if (!chart) {
    dom.textContent = '';
    chart = window.echarts.init(dom, undefined, { renderer: 'canvas' });
    chartRegistry.set(containerId, chart);

    if (typeof ResizeObserver !== 'undefined') {
      const ro = new ResizeObserver(() => {
        if (dom.offsetWidth > 0 && dom.offsetHeight > 0) {
          chart.resize();
        }
      });
      ro.observe(dom);
      resizeObservers.set(containerId, ro);
    }
  }
  return chart;
}

function showChartEmpty(containerId, message) {
  const existing = chartRegistry.get(containerId);
  if (existing) {
    existing.dispose();
    chartRegistry.delete(containerId);
  }
  const ro = resizeObservers.get(containerId);
  if (ro) {
    ro.disconnect();
    resizeObservers.delete(containerId);
  }
  const dom = document.getElementById(containerId);
  if (!dom) return;
  dom.textContent = '';
  const box = document.createElement('div');
  box.className = 'chart-fallback';
  box.textContent = message;
  dom.appendChild(box);
}

export function registerChartRetheme(fn) {
  rethemeCallbacks.add(fn);
}

export function rethemeAllCharts() {
  for (const fn of rethemeCallbacks) {
    try {
      fn();
    } catch (err) {
      console.error('Chart re-theme error:', err);
    }
  }
}

export function resizeChartsInPanel(panelEl) {
  if (!panelEl) return;
  panelEl.querySelectorAll('.chart-box').forEach((box) => {
    const chart = chartRegistry.get(box.id);
    if (chart && box.offsetWidth > 0 && box.offsetHeight > 0) {
      chart.resize();
    }
  });
}

function baseTooltip(theme) {
  return {
    backgroundColor: theme.tooltipBg,
    borderColor: theme.tooltipBorder,
    borderWidth: 1,
    textStyle: {
      color: theme.text,
      fontFamily: theme.fontSans,
      fontSize: 12,
    },
    extraCssText: 'box-shadow: 0 8px 24px rgba(0,0,0,0.16); border-radius: 8px; padding: 10px 12px;',
  };
}

function regionOfState(state) {
  if (!state) return 'Peninsular Malaysia';
  if (state === 'Sabah' || state === 'Sarawak') return 'Sabah & Sarawak';
  if (state.startsWith('W.P.')) return 'Federal Territories';
  return 'Peninsular Malaysia';
}

/* ==========================================================================
   Tab 1: District Macro Scatter Plot
   ========================================================================== */
export function renderMacroScatter(containerId, data, metricKey, stateFilter = 'ALL') {
  const districts = data?.districts || [];
  const corr = data?.correlations?.[metricKey];
  if (!districts.length || !corr) {
    showChartEmpty(containerId, 'No district macro correlation data available.');
    return;
  }

  const chart = getOrCreateChart(containerId);
  if (!chart) return;
  const theme = getChartTheme();

  const validAll = districts.filter(
    (d) => isFiniteNum(d[metricKey]) && isFiniteNum(d.basket_index)
  );
  if (!validAll.length) {
    showChartEmpty(containerId, 'No valid observations for selected indicator.');
    return;
  }

  const filtered =
    stateFilter && stateFilter !== 'ALL'
      ? validAll.filter((d) => d.state === stateFilter)
      : validAll;

  const xValues = validAll.map((d) => d[metricKey]);
  const xMin = Math.min(...xValues);
  const xMax = Math.max(...xValues);
  const xPad = (xMax - xMin) * 0.06 || 1;

  const popValues = validAll.map((d) => d.population_2026_k || 100);
  const maxPop = Math.max(...popValues, 100);

  const regionGroups = {
    'Peninsular Malaysia': { color: theme.accent, rows: [] },
    'Sabah & Sarawak': { color: theme.amber, rows: [] },
    'Federal Territories': { color: theme.accentBlue, rows: [] },
  };

  for (const d of filtered) {
    const reg = regionOfState(d.state);
    const label = d.display_name || `${d.district}, ${d.state}`;
    regionGroups[reg].rows.push({
      name: label,
      value: [d[metricKey], d.basket_index, d.population_2026_k || 50],
      raw: d,
    });
  }

  const olsLine =
    isFiniteNum(corr.ols_slope) && isFiniteNum(corr.ols_intercept)
      ? [
          [xMin, corr.ols_intercept + corr.ols_slope * xMin],
          [xMax, corr.ols_intercept + corr.ols_slope * xMax],
        ]
      : [];

  const formatXAxis = (v) => {
    if (metricKey === 'gini_2024') return Number(v).toFixed(2);
    if (metricKey === 'poverty_abs_2024') return `${Number(v).toFixed(0)}%`;
    return `RM${Math.round(v / 1000)}k`;
  };

  const formatMetricVal = (v) => {
    if (!isFiniteNum(v)) return '—';
    if (metricKey === 'gini_2024') return v.toFixed(3);
    if (metricKey === 'poverty_abs_2024') return fmtPct(v, 1);
    return fmtRM(v, 0);
  };

  const series = Object.entries(regionGroups)
    .filter(([, cfg]) => cfg.rows.length > 0)
    .map(([name, cfg]) => ({
      name,
      type: 'scatter',
      data: cfg.rows,
      symbolSize: (val) => {
        const pop = val[2] || 50;
        const scaled = Math.sqrt(pop / maxPop) * 28;
        return Math.max(8, Math.min(34, scaled));
      },
      itemStyle: {
        color: cfg.color,
        opacity: 0.78,
        borderColor: theme.surface,
        borderWidth: 1.2,
      },
      emphasis: {
        scale: 1.25,
        itemStyle: { opacity: 1, borderWidth: 2, borderColor: theme.text },
      },
    }));

  if (olsLine.length) {
    series.push({
      name: 'National OLS Fit',
      type: 'line',
      data: olsLine,
      showSymbol: false,
      silent: true,
      lineStyle: {
        color: theme.textSecondary,
        type: 'dashed',
        width: 1.8,
        opacity: stateFilter === 'ALL' ? 0.85 : 0.45,
      },
    });
  }

  chart.setOption(
    {
      backgroundColor: theme.bg,
      textStyle: { fontFamily: theme.fontSans, color: theme.text },
      legend: {
        top: 0,
        left: 0,
        type: 'scroll',
        textStyle: { color: theme.textSecondary, fontSize: 12 },
        itemWidth: 10,
        itemHeight: 10,
      },
      grid: { top: 62, right: 26, bottom: 52, left: 16, containLabel: true },
      tooltip: {
        ...baseTooltip(theme),
        trigger: 'item',
        formatter: (params) => {
          const d = params.data?.raw;
          if (!d) return '';
          const badge =
            d.macro_fallback_level === 'state'
              ? `<span style="color:${theme.amber};font-size:11px;font-weight:600"> · State-level fallback</span>`
              : '';
          return (
            `<div style="font-weight:700;margin-bottom:4px">${escapeHtml(d.display_name || `${d.district}, ${d.state}`)}${badge}</div>` +
            `<div style="display:grid;grid-template-columns:auto auto;gap:2px 14px;font-family:${theme.fontMono};font-size:11.5px">` +
            `<span style="color:${theme.textMuted}">Basket Index</span><span style="text-align:right;font-weight:600">${fmtNum(d.basket_index, 1)}</span>` +
            `<span style="color:${theme.textMuted}">15-Item Basket</span><span style="text-align:right">${fmtRM(d.basket_cost_rm)}</span>` +
            `<span style="color:${theme.textMuted}">${escapeHtml(corr.label)}</span><span style="text-align:right">${formatMetricVal(d[metricKey])}</span>` +
            `<span style="color:${theme.textMuted}">Median Income</span><span style="text-align:right">${fmtRM(d.income_median_2024, 0)}</span>` +
            `<span style="color:${theme.textMuted}">Gini (2024)</span><span style="text-align:right">${isFiniteNum(d.gini_2024) ? d.gini_2024.toFixed(3) : '—'}</span>` +
            `<span style="color:${theme.textMuted}">GDP / Capita</span><span style="text-align:right">${fmtRM(d.gdp_per_capita_2020_rm, 0)}</span>` +
            `<span style="color:${theme.textMuted}">Population</span><span style="text-align:right">${fmtNum(d.population_2026_k, 1)}k</span>` +
            `<span style="color:${theme.textMuted}">Basket / Income</span><span style="text-align:right">${fmtPct(d.basket_to_income_pct, 2)}</span>` +
            `</div>`
          );
        },
      },
      xAxis: {
        type: 'value',
        name: `${corr.label}${corr.x_unit ? ` (${corr.x_unit})` : ''}`,
        nameLocation: 'middle',
        nameGap: 32,
        nameTextStyle: { color: theme.textSecondary, fontSize: 12, fontWeight: 600 },
        min: Math.floor((xMin - xPad) * 100) / 100,
        max: Math.ceil((xMax + xPad) * 100) / 100,
        axisLabel: { color: theme.textMuted, fontFamily: theme.fontMono, fontSize: 11, formatter: formatXAxis },
        axisLine: { lineStyle: { color: theme.axisLine } },
        splitLine: { lineStyle: { color: theme.gridLine } },
      },
      yAxis: {
        type: 'value',
        name: 'Basket Index (Nat = 100)',
        nameGap: 16,
        nameTextStyle: { color: theme.textSecondary, fontSize: 11.5, fontWeight: 600, align: 'left' },
        scale: true,
        axisLabel: { color: theme.textMuted, fontFamily: theme.fontMono, fontSize: 11 },
        axisLine: { show: false },
        splitLine: { lineStyle: { color: theme.gridLine } },
        min: (val) => Math.floor(val.min - 2),
        max: (val) => Math.ceil(val.max + 2),
      },
      series,
    },
    true
  );

  // Subtle national = 100 reference line
  chart.setOption({
    series: [
      {
        markLine: {
          silent: true,
          symbol: 'none',
          lineStyle: { color: theme.accent, type: 'dotted', width: 1.4, opacity: 0.7 },
          label: {
            formatter: 'National = 100',
            position: 'insideEndTop',
            color: theme.accent,
            fontSize: 10.5,
            fontFamily: theme.fontMono,
          },
          data: [{ yAxis: 100 }],
        },
      },
    ],
  });
}

/* ==========================================================================
   Tab 1: Cross-Store Format Index Bar Chart
   ========================================================================== */
export function renderFormatIndexChart(containerId, formatSummary) {
  if (!Array.isArray(formatSummary) || !formatSummary.length) {
    showChartEmpty(containerId, 'No cross-store format summary available.');
    return;
  }
  const chart = getOrCreateChart(containerId);
  if (!chart) return;
  const theme = getChartTheme();

  const sorted = [...formatSummary].sort(
    (a, b) => (a.avg_relative_price_index || 100) - (b.avg_relative_price_index || 100)
  );
  const labels = sorted.map((f) => f.premise_type);
  const values = sorted.map((f) => ({
    value: f.avg_relative_price_index,
    raw: f,
    itemStyle: {
      color: (f.avg_relative_price_index || 100) <= 100 ? theme.emerald : theme.crimson,
      borderRadius: [0, 5, 5, 0],
    },
  }));

  chart.setOption(
    {
      backgroundColor: theme.bg,
      grid: { top: 28, right: 56, bottom: 32, left: 14, containLabel: true },
      tooltip: {
        ...baseTooltip(theme),
        trigger: 'axis',
        axisPointer: { type: 'shadow' },
        formatter: (params) => {
          const item = params?.[0]?.data?.raw;
          if (!item) return '';
          return (
            `<div style="font-weight:700;margin-bottom:4px">${escapeHtml(item.premise_type)}</div>` +
            `<div style="font-family:${theme.fontMono};font-size:11.5px;line-height:1.6">` +
            `Index: <strong>${fmtNum(item.avg_relative_price_index, 1)}</strong><br>` +
            `Median vs Nat.: <strong>${fmtSignedPct(item.median_delta_vs_national_pct, 1)}</strong><br>` +
            `Premises: ${fmtNum(item.n_premises)}<br>` +
            `Items Covered: ${fmtNum(item.n_items_covered)}` +
            `</div>`
          );
        },
      },
      xAxis: {
        type: 'value',
        min: (v) => Math.floor(Math.min(v.min, 92) - 2),
        max: (v) => Math.ceil(Math.max(v.max, 108) + 2),
        axisLabel: { color: theme.textMuted, fontFamily: theme.fontMono, fontSize: 11 },
        splitLine: { lineStyle: { color: theme.gridLine } },
      },
      yAxis: {
        type: 'category',
        data: labels,
        axisLabel: { color: theme.textSecondary, fontSize: 11.5 },
        axisLine: { lineStyle: { color: theme.axisLine } },
        axisTick: { show: false },
      },
      series: [
        {
          type: 'bar',
          barMaxWidth: 26,
          data: values,
          label: {
            show: true,
            position: 'right',
            fontFamily: theme.fontMono,
            fontSize: 11,
            color: theme.textSecondary,
            formatter: (p) => fmtNum(p.value, 1),
          },
          markLine: {
            silent: true,
            symbol: 'none',
            lineStyle: { color: theme.accentBlue, type: 'dashed', width: 1.5 },
            label: {
              formatter: 'Nat = 100',
              color: theme.accentBlue,
              fontFamily: theme.fontMono,
              fontSize: 10.5,
              position: 'end',
            },
            data: [{ xAxis: 100 }],
          },
        },
      ],
    },
    true
  );
}

/* ==========================================================================
   Tab 1: Single Item Format IQR Range Chart (Custom Box/Whisker Bar)
   ========================================================================== */
export function renderItemFormatChart(containerId, item) {
  const byFormat = item?.by_format || [];
  if (!byFormat.length) {
    showChartEmpty(containerId, 'No store-format breakdown for this item.');
    return;
  }
  const chart = getOrCreateChart(containerId);
  if (!chart) return;
  const theme = getChartTheme();

  const sorted = [...byFormat].sort((a, b) => (a.median_rm || 0) - (b.median_rm || 0));
  const categories = sorted.map((f) => f.premise_type);
  const mins = sorted.map((f) => f.p25_rm);
  const maxs = sorted.map((f) => f.p75_rm);
  const natMed = item.national_median_rm;

  const xMin = Math.min(...mins, natMed) * 0.94;
  const xMax = Math.max(...maxs, natMed) * 1.06;

  // Custom series rendering P25-P75 capsule + bold median tick
  const customData = sorted.map((f, idx) => [idx, f.p25_rm, f.median_rm, f.p75_rm, f.n_premises, f.index_vs_national]);

  chart.setOption(
    {
      backgroundColor: theme.bg,
      grid: { top: 24, right: 28, bottom: 32, left: 14, containLabel: true },
      tooltip: {
        ...baseTooltip(theme),
        trigger: 'item',
        formatter: (p) => {
          const [, p25, med, p75, nPrem, idxVal] = p.data;
          const cat = categories[p.data[0]];
          return (
            `<div style="font-weight:700;margin-bottom:4px">${escapeHtml(cat)}</div>` +
            `<div style="font-family:${theme.fontMono};font-size:11.5px;line-height:1.6">` +
            `Median: <strong>${fmtRM(med)}</strong> (${fmtNum(idxVal, 1)} idx)<br>` +
            `IQR (P25–P75): ${fmtRM(p25)} – ${fmtRM(p75)}<br>` +
            `Premises: ${fmtNum(nPrem)}` +
            `</div>`
          );
        },
      },
      xAxis: {
        type: 'value',
        min: Math.max(0, Number(xMin.toFixed(2))),
        max: Number(xMax.toFixed(2)),
        axisLabel: {
          color: theme.textMuted,
          fontFamily: theme.fontMono,
          fontSize: 10.5,
          formatter: (v) => `RM${Number(v).toFixed(2)}`,
        },
        splitLine: { lineStyle: { color: theme.gridLine } },
      },
      yAxis: {
        type: 'category',
        data: categories,
        axisLabel: { color: theme.textSecondary, fontSize: 11 },
        axisLine: { lineStyle: { color: theme.axisLine } },
        axisTick: { show: false },
      },
      series: [
        {
          type: 'custom',
          name: 'P25–P75 & Median',
          renderItem: (_params, api) => {
            const catIdx = api.value(0);
            const p25Coord = api.coord([api.value(1), catIdx]);
            const medCoord = api.coord([api.value(2), catIdx]);
            const p75Coord = api.coord([api.value(3), catIdx]);
            const belowNat = api.value(2) <= natMed;
            const barColor = belowNat ? theme.emerald : theme.crimson;
            const barH = 12;
            const xLeft = p25Coord[0];
            const width = Math.max(3, p75Coord[0] - p25Coord[0]);

            return {
              type: 'group',
              children: [
                {
                  type: 'rect',
                  shape: { x: xLeft, y: p25Coord[1] - barH / 2, width, height: barH, r: 4 },
                  style: { fill: barColor, opacity: 0.28, stroke: barColor, lineWidth: 1.4 },
                },
                {
                  type: 'rect',
                  shape: { x: medCoord[0] - 2, y: medCoord[1] - 10, width: 4, height: 20, r: 2 },
                  style: { fill: barColor },
                },
              ],
            };
          },
          data: customData,
          markLine: {
            silent: true,
            symbol: 'none',
            lineStyle: { color: theme.accentBlue, type: 'dashed', width: 1.4 },
            label: {
              formatter: `Nat ${fmtRM(natMed)}`,
              color: theme.accentBlue,
              fontFamily: theme.fontMono,
              fontSize: 10,
              position: 'end',
            },
            data: [{ xAxis: natMed }],
          },
        },
      ],
    },
    true
  );
}

/* ==========================================================================
   Tab 1: Single Item State Median + Min/Max Range Chart
   ========================================================================== */
export function renderItemStateChart(containerId, item) {
  const byState = item?.by_state || [];
  if (!byState.length) {
    showChartEmpty(containerId, 'No state-level breakdown available for this item.');
    return;
  }
  const chart = getOrCreateChart(containerId);
  if (!chart) return;
  const theme = getChartTheme();

  const sorted = [...byState].sort((a, b) => (a.median_rm || 0) - (b.median_rm || 0));
  const states = sorted.map((s) => s.state);
  const natMed = item.national_median_rm;
  const allMin = Math.min(...sorted.map((s) => s.min_rm), natMed);
  const allMax = Math.max(...sorted.map((s) => s.max_rm), natMed);

  const rangeData = sorted.map((s, idx) => [idx, s.min_rm, s.median_rm, s.max_rm, s.n_premises]);

  chart.setOption(
    {
      backgroundColor: theme.bg,
      grid: { top: 26, right: 32, bottom: 38, left: 14, containLabel: true },
      tooltip: {
        ...baseTooltip(theme),
        trigger: 'item',
        formatter: (p) => {
          const [idx, minV, medV, maxV, nPrem] = p.data;
          const st = states[idx];
          const delta = natMed > 0 ? ((medV - natMed) / natMed) * 100 : 0;
          return (
            `<div style="font-weight:700;margin-bottom:4px">${escapeHtml(st)}</div>` +
            `<div style="font-family:${theme.fontMono};font-size:11.5px;line-height:1.6">` +
            `Median: <strong>${fmtRM(medV)}</strong> (${fmtSignedPct(delta)})<br>` +
            `Range: ${fmtRM(minV)} – ${fmtRM(maxV)}<br>` +
            `Premises: ${fmtNum(nPrem)}` +
            `</div>`
          );
        },
      },
      xAxis: {
        type: 'value',
        min: Math.max(0, Number((allMin * 0.92).toFixed(2))),
        max: Number((allMax * 1.05).toFixed(2)),
        axisLabel: {
          color: theme.textMuted,
          fontFamily: theme.fontMono,
          fontSize: 11,
          formatter: (v) => `RM${Number(v).toFixed(2)}`,
        },
        splitLine: { lineStyle: { color: theme.gridLine } },
      },
      yAxis: {
        type: 'category',
        data: states,
        axisLabel: { color: theme.textSecondary, fontSize: 11 },
        axisLine: { lineStyle: { color: theme.axisLine } },
        axisTick: { show: false },
      },
      series: [
        {
          type: 'custom',
          renderItem: (_params, api) => {
            const idx = api.value(0);
            const minPt = api.coord([api.value(1), idx]);
            const medPt = api.coord([api.value(2), idx]);
            const maxPt = api.coord([api.value(3), idx]);
            const color = api.value(2) <= natMed ? theme.emerald : theme.crimson;
            return {
              type: 'group',
              children: [
                {
                  type: 'line',
                  shape: { x1: minPt[0], y1: minPt[1], x2: maxPt[0], y2: maxPt[1] },
                  style: { stroke: theme.textMuted, lineWidth: 1.5, opacity: 0.55 },
                },
                {
                  type: 'circle',
                  shape: { cx: minPt[0], cy: minPt[1], r: 3 },
                  style: { fill: theme.textMuted, opacity: 0.7 },
                },
                {
                  type: 'circle',
                  shape: { cx: maxPt[0], cy: maxPt[1], r: 3 },
                  style: { fill: theme.textMuted, opacity: 0.7 },
                },
                {
                  type: 'circle',
                  shape: { cx: medPt[0], cy: medPt[1], r: 5.5 },
                  style: { fill: color, stroke: theme.surface, lineWidth: 1.4 },
                },
              ],
            };
          },
          data: rangeData,
          markLine: {
            silent: true,
            symbol: 'none',
            lineStyle: { color: theme.accentBlue, type: 'dashed', width: 1.5 },
            label: {
              formatter: `National ${fmtRM(natMed)}`,
              color: theme.accentBlue,
              fontFamily: theme.fontMono,
              fontSize: 10.5,
              position: 'end',
            },
            data: [{ xAxis: natMed }],
          },
        },
      ],
    },
    true
  );
}

/* ==========================================================================
   Tab 2: Official DOSM CPI Monthly Trend (YoY % vs Index 2010=100)
   ========================================================================== */
export function renderCpiTrendChart(containerId, monthlySeries, mode = 'yoy') {
  if (!Array.isArray(monthlySeries) || !monthlySeries.length) {
    showChartEmpty(containerId, 'No DOSM CPI monthly time series available.');
    return;
  }
  const chart = getOrCreateChart(containerId);
  if (!chart) return;
  const theme = getChartTheme();

  const dates = monthlySeries.map((r) => String(r.date).slice(0, 10));
  const isYoY = mode === 'yoy';

  const pick = (kYoy, kIdx) => monthlySeries.map((r) => (isYoY ? r[kYoy] : r[kIdx]));

  // Find nearest date >= milestone for markLine
  const nearestDate = (target) => {
    const found = dates.find((d) => d >= target);
    return found || null;
  };
  const m1 = nearestDate('2025-09-01');
  const m2 = nearestDate('2026-07-01');
  const markLines = [];
  if (m1) {
    markLines.push({
      xAxis: m1,
      lineStyle: { color: theme.accent, type: 'dashed', width: 1.4 },
      label: {
        formatter: 'Sep 2025 · BUDI 95',
        color: theme.accent,
        fontSize: 10,
        position: 'end',
        align: 'right',
        distance: 4,
        backgroundColor: theme.surface,
        padding: [2, 5],
        borderRadius: 3,
      },
    });
  }
  if (m2) {
    markLines.push({
      xAxis: m2,
      lineStyle: { color: theme.amber, type: 'dashed', width: 1.4 },
      label: {
        formatter: 'Jul 2026 · East MY Diesel',
        color: theme.amber,
        fontSize: 10,
        position: 'end',
        align: 'right',
        distance: 22,
        backgroundColor: theme.surface,
        padding: [2, 5],
        borderRadius: 3,
      },
    });
  }

  chart.setOption(
    {
      backgroundColor: theme.bg,
      legend: {
        top: 0,
        left: 0,
        type: 'scroll',
        itemGap: 14,
        textStyle: { color: theme.textSecondary, fontSize: 12 },
      },
      grid: { top: 76, right: 26, bottom: 56, left: 16, containLabel: true },
      dataZoom: [
        { type: 'inside', start: 0, end: 100 },
        {
          type: 'slider',
          height: 18,
          bottom: 10,
          borderColor: theme.axisLine,
          textStyle: { color: theme.textMuted, fontSize: 10 },
        },
      ],
      tooltip: {
        ...baseTooltip(theme),
        trigger: 'axis',
        axisPointer: { type: 'line', lineStyle: { color: theme.axisLine, width: 1 } },
        formatter: (params) => {
          if (!params?.length) return '';
          let out = `<div style="font-weight:700;margin-bottom:4px">${escapeHtml(fmtDate(params[0].axisValue))}</div>`;
          out += `<div style="display:grid;grid-template-columns:auto auto;gap:2px 14px;font-family:${theme.fontMono};font-size:11.5px">`;
          for (const p of params) {
            const valStr = isFiniteNum(p.value) ? (isYoY ? fmtSignedPct(p.value, 1) : fmtNum(p.value, 1)) : '—';
            out += `<span>${p.marker}${escapeHtml(p.seriesName)}</span><span style="text-align:right;font-weight:600">${valStr}</span>`;
          }
          out += `</div>`;
          return out;
        },
      },
      xAxis: {
        type: 'category',
        data: dates,
        boundaryGap: false,
        axisLabel: {
          color: theme.textMuted,
          fontFamily: theme.fontMono,
          fontSize: 10.5,
          formatter: (v) => String(v).slice(0, 7),
        },
        axisLine: { lineStyle: { color: theme.axisLine } },
      },
      yAxis: {
        type: 'value',
        name: isYoY ? 'YoY %' : 'Index (2010=100)',
        nameGap: 16,
        nameTextStyle: { color: theme.textSecondary, fontSize: 11, align: 'left' },
        scale: !isYoY,
        axisLabel: {
          color: theme.textMuted,
          fontFamily: theme.fontMono,
          fontSize: 11,
          formatter: (v) => (isYoY ? `${v}%` : v),
        },
        splitLine: { lineStyle: { color: theme.gridLine } },
      },
      series: [
        {
          name: 'Headline Overall',
          type: 'line',
          showSymbol: false,
          smooth: 0.15,
          lineStyle: { width: 2.5, color: theme.accentBlue },
          itemStyle: { color: theme.accentBlue },
          data: pick('headline_overall_yoy', 'headline_overall_idx'),
          markLine: { silent: true, symbol: 'none', data: markLines },
        },
        {
          name: 'Core Overall',
          type: 'line',
          showSymbol: false,
          smooth: 0.15,
          lineStyle: { width: 2.2, color: theme.accent },
          itemStyle: { color: theme.accent },
          data: pick('core_overall_yoy', 'core_overall_idx'),
        },
        {
          name: 'Food & Beverages',
          type: 'line',
          showSymbol: false,
          smooth: 0.15,
          lineStyle: { width: 1.9, color: theme.amber },
          itemStyle: { color: theme.amber },
          data: pick('headline_food_yoy', 'headline_food_idx'),
        },
        {
          name: 'Transport',
          type: 'line',
          showSymbol: false,
          smooth: 0.15,
          lineStyle: { width: 1.8, color: theme.crimson, type: 'solid' },
          itemStyle: { color: theme.crimson },
          data: pick('headline_transport_yoy', 'headline_transport_idx'),
        },
      ],
    },
    true
  );
}

/* ==========================================================================
   Tab 2: COICOP 13-Division Grouped Bar Chart
   ========================================================================== */
export function renderCpiDivisionsChart(containerId, divisionsLatest) {
  if (!Array.isArray(divisionsLatest) || !divisionsLatest.length) {
    showChartEmpty(containerId, 'No COICOP division breakdown available.');
    return;
  }
  const chart = getOrCreateChart(containerId);
  if (!chart) return;
  const theme = getChartTheme();

  const divs = divisionsLatest.filter((d) => d.division !== 'overall');
  const labels = divs.map((d) => `${d.division} · ${shortenDivision(d.label)}`);

  chart.setOption(
    {
      backgroundColor: theme.bg,
      legend: {
        top: 0,
        left: 0,
        type: 'scroll',
        textStyle: { color: theme.textSecondary, fontSize: 12 },
      },
      grid: { top: 64, right: 20, bottom: 82, left: 58, containLabel: true },
      tooltip: {
        ...baseTooltip(theme),
        trigger: 'axis',
        axisPointer: { type: 'shadow' },
        formatter: (params) => {
          const idx = params?.[0]?.dataIndex;
          const d = divs[idx];
          if (!d) return '';
          const coreStr = isFiniteNum(d.core_yoy) ? fmtSignedPct(d.core_yoy, 1) : 'Excluded from Core CPI';
          return (
            `<div style="font-weight:700;margin-bottom:4px">${escapeHtml(d.division)} · ${escapeHtml(d.label)}</div>` +
            `<div style="font-family:${theme.fontMono};font-size:11.5px;line-height:1.6">` +
            `Headline YoY: <strong>${fmtSignedPct(d.headline_yoy, 1)}</strong><br>` +
            `Headline MoM: ${fmtSignedPct(d.headline_mom, 1)}<br>` +
            `Core YoY: <strong>${escapeHtml(coreStr)}</strong>` +
            `</div>`
          );
        },
      },
      xAxis: {
        type: 'category',
        data: labels,
        axisLabel: {
          color: theme.textSecondary,
          fontSize: 10.5,
          rotate: 28,
          interval: 0,
        },
        axisLine: { lineStyle: { color: theme.axisLine } },
      },
      yAxis: {
        type: 'value',
        name: 'YoY %',
        nameGap: 16,
        nameTextStyle: { color: theme.textSecondary, fontSize: 11, align: 'left' },
        axisLabel: { color: theme.textMuted, fontFamily: theme.fontMono, fontSize: 11, formatter: (v) => `${v}%` },
        splitLine: { lineStyle: { color: theme.gridLine } },
      },
      series: [
        {
          name: 'Headline YoY (%)',
          type: 'bar',
          barMaxWidth: 20,
          itemStyle: { color: theme.accentBlue, borderRadius: [4, 4, 0, 0] },
          data: divs.map((d) => d.headline_yoy),
        },
        {
          name: 'Core YoY (%)',
          type: 'bar',
          barMaxWidth: 20,
          itemStyle: { color: theme.accent, borderRadius: [4, 4, 0, 0] },
          data: divs.map((d) => (isFiniteNum(d.core_yoy) ? d.core_yoy : null)),
        },
      ],
    },
    true
  );
}

function shortenDivision(label) {
  if (!label) return '';
  return label
    .replace('Alcoholic Beverages & Tobacco', 'Alcohol & Tobacco')
    .replace('Housing, Water, Electricity & Gas', 'Housing & Utilities')
    .replace('Furnishings & Household Maintenance', 'Furnishings')
    .replace('Information & Communication', 'Info & Comm.')
    .replace('Recreation, Sport & Culture', 'Recreation & Culture')
    .replace('Restaurants & Accommodation', 'Restaurants & Hotels')
    .replace('Insurance & Financial Services', 'Insurance & Finance')
    .replace('Personal Care & Miscellaneous', 'Personal Care & Misc.');
}

/* ==========================================================================
   Tab 2: State Inflation Horizontal Bar Chart (clickable)
   ========================================================================== */
export function renderCpiStatesChart(containerId, statesLatest, selectedState, onSelectState) {
  if (!Array.isArray(statesLatest) || !statesLatest.length) {
    showChartEmpty(containerId, 'No state inflation data available.');
    return;
  }
  const chart = getOrCreateChart(containerId);
  if (!chart) return;
  const theme = getChartTheme();

  const sorted = [...statesLatest].sort((a, b) => (a.overall_yoy || 0) - (b.overall_yoy || 0));
  const names = sorted.map((s) => s.state);

  chart.setOption(
    {
      backgroundColor: theme.bg,
      grid: { top: 18, right: 48, bottom: 30, left: 14, containLabel: true },
      tooltip: {
        ...baseTooltip(theme),
        trigger: 'axis',
        axisPointer: { type: 'shadow' },
        formatter: (params) => {
          const s = params?.[0]?.data?.raw;
          if (!s) return '';
          return (
            `<div style="font-weight:700;margin-bottom:4px">${escapeHtml(s.state)}</div>` +
            `<div style="font-family:${theme.fontMono};font-size:11.5px;line-height:1.6">` +
            `Overall YoY: <strong>${fmtSignedPct(s.overall_yoy, 1)}</strong><br>` +
            `Food &amp; Bev YoY: ${fmtSignedPct(s.food_yoy, 1)}<br>` +
            `Transport YoY: ${fmtSignedPct(s.transport_yoy, 1)}<br>` +
            `MoM: ${fmtSignedPct(s.overall_mom, 1)}` +
            `</div>`
          );
        },
      },
      xAxis: {
        type: 'value',
        axisLabel: { color: theme.textMuted, fontFamily: theme.fontMono, fontSize: 10.5, formatter: (v) => `${v}%` },
        splitLine: { lineStyle: { color: theme.gridLine } },
      },
      yAxis: {
        type: 'category',
        data: names,
        axisLabel: { color: theme.textSecondary, fontSize: 11 },
        axisLine: { lineStyle: { color: theme.axisLine } },
        axisTick: { show: false },
      },
      series: [
        {
          type: 'bar',
          barMaxWidth: 18,
          cursor: 'pointer',
          data: sorted.map((s) => ({
            value: s.overall_yoy,
            raw: s,
            itemStyle: {
              color:
                s.state === selectedState
                  ? theme.accent
                  : (s.overall_yoy || 0) >= 2.0
                    ? theme.amber
                    : theme.accentBlue,
              opacity: !selectedState || s.state === selectedState ? 1 : 0.65,
              borderRadius: [0, 4, 4, 0],
            },
          })),
          label: {
            show: true,
            position: 'right',
            fontFamily: theme.fontMono,
            fontSize: 10.5,
            color: theme.textSecondary,
            formatter: (p) => fmtPct(p.value, 1),
          },
        },
      ],
    },
    true
  );

  chart.off('click');
  chart.on('click', (params) => {
    const clickedState = params?.data?.raw?.state;
    if (clickedState && typeof onSelectState === 'function') {
      onSelectState(clickedState);
    }
  });
}

/* ==========================================================================
   Tab 2: Selected State 36-Month YoY Trend Mini-Chart
   ========================================================================== */
export function renderCpiStateTrendChart(containerId, stateName, history) {
  if (!Array.isArray(history) || !history.length) {
    showChartEmpty(containerId, `No 36-month history available for ${stateName || 'selected state'}.`);
    return;
  }
  const chart = getOrCreateChart(containerId);
  if (!chart) return;
  const theme = getChartTheme();

  const recent = history.slice(-36);
  const dates = recent.map((r) => String(r.date).slice(0, 10));

  chart.setOption(
    {
      backgroundColor: theme.bg,
      legend: {
        top: 0,
        left: 0,
        type: 'scroll',
        textStyle: { color: theme.textSecondary, fontSize: 12 },
      },
      grid: { top: 48, right: 20, bottom: 38, left: 14, containLabel: true },
      tooltip: {
        ...baseTooltip(theme),
        trigger: 'axis',
        formatter: (params) => {
          if (!params?.length) return '';
          let out = `<div style="font-weight:700;margin-bottom:4px">${escapeHtml(stateName)} · ${escapeHtml(fmtDate(params[0].axisValue))}</div>`;
          out += `<div style="font-family:${theme.fontMono};font-size:11.5px;line-height:1.6">`;
          for (const p of params) {
            out += `${p.marker}${escapeHtml(p.seriesName)}: <strong>${isFiniteNum(p.value) ? fmtSignedPct(p.value, 1) : '—'}</strong><br>`;
          }
          out += `</div>`;
          return out;
        },
      },
      xAxis: {
        type: 'category',
        data: dates,
        boundaryGap: false,
        axisLabel: {
          color: theme.textMuted,
          fontFamily: theme.fontMono,
          fontSize: 10.5,
          formatter: (v) => String(v).slice(0, 7),
        },
        axisLine: { lineStyle: { color: theme.axisLine } },
      },
      yAxis: {
        type: 'value',
        axisLabel: { color: theme.textMuted, fontFamily: theme.fontMono, fontSize: 11, formatter: (v) => `${v}%` },
        splitLine: { lineStyle: { color: theme.gridLine } },
      },
      series: [
        {
          name: 'Overall',
          type: 'line',
          showSymbol: false,
          smooth: 0.2,
          lineStyle: { width: 2.5, color: theme.accent },
          itemStyle: { color: theme.accent },
          data: recent.map((r) => r.overall_yoy),
        },
        {
          name: 'Food & Bev',
          type: 'line',
          showSymbol: false,
          smooth: 0.2,
          lineStyle: { width: 2, color: theme.amber },
          itemStyle: { color: theme.amber },
          data: recent.map((r) => r.food_yoy),
        },
        {
          name: 'Transport',
          type: 'line',
          showSymbol: false,
          smooth: 0.2,
          lineStyle: { width: 1.8, color: theme.crimson },
          itemStyle: { color: theme.crimson },
          data: recent.map((r) => r.transport_yoy),
        },
      ],
    },
    true
  );
}

/* ==========================================================================
   Tab 3: Kinked 0-600 L/mo Fuel Spend & Subsidy Curve
   ========================================================================== */
export function renderFuelCurveChart(containerId, curveModel) {
  if (!curveModel || !Array.isArray(curveModel.liters)) {
    showChartEmpty(containerId, 'Fuel curve unavailable.');
    return;
  }
  const chart = getOrCreateChart(containerId);
  if (!chart) return;
  const theme = getChartTheme();

  const {
    liters,
    selectedLiters,
    marketCurve,
    legacyCurve,
    primarySubCurve,
    primaryLabel,
    legacyLabel,
    secondaryCurve,
    secondaryLabel,
    capLiters,
  } = curveModel;

  const markLines = [
    {
      xAxis: String(selectedLiters),
      lineStyle: { color: theme.accent, width: 2, type: 'solid' },
      label: {
        formatter: `You: ${selectedLiters} L`,
        color: theme.accent,
        fontFamily: theme.fontMono,
        fontSize: 11,
        fontWeight: 600,
        position: 'insideEndTop',
      },
    },
  ];

  if (capLiters && capLiters > 0) {
    markLines.push({
      xAxis: String(capLiters),
      lineStyle: { color: theme.amber, width: 1.6, type: 'dashed' },
      label: {
        formatter: `${capLiters} L Cap`,
        color: theme.amber,
        fontFamily: theme.fontMono,
        fontSize: 10.5,
        position: 'insideMiddleTop',
      },
    });
  }

  const series = [
    {
      name: primaryLabel,
      type: 'line',
      showSymbol: false,
      lineStyle: { width: 2.8, color: theme.emerald },
      itemStyle: { color: theme.emerald },
      data: primarySubCurve,
      markLine: { silent: true, symbol: 'none', data: markLines },
    },
    {
      name: 'Market Float',
      type: 'line',
      showSymbol: false,
      lineStyle: { width: 2.1, color: theme.crimson },
      itemStyle: { color: theme.crimson },
      data: marketCurve,
    },
    {
      name: legacyLabel,
      type: 'line',
      showSymbol: false,
      lineStyle: { width: 1.8, color: theme.slate, type: 'dotted' },
      itemStyle: { color: theme.slate },
      data: legacyCurve,
    },
  ];

  if (Array.isArray(secondaryCurve) && secondaryLabel) {
    series.push({
      name: secondaryLabel,
      type: 'line',
      showSymbol: false,
      lineStyle: { width: 2.1, color: theme.accentBlue, type: 'dashed' },
      itemStyle: { color: theme.accentBlue },
      data: secondaryCurve,
    });
  }

  chart.setOption(
    {
      backgroundColor: theme.bg,
      legend: {
        top: 0,
        left: 0,
        type: 'scroll',
        textStyle: { color: theme.textSecondary, fontSize: 11.5 },
      },
      grid: { top: 56, right: 26, bottom: 38, left: 18, containLabel: true },
      tooltip: {
        ...baseTooltip(theme),
        trigger: 'axis',
        formatter: (params) => {
          if (!params?.length) return '';
          let out = `<div style="font-weight:700;margin-bottom:4px">${escapeHtml(params[0].axisValue)} L / month</div>`;
          out += `<div style="display:grid;grid-template-columns:auto auto;gap:2px 14px;font-family:${theme.fontMono};font-size:11.5px">`;
          for (const p of params) {
            out += `<span>${p.marker}${escapeHtml(p.seriesName)}</span><span style="text-align:right;font-weight:600">${fmtRM(p.value, 2)}</span>`;
          }
          out += `</div>`;
          return out;
        },
      },
      xAxis: {
        type: 'category',
        data: liters.map(String),
        boundaryGap: false,
        axisLabel: {
          color: theme.textMuted,
          fontFamily: theme.fontMono,
          fontSize: 10.5,
          interval: 4,
          formatter: (v) => `${v}L`,
        },
        axisLine: { lineStyle: { color: theme.axisLine } },
      },
      yAxis: {
        type: 'value',
        axisLabel: {
          color: theme.textMuted,
          fontFamily: theme.fontMono,
          fontSize: 11,
          formatter: (v) => `RM${v}`,
        },
        splitLine: { lineStyle: { color: theme.gridLine } },
      },
      series,
    },
    true
  );
}

/* ==========================================================================
   Tab 3: Weekly Pump Price History (2024-Present)
   ========================================================================== */
export function renderFuelHistoryChart(containerId, weeklySeries, milestones) {
  if (!Array.isArray(weeklySeries) || !weeklySeries.length) {
    showChartEmpty(containerId, 'No weekly pump price history available.');
    return;
  }
  const chart = getOrCreateChart(containerId);
  if (!chart) return;
  const theme = getChartTheme();

  const dates = weeklySeries.map((r) => String(r.date).slice(0, 10));

  const milestoneList = milestones || [];
  const markLines = milestoneList.map((m, idx) => {
    const target = String(m.date).slice(0, 10);
    const snapped = dates.find((d) => d >= target) || dates[dates.length - 1];
    const lineColor = idx === 0 ? theme.accentBlue : idx === 1 ? theme.accent : theme.amber;
    const shortLabel = String(m.label || '')
      .replace('East Malaysia BUDI Diesel Transition', 'East MY BUDI Diesel')
      .replace('RON95 BUDI 95 Launch', 'RON95 BUDI 95')
      .replace('Peninsular Diesel Rationalization', 'Pen. Diesel Reform');
    const isLast = idx === milestoneList.length - 1;
    return {
      xAxis: snapped,
      lineStyle: { color: lineColor, type: 'dashed', width: 1.5 },
      label: {
        formatter: `${target} · ${shortLabel}`,
        color: lineColor,
        fontSize: 9.8,
        position: 'end',
        align: isLast ? 'right' : idx === 0 ? 'left' : 'center',
        distance: idx % 2 === 1 ? 24 : 5,
        backgroundColor: theme.surface,
        borderColor: lineColor,
        borderWidth: 0.75,
        padding: [2, 5],
        borderRadius: 3,
      },
    };
  });

  const defs = [
    { key: 'ron97', name: 'RON97 (Market)', color: theme.violet, width: 1.8, type: 'solid' },
    { key: 'ron95', name: 'RON95 (Market)', color: theme.crimson, width: 2.2, type: 'solid' },
    { key: 'ron95_budi95', name: 'RON95 BUDI 95', color: theme.emerald, width: 2.4, type: 'solid' },
    { key: 'diesel', name: 'Diesel (Peninsular)', color: theme.accentBlue, width: 2.2, type: 'solid' },
    { key: 'diesel_eastmsia', name: 'Diesel (East MY)', color: theme.amber, width: 2.1, type: 'dashed' },
    { key: 'diesel_budi', name: 'BUDI Diesel Tier', color: theme.accent, width: 2.0, type: 'dotted' },
  ];

  const series = defs
    .filter((def) => weeklySeries.some((r) => isFiniteNum(r[def.key])))
    .map((def, i) => ({
      name: def.name,
      type: 'line',
      showSymbol: false,
      step: 'end',
      lineStyle: { width: def.width, color: def.color, type: def.type },
      itemStyle: { color: def.color },
      data: weeklySeries.map((r) => (isFiniteNum(r[def.key]) ? r[def.key] : null)),
      ...(i === 0 ? { markLine: { silent: true, symbol: 'none', data: markLines } } : {}),
    }));

  chart.setOption(
    {
      backgroundColor: theme.bg,
      legend: {
        top: 0,
        left: 0,
        type: 'scroll',
        itemGap: 14,
        textStyle: { color: theme.textSecondary, fontSize: 11.5 },
      },
      grid: { top: 82, right: 26, bottom: 56, left: 16, containLabel: true },
      dataZoom: [
        { type: 'inside', start: 0, end: 100 },
        { type: 'slider', height: 18, bottom: 10, borderColor: theme.axisLine },
      ],
      tooltip: {
        ...baseTooltip(theme),
        trigger: 'axis',
        formatter: (params) => {
          if (!params?.length) return '';
          let out = `<div style="font-weight:700;margin-bottom:4px">${escapeHtml(fmtDate(params[0].axisValue))}</div>`;
          out += `<div style="display:grid;grid-template-columns:auto auto;gap:2px 14px;font-family:${theme.fontMono};font-size:11.5px">`;
          for (const p of params) {
            if (!isFiniteNum(p.value)) continue;
            out += `<span>${p.marker}${escapeHtml(p.seriesName)}</span><span style="text-align:right;font-weight:600">${fmtRM(p.value, 2)}/L</span>`;
          }
          out += `</div>`;
          return out;
        },
      },
      xAxis: {
        type: 'category',
        data: dates,
        boundaryGap: false,
        axisLabel: {
          color: theme.textMuted,
          fontFamily: theme.fontMono,
          fontSize: 10.5,
          formatter: (v) => String(v).slice(0, 7),
        },
        axisLine: { lineStyle: { color: theme.axisLine } },
      },
      yAxis: {
        type: 'value',
        name: 'RM / Litre',
        nameGap: 18,
        nameTextStyle: { color: theme.textSecondary, fontSize: 11, align: 'left' },
        scale: true,
        min: (v) => Math.max(1.5, Math.floor((v.min - 0.15) * 10) / 10),
        axisLabel: {
          color: theme.textMuted,
          fontFamily: theme.fontMono,
          fontSize: 11,
          formatter: (v) => `RM${Number(v).toFixed(2)}`,
        },
        splitLine: { lineStyle: { color: theme.gridLine } },
      },
      series,
    },
    true
  );
}

/* ==========================================================================
   Tab 1 (v2.0): Official Malaysia District Choropleth Map
   ========================================================================== */
export function registerMalaysiaDistrictsMap(geojson) {
  if (
    typeof window.echarts === 'undefined' ||
    !geojson ||
    geojson.type !== 'FeatureCollection' ||
    !Array.isArray(geojson.features)
  ) {
    return false;
  }
  const propsMap = new Map();
  for (const f of geojson.features) {
    const p = f?.properties || {};
    if (p.name) propsMap.set(String(p.name), p);
  }
  window.echarts.registerMap('malaysia_districts', geojson);
  registeredDistrictProps = propsMap;
  districtsMapRegistered = true;
  return true;
}

const MAP_METRICS = {
  basket_index: {
    label: 'Basket Index',
    shortUnit: 'Nat = 100',
    diverging: true,
    center: 100,
    format: (v) => fmtNum(v, 1),
  },
  residual_basket_index: {
    label: 'OLS Excess Residual',
    shortUnit: 'idx pts vs OLS fit',
    diverging: true,
    center: 0,
    format: (v) => fmtSignedNum(v, 2),
  },
  income_median_2024: {
    label: 'Median Income 2024',
    shortUnit: 'RM / mo',
    diverging: false,
    format: (v) => fmtRM(v, 0),
  },
  gini_2024: {
    label: 'Gini 2024',
    shortUnit: '0–1 inequality',
    diverging: false,
    format: (v) => (isFiniteNum(v) ? v.toFixed(3) : '—'),
  },
  poverty_abs_2024: {
    label: 'Poverty % 2024',
    shortUnit: '% households',
    diverging: false,
    format: (v) => fmtPct(v, 1),
  },
  active_alert_count: {
    label: 'Spike Alerts',
    shortUnit: 'active alerts',
    diverging: false,
    format: (v) => `${fmtNum(v, 0)}`,
  },
};

const MAP_BOUNDS = {
  all: [
    [99.6, 7.5],
    [119.35, 0.8],
  ],
  peninsular: [
    [99.5, 6.85],
    [104.75, 1.15],
  ],
  east: [
    [109.2, 7.5],
    [119.6, 0.7],
  ],
};

export function renderDistrictChoropleth(
  containerId,
  { districtMacro, metric = 'basket_index', region = 'all', selectedMapKey = null, onSelectDistrict } = {}
) {
  if (!districtsMapRegistered) {
    showChartEmpty(
      containerId,
      'District map boundary file (./data/malaysia_districts.geojson) unavailable. All charts and tables remain interactive below.'
    );
    return;
  }

  const chart = getOrCreateChart(containerId);
  if (!chart) return;
  const theme = getChartTheme();
  const cfg = MAP_METRICS[metric] || MAP_METRICS.basket_index;

  const districts = districtMacro?.districts || [];
  const dataByKey = new Map();
  for (const d of districts) {
    const key = d.map_key || `${d.state}::${d.district}`;
    dataByKey.set(String(key), d);
  }

  const numericVals = [];
  for (const d of districts) {
    const v = d[metric];
    if (isFiniteNum(v)) numericVals.push(v);
  }

  let vMin = 0;
  let vMax = 100;
  let colorStops = [];
  if (cfg.diverging) {
    const center = cfg.center;
    const absDevs = numericVals.map((v) => Math.abs(v - center)).sort((a, b) => a - b);
    const p95 = absDevs.length ? absDevs[Math.floor(absDevs.length * 0.95)] : 8;
    const span = metric === 'residual_basket_index'
      ? Math.max(5, Math.min(20, Math.ceil(p95)))
      : Math.max(6, Math.min(22, Math.ceil(p95)));
    vMin = center - span;
    vMax = center + span;
    colorStops = theme.dark
      ? ['#14b8a6', '#2b6f6a', '#263241', '#9c4242', '#f87171']
      : ['#0d7a5f', '#72b8a4', '#f2efe7', '#df9b93', '#b42318'];
  } else if (metric === 'income_median_2024') {
    vMin = numericVals.length ? Math.floor(Math.min(...numericVals) / 500) * 500 : 2500;
    vMax = numericVals.length ? Math.ceil(Math.max(...numericVals) / 500) * 500 : 12000;
    colorStops = theme.dark
      ? ['#1d2b3a', '#1e4e79', '#1e7b7a', '#34d399']
      : ['#e9efe9', '#99c9bd', '#2d8878', '#0b5248'];
  } else if (metric === 'active_alert_count') {
    vMin = 0;
    vMax = numericVals.length ? Math.max(3, Math.max(...numericVals)) : 5;
    colorStops = theme.dark
      ? ['#1f2937', '#854d0e', '#d97706', '#f87171']
      : ['#f0ece2', '#f3c677', '#d97706', '#b42318'];
  } else {
    // Gini & Poverty %: higher = warmer amber/crimson
    const sorted = [...numericVals].sort((a, b) => a - b);
    vMin = sorted.length ? sorted[0] : 0;
    vMax = sorted.length ? sorted[sorted.length - 1] : 1;
    if (vMax <= vMin) vMax = vMin + 1;
    colorStops = theme.dark
      ? ['#1e3a38', '#33655a', '#ca8a04', '#f87171']
      : ['#e3f0ea', '#9ec7b5', '#e5a44d', '#b42318'];
  }

  const mutedFill = theme.dark ? '#1b2430' : '#e5dfd3';
  const borderCol = theme.dark ? '#2e3c4e' : '#cbc2b2';
  const selectBorder = theme.dark ? '#f8fafc' : '#111827';

  const seriesData = [];
  const allKeys = new Set([...registeredDistrictProps.keys(), ...dataByKey.keys()]);
  for (const key of allKeys) {
    const d = dataByKey.get(key) || null;
    const prop = registeredDistrictProps.get(key) || null;
    const val = d && isFiniteNum(d[metric]) ? d[metric] : null;
    const isSelected = Boolean(selectedMapKey && String(selectedMapKey) === String(key));
    const entry = {
      name: key,
      value: val !== null ? val : NaN,
      raw: d,
      geoProps: prop,
    };
    if (val === null) {
      entry.itemStyle = {
        areaColor: mutedFill,
        borderColor: isSelected ? selectBorder : borderCol,
        borderWidth: isSelected ? 2 : 0.65,
      };
    } else if (isSelected) {
      entry.itemStyle = {
        borderColor: selectBorder,
        borderWidth: 2.2,
        shadowBlur: 8,
        shadowColor: theme.dark ? 'rgba(248,250,252,0.28)' : 'rgba(17,24,39,0.28)',
      };
    }
    seriesData.push(entry);
  }

  const bounds = MAP_BOUNDS[region] || MAP_BOUNDS.all;

  chart.setOption(
    {
      backgroundColor: theme.bg,
      tooltip: {
        ...baseTooltip(theme),
        trigger: 'item',
        formatter: (params) => {
          const d = params.data?.raw;
          const prop = params.data?.geoProps;
          const title =
            d?.display_name ||
            prop?.display_name ||
            (prop?.district && prop?.state ? `${prop.district}, ${prop.state}` : params.name);
          if (!d || !isFiniteNum(d[metric])) {
            return (
              `<div style="font-weight:700;margin-bottom:3px">${escapeHtml(title)}</div>` +
              `<div style="font-size:11.5px;color:${theme.textMuted}">No price data</div>`
            );
          }
          const alertTxt = isFiniteNum(d.active_alert_count) ? fmtNum(d.active_alert_count, 0) : '0';
          return (
            `<div style="font-weight:700;margin-bottom:4px">${escapeHtml(title)}</div>` +
            `<div style="display:grid;grid-template-columns:auto auto;gap:2px 14px;font-family:${theme.fontMono};font-size:11.5px">` +
            `<span style="color:${theme.textMuted}">${escapeHtml(cfg.label)}</span>` +
            `<span style="text-align:right;font-weight:700;color:${theme.accent}">${escapeHtml(cfg.format(d[metric]))}</span>` +
            `<span style="color:${theme.textMuted}">Basket Index</span><span style="text-align:right">${fmtNum(d.basket_index, 1)}</span>` +
            `<span style="color:${theme.textMuted}">OLS Residual</span><span style="text-align:right">${fmtSignedNum(d.residual_basket_index, 2)}</span>` +
            `<span style="color:${theme.textMuted}">Median Income</span><span style="text-align:right">${fmtRM(d.income_median_2024, 0)}</span>` +
            `<span style="color:${theme.textMuted}">Poverty %</span><span style="text-align:right">${fmtPct(d.poverty_abs_2024, 1)}</span>` +
            `<span style="color:${theme.textMuted}">Spike Alerts</span><span style="text-align:right">${escapeHtml(alertTxt)}</span>` +
            `</div>` +
            `<div style="margin-top:5px;font-size:10.5px;color:${theme.textMuted}">Click polygon to view cheapest stores</div>`
          );
        },
      },
      visualMap: {
        type: 'continuous',
        min: vMin,
        max: vMax,
        orient: 'horizontal',
        left: 16,
        bottom: 12,
        itemWidth: 12,
        itemHeight: 160,
        calculable: false,
        text: [
          `${cfg.format(vMax)}`,
          `${cfg.format(vMin)}`,
        ],
        textStyle: {
          color: theme.textSecondary,
          fontFamily: theme.fontMono,
          fontSize: 10.5,
        },
        inRange: { color: colorStops },
        outOfRange: { color: mutedFill },
        formatter: (v) => cfg.format(Number(v)),
      },
      series: [
        {
          name: cfg.label,
          type: 'map',
          map: 'malaysia_districts',
          roam: true,
          aspectScale: 1,
          boundingCoords: bounds,
          scaleLimit: { min: 0.9, max: 12 },
          selectedMode: false,
          top: 12,
          right: 16,
          bottom: 38,
          left: 16,
          label: { show: false },
          itemStyle: {
            areaColor: mutedFill,
            borderColor: borderCol,
            borderWidth: 0.65,
          },
          emphasis: {
            label: { show: false },
            itemStyle: {
              areaColor: theme.amber,
              borderColor: selectBorder,
              borderWidth: 1.5,
            },
          },
          data: seriesData,
        },
      ],
    },
    true
  );

  chart.off('click');
  chart.on('click', (params) => {
    const key = params?.name;
    if (key && typeof onSelectDistrict === 'function') {
      onSelectDistrict(String(key), params?.data?.raw || null);
    }
  });
}

/* ==========================================================================
   Tab 2 (v2.0): East Malaysia Diesel → Transport CPI Dual-Axis Event Study
   ========================================================================== */
export function renderDieselTransportEventChart(containerId, eventStudy) {
  const monthly = eventStudy?.monthly;
  if (!Array.isArray(monthly) || !monthly.length) {
    showChartEmpty(containerId, 'Diesel → Transport CPI event study series unavailable.');
    return;
  }

  const chart = getOrCreateChart(containerId);
  if (!chart) return;
  const theme = getChartTheme();

  const dates = monthly.map((r) => String(r.date).slice(0, 10));
  const snapDate = (target) => {
    if (!target) return null;
    const t = String(target).slice(0, 10);
    return dates.find((d) => d >= t) || dates[dates.length - 1];
  };

  const penReform = eventStudy.peninsular_reform_date || '2024-06-10';
  const emReform = eventStudy.reform_date || '2026-07-01';
  const penSnap = snapDate(penReform);
  const emSnap = snapDate(emReform);

  const markLines = [
    {
      yAxis: 0,
      lineStyle: { color: theme.axisLine, type: 'dotted', width: 1 },
      label: { show: false },
    },
  ];
  if (penSnap) {
    markLines.push({
      xAxis: penSnap,
      lineStyle: { color: theme.accentBlue, type: 'dashed', width: 1.5 },
      label: {
        formatter: `${penReform.slice(0, 7)} · Pen. Diesel Reform`,
        color: theme.accentBlue,
        fontSize: 9.8,
        fontWeight: 600,
        position: 'end',
        align: 'left',
        distance: 34,
        backgroundColor: theme.surface,
        borderColor: theme.accentBlue,
        borderWidth: 0.85,
        padding: [2, 6],
        borderRadius: 3,
      },
    });
  }
  if (emSnap) {
    markLines.push({
      xAxis: emSnap,
      lineStyle: { color: theme.amber, type: 'dashed', width: 1.5 },
      label: {
        formatter: `${emReform.slice(0, 7)} · East MY BUDI Diesel`,
        color: theme.amber,
        fontSize: 9.8,
        fontWeight: 600,
        position: 'end',
        align: 'right',
        distance: 10,
        backgroundColor: theme.surface,
        borderColor: theme.amber,
        borderWidth: 0.85,
        padding: [2, 6],
        borderRadius: 3,
      },
    });
  }

  chart.setOption(
    {
      backgroundColor: theme.bg,
      legend: {
        top: 0,
        left: 0,
        type: 'scroll',
        itemGap: 14,
        textStyle: { color: theme.textSecondary, fontSize: 11.5 },
      },
      grid: { top: 112, right: 56, bottom: 58, left: 58, containLabel: true },
      dataZoom: [
        { type: 'inside', start: 0, end: 100 },
        {
          type: 'slider',
          height: 18,
          bottom: 10,
          borderColor: theme.axisLine,
          textStyle: { color: theme.textMuted, fontSize: 10 },
        },
      ],
      tooltip: {
        ...baseTooltip(theme),
        trigger: 'axis',
        axisPointer: { type: 'line', lineStyle: { color: theme.axisLine, width: 1 } },
        formatter: (params) => {
          if (!params?.length) return '';
          const idx = params[0].dataIndex;
          const row = monthly[idx];
          let out = `<div style="font-weight:700;margin-bottom:4px">${escapeHtml(fmtDate(params[0].axisValue))}</div>`;
          out += `<div style="display:grid;grid-template-columns:auto auto;gap:2px 14px;font-family:${theme.fontMono};font-size:11.5px">`;
          for (const p of params) {
            if (!isFiniteNum(p.value)) continue;
            const isDiesel = p.seriesIndex >= 4;
            const valStr = isDiesel ? `${fmtRM(p.value, 2)}/L` : fmtSignedPct(p.value, 1);
            out += `<span>${p.marker}${escapeHtml(p.seriesName)}</span><span style="text-align:right;font-weight:600">${valStr}</span>`;
          }
          if (row && isFiniteNum(row.sabah_minus_peninsular_pp)) {
            out += `<span style="color:${theme.textMuted};border-top:1px solid ${theme.tooltipBorder};padding-top:3px;margin-top:2px">Sabah − Pen.</span>`;
            out += `<span style="text-align:right;font-weight:600;border-top:1px solid ${theme.tooltipBorder};padding-top:3px;margin-top:2px">${fmtSignedPp(row.sabah_minus_peninsular_pp, 1)}</span>`;
          }
          out += `</div>`;
          return out;
        },
      },
      xAxis: {
        type: 'category',
        data: dates,
        boundaryGap: false,
        axisLabel: {
          color: theme.textMuted,
          fontFamily: theme.fontMono,
          fontSize: 10.5,
          formatter: (v) => String(v).slice(0, 7),
        },
        axisLine: { lineStyle: { color: theme.axisLine } },
      },
      yAxis: [
        {
          type: 'value',
          name: 'Transport CPI YoY (%)',
          nameGap: 18,
          nameTextStyle: { color: theme.textSecondary, fontSize: 11, align: 'left' },
          scale: true,
          axisLabel: {
            color: theme.textMuted,
            fontFamily: theme.fontMono,
            fontSize: 11,
            formatter: (v) => `${v}%`,
          },
          splitLine: { lineStyle: { color: theme.gridLine } },
        },
        {
          type: 'value',
          name: 'Diesel (RM/L)',
          nameGap: 18,
          nameTextStyle: { color: theme.textSecondary, fontSize: 11, align: 'right' },
          min: (v) => Math.max(1.8, Math.floor((v.min - 0.15) * 10) / 10),
          max: (v) => Math.ceil((v.max + 0.15) * 10) / 10,
          axisLabel: {
            color: theme.textMuted,
            fontFamily: theme.fontMono,
            fontSize: 11,
            formatter: (v) => `RM${Number(v).toFixed(2)}`,
          },
          splitLine: { show: false },
        },
      ],
      series: [
        {
          name: 'Sabah',
          type: 'line',
          yAxisIndex: 0,
          showSymbol: false,
          smooth: 0.15,
          lineStyle: { width: 2.6, color: theme.crimson },
          itemStyle: { color: theme.crimson },
          data: monthly.map((r) => (isFiniteNum(r.sabah_transport_yoy) ? r.sabah_transport_yoy : null)),
          markLine: { silent: true, symbol: 'none', data: markLines },
        },
        {
          name: 'Sarawak',
          type: 'line',
          yAxisIndex: 0,
          showSymbol: false,
          smooth: 0.15,
          lineStyle: { width: 2.0, color: theme.amber },
          itemStyle: { color: theme.amber },
          data: monthly.map((r) => (isFiniteNum(r.sarawak_transport_yoy) ? r.sarawak_transport_yoy : null)),
        },
        {
          name: 'W.P. Labuan',
          type: 'line',
          yAxisIndex: 0,
          showSymbol: false,
          smooth: 0.15,
          lineStyle: { width: 1.9, color: theme.violet },
          itemStyle: { color: theme.violet },
          data: monthly.map((r) => (isFiniteNum(r.labuan_transport_yoy) ? r.labuan_transport_yoy : null)),
        },
        {
          name: 'Peninsular Avg',
          type: 'line',
          yAxisIndex: 0,
          showSymbol: false,
          smooth: 0.15,
          lineStyle: { width: 2.2, color: theme.accentBlue },
          itemStyle: { color: theme.accentBlue },
          data: monthly.map((r) =>
            isFiniteNum(r.peninsular_transport_yoy) ? r.peninsular_transport_yoy : null
          ),
        },
        {
          name: 'Diesel East MY (RM/L)',
          type: 'line',
          yAxisIndex: 1,
          showSymbol: false,
          step: 'end',
          lineStyle: { width: 1.9, color: theme.emerald, type: 'dashed' },
          itemStyle: { color: theme.emerald },
          data: monthly.map((r) => (isFiniteNum(r.diesel_em_rm) ? r.diesel_em_rm : null)),
        },
        {
          name: 'Diesel Peninsular (RM/L)',
          type: 'line',
          yAxisIndex: 1,
          showSymbol: false,
          step: 'end',
          lineStyle: { width: 1.9, color: theme.slate, type: 'dotted' },
          itemStyle: { color: theme.slate },
          data: monthly.map((r) => (isFiniteNum(r.diesel_pen_rm) ? r.diesel_pen_rm : null)),
        },
      ],
    },
    true
  );
}
