// Create Legal Case modal: creates a new legal case via POST /api/legal.

import { api } from './api.js';
import { h } from './dom.js';
import { isValidJalaliDate, normalizeDigits, parseAmount } from './format.js';
import { openModal, toast } from './overlay.js';
import { invalidateData } from './state.js';

const CASE_TYPES = [
  'تخلیه فوری (ماده ۲ قانون ۱۳۷۶)',
  'مطالبه اجور معوقه و خسارت تاخیر',
  'تخلیه و مطالبه اجور معوقه',
  'تامین خواسته / توقیف حساب',
  'سایر دعاوی ملکی',
];

const INITIAL_STATUSES = [
  { value: 'awaiting_branch', label: 'در انتظار ارجاع به شعبه' },
  { value: 'notice_sent', label: 'اظهارنامه ارسال شده' },
  { value: 'in_court', label: 'در جریان دادگاه' },
  { value: 'verdict_issued', label: 'رأی صادر شده' },
  { value: 'execution', label: 'اجرای احکام' },
];

export function openCreateLegalCaseModal({ units = [], defaultLeaseId = null, onCreated } = {}) {
  const leasedUnits = units.filter((u) => u.active_lease_id);

  const leaseSelect = h('select', { class: 'select', required: true, 'aria-label': 'انتخاب واحد و قرارداد' },
    leasedUnits.length === 0
      ? h('option', { value: '', text: 'واحدی با قرارداد فعال یافت نشد' })
      : leasedUnits.map((u) => h('option', {
        value: String(u.active_lease_id),
        text: `${u.complex_name} · واحد ${u.unit_number} (${u.tenant_name || 'بدون مستاجر'})`,
      })));

  if (defaultLeaseId) leaseSelect.value = String(defaultLeaseId);

  const typeSelect = h('select', { class: 'select', 'aria-label': 'نوع پرونده' },
    CASE_TYPES.map((t) => h('option', { value: t, text: t })));
  const statusSelect = h('select', { class: 'select', 'aria-label': 'وضعیت پرونده' },
    INITIAL_STATUSES.map((s) => h('option', { value: s.value, text: s.label })));

  const noticeNumIn = h('input', { class: 'input ltr-input', type: 'text', placeholder: 'شماره اظهارنامه', 'aria-label': 'شماره اظهارنامه' });
  const noticeDateIn = h('input', { class: 'input ltr-input', type: 'text', placeholder: '1405/09/01', 'aria-label': 'تاریخ ارسال اظهارنامه' });
  const servedDateIn = h('input', { class: 'input ltr-input', type: 'text', placeholder: '1405/09/05', 'aria-label': 'تاریخ ابلاغ اظهارنامه' });
  const trackingIn = h('input', { class: 'input ltr-input', type: 'text', placeholder: 'کد رهگیری ثنا', 'aria-label': 'کد رهگیری دادخواست' });
  const courtIn = h('input', { class: 'input', type: 'text', placeholder: 'دادگاه صلح / مجتمع قضایی', 'aria-label': 'نام دادگاه' });
  const branchIn = h('input', { class: 'input', type: 'text', placeholder: 'مثلاً شعبه ۱۲', 'aria-label': 'شماره شعبه' });
  const caseNumIn = h('input', { class: 'input ltr-input', type: 'text', placeholder: 'شماره پرونده', 'aria-label': 'شماره پرونده' });
  const claimedIn = h('input', { class: 'input num', type: 'text', inputmode: 'numeric', placeholder: '0', 'aria-label': 'مبلغ خواسته (تومان)' });
  const damagesIn = h('input', { class: 'input num', type: 'text', inputmode: 'numeric', placeholder: 'اختیاری', 'aria-label': 'ودیعه خسارت احتمالی (تومان)' });
  const notesIn = h('textarea', { class: 'textarea', placeholder: 'توضیحات تکمیلی پرونده…', 'aria-label': 'یادداشت' });

  const errorEl = h('div', { class: 'error-text', role: 'alert' });
  const saveBtn = h('button', { class: 'btn primary', type: 'submit', disabled: leasedUnits.length === 0 }, 'ثبت پرونده قضایی');

  const form = h('form', {
    class: 'form-grid',
    onSubmit: async (event) => {
      event.preventDefault();
      errorEl.textContent = '';

      const leaseId = Number(leaseSelect.value);
      if (!leaseId) { errorEl.textContent = 'انتخاب قرارداد الزامی است'; return; }

      const noticeDate = normalizeDigits(noticeDateIn.value.trim());
      if (noticeDate && !isValidJalaliDate(noticeDate)) {
        errorEl.textContent = 'تاریخ ارسال اظهارنامه معتبر نیست (مثال: 1405/09/01)';
        return;
      }
      const servedDate = normalizeDigits(servedDateIn.value.trim());
      if (servedDate && !isValidJalaliDate(servedDate)) {
        errorEl.textContent = 'تاریخ ابلاغ اظهارنامه معتبر نیست (مثال: 1405/09/05)';
        return;
      }

      const claimed = parseAmount(claimedIn.value);
      if (Number.isNaN(claimed) || (claimed !== null && claimed < 0)) {
        errorEl.textContent = 'مبلغ خواسته نامعتبر است';
        return;
      }
      const damages = parseAmount(damagesIn.value);
      if (Number.isNaN(damages) || (damages !== null && damages < 0)) {
        errorEl.textContent = 'مبلغ خسارت احتمالی نامعتبر است';
        return;
      }

      const payload = {
        lease_id: leaseId,
        case_type: typeSelect.value,
        status: statusSelect.value,
        notice_number: noticeNumIn.value.trim() || null,
        notice_date_jalali: noticeDate || null,
        notice_served_date_jalali: servedDate || null,
        lawsuit_tracking_code: trackingIn.value.trim() || null,
        court_name: courtIn.value.trim() || null,
        branch_number: branchIn.value.trim() || null,
        case_number: caseNumIn.value.trim() || null,
        claimed_amount_toman: claimed ?? 0,
        probable_damages_deposit_toman: damages,
        notes: notesIn.value.trim() || null,
      };

      saveBtn.disabled = true;
      try {
        const created = await api.createLegalCase(payload);
        toast('پرونده قضایی جدید ثبت شد', 'ok');
        modal.close();
        invalidateData();
        if (onCreated) onCreated(created);
      } catch (err) {
        errorEl.textContent = err.message || 'ثبت پرونده قضایی ممکن نشد';
        saveBtn.disabled = false;
      }
    },
  },
  h('label', { class: 'field full' }, h('span', { class: 'label', text: 'واحد و قرارداد *' }), leaseSelect),
  h('label', { class: 'field' }, h('span', { class: 'label', text: 'نوع پرونده *' }), typeSelect),
  h('label', { class: 'field' }, h('span', { class: 'label', text: 'وضعیت فعلی' }), statusSelect),
  h('label', { class: 'field' }, h('span', { class: 'label', text: 'مبلغ خواسته (تومان)' }), claimedIn),
  h('label', { class: 'field' }, h('span', { class: 'label', text: 'ودیعه خسارت احتمالی (تومان)' }), damagesIn),
  h('label', { class: 'field' }, h('span', { class: 'label', text: 'شماره اظهارنامه' }), noticeNumIn),
  h('label', { class: 'field' }, h('span', { class: 'label', text: 'تاریخ ارسال اظهارنامه' }), noticeDateIn),
  h('label', { class: 'field' }, h('span', { class: 'label', text: 'تاریخ ابلاغ (مبنای ماده ۵۲۲)' }), servedDateIn),
  h('label', { class: 'field' }, h('span', { class: 'label', text: 'کد رهگیری دادخواست' }), trackingIn),
  h('label', { class: 'field' }, h('span', { class: 'label', text: 'نام دادگاه' }), courtIn),
  h('label', { class: 'field' }, h('span', { class: 'label', text: 'شعبه' }), branchIn),
  h('label', { class: 'field' }, h('span', { class: 'label', text: 'شماره پرونده' }), caseNumIn),
  h('label', { class: 'field full' }, h('span', { class: 'label', text: 'یادداشت' }), notesIn),
  h('div', { class: 'full' }, errorEl),
  h('div', { class: 'form-actions full' },
    saveBtn,
    h('button', { class: 'btn ghost', type: 'button', onClick: () => modal.close() }, 'انصراف')));

  const modal = openModal({
    title: 'ثبت پرونده قضایی جدید',
    size: 'wide',
    content: form,
  });
  return modal;
}
