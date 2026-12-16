// API client + formatting helpers


// ─── lib/api.js ───
/**
 * Thin fetch wrapper around the SmartAttend API.
 * - attaches the JWT from localStorage
 * - normalises FastAPI error payloads into ApiError
 * - handles 401 by clearing the session and notifying the app
 */
const BASE = import.meta.env.VITE_API_URL || '/api';
const TOKEN_KEY = 'smartattend.token';

export function getToken() {
  return localStorage.getItem(TOKEN_KEY);
}

export function setToken(token) {
  if (token) localStorage.setItem(TOKEN_KEY, token);
  else localStorage.removeItem(TOKEN_KEY);
}

export class ApiError extends Error {
  constructor(message, status, payload) {
    super(message);
    this.name = 'ApiError';
    this.status = status;
    this.payload = payload;
  }
}

let onUnauthorized = () => {};
export function setUnauthorizedHandler(fn) {
  onUnauthorized = fn;
}

async function request(path, { method = 'GET', body, form, signal } = {}) {
  const headers = {};
  const token = getToken();
  if (token) headers.Authorization = `Bearer ${token}`;

  let payload = body;
  if (body && !form) {
    headers['Content-Type'] = 'application/json';
    payload = JSON.stringify(body);
  }

  let res;
  try {
    res = await fetch(`${BASE}${path}`, { method, headers, body: payload, signal });
  } catch (err) {
    if (err.name === 'AbortError') throw err;
    throw new ApiError('Cannot reach the server. Is the backend running?', 0, null);
  }

  if (res.status === 401 && !path.startsWith('/auth/login')) {
    onUnauthorized();
  }

  if (!res.ok) {
    let detail = `Request failed (${res.status})`;
    let parsed = null;
    try {
      parsed = await res.json();
      if (typeof parsed.detail === 'string') detail = parsed.detail;
      else if (Array.isArray(parsed.detail)) detail = parsed.detail.map((d) => d.msg).join(', ');
    } catch {
      /* non-JSON error body */
    }
    throw new ApiError(detail, res.status, parsed);
  }

  if (res.status === 204) return null;
  const type = res.headers.get('content-type') || '';
  if (type.includes('application/json')) return res.json();
  return res;
}

export const api = {
  get: (path, opts) => request(path, opts),
  post: (path, body, opts) => request(path, { ...opts, method: 'POST', body }),
  put: (path, body, opts) => request(path, { ...opts, method: 'PUT', body }),
  patch: (path, body, opts) => request(path, { ...opts, method: 'PATCH', body }),
  del: (path, opts) => request(path, { ...opts, method: 'DELETE' }),
  postForm: (path, formData, opts) => request(path, { ...opts, method: 'POST', body: formData, form: true }),

  /** Download a binary report with the auth header attached. */
  async download(path, filename) {
    const token = getToken();
    const res = await fetch(`${BASE}${path}`, {
      headers: token ? { Authorization: `Bearer ${token}` } : {},
    });
    if (!res.ok) throw new ApiError('Export failed', res.status, null);
    const blob = await res.blob();
    const url = URL.createObjectURL(blob);
    const a = document.createElement('a');
    a.href = url;
    a.download = filename || 'report';
    document.body.appendChild(a);
    a.click();
    a.remove();
    setTimeout(() => URL.revokeObjectURL(url), 4000);
  },
};

export function qs(params) {
  const search = new URLSearchParams();
  Object.entries(params || {}).forEach(([key, value]) => {
    if (value !== undefined && value !== null && value !== '') search.append(key, value);
  });
  const str = search.toString();
  return str ? `?${str}` : '';
}

// ─── lib/utils.js ───
export const pct = (value) => `${Number(value ?? 0).toFixed(1)}%`;

export const initials = (name = '') =>
  name
    .split(' ')
    .filter(Boolean)
    .slice(0, 2)
    .map((p) => p[0]?.toUpperCase())
    .join('') || '?';

export const fmtDate = (value) => {
  if (!value) return '—';
  const d = new Date(value);
  if (Number.isNaN(d.getTime())) return String(value);
  return d.toLocaleDateString('en-IN', { day: '2-digit', month: 'short', year: 'numeric' });
};

export const fmtDateTime = (value) => {
  if (!value) return '—';
  const d = new Date(value);
  if (Number.isNaN(d.getTime())) return String(value);
  return d.toLocaleString('en-IN', {
    day: '2-digit',
    month: 'short',
    hour: '2-digit',
    minute: '2-digit',
  });
};

export const todayISO = () => new Date().toISOString().slice(0, 10);

export const daysAgoISO = (days) => {
  const d = new Date();
  d.setDate(d.getDate() - days);
  return d.toISOString().slice(0, 10);
};

export const statusTone = (status) =>
  ({
    present: 'bg-emerald-500/10 text-emerald-600 dark:text-emerald-400',
    absent: 'bg-rose-500/10 text-rose-600 dark:text-rose-400',
    late: 'bg-amber-500/10 text-amber-600 dark:text-amber-400',
  })[status] || 'bg-slate-500/10 text-slate-500';

export const riskTone = (risk) =>
  ({
    critical: 'bg-rose-500/10 text-rose-600 dark:text-rose-400',
    high: 'bg-orange-500/10 text-orange-600 dark:text-orange-400',
    watch: 'bg-amber-500/10 text-amber-600 dark:text-amber-400',
    no_data: 'bg-slate-500/10 text-slate-500',
  })[risk] || 'bg-slate-500/10 text-slate-500';

export const decisionTone = (decision) =>
  ({
    matched: 'bg-emerald-500/10 text-emerald-600 dark:text-emerald-400',
    uncertain: 'bg-amber-500/10 text-amber-600 dark:text-amber-400',
    unknown: 'bg-slate-500/10 text-slate-500 dark:text-slate-400',
    low_quality: 'bg-orange-500/10 text-orange-600 dark:text-orange-400',
  })[decision] || 'bg-slate-500/10 text-slate-500';

export const cn = (...classes) => classes.filter(Boolean).join(' ');
