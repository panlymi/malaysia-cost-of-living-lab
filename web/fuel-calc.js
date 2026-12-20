/**
 * Interactive Household Fuel Subsidy Calculator (Tab 3).
 * Models post-Sep 2025 RON95 BUDI 95 (300 L/mo cap) and Jul 2026
 * East Malaysia BUDI Diesel pump tier vs RM200/mo BUDI MADANI cash aid.
 */

import { el, clearEl, fmtRM, fmtNum, fmtPct, fmtDate, isFiniteNum } from './tables.js';
import { renderFuelCurveChart } from './charts.js';

function getMarketUnitPrice(fuelData, state) {
  const latest = fuelData.latest_prices || {};
  const launch = fuelData.launch_prices || latest;

  if (state.scenario === 'custom') {
    const custom = Number(state.customPrice);
    if (Number.isFinite(custom) && custom > 0) return custom;
  }

  const src = state.scenario === 'launch' ? launch : latest;
  if (state.fuelType === 'ron95') {
    return isFiniteNum(src.ron95) ? src.ron95 : 2.6;
  }
  // Diesel unsubsidized retail float (Peninsular float benchmark)
  if (state.region === 'east' && state.scenario === 'live' && isFiniteNum(src.diesel_eastmsia)) {
    return isFiniteNum(src.diesel) ? src.diesel : src.diesel_eastmsia;
  }
  return isFiniteNum(src.diesel) ? src.diesel : 2.95;
}

/**
 * Pure calculation helper for a given litre volume and calculator state.
 */
export function computeFuelAtLiters(fuelData, state, liters) {
  const latest = fuelData.latest_prices || {};
  const params = fuelData.parameters || {};
  const L = Math.max(0, Number(liters) || 0);

  const cap = isFiniteNum(params.budi95_monthly_cap_l) ? params.budi95_monthly_cap_l : 300;
  const legacyRon95 = isFiniteNum(params.pre_sep2025_ron95_rm) ? params.pre_sep2025_ron95_rm : 2.05;
  const legacyDiesel = isFiniteNum(params.pre_jul2026_diesel_em_rm) ? params.pre_jul2026_diesel_em_rm : 2.15;
  const cashAid = isFiniteNum(params.budi_madani_cash_rm) ? params.budi_madani_cash_rm : 200;

  const marketUnit = getMarketUnitPrice(fuelData, state);
  const marketSpend = L * marketUnit;

  if (state.fuelType === 'ron95') {
    const budi95Unit = isFiniteNum(latest.ron95_budi95) ? latest.ron95_budi95 : 1.99;
    const legacySpend = L * legacyRon95;
    const subsidizedSpend = state.eligible
      ? Math.min(L, cap) * budi95Unit + Math.max(0, L - cap) * marketUnit
      : marketSpend;

    return {
      liters: L,
      marketUnit,
      subsidizedUnit: budi95Unit,
      legacyUnit: legacyRon95,
      capLiters: cap,
      subsidizedSpend,
      marketSpend,
      legacySpend,
      savingsVsMarket: marketSpend - subsidizedSpend,
      changeVsLegacy: subsidizedSpend - legacySpend,
      budiPumpSpend: null,
      budiCashSpend: null,
      effectivePerLiter: L > 0 ? subsidizedSpend / L : 0,
      cashAid,
      breakevenLiters: null,
    };
  }

  // Diesel calculation
  const budiPumpUnit = isFiniteNum(latest.diesel_budi)
    ? latest.diesel_budi
    : isFiniteNum(latest.diesel_eastmsia)
      ? latest.diesel_eastmsia
      : 2.1;

  const legacySpend = L * legacyDiesel;
  const budiPumpSpend = state.eligible ? L * budiPumpUnit : marketSpend;
  const budiCashSpend = state.eligible ? Math.max(0, marketSpend - cashAid) : marketSpend;

  // East MY uses BUDI Diesel RM2.10 pump tier as primary; Peninsular uses BUDI MADANI cash aid
  const subsidizedSpend = state.region === 'east' ? budiPumpSpend : budiCashSpend;
  const spread = marketUnit - budiPumpUnit;
  const breakevenLiters = spread > 0.01 ? cashAid / spread : null;

  return {
    liters: L,
    marketUnit,
    subsidizedUnit: budiPumpUnit,
    legacyUnit: legacyDiesel,
    capLiters: null,
    subsidizedSpend,
    marketSpend,
    legacySpend,
    savingsVsMarket: marketSpend - subsidizedSpend,
    changeVsLegacy: subsidizedSpend - legacySpend,
    budiPumpSpend,
    budiCashSpend,
    effectivePerLiter: L > 0 ? subsidizedSpend / L : 0,
    cashAid,
    breakevenLiters,
  };
}

