// Create Lease modal (new tenancy for a vacant unit) and Renewal Wizard (POST /api/leases/{id}/renew).

import { ApiError, api } from './api.js';
import { h } from './dom.js';
import {
  isValidJalaliDate, normalizeDigits, parseAmount, toman,
} from './format.js';
import { openModal, toast } from './overlay.js';
import { invalidateData } from './state.js';

const CONTRACT_TYPES = ['عادی با دو شاهد', 'عادی بدون شاهد', 'رسمی / کدرهگیری'];

const MSG_LEASE_OCCUPIED = 'این واحد هم‌اکنون قرارداد فعال یا حقوقی دارد؛ برای ادامه از «تمدید قرارداد» استفاده کنید.';
const MSG_ALREADY_CLOSED = 'این قرارداد قبلاً تمدید یا تخلیه شده است و دیگر قابل تمدید نیست.';

function field(label, control, { full = false } = {}) {
  return h('label', { class: `field${full ? ' full' : ''}` }, h('span', { class: 'label', text: label }), control);
}

function moneyInput(value, label) {
  return h('input', {
    class: 'input num', type: 'text', inputmode: 'numeric', autocomplete: 'off',
    value: value === null || value === undefined ? '' : String(value), 'aria-label': label,
  });
}

function dateInput(placeholder, label) {
  return h('input', {
    class: 'input ltr-input', type: 'text', inputmode: 'numeric', autocomplete: 'off',
    placeholder, 'aria-label': label,
  });
}

// Reads a non-negative integer; returns { value } or { error }.
function readMoney(input, label, { required = false } = {}) {
  const n = parseAmount(input.value);
  if (Number.isNaN(n)) return { error: `«${label}» باید عدد صحیح نامنفی باشد` };
  if (n === null) return required ? { error: `«${label}» الزامی است` } : { value: null };
  return { value: n };
}

function readOptionalDate(input, label) {
  const text = normalizeDigits(input.value.trim());
  if (!text) return { value: null };
  if (!isValidJalaliDate(text)) return { error: `«${label}» معتبر نیست (مثال: 1405/09/15)` };
  return { value: text };
}

function readDueDay(input) {
  const n = parseAmount(input.value);
  if (Number.isNaN(n) || n === null || n < 1 || n > 31) return { error: 'روز سررسید باید عددی بین ۱ تا ۳۱ باشد' };
  return { value: n };
}

function firstError(...results) {
  return results.find((r) => r && r.error);
}

// ---------- Create Lease ----------

