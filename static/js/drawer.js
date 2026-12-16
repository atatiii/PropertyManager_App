// Unit detail slide-over drawer (RTL). Does not touch body scroll, so the page
// keeps its scroll position while the drawer is open.

import { ApiError, api } from './api.js';
import { buildCalculatorWidget } from './calculator.js';
import { h, mount } from './dom.js';
import { editCard } from './edit-card.js';
import {
  LEASE_STATUS_LABELS, faInt, isValidJalaliDate, normalizeDigits, parseAmount,
  splitMonthLabel, statusTone, toman,
} from './format.js';
import { openCreateLeaseModal, openRenewalWizard } from './lease-modal.js';
import { openCreateLegalCaseModal } from './legal-modal.js';
import { openModal, registerOverlay, toast, trapFocus } from './overlay.js';
import { openPaymentEditor } from './payment-editor.js';
import { openFilePreview } from './receipt.js';
import { invalidateData, state } from './state.js';
import { printAccountStatement } from './statement.js';

const CONTRACT_ALLOWED_EXT = ['.pdf', '.jpg', '.jpeg', '.png', '.webp'];
const CONTRACT_MAX_BYTES = 10 * 1024 * 1024;

const TENANT_FIELDS = [
  { key: 'full_name', label: 'نام و نام خانوادگی', type: 'text', required: true },
  { key: 'father_name', label: 'نام پدر', type: 'text' },
  { key: 'national_id', label: 'کد ملی', type: 'text', ltr: true },
  { key: 'phone', label: 'تلفن همراه', type: 'text', ltr: true },
  { key: 'reliability_notes', label: 'یادداشت خوش‌حسابی', type: 'textarea' },
];

const UNIT_FIELDS = [
  { key: 'floor', label: 'طبقه', type: 'text' },
  { key: 'unit_type', label: 'کاربری', type: 'text' },
  { key: 'area_sqm', label: 'متراژ (متر مربع)', type: 'decimal' },
  { key: 'build_year', label: 'سال ساخت', type: 'int' },
  { key: 'has_parking', label: 'پارکینگ', type: 'bool' },
  { key: 'postal_code', label: 'کد پستی', type: 'text', ltr: true },
  { key: 'estimated_price_per_sqm', label: 'قیمت تخمینی هر متر (تومان)', type: 'money' },
  { key: 'notes', label: 'یادداشت', type: 'textarea' },
];

const UTILITY_FIELDS = [
  { key: 'electricity_id', label: 'شناسه برق', type: 'text', ltr: true },
  { key: 'water_id', label: 'شناسه آب', type: 'text', ltr: true },
  { key: 'gas_id', label: 'شناسه گاز', type: 'text', ltr: true },
  { key: 'phone_line', label: 'خط تلفن', type: 'text', ltr: true },
];

const CONTRACT_TYPES = ['عادی با دو شاهد', 'عادی بدون شاهد', 'رسمی / کدرهگیری'];

const LEASE_FIELDS = [
  {
    key: 'status', label: 'وضعیت قرارداد', type: 'select', required: true,
    options: Object.entries(LEASE_STATUS_LABELS).map(([value, label]) => ({ value, label })),
  },
  {
    key: 'contract_type', label: 'نوع قرارداد (قانون ۱۳۷۶)', type: 'select',
    options: [{ value: '', label: 'انتخاب نشده' }, ...CONTRACT_TYPES.map((v) => ({ value: v, label: v }))],
  },
  { key: 'has_sarghofli', label: 'دارای حق سرقفلی', type: 'bool' },
  { key: 'daily_eviction_penalty_toman', label: 'وجه التزام روزانه تاخیر تخلیه (تومان)', type: 'money', required: true },
  { key: 'deposit_toman', label: 'مبلغ رهن (تومان)', type: 'money', required: true },
  { key: 'monthly_rent_toman', label: 'اجاره ماهانه (تومان)', type: 'money', required: true },
  { key: 'prior_debt_toman', label: 'بدهی دوره قبل (تومان)', type: 'money', required: true },
  { key: 'notes', label: 'یادداشت قرارداد', type: 'textarea' },
];

