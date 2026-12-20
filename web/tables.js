/**
 * Shared safe DOM helpers, number/date formatters, and accessible
 * sortable/responsive table engine.
 *
 * Implements:
 * - commandfor / command="--sort" invoker API with feature-detected click fallback
 * - aria-sort strictly on the single active <th>
 * - Intl.Collator({ numeric: true, sensitivity: 'base' })
 * - In-place DOM reordering via moveBefore() with appendChild() fallback
 * - Single visually hidden role="status" live region announcements
 * - Dynamic --label-N CSS custom properties for container-query card stacking
 */

const collator = new Intl.Collator(undefined, { numeric: true, sensitivity: 'base' });
const SUPPORTS_COMMAND =
  typeof HTMLButtonElement !== 'undefined' && 'commandForElement' in HTMLButtonElement.prototype;

/**
 * Safely escape HTML entities (for ECharts HTML tooltips only).
 */
export function escapeHtml(value) {
  if (value === null || value === undefined) return '';
  return String(value)
    .replaceAll('&', '&amp;')
    .replaceAll('<', '&lt;')
    .replaceAll('>', '&gt;')
    .replaceAll('"', '&quot;')
    .replaceAll("'", '&#39;');
}

/**
 * Safe DOM element builder — never uses innerHTML.
 */
export function el(tag, attrs = {}, children = []) {
  const node = document.createElement(tag);
  if (attrs) {
    for (const [key, val] of Object.entries(attrs)) {
      if (val === null || val === undefined || val === false) continue;
      if (key === 'className') {
        node.className = val;
      } else if (key === 'dataset' && typeof val === 'object') {
        for (const [dk, dv] of Object.entries(val)) {
          if (dv !== null && dv !== undefined) node.dataset[dk] = String(dv);
        }
      } else if (key === 'style' && typeof val === 'object') {
        for (const [sk, sv] of Object.entries(val)) {
          node.style.setProperty(sk, String(sv));
        }
      } else if (key === 'textContent') {
        node.textContent = String(val);
      } else if (key === 'on' && typeof val === 'object') {
        for (const [ev, fn] of Object.entries(val)) {
          if (typeof fn === 'function') node.addEventListener(ev, fn);
        }
      } else if (val === true) {
        node.setAttribute(key, '');
      } else {
        node.setAttribute(key, String(val));
      }
    }
  }
  const list = Array.isArray(children) ? children : [children];
  for (const child of list) {
    if (child === null || child === undefined || child === false) continue;
    node.append(child instanceof Node ? child : document.createTextNode(String(child)));
  }
  return node;
}

export function clearEl(node) {
  if (!node) return;
  while (node.firstChild) node.removeChild(node.firstChild);
}

/* ==========================================================================
   Formatting Utilities
   ========================================================================== */
export function isFiniteNum(v) {
  return typeof v === 'number' && Number.isFinite(v);
}

export function fmtNum(v, decimals = 0) {
  if (!isFiniteNum(v)) return '—';
  return v.toLocaleString('en-MY', {
    minimumFractionDigits: decimals,
    maximumFractionDigits: decimals,
  });
}

export function fmtRM(v, decimals = 2) {
  if (!isFiniteNum(v)) return '—';
  return `RM${v.toLocaleString('en-MY', {
    minimumFractionDigits: decimals,
    maximumFractionDigits: decimals,
  })}`;
}

export function fmtPct(v, decimals = 1) {
  if (!isFiniteNum(v)) return '—';
  return `${v.toFixed(decimals)}%`;
}

export function fmtSignedPct(v, decimals = 1) {
  if (!isFiniteNum(v)) return '—';
  const sign = v > 0 ? '+' : '';
  return `${sign}${v.toFixed(decimals)}%`;
}

export function fmtSignedNum(v, decimals = 1) {
  if (!isFiniteNum(v)) return '—';
  const sign = v > 0 ? '+' : v < 0 ? '−' : '';
  return `${sign}${Math.abs(v).toFixed(decimals)}`;
}

export function fmtSignedPp(v, decimals = 1) {
  if (!isFiniteNum(v)) return '—';
  const sign = v > 0 ? '+' : v < 0 ? '−' : '';
  return `${sign}${Math.abs(v).toFixed(decimals)} pp`;
}

export function fmtPValue(p) {
  if (!isFiniteNum(p)) return '—';
  if (p < 0.001) return '<0.001';
  return p.toFixed(3);
}