export function openCreateLeaseModal({ unit, onCreated } = {}) {
  const modeSelect = h('select', { class: 'select', 'aria-label': 'نوع مستاجر' },
    h('option', { value: 'existing', text: 'انتخاب از مستاجران ثبت‌شده' }),
    h('option', { value: 'new', text: 'ثبت مستاجر جدید' }));

  const tenantSelect = h('select', { class: 'select', 'aria-label': 'انتخاب مستاجر' },
    h('option', { value: '', text: 'در حال بارگذاری…' }));
  const existingBox = h('div', { class: 'form-grid full' }, field('مستاجر *', tenantSelect, { full: true }));

  const nameIn = h('input', { class: 'input', type: 'text', autocomplete: 'off', 'aria-label': 'نام و نام خانوادگی' });
  const fatherIn = h('input', { class: 'input', type: 'text', autocomplete: 'off', 'aria-label': 'نام پدر' });
  const nationalIn = h('input', { class: 'input ltr-input', type: 'text', autocomplete: 'off', 'aria-label': 'کد ملی' });
  const phoneIn = h('input', { class: 'input ltr-input', type: 'text', autocomplete: 'off', 'aria-label': 'تلفن همراه' });
  const newBox = h('div', { class: 'form-grid full', hidden: true },
    field('نام و نام خانوادگی *', nameIn),
    field('نام پدر', fatherIn),
    field('کد ملی', nationalIn),
    field('تلفن همراه', phoneIn));

  const startIn = dateInput('1405/09/15', 'تاریخ شروع قرارداد');
  const endIn = dateInput('خالی = یک سال بعد', 'تاریخ پایان قرارداد');
  const dueIn = moneyInput(1, 'روز سررسید اجاره');
  const depositIn = moneyInput(0, 'مبلغ رهن');
  const rentIn = moneyInput(0, 'اجاره ماهانه');
  const debtIn = moneyInput(0, 'بدهی دوره قبل');
  const penaltyIn = moneyInput(0, 'وجه التزام روزانه');
  const typeSelect = h('select', { class: 'select', 'aria-label': 'نوع قرارداد' },
    h('option', { value: '', text: 'انتخاب نشده' }),
    CONTRACT_TYPES.map((t) => h('option', { value: t, text: t })));
  const sarghofliIn = h('input', { type: 'checkbox' });
  const notesIn = h('textarea', { class: 'textarea', 'aria-label': 'یادداشت قرارداد' });

  const errorEl = h('div', { class: 'error-text', role: 'alert' });
  const saveBtn = h('button', { class: 'btn primary', type: 'submit' }, 'ثبت قرارداد و ایجاد برنامه ۱۲ ماهه');

  modeSelect.addEventListener('change', () => {
    const isNew = modeSelect.value === 'new';
    existingBox.hidden = isNew;
    newBox.hidden = !isNew;
  });

  api.tenants().then((tenants) => {
    tenantSelect.replaceChildren(
      h('option', { value: '', text: tenants.length ? 'یک مستاجر انتخاب کنید' : 'مستاجری ثبت نشده است' }),
      ...tenants.map((t) => h('option', {
        value: String(t.id),
        text: `${t.full_name}${t.phone ? ` — ${t.phone}` : ''}`,
      })));
  }).catch((err) => {
    if (err.status !== 401) errorEl.textContent = err.message || 'بارگذاری فهرست مستاجران ممکن نشد';
  });

  const form = h('form', {
    class: 'form-grid',
    onSubmit: async (event) => {
      event.preventDefault();
      errorEl.textContent = '';

      const start = readOptionalDate(startIn, 'تاریخ شروع');
      const end = readOptionalDate(endIn, 'تاریخ پایان');
      const due = readDueDay(dueIn);
      const deposit = readMoney(depositIn, 'مبلغ رهن', { required: true });
      const rent = readMoney(rentIn, 'اجاره ماهانه', { required: true });
      const debt = readMoney(debtIn, 'بدهی دوره قبل');
      const penalty = readMoney(penaltyIn, 'وجه التزام روزانه');
      const bad = firstError(start, end, due, deposit, rent, debt, penalty);
      if (bad) { errorEl.textContent = bad.error; return; }
      if (!start.value) { errorEl.textContent = 'تاریخ شروع قرارداد الزامی است'; return; }

      const payload = {
        unit_id: unit.id,
        start_date_jalali: start.value,
        due_day: due.value,
        deposit_toman: deposit.value,
        monthly_rent_toman: rent.value,
        prior_debt_toman: debt.value ?? 0,
        daily_eviction_penalty_toman: penalty.value ?? 0,
        has_sarghofli: sarghofliIn.checked,
        contract_type: typeSelect.value || null,
        notes: notesIn.value.trim() || null,
      };
      if (end.value) payload.end_date_jalali = end.value;

      if (modeSelect.value === 'new') {
        const fullName = nameIn.value.trim();
        if (!fullName) { errorEl.textContent = 'نام مستاجر جدید الزامی است'; return; }
        payload.tenant = {
          full_name: fullName,
          father_name: fatherIn.value.trim() || null,
          national_id: normalizeDigits(nationalIn.value.trim()) || null,
          phone: normalizeDigits(phoneIn.value.trim()) || null,
        };
      } else {
        if (!tenantSelect.value) { errorEl.textContent = 'یک مستاجر انتخاب کنید یا مستاجر جدید ثبت کنید'; return; }
        payload.tenant_id = Number(tenantSelect.value);
      }

      saveBtn.disabled = true;
      try {
        const created = await api.createLease(payload);
        toast('قرارداد جدید و برنامه پرداخت ۱۲ ماهه ثبت شد', 'ok');
        modal.close();
        invalidateData();
        if (onCreated) onCreated(created);
      } catch (err) {
        if (err instanceof ApiError && err.status === 409) errorEl.textContent = MSG_LEASE_OCCUPIED;
        else if (err instanceof ApiError && err.status === 422) errorEl.textContent = 'اطلاعات قرارداد نامعتبر است؛ تاریخ پایان باید بعد از تاریخ شروع باشد';
        else errorEl.textContent = err.message || 'ثبت قرارداد ممکن نشد';
        saveBtn.disabled = false;
      }
    },
  },
  field('نحوه تعیین مستاجر', modeSelect, { full: true }),
  existingBox,
  newBox,
  field('تاریخ شروع *', startIn),
  field('تاریخ پایان (اختیاری)', endIn),
  field('روز سررسید اجاره (۱ تا ۳۱) *', dueIn),
  field('نوع قرارداد (قانون ۱۳۷۶)', typeSelect),
  field('مبلغ رهن (تومان) *', depositIn),
  field('اجاره ماهانه (تومان) *', rentIn),
  field('بدهی دوره قبل (تومان)', debtIn),
  field('وجه التزام روزانه تاخیر تخلیه (تومان)', penaltyIn),
  h('label', { class: 'check full' }, sarghofliIn, h('span', { text: 'دارای حق سرقفلی' })),
  field('یادداشت', notesIn, { full: true }),
  h('div', { class: 'full' }, errorEl),
  h('div', { class: 'form-actions full' },
    saveBtn,
    h('button', { class: 'btn ghost', type: 'button', onClick: () => modal.close() }, 'انصراف')));

  const modal = openModal({
    title: `قرارداد جدید — ${unit.complex_name} · واحد ${unit.unit_number}`,
    size: 'wide',
    content: form,
  });
  return modal;
}