/**
 * Build curve arrays from 0 to 600 L/mo (step 10 L).
 */
export function buildFuelCurveModel(fuelData, state) {
  const liters = [];
  const marketCurve = [];
  const legacyCurve = [];
  const primarySubCurve = [];
  const secondaryCurve = [];

  for (let L = 0; L <= 600; L += 10) {
    liters.push(L);
    const res = computeFuelAtLiters(fuelData, state, L);
    marketCurve.push(Number(res.marketSpend.toFixed(2)));
    legacyCurve.push(Number(res.legacySpend.toFixed(2)));
    primarySubCurve.push(Number(res.subsidizedSpend.toFixed(2)));
    if (state.fuelType === 'diesel') {
      const alt = state.region === 'east' ? res.budiCashSpend : res.budiPumpSpend;
      secondaryCurve.push(Number(alt.toFixed(2)));
    }
  }

  const sample = computeFuelAtLiters(fuelData, state, state.monthlyLiters);
  const isRon95 = state.fuelType === 'ron95';

  return {
    liters,
    selectedLiters: state.monthlyLiters,
    marketCurve,
    legacyCurve,
    primarySubCurve,
    primaryLabel: !state.eligible
      ? 'Non-Eligible (Market)'
      : isRon95
        ? `BUDI 95 (${fmtRM(sample.subsidizedUnit)}/L, ${sample.capLiters}L cap)`
        : state.region === 'east'
          ? `BUDI Diesel Pump (${fmtRM(sample.subsidizedUnit)}/L)`
          : `BUDI MADANI (-RM${sample.cashAid}/mo cash)`,
    legacyLabel: isRon95
      ? `Legacy (${fmtRM(sample.legacyUnit)}/L)`
      : `Pre-Jul 2026 EM (${fmtRM(sample.legacyUnit)}/L)`,
    secondaryCurve: !isRon95 ? secondaryCurve : null,
    secondaryLabel: !isRon95
      ? state.region === 'east'
        ? `Alt: BUDI MADANI Cash (-RM${sample.cashAid})`
        : `Alt: BUDI Diesel Pump (${fmtRM(sample.subsidizedUnit)}/L)`
      : null,
    capLiters: isRon95 && state.eligible ? sample.capLiters : null,
  };
}

const VEHICLE_PRESETS = [
  { id: 'bezza', label: 'Perodua Bezza · 5.0 L/100km', fuelType: 'ron95', lPer100: 5.0 },
  { id: 'myvi', label: 'Perodua Myvi · 5.5 L/100km', fuelType: 'ron95', lPer100: 5.5 },
  { id: 'city', label: 'Honda City · 6.0 L/100km', fuelType: 'ron95', lPer100: 6.0 },
  { id: 'x50', label: 'Proton X50 · 6.8 L/100km', fuelType: 'ron95', lPer100: 6.8 },
  { id: 'hilux', label: 'Toyota Hilux Diesel · 9.2 L/100km', fuelType: 'diesel', lPer100: 9.2 },
  { id: 'dmax', label: 'Isuzu D-Max / Ranger · 8.5 L/100km', fuelType: 'diesel', lPer100: 8.5 },
  { id: 'custom', label: 'Custom', fuelType: null, lPer100: null },
];