const NOTE_CATEGORIES = ['تماس', 'پیام', 'بازدید', 'تذکر', 'سایر'];

function noteCategoryTone(cat) {
  if (cat === 'تذکر') return 'bad';
  if (cat === 'تماس' || cat === 'بازدید') return 'warn';
  if (cat === 'پیام') return 'ok';
  return 'neutral';
}

let active = null; // { close, unitId, drawerEl, bodyEl, titleEl, previews }

function closeTrackedPreviews() {
  if (!active || !active.previews) return;
  for (const p of [...active.previews]) p.close();
  active.previews.clear();
}

async function openTrackedPreview(relPath, title) {
  const modal = await openFilePreview(relPath, title);
  if (modal && active && active.previews) {
    active.previews.add(modal);
  }
}

function openDeleteUnitConfirm(unit) {
  const errEl = h('div', { class: 'error-text', role: 'alert' });
  const confirmBtn = h('button', {
    class: 'btn danger', type: 'button',
    onClick: async () => {
      errEl.textContent = '';
      confirmBtn.disabled = true;
      try {
        await api.deleteUnit(unit.id);
        toast('واحد با موفقیت حذف شد', 'ok');
        modal.close();
        closeDrawer();
        invalidateData();
      } catch (err) {
        if (err instanceof ApiError && err.status === 409) {
          errEl.textContent = 'این واحد دارای قرارداد، عوارض صنفی یا گزارش پیگیری است و قابل حذف نیست.';
        } else {
          errEl.textContent = err.message || 'حذف واحد ممکن نشد';
        }
        confirmBtn.disabled = false;
      }
    },
  }, 'بله، حذف شود');

  const modal = openModal({
    title: 'حذف واحد',
    content: h('div', { class: 'stack' },
      h('p', { text: `آیا از حذف «${unit.complex_name} · واحد ${unit.unit_number}» مطمئن هستید؟` }),
      h('p', { class: 'muted', text: 'فقط واحدهای بدون قرارداد، عوارض یا گزارش پیگیری قابل حذف هستند.' }),
      errEl,
      h('div', { class: 'form-actions' },
        confirmBtn,
        h('button', { class: 'btn ghost', type: 'button', onClick: () => modal.close() }, 'انصراف'))),
  });
}

