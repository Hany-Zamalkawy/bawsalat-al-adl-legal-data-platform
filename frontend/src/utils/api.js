const API_BASE = import.meta.env.VITE_API_BASE || '/api';

export async function apiCall(path, options = {}) {
  const endpoint = path.startsWith('/api/') ? path.slice(4) : path;
  const response = await fetch(`${API_BASE}${endpoint}`, {
    headers: {
      'Content-Type': 'application/json',
      ...(options.headers || {}),
    },
    ...options,
  });
  const payload = await response.json().catch(() => ({
    detail: 'تعذر قراءة استجابة الخادم.',
  }));
  if (!response.ok) {
    throw new Error(payload.detail || `HTTP ${response.status}`);
  }
  return payload;
}

export function formatNumber(val) {
  if (val === null || val === undefined || Number.isNaN(Number(val))) return '—';
  return new Intl.NumberFormat('ar-EG-u-nu-latn').format(Number(val));
}

export function exportRowsToCsv(filename, columns, rows) {
  if (!rows || !rows.length) return;
  const escapeCell = (v) => {
    const str = v === null || v === undefined ? '' : String(v);
    return `"${str.replace(/"/g, '""')}"`;
  };
  const header = columns.map((c) => escapeCell(c.label)).join(',');
  const lines = rows.map((row) =>
    columns.map((c) => escapeCell(typeof c.accessor === 'function' ? c.accessor(row) : row[c.accessor])).join(',')
  );
  // UTF-8 BOM ensures Arabic characters open cleanly in Microsoft Excel
  const blob = new Blob(['\uFEFF' + [header, ...lines].join('\r\n')], {
    type: 'text/csv;charset=utf-8;',
  });
  const url = URL.createObjectURL(blob);
  const link = document.createElement('a');
  link.href = url;
  link.download = filename;
  document.body.appendChild(link);
  link.click();
  link.remove();
  URL.revokeObjectURL(url);
}

/**
 * Modern Web Guidance compliant two-state theme toggle:
 * Keeps `<meta name="color-scheme">` in sync with `localStorage`, and removes
 * the stored override whenever the chosen scheme matches the OS system preference.
 */
export function getRenderedScheme() {
  const meta = document.querySelector('meta[name="color-scheme"]');
  const current = meta?.content || 'light dark';
  if (current === 'dark' || current === 'light') return current;
  return window.matchMedia('(prefers-color-scheme: dark)').matches ? 'dark' : 'light';
}

export function toggleColorScheme() {
  const systemScheme = window.matchMedia('(prefers-color-scheme: dark)').matches ? 'dark' : 'light';
  const rendered = getRenderedScheme();
  const target = rendered === 'dark' ? 'light' : 'dark';
  const meta = document.querySelector('meta[name="color-scheme"]');

  try {
    if (target === systemScheme) {
      localStorage.removeItem('color-scheme');
      if (meta) meta.content = 'light dark';
    } else {
      localStorage.setItem('color-scheme', target);
      if (meta) meta.content = target;
    }
  } catch {
    if (meta) meta.content = target;
  }
  return target;
}