export function fmtDate(iso) {
  if (!iso) return '—';
  const clean = String(iso).slice(0, 10);
  const d = new Date(`${clean}T00:00:00`);
  if (Number.isNaN(d.getTime())) return clean;
  return d.toLocaleDateString('en-MY', { day: 'numeric', month: 'short', year: 'numeric' });
}

export function fmtShortMonth(iso) {
  if (!iso) return '—';
  const clean = String(iso).slice(0, 10);
  const d = new Date(`${clean}T00:00:00`);
  if (Number.isNaN(d.getTime())) return clean;
  return d.toLocaleDateString('en-MY', { month: 'short', year: 'numeric' });
}

/* ==========================================================================
   Sortable & Responsive Table Engine
   ========================================================================== */
function getLiveStatusEl() {
  return document.getElementById('table-sort-status');
}

function announceSort(table, label, direction) {
  const live = getLiveStatusEl();
  if (!live) return;
  const caption = table.querySelector('caption');
  const tableName = caption ? caption.textContent.trim().split(' ').slice(0, 4).join(' ') : 'Table';
  live.textContent = `${tableName} sorted by ${label}, ${direction}.`;
}

/**
 * Copy column header labels to --label-N CSS variables on the <table>
 * for narrow container-query stacked card rendering.
 */
export function applyTableLabels(table) {
  if (!table) return;
  const ths = table.querySelectorAll('thead th');
  ths.forEach((th, idx) => {
    const btn = th.querySelector('button');
    const raw = (btn ? btn.textContent : th.textContent).replace(/[↕↑↓]/g, '').trim();
    const quoted = `"${raw.replaceAll('\\', '\\\\').replaceAll('"', '\\"')}"`;
    table.style.setProperty(`--label-${idx + 1}`, quoted);
  });
}

function getCellRawValue(row, colIdx, type) {
  const cell = row.children[colIdx];
  if (!cell) return null;
  if (cell.dataset && cell.dataset.value !== undefined && cell.dataset.value !== '') {
    if (type === 'number') {
      const parsed = Number(cell.dataset.value);
      return Number.isFinite(parsed) ? parsed : null;
    }
    return cell.dataset.value;
  }
  const text = cell.textContent.trim();
  if (!text || text === '—') return null;
  if (type === 'number') {
    const cleaned = text.replace(/[^0-9.\-+]/g, '');
    const parsed = Number(cleaned);
    return Number.isFinite(parsed) ? parsed : null;
  }
  return text;
}

function moveRowToEnd(tbody, row) {
  if (typeof tbody.moveBefore === 'function') {
    try {
      tbody.moveBefore(row, null);
      return;
    } catch {
      // Fallback below if browser rejects moveBefore
    }
  }
  tbody.appendChild(row);
}

/**
 * Sort a table in-place by clicking its header <th>.
 */
export function sortTableByHeader(table, th, forceDir = null) {
  if (!table || !th) return;
  const headerRow = th.parentElement;
  const headers = Array.from(headerRow.children);
  const colIdx = headers.indexOf(th);
  if (colIdx < 0) return;

  const type = th.dataset.type || 'text';
  const current = th.getAttribute('aria-sort');
  const nextDir = forceDir || (current === 'ascending' ? 'descending' : 'ascending');

  // Strict rule: aria-sort ONLY on the single active <th>
  headers.forEach((h) => {
    if (h === th) {
      h.setAttribute('aria-sort', nextDir);
    } else {
      h.removeAttribute('aria-sort');
    }
  });

  const tbody = table.querySelector('tbody');
  if (!tbody) return;
  const rows = Array.from(tbody.querySelectorAll('tr')).filter(
    (r) => !r.classList.contains('empty-row')
  );
  if (rows.length <= 1) return;

  const mult = nextDir === 'ascending' ? 1 : -1;
  rows.sort((a, b) => {
    const va = getCellRawValue(a, colIdx, type);
    const vb = getCellRawValue(b, colIdx, type);
    if (va === null && vb === null) return 0;
    if (va === null) return 1; // Always push missing values to bottom
    if (vb === null) return -1;
    if (type === 'number') {
      return (va - vb) * mult;
    }
    return collator.compare(String(va), String(vb)) * mult;
  });

  for (const row of rows) {
    moveRowToEnd(tbody, row);
  }

  const btn = th.querySelector('button');
  const label = (btn ? btn.textContent : th.textContent).replace(/[↕↑↓]/g, '').trim();
  announceSort(table, label, nextDir);
}