function buildContractVaultSection(lease, reload) {
  const fileIn = h('input', {
    class: 'input', type: 'file', accept: CONTRACT_ALLOWED_EXT.join(','), 'aria-label': 'فایل سند قرارداد',
  });
  const errEl = h('div', { class: 'error-text', role: 'alert' });
  const hasFile = Boolean(lease.contract_file_path);

  const uploadBtn = h('button', {
    class: 'btn primary small', type: 'button',
    onClick: async () => {
      errEl.textContent = '';
      const file = fileIn.files && fileIn.files[0];
      if (!file) { errEl.textContent = 'ابتدا فایل قرارداد را انتخاب کنید'; return; }
      const lower = file.name.toLowerCase();
      if (!CONTRACT_ALLOWED_EXT.some((ext) => lower.endsWith(ext))) {
        errEl.textContent = 'فرمت فایل مجاز نیست؛ فقط PDF یا تصویر (JPG، PNG، WEBP) مجاز است';
        return;
      }
      if (file.size > CONTRACT_MAX_BYTES) {
        errEl.textContent = 'حجم فایل نباید بیشتر از ۱۰ مگابایت باشد';
        return;
      }
      uploadBtn.disabled = true;
      try {
        closeTrackedPreviews();
        await api.uploadContract(lease.id, file);
        fileIn.value = '';
        toast(hasFile ? 'سند قرارداد جایگزین شد' : 'سند قرارداد ذخیره شد', 'ok');
        await reload();
      } catch (err) {
        if (err instanceof ApiError && err.status === 413) {
          errEl.textContent = 'حجم فایل نباید بیشتر از ۱۰ مگابایت باشد';
        } else if (err instanceof ApiError && err.status === 400) {
          errEl.textContent = 'فایل نامعتبر است؛ فقط PDF، JPG، PNG و WEBP مجاز است';
        } else {
          errEl.textContent = err.message || 'بارگذاری سند قرارداد ممکن نشد';
        }
        uploadBtn.disabled = false;
      }
    },
  }, hasFile ? 'جایگزینی سند قرارداد' : 'بارگذاری سند قرارداد');

  const removeBtn = hasFile
    ? h('button', {
      class: 'btn danger small', type: 'button',
      onClick: () => {
        const rmErr = h('div', { class: 'error-text', role: 'alert' });
        const okBtn = h('button', {
          class: 'btn danger', type: 'button',
          onClick: async () => {
            okBtn.disabled = true;
            try {
              closeTrackedPreviews();
              await api.deleteContract(lease.id);
              toast('سند قرارداد حذف شد', 'ok');
              confirmModal.close();
              await reload();
            } catch (err) {
              rmErr.textContent = err.message || 'حذف سند قرارداد ممکن نشد';
              okBtn.disabled = false;
            }
          },
        }, 'بله، حذف شود');

        const confirmModal = openModal({
          title: 'حذف سند قرارداد',
          content: h('div', { class: 'stack' },
            h('p', { text: 'آیا از حذف فایل سند این قرارداد از خزانه مطمئن هستید؟' }),
            rmErr,
            h('div', { class: 'form-actions' },
              okBtn,
              h('button', { class: 'btn ghost', type: 'button', onClick: () => confirmModal.close() }, 'انصراف'))),
        });
      },
    }, 'حذف سند')
    : null;

  return h('section', { class: 'card', id: 'contract-vault-card' },
    h('div', { class: 'card-head' },
      h('h3', { text: 'خزانه سند قرارداد' }),
      hasFile
        ? h('span', { class: 'pill ok', text: 'ثبت شده' })
        : h('span', { class: 'badge-missing', text: 'ثبت نشده' })),
    hasFile
      ? h('div', { class: 'row', style: { 'margin-bottom': '10px' } },
        h('button', {
          class: 'btn small', type: 'button', id: 'preview-contract-btn',
          onClick: () => openTrackedPreview(lease.contract_file_path, 'سند قرارداد'),
        }, 'مشاهده سند قرارداد'),
        removeBtn)
      : null,
    h('div', { class: 'form-grid' },
      h('label', { class: 'field full' },
        h('span', { class: 'label', text: 'فایل PDF یا تصویر قرارداد (حداکثر ۱۰ مگابایت)' }),
        fileIn),
      h('div', { class: 'full' }, errEl),
      h('div', { class: 'form-actions full' }, uploadBtn)));
}

function leaseTone(status) {
  if (status === 'legal') return 'bad';
  if (status === 'active' || status === 'renewed') return 'ok';
  return 'neutral';
}

function monthPill(payment, onClick) {
  const { month, year } = splitMonthLabel(payment.jalali_month_label);
  return h('button', {
    class: `month ${statusTone(payment.status)}`,
    type: 'button',
    title: `${payment.jalali_month_label} — ${payment.status}`,
    onClick,
  }, h('span', { class: 'm', text: month }), h('span', { class: 'y num', text: year }));
}

