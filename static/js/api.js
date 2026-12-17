// Authenticated API client. Every request carries the bearer token; any 401
// clears the session and tells the app to show the lock screen.

import { clearToken, getToken } from './session.js';

export class ApiError extends Error {
  constructor(status, message) {
    super(message);
    this.status = status;
  }
}

function describeDetail(detail) {
  if (typeof detail === 'string') return detail;
  if (Array.isArray(detail) && detail.length > 0) {
    const first = detail[0];
    const where = Array.isArray(first.loc) ? first.loc[first.loc.length - 1] : '';
    return `مقدار نامعتبر${where ? ` (${where})` : ''}`;
  }
  return '';
}

async function request(path, { method = 'GET', json, form, query } = {}) {
  const headers = {};
  const token = getToken();
  if (token) headers.Authorization = `Bearer ${token}`;

  let body;
  if (json !== undefined) {
    headers['Content-Type'] = 'application/json';
    body = JSON.stringify(json);
  } else if (form) {
    body = form;
  }

  let url = path;
  if (query) {
    const params = new URLSearchParams();
    for (const [k, v] of Object.entries(query)) {
      if (v !== undefined && v !== null && v !== '') params.set(k, String(v));
    }
    const qs = params.toString();
    if (qs) url += `?${qs}`;
  }

  let res;
  try {
    res = await fetch(url, { method, headers, body, cache: 'no-store' });
  } catch {
    throw new ApiError(0, 'ارتباط با سرور برقرار نشد');
  }

  if (res.status === 401 && path !== '/api/auth/login') {
    clearToken();
    window.dispatchEvent(new CustomEvent('session:expired'));
    throw new ApiError(401, 'نشست منقضی شد؛ دوباره وارد شوید');
  }

  if (!res.ok) {
    let message = '';
    try {
      const data = await res.json();
      message = describeDetail(data.detail);
    } catch { /* non-JSON error body */ }
    throw new ApiError(res.status, message || `خطا (${res.status})`);
  }
  return res;
}

async function json(path, options) {
  const res = await request(path, options);
  return res.status === 204 ? null : res.json();
}

function encodeFilePath(relPath) {
  return String(relPath).split('/').map(encodeURIComponent).join('/');
}

export const api = {
  login: (username, password) => json('/api/auth/login', { method: 'POST', json: { username, password } }),
  me: () => json('/api/auth/me'),
  summary: () => json('/api/dashboard/summary'),
  units: () => json('/api/units'),
  unit: (id) => json(`/api/units/${id}`),
  createUnit: (payload) => json('/api/units', { method: 'POST', json: payload }),
  patchUnit: (id, patch) => json(`/api/units/${id}`, { method: 'PATCH', json: patch }),
  deleteUnit: (id) => json(`/api/units/${id}`, { method: 'DELETE' }),
  tenants: (search) => json('/api/tenants', { query: { search } }),
  createTenant: (payload) => json('/api/tenants', { method: 'POST', json: payload }),
  patchTenant: (id, patch) => json(`/api/tenants/${id}`, { method: 'PATCH', json: patch }),
  deleteTenant: (id) => json(`/api/tenants/${id}`, { method: 'DELETE' }),
  patchLease: (id, patch) => json(`/api/leases/${id}`, { method: 'PATCH', json: patch }),
  createLease: (payload) => json('/api/leases', { method: 'POST', json: payload }),
  renewLease: (id, payload) => json(`/api/leases/${id}/renew`, { method: 'POST', json: payload }),
  uploadContract(leaseId, file) {
    const form = new FormData();
    form.append('file', file);
    return json(`/api/leases/${leaseId}/contract`, { method: 'POST', form });
  },
  deleteContract: (leaseId) => json(`/api/leases/${leaseId}/contract`, { method: 'DELETE' }),
  unitNotes: (id) => json(`/api/units/${id}/notes`),
  createUnitNote: (id, payload) => json(`/api/units/${id}/notes`, { method: 'POST', json: payload }),
  deleteUnitNote: (unitId, noteId) => json(`/api/units/${unitId}/notes/${noteId}`, { method: 'DELETE' }),
  createMunicipalFee: (unitId, payload) => json(`/api/units/${unitId}/municipal-fees`, { method: 'POST', json: payload }),
  patchMunicipalFee: (unitId, feeId, patch) => json(`/api/units/${unitId}/municipal-fees/${feeId}`, { method: 'PATCH', json: patch }),
  deleteMunicipalFee: (unitId, feeId) => json(`/api/units/${unitId}/municipal-fees/${feeId}`, { method: 'DELETE' }),
  legalCases: () => json('/api/legal'),
  createLegalCase: (payload) => json('/api/legal', { method: 'POST', json: payload }),
  patchLegalCase: (id, patch) => json(`/api/legal/${id}`, { method: 'PATCH', json: patch }),
  legalEvents: (caseId) => json(`/api/legal/${caseId}/events`),
  createLegalEvent(caseId, formData) {
    return json(`/api/legal/${caseId}/events`, { method: 'POST', form: formData });
  },
  deleteLegalEvent: (caseId, eventId) => json(`/api/legal/${caseId}/events/${eventId}`, { method: 'DELETE' }),
  queue: (jalaliMonth) => json('/api/payments/monthly-queue', { query: { jalali_month: jalaliMonth } }),
  grid: () => json('/api/payments/grid'),
  patchPayment: (id, patch) => json(`/api/payments/${id}`, { method: 'PATCH', json: patch }),
  uploadReceipt(id, file) {
    const form = new FormData();
    form.append('file', file);
    return json(`/api/payments/${id}/receipt`, { method: 'POST', form });
  },

  // Protected downloads: authenticated fetch -> Blob (never a direct link).
  async blob(path) {
    const res = await request(path);
    return res.blob();
  },
  fileBlob: (relPath) => api.blob(`/api/files/${encodeFilePath(relPath)}`),
  exportExcel: () => api.blob('/api/export/excel'),
};

export function downloadBlob(blob, filename) {
  const url = URL.createObjectURL(blob);
  const link = document.createElement('a');
  link.setAttribute('href', url);
  link.setAttribute('download', filename);
  document.body.appendChild(link);
  link.click();
  link.remove();
  setTimeout(() => URL.revokeObjectURL(url), 10_000);
}
