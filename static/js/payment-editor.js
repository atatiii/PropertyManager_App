// Payment editor modal: status, paid amount (live shortfall preview), paid date, notes, receipt.

import { api } from './api.js';
import { h } from './dom.js';
import {
  STATUS, STATUS_OPTIONS, canonicalStatus, computeShortfall, isValidJalaliDate,
  normalizeDigits, parseAmount, toman,
} from './format.js';
import { openModal, toast } from './overlay.js';
import { openFilePreview } from './receipt.js';
import { invalidateData } from './state.js';

const ALLOWED_EXT = ['.pdf', '.jpg', '.jpeg', '.png', '.webp'];
const MAX_BYTES = 10 * 1024 * 1024;

export function openPaymentEditor(payment, { title, onSaved } = {}) {
  const paymentId = payment.payment_id ?? payment.id;
  const expected = Number(payment.expected_amount_toman) || 0;
  const originalStatus = canonicalStatus(payment.status);
  const originalPaid = Number(payment.paid_amount_toman) || 0;
  const originalDate = payment.paid_date_jalali || '';
  const originalNotes = payment.notes || '';
  let receiptPath = payment.receipt_file_path || null;

  const statusSelect = h('select', { class: 'select', value: originalStatus },
    STATUS_OPTIONS.map((s) => h('option', { value: s, text: s })));
  const amountInput = h('input', {
    class: 'input num', type: 'text', inputmode: 'numeric', autocomplete: 'off',
    value: originalPaid ? String(originalPaid) : '', placeholder: '0',
  });
  const amountField = h('div', { class: 'field' }, h('label', { text: 'مبلغ پرداخت‌شده (تومان)' }), amountInput);
  const dateInput = h('input', {
    class: 'input ltr-input', type: 'text', inputmode: 'numeric', autocomplete: 'off',
    value: originalDate, placeholder: '1405/09/15',
  });
  const notesInput = h('textarea', { class: 'textarea', value: originalNotes, placeholder: 'یادداشت (اختیاری)' });
  const shortfallValue = h('strong', { class: 'num' });
  const errorEl = h('div', { class: 'error-text', role: 'alert' });
  const receiptHost = h('div', { class: 'row' });
  const fileInput = h('input', { class: 'input', type: 'file', accept: ALLOWED_EXT.join(',') });
  const saveBtn = h('button', { class: 'btn primary', type: 'submit' }, 'ذخیره');

  function currentAmount() {
    const n = parseAmount(amountInput.value);
    return Number.isNaN(n) || n === null ? 0 : n;
  }

  function refreshPreview() {
    const status = statusSelect.value;
    amountField.hidden = !(status === STATUS.PARTIAL || status === STATUS.PAID);
    shortfallValue.textContent = `${toman(computeShortfall(status, expected, currentAmount()))} تومان`;
  }

  function renderReceipt() {
    receiptHost.replaceChildren(
      receiptPath
        ? h('button', { class: 'btn small', type: 'button', onClick: () => openFilePreview(receiptPath, 'رسید پرداخت') }, 'مشاهده رسید')
        : h('span', { class: 'badge-missing', text: 'رسیدی ثبت نشده' }),
    );
  }

  statusSelect.addEventListener('change', () => {
    const status = statusSelect.value;
    if (status === STATUS.PAID) amountInput.value = String(expected);
    else if (status === STATUS.UNPAID || status === STATUS.PENDING || status === STATUS.AWAIT) amountInput.value = '';
    refreshPreview();
  });
  amountInput.addEventListener('input', refreshPreview);

  async function uploadReceipt() {
    const file = fileInput.files && fileInput.files[0];
    if (!file) { errorEl.textContent = 'ابتدا یک فایل انتخاب کنید'; return; }
    const lower = file.name.toLowerCase();
    if (!ALLOWED_EXT.some((ext) => lower.endsWith(ext))) { errorEl.textContent = 'فقط PDF، JPG، PNG و WEBP مجاز است'; return; }
    if (file.size > MAX_BYTES) { errorEl.textContent = 'حداکثر حجم فایل ۱۰ مگابایت است'; return; }
    errorEl.textContent = '';
    try {
      const result = await api.uploadReceipt(paymentId, file);
      receiptPath = result.receipt_file_path;
      renderReceipt();
      fileInput.value = '';
      invalidateData();
      toast('رسید ذخیره شد', 'ok');
    } catch (err) {
      errorEl.textContent = err.message;
    }
  }

  async function save(event) {
    event.preventDefault();
    errorEl.textContent = '';
    const status = statusSelect.value;
    const patch = {};

    if (status !== originalStatus) patch.status = status;

    const amount = parseAmount(amountInput.value);
    if (Number.isNaN(amount)) { errorEl.textContent = 'مبلغ نامعتبر است'; return; }
    if (status === STATUS.PARTIAL) {
      if (amount === null) { errorEl.textContent = 'مبلغ پرداخت‌شده را وارد کنید'; return; }
      if (amount !== originalPaid || status !== originalStatus) patch.paid_amount_toman = amount;
    } else if (status === STATUS.PAID && amount !== null && (amount !== originalPaid || status !== originalStatus)) {
      patch.paid_amount_toman = amount;
    }

    const dateText = normalizeDigits(dateInput.value.trim());
    if (dateText && !isValidJalaliDate(dateText)) { errorEl.textContent = 'تاریخ را به شکل 1405/09/15 وارد کنید'; return; }
    if (dateText !== originalDate) patch.paid_date_jalali = dateText || null;

    const notesText = notesInput.value.trim();
    if (notesText !== originalNotes) patch.notes = notesText || null;

    if (Object.keys(patch).length === 0) { toast('تغییری برای ذخیره وجود ندارد'); modal.close(); return; }

    saveBtn.disabled = true;
    try {
      const updated = await api.patchPayment(paymentId, patch);
      toast('پرداخت ثبت شد', 'ok');
      modal.close();
      invalidateData();
      if (onSaved) onSaved(updated);
    } catch (err) {
      errorEl.textContent = err.message;
      saveBtn.disabled = false;
    }
  }

  renderReceipt();
  const form = h('form', { class: 'stack', onSubmit: save },
    h('div', { class: 'row' },
      h('span', { class: 'muted', text: 'مبلغ اجاره' }),
      h('strong', { class: 'num', text: `${toman(expected)} تومان` })),
    h('div', { class: 'field' }, h('label', { text: 'وضعیت' }), statusSelect),
    amountField,
    h('div', { class: 'shortfall' }, h('span', { text: 'کسری محاسبه‌شده' }), shortfallValue),
    h('div', { class: 'field' }, h('label', { text: 'تاریخ پرداخت (شمسی)' }), dateInput),
    h('div', { class: 'field' }, h('label', { text: 'یادداشت' }), notesInput),
    h('div', { class: 'field' },
      h('span', { class: 'label', text: 'رسید پرداخت' }),
      receiptHost,
      h('div', { class: 'row' }, fileInput,
        h('button', { class: 'btn small', type: 'button', onClick: uploadReceipt }, 'آپلود رسید'))),
    errorEl,
    h('div', { class: 'form-actions' }, saveBtn,
      h('button', { class: 'btn ghost', type: 'button', onClick: () => modal.close() }, 'انصراف')),
  );

  const modal = openModal({
    title: title || `ویرایش پرداخت — ${payment.jalali_month_label || ''}`,
    content: form,
  });
  refreshPreview();
  return modal;
}