function buildFollowUpSection(unit, lease, notes = [], reload) {
  const dateIn = h('input', {
    class: 'input ltr-input', type: 'text', placeholder: '1405/09/15', 'aria-label': 'تاریخ پیگیری',
  });
  const catSel = h('select', { class: 'select', 'aria-label': 'دسته‌بندی پیگیری' },
    NOTE_CATEGORIES.map((c) => h('option', { value: c, text: c })));
  const contentIn = h('textarea', {
    class: 'textarea', placeholder: 'شرح تماس، پیام یا بازدید…', 'aria-label': 'متن پیگیری',
  });
  const errEl = h('div', { class: 'error-text', role: 'alert' });
  const addBtn = h('button', { class: 'btn primary small', type: 'submit' }, 'ثبت گزارش');

  const form = h('form', {
    class: 'form-grid',
    onSubmit: async (event) => {
      event.preventDefault();
      errEl.textContent = '';
      const dateVal = normalizeDigits(dateIn.value.trim());
      if (!isValidJalaliDate(dateVal)) {
        errEl.textContent = 'تاریخ شمسی معتبر نیست (مثال: 1405/09/15)';
        return;
      }
      const contentVal = contentIn.value.trim();
      if (!contentVal) {
        errEl.textContent = 'متن گزارش پیگیری الزامی است';
        return;
      }
      addBtn.disabled = true;
      try {
        await api.createUnitNote(unit.id, {
          lease_id: lease ? lease.id : null,
          note_date_jalali: dateVal,
          category: catSel.value,
          content: contentVal,
        });
        toast('گزارش پیگیری ثبت شد', 'ok');
        await reload();
      } catch (err) {
        errEl.textContent = err.message || 'ثبت گزارش ممکن نشد';
        addBtn.disabled = false;
      }
    },
  },
  h('div', { class: 'field' }, h('label', { text: 'تاریخ (شمسی)' }), dateIn),
  h('div', { class: 'field' }, h('label', { text: 'نوع پیگیری' }), catSel),
  h('div', { class: 'field full' }, h('label', { text: 'شرح پیگیری' }), contentIn),
  h('div', { class: 'full' }, errEl),
  h('div', { class: 'form-actions full' }, addBtn));

  return h('section', { class: 'card stack' },
    h('div', { class: 'card-head' }, h('h3', { text: 'گزارش پیگیری و تماس' })),
    notes.length === 0
      ? h('p', { class: 'muted', text: 'گزارش پیگیری ثبت نشده است.' })
      : h('div', { class: 'list' }, notes.map((n) => h('div', { class: 'list-item' },
        h('div', { class: 'row' },
          h('div', { class: 'row' },
            h('span', { class: `pill cat-pill ${noteCategoryTone(n.category)}`, text: n.category }),
            h('span', { class: 'muted num', text: n.note_date_jalali })),
          h('button', {
            class: 'btn danger small', type: 'button',
            onClick: async () => {
              try {
                await api.deleteUnitNote(unit.id, n.id);
                toast('گزارش حذف شد', 'ok');
                await reload();
              } catch (err) {
                toast(err.message || 'حذف ممکن نشد', 'bad');
              }
            },
          }, 'حذف')),
        h('div', { text: n.content })))),
    h('details', { class: 'card flat' },
      h('summary', { class: 'btn small', text: 'ثبت گزارش پیگیری جدید' }),
      h('div', { style: { 'margin-top': '12px' } }, form)));
}