// ---------- Renewal Wizard ----------

// lease: current active/legal lease; payments: its rent_payments; prefill: { deposit_toman, monthly_rent_toman }.
export function openRenewalWizard({
  unit, lease, tenant = null, payments = [], prefill = null, onRenewed,
} = {}) {
  const arrears = Number(lease.prior_debt_toman || 0)
    + payments.reduce((sum, p) => sum + Number(p.shortfall_toman || 0), 0);
  const startDefault = prefill?.start_date_jalali || '';
  const depositDefault = prefill?.deposit_toman ?? lease.deposit_toman;
  const rentDefault = prefill?.monthly_rent_toman ?? lease.monthly_rent_toman;

  const startIn = dateInput('خالی = روز بعد از پایان قرارداد فعلی', 'تاریخ شروع قرارداد جدید');
  startIn.value = startDefault;
  const endIn = dateInput('خالی = یک سال بعد از شروع', 'تاریخ پایان قرارداد جدید');
  const dueIn = moneyInput(lease.due_day, 'روز سررسید اجاره');
  const depositIn = moneyInput(depositDefault, 'رهن جدید');
  const rentIn = moneyInput(rentDefault, 'اجاره جدید');
  const debtIn = moneyInput(arrears, 'بدهی منتقل‌شده');
  const penaltyIn = moneyInput(lease.daily_eviction_penalty_toman || 0, 'وجه التزام روزانه');
  const typeSelect = h('select', { class: 'select', 'aria-label': 'نوع قرارداد' },
    h('option', { value: '', text: 'همان قرارداد قبلی' }),
    CONTRACT_TYPES.map((t) => h('option', { value: t, text: t })));
  if (lease.contract_type) typeSelect.value = lease.contract_type;
  const notesIn = h('textarea', { class: 'textarea', 'aria-label': 'یادداشت قرارداد جدید' });
  notesIn.value = lease.notes || '';

  const previewEl = h('div', { class: 'shortfall' });
  const errorEl = h('div', { class: 'error-text', role: 'alert' });
  const saveBtn = h('button', { class: 'btn primary', type: 'submit' }, 'تمدید قرارداد');

  function refreshPreview() {
    const rent = parseAmount(rentIn.value);
    const debt = parseAmount(debtIn.value);
    const rentOk = rent !== null && !Number.isNaN(rent);
    const debtOk = debt !== null && !Number.isNaN(debt);
    previewEl.replaceChildren(
      h('span', { text: 'پیش‌نمایش: ۱۲ ماه اجاره در وضعیت «در انتظار سررسید» ایجاد می‌شود' }),
      h('strong', {
        class: 'num',
        text: rentOk ? `جمع ۱۲ ماه: ${toman(rent * 12)} تومان` : 'مبلغ اجاره نامعتبر است',
      }),
      h('span', {
        class: 'num',
        text: debtOk ? `بدهی منتقل‌شده به قرارداد جدید: ${toman(debt)} تومان` : '',
      }));
  }
  for (const el of [rentIn, debtIn]) el.addEventListener('input', refreshPreview);
  refreshPreview();

  const form = h('form', {
    class: 'form-grid',
    onSubmit: async (event) => {
      event.preventDefault();
      errorEl.textContent = '';

      const start = readOptionalDate(startIn, 'تاریخ شروع');
      const end = readOptionalDate(endIn, 'تاریخ پایان');
      const due = readDueDay(dueIn);
      const deposit = readMoney(depositIn, 'رهن جدید', { required: true });
      const rent = readMoney(rentIn, 'اجاره جدید', { required: true });
      const debt = readMoney(debtIn, 'بدهی منتقل‌شده', { required: true });
      const penalty = readMoney(penaltyIn, 'وجه التزام روزانه');
      const bad = firstError(start, end, due, deposit, rent, debt, penalty);
      if (bad) { errorEl.textContent = bad.error; return; }

      const payload = {
        due_day: due.value,
        deposit_toman: deposit.value,
        monthly_rent_toman: rent.value,
        prior_debt_toman: debt.value,
        daily_eviction_penalty_toman: penalty.value ?? 0,
        notes: notesIn.value.trim() || null,
      };
      if (start.value) payload.start_date_jalali = start.value;
      if (end.value) payload.end_date_jalali = end.value;
      if (typeSelect.value) payload.contract_type = typeSelect.value;

      saveBtn.disabled = true;
      try {
        const created = await api.renewLease(lease.id, payload);
        toast('قرارداد تمدید شد و برنامه ۱۲ ماهه جدید ایجاد شد', 'ok');
        modal.close();
        invalidateData();
        if (onRenewed) onRenewed(created);
      } catch (err) {
        if (err instanceof ApiError && err.status === 409) {
          errorEl.textContent = MSG_ALREADY_CLOSED;
          invalidateData();
          if (onRenewed) onRenewed(null);
        } else if (err instanceof ApiError && err.status === 422) {
          errorEl.textContent = 'اطلاعات تمدید نامعتبر است؛ تاریخ پایان باید بعد از تاریخ شروع باشد';
          saveBtn.disabled = false;
        } else {
          errorEl.textContent = err.message || 'تمدید قرارداد ممکن نشد';
          saveBtn.disabled = false;
        }
      }
    },
  },
  h('div', { class: 'full' },
    h('p', { class: 'muted', text: `${unit.complex_name} · واحد ${unit.unit_number}${tenant ? ` — ${tenant.full_name}` : ''}` }),
    h('p', { class: 'faint num', text: `قرارداد فعلی: ${lease.start_date_jalali} تا ${lease.end_date_jalali} · اجاره ${toman(lease.monthly_rent_toman)} تومان · بدهی جاری ${toman(arrears)} تومان` }),
    prefill
      ? h('span', { class: 'pill ok', text: 'مقادیر رهن و اجاره از ماشین‌حساب تمدید پر شده‌اند' })
      : null),
  field('تاریخ شروع قرارداد جدید', startIn),
  field('تاریخ پایان قرارداد جدید', endIn),
  field('روز سررسید اجاره (۱ تا ۳۱)', dueIn),
  field('نوع قرارداد (قانون ۱۳۷۶)', typeSelect),
  field('رهن جدید (تومان)', depositIn),
  field('اجاره ماهانه جدید (تومان)', rentIn),
  field('بدهی منتقل‌شده از قرارداد قبل (تومان) — قابل ویرایش', debtIn, { full: true }),
  field('وجه التزام روزانه تاخیر تخلیه (تومان)', penaltyIn),
  field('یادداشت', notesIn, { full: true }),
  h('div', { class: 'full' }, previewEl),
  h('div', { class: 'full' }, errorEl),
  h('div', { class: 'form-actions full' },
    saveBtn,
    h('button', { class: 'btn ghost', type: 'button', onClick: () => modal.close() }, 'انصراف')));

  const modal = openModal({
    title: `تمدید قرارداد — ${unit.complex_name} · واحد ${unit.unit_number}`,
    size: 'wide',
    content: form,
  });
  return modal;
}