/**
 * Re-apply the currently active aria-sort column after tbody rows are re-filtered/replaced.
 */
export function reapplyCurrentSort(table) {
  if (!table) return;
  const activeTh = table.querySelector('thead th[aria-sort]');
  if (!activeTh) return;
  const dir = activeTh.getAttribute('aria-sort');
  if (dir === 'ascending' || dir === 'descending') {
    sortTableByHeader(table, activeTh, dir);
  }
}

/**
 * Initialize sortable command invoker wiring on a table.
 * Uses native `command` event when supported, and falls back to `click` ONLY otherwise.
 */
export function initSortableTable(tableId, options = {}) {
  const table = document.getElementById(tableId);
  if (!table || table.dataset.sortInit === 'true') return table;
  table.dataset.sortInit = 'true';

  applyTableLabels(table);

  if (SUPPORTS_COMMAND) {
    table.addEventListener('command', (event) => {
      if (event.command !== '--sort') return;
      const btn = event.source;
      const th = btn ? btn.closest('th') : null;
      if (th && table.contains(th)) {
        sortTableByHeader(table, th);
      }
    });
  } else {
    // Fallback strictly when commandForElement is unavailable
    table.querySelectorAll('thead button[command="--sort"]').forEach((btn) => {
      btn.addEventListener('click', () => {
        const th = btn.closest('th');
        if (th && table.contains(th)) {
          sortTableByHeader(table, th);
        }
      });
    });
  }

  if (typeof options.defaultCol === 'number') {
    const th = table.querySelectorAll('thead th')[options.defaultCol];
    if (th) {
      th.setAttribute('aria-sort', options.defaultDir || 'descending');
    }
  }

  return table;
}

/**
 * Render an empty state row spanning all table columns.
 */
export function renderEmptyRow(tbody, colSpan, message) {
  clearEl(tbody);
  tbody.appendChild(
    el('tr', { className: 'empty-row' }, [
      el('td', { colspan: String(colSpan) }, [message]),
    ])
  );
}

/* ==========================================================================
   RFC-4180 CSV Export Utility
   ========================================================================== */
function csvEscape(value) {
  const str = value === null || value === undefined ? '' : String(value);
  if (/[",\r\n]/.test(str)) {
    return `"${str.replaceAll('"', '""')}"`;
  }
  return str;
}

function getHeaderLabel(th) {
  const btn = th.querySelector('button');
  return (btn ? btn.textContent : th.textContent).replace(/[↕↑↓]/g, '').replace(/\s+/g, ' ').trim();
}

function getCellExportText(cell) {
  if (!cell) return '';
  if (cell.dataset && cell.dataset.csv !== undefined) {
    return cell.dataset.csv;
  }
  return cell.textContent.replace(/\s+/g, ' ').trim();
}

/**
 * Export currently visible, non-empty rows of a table (respecting active filters
 * and current sorted DOM order) to an RFC-4180 UTF-8 CSV download.
 * Returns the number of exported data rows.
 */
export function exportVisibleTableToCsv(tableId, filename = 'export.csv') {
  const table = document.getElementById(tableId);
  if (!table) return 0;

  const headers = Array.from(table.querySelectorAll('thead th')).map(getHeaderLabel);
  const tbody = table.querySelector('tbody');
  if (!tbody) return 0;

  const rows = Array.from(tbody.querySelectorAll('tr')).filter((row) => {
    if (row.classList.contains('empty-row')) return false;
    if (row.hidden) return false;
    const style = window.getComputedStyle(row);
    return style.display !== 'none' && style.visibility !== 'hidden';
  });

  const lines = [headers.map(csvEscape).join(',')];
  for (const row of rows) {
    const cells = Array.from(row.children).map(getCellExportText);
    lines.push(cells.map(csvEscape).join(','));
  }

  const csvBody = `\uFEFF${lines.join('\r\n')}\r\n`;
  const blob = new Blob([csvBody], { type: 'text/csv;charset=utf-8;' });
  const url = URL.createObjectURL(blob);
  const link = document.createElement('a');
  link.href = url;
  link.download = filename;
  link.style.display = 'none';
  document.body.appendChild(link);
  link.click();
  document.body.removeChild(link);
  setTimeout(() => URL.revokeObjectURL(url), 1000);

  return rows.length;
}