function openMunicipalFeeModal(unitId, fee, reload) {
  const isEdit = Boolean(fee);
  const typeIn = h('input', { class: 'input', type: 'text', value: fee?.fee_type || 'عوارض صنفی شهرداری' });
  const yearIn = h('input', { class: 'input ltr-input', type: 'text', value: fee?.jalali_year || '1405' });
  const amountIn = h('input', { class: 'input num', type: 'text', inputmode: 'numeric', value: fee?.amount_toman ?? '' });
  const statusSel = h('select', { class: 'select', value: fee?.status || 'در انتظار پرداخت' },
    ['در انتظار پرداخت', 'پرداخت‌شده', 'ثبت‌شده (از فیش عوارض)'].map((s) => h('option', { value: s, text: s })));
  const paidDateIn = h('input', {
    class: 'input ltr-input', type: 'text', placeholder: '1405/09/15', value: fee?.paid_date_jalali || '',
  });
  const notesIn = h('textarea', { class: 'textarea', value: fee?.notes || '' });
  const errEl = h('div', { class: 'error-text', role: 'alert' });
  const saveBtn = h('button', { class: 'btn primary small', type: 'submit' }, 'ذخیره');

  const form = h('form', {
    class: 'form-grid',
    onSubmit: async (event) => {
      event.preventDefault();
      errEl.textContent = '';
      const amt = parseAmount(amountIn.value);
      if (amt === null || Number.isNaN(amt)) {
        errEl.textContent = 'مبلغ به تومان باید عدد صحیح باشد';
        return;
      }
      const paidDate = normalizeDigits(paidDateIn.value.trim());
      if (paidDate && !isValidJalaliDate(paidDate)) {
        errEl.textContent = 'تاریخ پرداخت باید به شکل 1405/09/15 باشد';
        return;
      }
      const payload = {
        fee_type: typeIn.value.trim(),
        jalali_year: yearIn.value.trim(),
        amount_toman: amt,
        status: statusSel.value,
        paid_date_jalali: paidDate || null,
        notes: notesIn.value.trim() || null,
      };
      if (!payload.fee_type || !payload.jalali_year) {
        errEl.textContent = 'نوع عوارض و سال الزامی است';
        return;
      }
      saveBtn.disabled = true;
      try {
        if (isEdit) await api.patchMunicipalFee(unitId, fee.id, payload);
        else await api.createMunicipalFee(unitId, payload);
        toast('عوارض ذخیره شد', 'ok');
        modal.close();
        await reload();
      } catch (err) {
        errEl.textContent = err.message || 'ذخیره ممکن نشد';
        saveBtn.disabled = false;
      }
    },
  },
  h('div', { class: 'field' }, h('label', { text: 'نوع عوارض' }), typeIn),
  h('div', { class: 'field' }, h('label', { text: 'سال / دوره' }), yearIn),
  h('div', { class: 'field' }, h('label', { text: 'مبلغ (تومان)' }), amountIn),
  h('div', { class: 'field' }, h('label', { text: 'وضعیت' }), statusSel),
  h('div', { class: 'field full' }, h('label', { text: 'تاریخ پرداخت (اختیاری)' }), paidDateIn),
  h('div', { class: 'field full' }, h('label', { text: 'توضیحات' }), notesIn),
  h('div', { class: 'full' }, errEl),
  h('div', { class: 'form-actions full' }, saveBtn));

  const modal = openModal({ title: isEdit ? 'ویرایش عوارض' : 'افزودن عوارض صنفی', content: form });
}

function buildMunicipalFeesSection(unit, fees = [], reload) {
  return h('section', { class: 'card' },
    h('div', { class: 'card-head' },
      h('h3', { text: 'عوارض صنفی و شهرداری' }),
      h('button', {
        class: 'btn small', type: 'button',
        onClick: () => openMunicipalFeeModal(unit.id, null, reload),
      }, '+ افزودن فیش')),
    fees.length === 0
      ? h('p', { class: 'muted', text: 'موردی ثبت نشده است.' })
      : h('div', { class: 'list' }, fees.map((fee) => h('div', { class: 'list-item' },
        h('div', { class: 'row' },
          h('strong', { text: fee.fee_type }),
          h('span', { class: `pill ${fee.status === 'پرداخت‌شده' ? 'ok' : 'neutral'}`, text: fee.status })),
        h('div', { class: 'muted num', text: `${fee.jalali_year} · ${toman(fee.amount_toman)} تومان` }),
        fee.notes ? h('div', { class: 'faint', text: fee.notes }) : null,
        h('div', { class: 'row' },
          fee.status === 'پرداخت‌شده'
            ? null
            : h('button', {
              class: 'btn ok small', type: 'button',
              onClick: async () => {
                try {
                  await api.patchMunicipalFee(unit.id, fee.id, { status: 'پرداخت‌شده' });
                  toast('عوارض پرداخت شد', 'ok');
                  await reload();
                } catch (err) {
                  toast(err.message || 'خطا در به‌روزرسانی', 'bad');
                }
              },
            }, 'پرداخت شد'),
          h('button', {
            class: 'btn small', type: 'button',
            onClick: () => openMunicipalFeeModal(unit.id, fee, reload),
          }, 'ویرایش'),
          h('button', {
            class: 'btn danger small', type: 'button',
            onClick: async () => {
              try {
                await api.deleteMunicipalFee(unit.id, fee.id);
                toast('فیش عوارض حذف شد', 'ok');
                await reload();
              } catch (err) {
                toast(err.message || 'حذف ممکن نشد', 'bad');
              }
            },
          }, 'حذف'))))));
}