/**
 * Initialize interactive DOM controls, Commute-to-Liters helper, and archetype cards for Tab 3.
 */
export function initFuelCalculator(fuelData, districts = [], options = {}) {
  if (!fuelData) return { redraw: () => {}, getState: () => null };

  const init = options.initialState || {};
  const initFuel = init.fuelType === 'diesel' ? 'diesel' : 'ron95';
  const initRegion = init.region === 'east' ? 'east' : 'peninsular';
  const initScenario = ['live', 'launch', 'custom'].includes(init.scenario) ? init.scenario : 'live';
  const initLiters = isFiniteNum(init.monthlyLiters)
    ? Math.max(0, Math.min(600, Math.round(init.monthlyLiters / 10) * 10))
    : 200;

  const state = {
    fuelType: initFuel,
    region: initRegion,
    eligible: true,
    scenario: initScenario,
    customPrice: isFiniteNum(fuelData.latest_prices?.[initFuel])
      ? fuelData.latest_prices[initFuel]
      : initFuel === 'diesel'
        ? 2.95
        : 2.6,
    monthlyLiters: initLiters,
    selectedDistrictKey: '',
    activeArchetypeId: null,
  };

  function emitChange() {
    if (typeof options.onStateChange === 'function') {
      options.onStateChange({
        fuelType: state.fuelType,
        region: state.region,
        scenario: state.scenario,
        monthlyLiters: state.monthlyLiters,
      });
    }
  }

  const els = {
    fuelBtns: document.querySelectorAll('[data-fuel]'),
    regionBtns: document.querySelectorAll('[data-region]'),
    eligBtns: document.querySelectorAll('[data-eligible]'),
    scenarioBtns: document.querySelectorAll('[data-scenario]'),
    customWrap: document.getElementById('custom-price-wrap'),
    customInput: document.getElementById('custom-pump-price'),
    scenarioNote: document.getElementById('scenario-price-note'),
    slider: document.getElementById('fuel-liters-slider'),
    sliderOut: document.getElementById('fuel-liters-output'),
    capTick: document.getElementById('slider-cap-tick'),
    districtSelect: document.getElementById('fuel-district-select'),
    incomeShareNote: document.getElementById('fuel-income-share-note'),
    archetypeGrid: document.getElementById('archetype-grid'),
    outSubSpend: document.getElementById('out-sub-spend'),
    outSubMeta: document.getElementById('out-sub-meta'),
    outMktSpend: document.getElementById('out-mkt-spend'),
    outMktMeta: document.getElementById('out-mkt-meta'),
    outSavingsMkt: document.getElementById('out-savings-mkt'),
    outSavingsAnnual: document.getElementById('out-savings-annual'),
    outLegacyLabel: document.getElementById('out-legacy-label'),
    outVsLegacy: document.getElementById('out-vs-legacy'),
    outLegacyMeta: document.getElementById('out-legacy-meta'),
    dieselCard: document.getElementById('diesel-compare-card'),
    dieselBreakeven: document.getElementById('diesel-breakeven-text'),
    compareBudiPrice: document.getElementById('compare-budi-price'),
    comparePumpSpend: document.getElementById('compare-pump-spend'),
    comparePumpNote: document.getElementById('compare-pump-note'),
    compareCashAmt: document.getElementById('compare-cash-amt'),
    compareCashSpend: document.getElementById('compare-cash-spend'),
    compareCashNote: document.getElementById('compare-cash-note'),
    curveSubtitle: document.getElementById('fuel-curve-subtitle'),
    // Commute-to-Liters helper controls
    commuteVehicle: document.getElementById('commute-vehicle-select'),
    commuteEff: document.getElementById('commute-efficiency'),
    commuteDailyKm: document.getElementById('commute-daily-km'),
    commuteDailyOut: document.getElementById('commute-daily-km-out'),
    commuteWorkdays: document.getElementById('commute-workdays'),
    commuteWeekendKm: document.getElementById('commute-weekend-km'),
    commuteEstLiters: document.getElementById('commute-est-liters'),
    commuteEstKm: document.getElementById('commute-est-km'),
    commuteCapNote: document.getElementById('commute-cap-note'),
    commuteApplyBtn: document.getElementById('commute-apply-btn'),
  };

  if (els.slider) els.slider.value = String(state.monthlyLiters);

  // Commute estimator state
  const commute = {
    presetId: 'myvi',
    lPer100: 5.5,
    dailyKm: 40,
    workdays: 22,
    weekendKm: 200,
  };

  if (els.commuteVehicle) {
    clearEl(els.commuteVehicle);
    for (const p of VEHICLE_PRESETS) {
      els.commuteVehicle.appendChild(el('option', { value: p.id }, [p.label]));
    }
    els.commuteVehicle.value = commute.presetId;
  }
  if (els.commuteEff) els.commuteEff.value = commute.lPer100.toFixed(1);
  if (els.commuteDailyKm) els.commuteDailyKm.value = String(commute.dailyKm);
  if (els.commuteWorkdays) els.commuteWorkdays.value = String(commute.workdays);
  if (els.commuteWeekendKm) els.commuteWeekendKm.value = String(commute.weekendKm);

  function updateCommuteUI() {
    const preset = VEHICLE_PRESETS.find((p) => p.id === commute.presetId) || VEHICLE_PRESETS[1];
    const eff = Math.max(0.5, Number(commute.lPer100) || 5.5);
    const workdays = Math.max(1, Math.min(30, Number(commute.workdays) || 22));
    const dailyKm = Math.max(0, Number(commute.dailyKm) || 0);
    const weekendKm = Math.max(0, Number(commute.weekendKm) || 0);

    const monthlyKm = dailyKm * workdays + weekendKm;
    const estLiters = (monthlyKm * eff) / 100;

    if (els.commuteDailyOut) els.commuteDailyOut.textContent = `${dailyKm} km / day`;
    if (els.commuteEstLiters) els.commuteEstLiters.textContent = `${Math.round(estLiters)} L / mo`;
    if (els.commuteEstKm) {
      els.commuteEstKm.textContent = `${fmtNum(monthlyKm, 0)} km/mo (${eff.toFixed(1)} L/100km)`;
    }

    if (els.commuteCapNote) {
      const targetFuel = preset.fuelType || state.fuelType;
      if (targetFuel === 'diesel') {
        const dieselCalc = computeFuelAtLiters(
          fuelData,
          { ...state, fuelType: 'diesel', eligible: true },
          Math.max(1, estLiters)
        );
        if (isFiniteNum(dieselCalc.breakevenLiters)) {
          const beTotalKm = (dieselCalc.breakevenLiters * 100) / eff;
          const beDailyKm = Math.max(0, (beTotalKm - weekendKm) / workdays);
          els.commuteCapNote.textContent =
            `Diesel pump tier vs RM${dieselCalc.cashAid} cash breakeven (${Math.round(dieselCalc.breakevenLiters)} L/mo) ≈ ${Math.round(beDailyKm)} km/day. ` +
            `East MY uses BUDI Diesel pump tier; Peninsular uses cash aid.`;
        } else {
          els.commuteCapNote.textContent =
            'Applying sets Fuel Type to Diesel. Compare East MY pump tier vs Peninsular BUDI MADANI cash aid above.';
        }
      } else {
        const capL = isFiniteNum(fuelData.parameters?.budi95_monthly_cap_l)
          ? fuelData.parameters.budi95_monthly_cap_l
          : 300;
        const capTotalKm = (capL * 100) / eff;
        const capDailyKm = Math.max(0, (capTotalKm - weekendKm) / workdays);
        const status =
          estLiters > capL
            ? `Exceeds ${capL} L cap by ${Math.round(estLiters - capL)} L`
            : `${Math.round(capL - estLiters)} L below ${capL} L cap`;
        els.commuteCapNote.textContent =
          `${capL} L BUDI 95 cap reached at ≈ ${Math.round(capDailyKm)} km/day (${status}).`;
      }
    }
    return { estLiters, preset };
  }

  // Populate optional district income linker dropdown (idempotent on Retry)
  const districtMap = new Map();
  if (els.districtSelect && Array.isArray(districts)) {
    const prevKey = els.districtSelect.value || '';
    clearEl(els.districtSelect);
    els.districtSelect.appendChild(
      el('option', { value: '' }, ['— None (RM amounts only) —'])
    );
    const sortedDist = [...districts]
      .filter((d) => isFiniteNum(d.income_median_2024))
      .sort((a, b) => `${a.state} ${a.district}`.localeCompare(`${b.state} ${b.district}`));
    for (const d of sortedDist) {
      const key = `${d.state}||${d.district}`;
      districtMap.set(key, d);
      const label = d.display_name || `${d.district}, ${d.state}`;
      els.districtSelect.appendChild(
        el('option', { value: key }, [`${label} (${fmtRM(d.income_median_2024, 0)}/mo)`])
      );
    }
    if (districtMap.has(prevKey)) {
      els.districtSelect.value = prevKey;
      state.selectedDistrictKey = prevKey;
    }
  }

  function syncToggleButtons(nodeList, attr, currentVal) {
    nodeList.forEach((btn) => {
      const isMatch = String(btn.getAttribute(attr)) === String(currentVal);
      btn.classList.toggle('active', isMatch);
      btn.setAttribute('aria-pressed', isMatch ? 'true' : 'false');
    });
  }

  function renderArchetypes() {
    if (!els.archetypeGrid) return;
    clearEl(els.archetypeGrid);
    const archetypes = fuelData.archetypes || [];
    for (const a of archetypes) {
      const isActive = state.activeArchetypeId === a.id;
      const fuelTag = a.fuel_type === 'diesel' ? 'Diesel' : 'RON95';
      const card = el(
        'button',
        {
          type: 'button',
          className: `archetype-card${isActive ? ' is-active' : ''}`,
          'aria-pressed': isActive ? 'true' : 'false',
          on: {
            click: () => {
              state.activeArchetypeId = a.id;
              state.fuelType = a.fuel_type === 'diesel' ? 'diesel' : 'ron95';
              state.region = String(a.region).toLowerCase().includes('east') ? 'east' : 'peninsular';
              state.eligible = Boolean(a.eligible);
              state.monthlyLiters = Math.max(0, Math.min(600, Math.round((a.monthly_liters || 0) / 10) * 10));
              if (els.slider) els.slider.value = String(state.monthlyLiters);
              updateUI();
              emitChange();
            },
          },
        },
        [
          el('div', { className: 'archetype-top' }, [
            el('span', { className: 'archetype-title' }, [a.label]),
            el('span', { className: 'archetype-badge' }, [`${fuelTag} · ${a.monthly_liters}L`]),
          ]),
          el('span', { className: 'archetype-desc' }, [a.description || '']),
          el('div', { className: 'archetype-meta' }, [
            el('span', {}, [`Est. ${fmtRM(a.monthly_spend_subsidized_rm, 0)}/mo`]),
            el('span', { className: 'emerald-text' }, [
              a.monthly_savings_vs_market_rm > 0
                ? `Save ${fmtRM(a.monthly_savings_vs_market_rm, 0)}/mo`
                : 'Market rate',
            ]),
          ]),
        ]
      );
      els.archetypeGrid.appendChild(card);
    }
  }

  function updateUI() {
    syncToggleButtons(els.fuelBtns, 'data-fuel', state.fuelType);
    syncToggleButtons(els.regionBtns, 'data-region', state.region);
    syncToggleButtons(els.eligBtns, 'data-eligible', String(state.eligible));
    syncToggleButtons(els.scenarioBtns, 'data-scenario', state.scenario);

    if (els.customWrap) els.customWrap.hidden = state.scenario !== 'custom';
    if (els.sliderOut) els.sliderOut.textContent = `${state.monthlyLiters} L / mo`;
    if (els.capTick) {
      els.capTick.textContent =
        state.fuelType === 'ron95'
          ? `${fuelData.parameters?.budi95_monthly_cap_l || 300} L Cap`
          : '300 L';
    }

    const res = computeFuelAtLiters(fuelData, state, state.monthlyLiters);
    const isRon95 = state.fuelType === 'ron95';

    if (els.scenarioNote) {
      const scenarioLabel =
        state.scenario === 'launch'
          ? `Sep 2025 launch (${fmtDate(fuelData.launch_date)})`
          : state.scenario === 'custom'
            ? 'Custom override'
            : `Live (${fmtDate(fuelData.latest_date)})`;
      els.scenarioNote.textContent = `Benchmark market pump: ${fmtRM(res.marketUnit)}/L · ${scenarioLabel}`;
    }

    if (els.outSubSpend) els.outSubSpend.textContent = fmtRM(res.subsidizedSpend);
    if (els.outSubMeta) {
      if (!state.eligible) {
        els.outSubMeta.textContent = 'Ineligible — paying full market float';
      } else if (isRon95) {
        const overCap = Math.max(0, state.monthlyLiters - res.capLiters);
        els.outSubMeta.textContent =
          overCap > 0
            ? `${res.capLiters}L @ ${fmtRM(res.subsidizedUnit)} + ${overCap}L @ ${fmtRM(res.marketUnit)} (avg ${fmtRM(res.effectivePerLiter)}/L)`
            : `Eff. ${fmtRM(res.effectivePerLiter)}/L under BUDI 95 quota`;
      } else {
        els.outSubMeta.textContent =
          state.region === 'east'
            ? `East MY BUDI Diesel pump tier (${fmtRM(res.subsidizedUnit)}/L)`
            : `Peninsular float minus RM${res.cashAid} BUDI MADANI cash`;
      }
    }

    if (els.outMktSpend) els.outMktSpend.textContent = fmtRM(res.marketSpend);
    if (els.outMktMeta) els.outMktMeta.textContent = `${state.monthlyLiters} L × ${fmtRM(res.marketUnit)}/L float`;

    if (els.outSavingsMkt) {
      els.outSavingsMkt.textContent = fmtRM(Math.max(0, res.savingsVsMarket));
      els.outSavingsMkt.className = `result-value tabular ${res.savingsVsMarket > 0 ? 'emerald-text' : ''}`;
    }
    if (els.outSavingsAnnual) {
      els.outSavingsAnnual.textContent = `${fmtRM(Math.max(0, res.savingsVsMarket * 12), 0)} / year saved`;
    }

    if (els.outLegacyLabel) {
      els.outLegacyLabel.textContent = isRon95
        ? `vs. Legacy ${fmtRM(res.legacyUnit)} Benchmark`
        : `vs. Pre-Jul 2026 EM ${fmtRM(res.legacyUnit)}`;
    }
    if (els.outVsLegacy) {
      const diff = res.changeVsLegacy;
      const sign = diff > 0 ? '+' : diff < 0 ? '−' : '';
      els.outVsLegacy.textContent = `${sign}${fmtRM(Math.abs(diff))}`;
      els.outVsLegacy.className = `result-value tabular ${diff > 0.01 ? 'crimson-text' : diff < -0.01 ? 'emerald-text' : ''}`;
    }
    if (els.outLegacyMeta) {
      els.outLegacyMeta.textContent =
        res.changeVsLegacy > 0.01
          ? `Higher than legacy ${fmtRM(res.legacySpend)}`
          : res.changeVsLegacy < -0.01
            ? `Lower than legacy ${fmtRM(res.legacySpend)}`
            : 'Equal to legacy benchmark';
    }

    // Diesel Pump Tier vs Cash Aid comparison panel
    if (els.dieselCard) {
      els.dieselCard.hidden = isRon95;
      if (!isRon95) {
        if (els.compareBudiPrice) els.compareBudiPrice.textContent = fmtRM(res.subsidizedUnit);
        if (els.comparePumpSpend) els.comparePumpSpend.textContent = fmtRM(res.budiPumpSpend);
        if (els.compareCashAmt) els.compareCashAmt.textContent = `RM${res.cashAid}`;
        if (els.compareCashSpend) els.compareCashSpend.textContent = fmtRM(res.budiCashSpend);
        if (els.dieselBreakeven) {
          els.dieselBreakeven.textContent =
            res.breakevenLiters && state.eligible
              ? `Breakeven ≈ ${Math.round(res.breakevenLiters)} L/mo (cash aid wins below, pump tier wins above)`
              : state.eligible
                ? 'Market price ≤ BUDI pump tier'
                : 'Applies to eligible private diesel owners';
        }
        if (els.comparePumpNote) {
          const diff = res.budiPumpSpend - res.budiCashSpend;
          els.comparePumpNote.textContent =
            state.eligible && diff < -0.01
              ? `${fmtRM(Math.abs(diff))} cheaper than cash aid at ${state.monthlyLiters}L`
              : state.eligible && diff > 0.01
                ? `${fmtRM(diff)} costlier than cash aid at ${state.monthlyLiters}L`
                : 'Direct discount at East MY pump';
        }
        if (els.compareCashNote) {
          const diff = res.budiCashSpend - res.budiPumpSpend;
          els.compareCashNote.textContent =
            state.eligible && diff < -0.01
              ? `${fmtRM(Math.abs(diff))} cheaper than RM${res.subsidizedUnit.toFixed(2)} tier at ${state.monthlyLiters}L`
              : state.eligible && diff > 0.01
                ? `${fmtRM(diff)} costlier than RM${res.subsidizedUnit.toFixed(2)} tier at ${state.monthlyLiters}L`
                : 'Net after flat monthly transfer';
        }
      }
    }

    // District income share linker
    if (els.incomeShareNote) {
      const dist = districtMap.get(state.selectedDistrictKey);
      if (dist && isFiniteNum(dist.income_median_2024) && dist.income_median_2024 > 0) {
        const subShare = (res.subsidizedSpend / dist.income_median_2024) * 100;
        const mktShare = (res.marketSpend / dist.income_median_2024) * 100;
        els.incomeShareNote.textContent =
          `${dist.district} median income (${fmtRM(dist.income_median_2024, 0)}): ` +
          `${fmtPct(subShare, 2)} subsidized vs. ${fmtPct(mktShare, 2)} unsubsidized.`;
      } else {
        els.incomeShareNote.textContent =
          'Select a district to view fuel spend as a share of median household income.';
      }
    }

    if (els.curveSubtitle) {
      els.curveSubtitle.textContent = isRon95
        ? `Kink at ${res.capLiters} L reflects BUDI 95 monthly quota cap; vertical pin tracks your slider.`
        : 'Compares BUDI Diesel pump tier, BUDI MADANI RM200/mo cash aid, and unsubsidized float.';
    }

    renderArchetypes();
    updateCommuteUI();
    renderFuelCurveChart('chart-fuel-curve', buildFuelCurveModel(fuelData, state));
  }

  // Event bindings (use single-assignment handlers where appropriate so Retry is idempotent)
  const controlsCard = document.querySelector('.fuel-controls-card');
  if (controlsCard) controlsCard.dataset.fuelBound = 'true';

  els.fuelBtns.forEach((btn) => {
    btn.onclick = () => {
      state.activeArchetypeId = null;
      state.fuelType = btn.dataset.fuel;
      if (state.scenario === 'custom' && els.customInput) {
        const def =
          state.fuelType === 'ron95'
            ? fuelData.latest_prices?.ron95 || 2.6
            : fuelData.latest_prices?.diesel || 2.95;
        state.customPrice = def;
        els.customInput.value = def.toFixed(2);
      }
      updateUI();
      emitChange();
    };
  });

  els.regionBtns.forEach((btn) => {
    btn.onclick = () => {
      state.activeArchetypeId = null;
      state.region = btn.dataset.region;
      updateUI();
      emitChange();
    };
  });

  els.eligBtns.forEach((btn) => {
    btn.onclick = () => {
      state.activeArchetypeId = null;
      state.eligible = btn.dataset.eligible === 'true';
      updateUI();
    };
  });

  els.scenarioBtns.forEach((btn) => {
    btn.onclick = () => {
      state.scenario = btn.dataset.scenario;
      if (state.scenario === 'custom' && els.customInput) {
        const current = getMarketUnitPrice(fuelData, { ...state, scenario: 'live' });
        state.customPrice = current;
        els.customInput.value = current.toFixed(2);
      }
      updateUI();
      emitChange();
    };
  });

  if (els.customInput) {
    els.customInput.oninput = () => {
      const val = Number(els.customInput.value);
      if (Number.isFinite(val) && val > 0) {
        state.customPrice = val;
        updateUI();
      }
    };
  }

  if (els.slider) {
    els.slider.oninput = () => {
      state.activeArchetypeId = null;
      state.monthlyLiters = Number(els.slider.value);
      updateUI();
      emitChange();
    };
  }

  if (els.districtSelect) {
    els.districtSelect.onchange = () => {
      state.selectedDistrictKey = els.districtSelect.value;
      updateUI();
    };
  }

  if (els.commuteVehicle) {
    els.commuteVehicle.onchange = () => {
      commute.presetId = els.commuteVehicle.value;
      const preset = VEHICLE_PRESETS.find((p) => p.id === commute.presetId);
      if (preset && isFiniteNum(preset.lPer100)) {
        commute.lPer100 = preset.lPer100;
        if (els.commuteEff) els.commuteEff.value = preset.lPer100.toFixed(1);
      }
      updateCommuteUI();
    };
  }
  if (els.commuteEff) {
    els.commuteEff.oninput = () => {
      const v = Number(els.commuteEff.value);
      if (Number.isFinite(v) && v > 0) {
        commute.lPer100 = v;
        commute.presetId = 'custom';
        if (els.commuteVehicle) els.commuteVehicle.value = 'custom';
        updateCommuteUI();
      }
    };
  }
  if (els.commuteDailyKm) {
    els.commuteDailyKm.oninput = () => {
      commute.dailyKm = Number(els.commuteDailyKm.value) || 0;
      updateCommuteUI();
    };
  }
  if (els.commuteWorkdays) {
    els.commuteWorkdays.oninput = () => {
      const v = Number(els.commuteWorkdays.value);
      if (Number.isFinite(v) && v >= 1) {
        commute.workdays = Math.min(30, v);
        updateCommuteUI();
      }
    };
  }
  if (els.commuteWeekendKm) {
    els.commuteWeekendKm.oninput = () => {
      const v = Number(els.commuteWeekendKm.value);
      if (Number.isFinite(v) && v >= 0) {
        commute.weekendKm = Math.min(1500, v);
        updateCommuteUI();
      }
    };
  }
  if (els.commuteApplyBtn) {
    els.commuteApplyBtn.onclick = () => {
      const { estLiters, preset } = updateCommuteUI();
      state.activeArchetypeId = null;
      if (preset?.fuelType) {
        state.fuelType = preset.fuelType;
      }
      const rounded = Math.max(0, Math.min(600, Math.round(estLiters / 10) * 10));
      state.monthlyLiters = rounded;
      if (els.slider) els.slider.value = String(rounded);
      updateUI();
      emitChange();
    };
  }

  updateUI();
  return { redraw: updateUI, getState: () => ({ ...state }) };
}
