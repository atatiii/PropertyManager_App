// Formatting, normalization, and status helpers (all Persian-aware).

export const STATUS = Object.freeze({
  PAID: 'پرداخت‌شده',
  UNPAID: 'پرداخت‌نشده',
  PARTIAL: 'پرداخت‌ناقص',
  PENDING: 'در انتظار سررسید',
  AWAIT: 'در انتظار تایید',
});

export const STATUS_OPTIONS = [STATUS.PAID, STATUS.UNPAID, STATUS.PARTIAL, STATUS.PENDING, STATUS.AWAIT];

export const LEASE_STATUS_LABELS = Object.freeze({
  active: 'فعال',
  renewed: 'تمدید شده',
  vacated: 'تخلیه شده',
  legal: 'حقوقی',
});

export const MONTH_NAMES = [
  'فروردین', 'اردیبهشت', 'خرداد', 'تیر', 'مرداد', 'شهریور',
  'مهر', 'آبان', 'آذر', 'دی', 'بهمن', 'اسفند',
];

const faNumber = new Intl.NumberFormat('fa-IR');
const faCompact = new Intl.NumberFormat('fa-IR', { maximumFractionDigits: 1 });

export function toman(value) {
  if (value === null || value === undefined || value === '') return '—';
  const n = Number(value);
  return Number.isFinite(n) ? faNumber.format(n) : '—';
}

export function compactToman(value) {
  const n = Math.abs(Number(value));
  if (!Number.isFinite(n)) return '—';
  if (n >= 1_000_000) return `${faCompact.format(n / 1_000_000)} م`;
  if (n >= 1_000) return `${faCompact.format(n / 1_000)} ه`;
  return faNumber.format(n);
}

export function faInt(value) {
  const n = Number(value);
  return Number.isFinite(n) ? faNumber.format(n) : '—';
}

const DIGIT_MAP = {
  '۰': '0', '۱': '1', '۲': '2', '۳': '3', '۴': '4', '۵': '5', '۶': '6', '۷': '7', '۸': '8', '۹': '9',
  '٠': '0', '١': '1', '٢': '2', '٣': '3', '٤': '4', '٥': '5', '٦': '6', '٧': '7', '٨': '8', '٩': '9',
};

export function normalizeDigits(text) {
  return String(text ?? '').replace(/[۰-۹٠-٩]/g, (d) => DIGIT_MAP[d]);
}

// Lowercase, ASCII digits, Persian yeh/kaf: used for search matching.
export function normalizeSearch(text) {
  return normalizeDigits(text)
    .replace(/\u064a/g, '\u06cc')
    .replace(/\u0643/g, '\u06a9')
    .replace(/\u200c/g, '')
    .toLowerCase()
    .trim();
}

// Returns a non-negative integer, null for empty input, or NaN when invalid.
export function parseAmount(text) {
  const cleaned = normalizeDigits(text).replace(/[,٬،\s]/g, '');
  if (cleaned === '') return null;
  if (!/^\d+$/.test(cleaned)) return Number.NaN;
  return Number(cleaned);
}

export function parseDecimal(text) {
  const cleaned = normalizeDigits(text).replace(/[٬,\s]/g, '').replace(/٫/g, '.');
  if (cleaned === '') return null;
  if (!/^\d+(\.\d+)?$/.test(cleaned)) return Number.NaN;
  return Number(cleaned);
}

export function isValidJalaliDate(text) {
  const t = normalizeDigits(text);
  const m = /^(\d{4})\/(\d{2})\/(\d{2})$/.exec(t);
  if (!m) return false;
  const month = Number(m[2]);
  const day = Number(m[3]);
  return month >= 1 && month <= 12 && day >= 1 && day <= 31;
}

// Maps a payment status to a pill tone: ok (emerald), warn (amber), info (indigo), soft (muted amber), bad (rose).
export function statusTone(status) {
  const s = String(status || '');
  if (s === STATUS.PAID) return 'ok';
  if (s === STATUS.UNPAID) return 'bad';
  if (s === STATUS.PARTIAL) return 'warn';
  if (s.startsWith(STATUS.AWAIT)) return 'info';
  return 'soft';
}

// Collapse "در انتظار تایید (سررسید ...)" into the canonical option for selects.
export function canonicalStatus(status) {
  const s = String(status || '');
  return s.startsWith(STATUS.AWAIT) ? STATUS.AWAIT : s;
}

// Mirrors the server-side shortfall rules for a live preview.
export function computeShortfall(status, expected, paid) {
  const exp = Number(expected) || 0;
  const pd = Number(paid) || 0;
  switch (canonicalStatus(status)) {
    case STATUS.PAID: return 0;
    case STATUS.PARTIAL: return Math.max(0, exp - pd);
    case STATUS.UNPAID: return exp;
    default: return 0;
  }
}

export function splitMonthLabel(label) {
  const parts = String(label || '').trim().split(/\s+/);
  return { month: parts[0] || '', year: parts[1] || '' };
}

export function isPastDue(dateIso) {
  if (!dateIso) return false;
  const due = new Date(`${String(dateIso).slice(0, 10)}T23:59:59`);
  return due.getTime() < Date.now();
}