function buildLeaseHistorySection(history) {
  const body = h('div', { class: 'list' }, history.map((l) => h('div', { class: 'list-item' },
    h('div', { class: 'row' },
      h('strong', { text: l.tenant_name }),
      h('span', { class: 'pill neutral', text: LEASE_STATUS_LABELS[l.status] || l.status })),
    h('div', { class: 'muted num', text: `${l.start_date_jalali} تا ${l.end_date_jalali}` }),
    h('div', { class: 'num', text: `رهن: ${toman(l.deposit_toman)} · اجاره: ${toman(l.monthly_rent_toman)} تومان` }),
    h('div', { class: Number(l.total_arrears_toman) > 0 ? 'num error-text' : 'faint num', text: Number(l.total_arrears_toman) > 0 ? `بدهی باقی‌مانده: ${toman(l.total_arrears_toman)} تومان` : 'بدون بدهی' }),
    l.contract_file_path
      ? h('div', { class: 'row' }, h('button', {
        class: 'btn small', type: 'button',
        onClick: () => openTrackedPreview(l.contract_file_path, `سند قرارداد ${l.start_date_jalali}`),
      }, 'مشاهده سند قرارداد'))
      : null)));

  return h('details', { class: 'card', id: 'lease-history-card' },
    h('summary', { class: 'card-head' },
      h('h3', { text: 'تاریخچه قراردادها' }),
      h('span', { class: 'pill neutral num', text: faInt(history.length) })),
    history.length === 0
      ? h('p', { class: 'muted', text: 'قرارداد قبلی (تمدید یا تخلیه‌شده) برای این واحد ثبت نشده است.' })
      : body);
}

function buildContent(data, reload) {
  const {
    unit,
    active_lease: latestLease,
    tenant: latestTenant,
    rent_payments: latestPayments,
    municipal_fees: fees,
    legal_cases: cases,
    follow_up_notes: followUpNotes = [],
    lease_history: leaseHistory = [],
  } = data;
  // The API falls back to the latest closed lease when none is active; only live leases are "current".
  const isLive = Boolean(latestLease) && ['active', 'legal'].includes(latestLease.status);
  const lease = isLive ? latestLease : null;
  const tenant = isLive ? latestTenant : null;
  const payments = isLive ? latestPayments : [];
  const sections = [];

  const openRenewal = (prefill = null) => openRenewalWizard({
    unit, lease, tenant, payments, prefill, onRenewed: () => { reload(); },
  });

  sections.push(h('div', { class: 'drawer-actions' },
    h('button', {
      class: 'btn small', type: 'button',
      onClick: () => {
        const w = buildCalculatorWidget({
          area_sqm: unit.area_sqm,
          estimated_price_per_sqm: unit.estimated_price_per_sqm,
          deposit_toman: lease?.deposit_toman || 0,
          monthly_rent_toman: lease?.monthly_rent_toman || 0,
        });
        const calcModal = openModal({
          title: `ماشین‌حساب تمدید — ${unit.complex_name} · واحد ${unit.unit_number}`,
          size: 'wide',
          content: [
            w.el,
            lease
              ? h('div', { class: 'form-actions' }, h('button', {
                class: 'btn primary', type: 'button', id: 'renew-from-drawer-calculator-btn',
                onClick: () => { const prefill = w.getProposed(); calcModal.close(); openRenewal(prefill); },
              }, 'تمدید با این شرایط'))
              : null,
          ],
        });
      },
    }, 'ماشین‌حساب تمدید'),
    lease
      ? h('button', {
        class: 'btn primary small', type: 'button', id: 'renew-lease-btn',
        onClick: () => openRenewal(),
      }, 'تمدید قرارداد')
      : h('button', {
        class: 'btn primary small', type: 'button', id: 'create-lease-btn',
        onClick: () => openCreateLeaseModal({ unit, onCreated: () => { reload(); } }),
      }, '+ قرارداد جدید'),
    h('button', {
      class: 'btn primary small', type: 'button', id: 'print-statement-btn',
      onClick: () => printAccountStatement(data),
    }, 'چاپ صورت‌حساب'),
    h('button', {
      class: 'btn danger small', type: 'button', id: 'delete-unit-btn',
      onClick: () => openDeleteUnitConfirm(unit),
    }, 'حذف واحد')));

  sections.push(editCard({
    title: 'مشخصات واحد',
    fields: UNIT_FIELDS,
    data: unit,
    onSave: async (patch) => { await api.patchUnit(unit.id, patch); invalidateData(); await reload(); },
  }));

  sections.push(editCard({
    title: 'انشعابات',
    fields: UTILITY_FIELDS,
    data: unit,
    onSave: async (patch) => { await api.patchUnit(unit.id, patch); invalidateData(); await reload(); },
  }));

  if (tenant) {
    sections.push(editCard({
      title: 'مشخصات مستاجر',
      fields: TENANT_FIELDS,
      data: tenant,
      onSave: async (patch) => { await api.patchTenant(tenant.id, patch); invalidateData(); await reload(); },
    }));
  }

  if (lease) {
    sections.push(editCard({
      title: 'قرارداد فعال',
      fields: LEASE_FIELDS,
      data: lease,
      extra: [
        ['مدت قرارداد', h('span', { class: 'num', text: `${lease.start_date_jalali} تا ${lease.end_date_jalali}` })],
        ['روز سررسید اجاره', h('span', { class: 'num', text: String(lease.due_day) })],
      ],
      badge: h('span', { class: `pill ${leaseTone(lease.status)}`, text: LEASE_STATUS_LABELS[lease.status] || lease.status }),
      onSave: async (patch) => {
        if (patch.contract_type === '') patch.contract_type = null;
        await api.patchLease(lease.id, patch);
        invalidateData();
        await reload();
      },
    }));

    sections.push(buildContractVaultSection(lease, reload));

    const arrears = Number(lease.prior_debt_toman || 0)
      + payments.reduce((sum, p) => sum + Number(p.shortfall_toman || 0), 0);
    sections.push(h('section', { class: 'card' },
      h('div', { class: 'card-head' }, h('h3', { text: 'پرداخت‌های ۱۲ ماهه' }),
        h('span', { class: `pill ${arrears > 0 ? 'bad' : 'ok'}`, text: arrears > 0 ? `بدهی: ${toman(arrears)} تومان` : 'بدون بدهی' })),
      h('div', { class: 'months' }, payments.map((p) => monthPill(p, () => openPaymentEditor(p, {
        title: `${unit.complex_name} · واحد ${unit.unit_number} — ${p.jalali_month_label}`,
        onSaved: () => reload(),
      }))))));
  } else {
    sections.push(h('section', { class: 'card' }, h('p', { class: 'muted', text: 'برای این واحد قرارداد فعالی ثبت نشده است.' })));
  }

  sections.push(buildLeaseHistorySection(leaseHistory));
  sections.push(buildFollowUpSection(unit, lease, followUpNotes, reload));
  sections.push(buildMunicipalFeesSection(unit, fees, reload));

  sections.push(h('section', { class: 'card' },
    h('div', { class: 'card-head' },
      h('h3', { text: 'پرونده‌های حقوقی' }),
      lease
        ? h('button', {
          class: 'btn small', type: 'button',
          onClick: async () => {
            try {
              const units = state.units || await api.units();
              state.units = units;
              openCreateLegalCaseModal({ units, defaultLeaseId: lease.id, onCreated: () => reload() });
            } catch (err) {
              toast(err.message || 'باز کردن فرم پرونده ممکن نشد', 'bad');
            }
          },
        }, '+ ثبت پرونده')
        : null),
    cases.length === 0
      ? h('p', { class: 'muted', text: 'پرونده حقوقی ثبت نشده است.' })
      : h('div', { class: 'list' }, cases.map((c) => h('div', { class: 'list-item' },
        h('div', { class: 'row' }, h('strong', { text: c.case_type }), h('span', { class: 'pill bad', text: c.status })),
        h('div', { class: 'muted', text: [c.court_name, c.branch_number].filter(Boolean).join(' · ') || 'دادگاه ثبت نشده' }),
        h('div', { class: 'num', text: `مبلغ خواسته: ${toman(c.claimed_amount_toman)} تومان` }),
        c.lawsuit_tracking_code ? h('div', { class: 'faint' }, 'کد رهگیری: ', h('span', { class: 'ltr', text: c.lawsuit_tracking_code })) : null,
        c.notes ? h('div', { class: 'faint', text: c.notes }) : null,
        c.document_file_path
          ? h('button', { class: 'btn small', type: 'button', onClick: () => openFilePreview(c.document_file_path, 'سند پرونده') }, 'مشاهده سند')
          : null)))));

  return sections;
}

async function load(unitId) {
  const { drawerEl, bodyEl, titleEl } = active;
  const scrollTop = drawerEl.scrollTop;
  const data = await api.unit(unitId);
  if (!active || active.unitId !== unitId) return;
  const { unit, active_lease: lease } = data;
  titleEl.textContent = `${unit.complex_name} · واحد ${unit.unit_number}`;
  mount(bodyEl, buildContent(data, () => load(unitId)));
  drawerEl.scrollTop = scrollTop;
  return lease;
}

export function closeDrawer() {
  if (active) active.close();
}

export async function openUnit(unitId) {
  if (active) {
    active.unitId = unitId;
    try { await load(unitId); } catch (err) { toast(err.message, 'bad'); }
    return;
  }

  const previouslyFocused = document.activeElement;
  const titleEl = h('h2', { text: 'در حال بارگذاری…' });
  const closeBtn = h('button', { class: 'btn ghost small', type: 'button', 'aria-label': 'بستن', onClick: () => close() }, '✕');
  const bodyEl = h('div', { class: 'drawer-body' }, h('div', { class: 'loading', text: 'در حال بارگذاری…' }));
  const drawerEl = h('aside', { class: 'drawer', role: 'dialog', 'aria-modal': 'true', 'aria-label': 'جزئیات واحد' },
    h('div', { class: 'drawer-head' }, titleEl, closeBtn), bodyEl);
  const backdrop = h('div', {
    class: 'backdrop side',
    onMousedown: (event) => { if (event.target === backdrop) close(); },
  }, drawerEl);

  document.body.appendChild(backdrop);
  const unregister = registerOverlay(() => close());
  const release = trapFocus(drawerEl);

  function close() {
    if (active && active.previews) {
      for (const p of [...active.previews]) p.close();
      active.previews.clear();
    }
    release();
    unregister();
    backdrop.remove();
    active = null;
    if (previouslyFocused && previouslyFocused.focus) previouslyFocused.focus();
  }

  active = { close, unitId, drawerEl, bodyEl, titleEl, previews: new Set() };
  closeBtn.focus();
  try {
    await load(unitId);
  } catch (err) {
    if (err.status !== 401) toast(err.message || 'بارگذاری واحد ممکن نشد', 'bad');
    close();
  }
}
