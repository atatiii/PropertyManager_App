// Add Unit modal: creates a new commercial/office unit via POST /api/units.

import { ApiError, api } from './api.js';
import { h } from './dom.js';
import { parseAmount, parseDecimal } from './format.js';
import { openModal, toast } from './overlay.js';
import { invalidateData } from './state.js';

export function openAddUnitModal({ complexes = [], onCreated } = {}) {
  const complexIn = h('input', {
    class: 'input', type: 'text', required: true, autocomplete: 'off',
    placeholder: complexes[0] || 'نام مجتمع', 'aria-label': 'نام مجتمع',
  });
  const unitNumIn = h('input', {
    class: 'input', type: 'text', required: true, autocomplete: 'off',
    placeholder: 'مثلاً 204', 'aria-label': 'شماره واحد',
  });
  const floorIn = h('input', { class: 'input', type: 'text', placeholder: 'مثلاً دوم', 'aria-label': 'طبقه' });
  const typeIn = h('input', { class: 'input', type: 'text', placeholder: 'تجاری / اداری', 'aria-label': 'کاربری' });
  const areaIn = h('input', { class: 'input num', type: 'text', inputmode: 'decimal', placeholder: '65.5', 'aria-label': 'متراژ' });
  const yearIn = h('input', { class: 'input num', type: 'text', inputmode: 'numeric', placeholder: '1398', 'aria-label': 'سال ساخت' });
  const priceIn = h('input', { class: 'input num', type: 'text', inputmode: 'numeric', placeholder: '0', 'aria-label': 'قیمت تخمینی هر متر' });
  const postalIn = h('input', { class: 'input ltr-input', type: 'text', placeholder: '1234567890', 'aria-label': 'کد پستی' });
  const elecIn = h('input', { class: 'input ltr-input', type: 'text', 'aria-label': 'شناسه برق' });
  const waterIn = h('input', { class: 'input ltr-input', type: 'text', 'aria-label': 'شناسه آب' });
  const gasIn = h('input', { class: 'input ltr-input', type: 'text', 'aria-label': 'شناسه گاز' });
  const phoneIn = h('input', { class: 'input ltr-input', type: 'text', 'aria-label': 'خط تلفن' });
  const parkingIn = h('input', { type: 'checkbox' });
  const notesIn = h('textarea', { class: 'textarea', placeholder: 'یادداشت اختیاری…', 'aria-label': 'یادداشت' });

  const errorEl = h('div', { class: 'error-text', role: 'alert' });
  const saveBtn = h('button', { class: 'btn primary', type: 'submit' }, 'ثبت واحد');

  const form = h('form', {
    class: 'form-grid',
    onSubmit: async (event) => {
      event.preventDefault();
      errorEl.textContent = '';

      const complexName = complexIn.value.trim();
      const unitNumber = unitNumIn.value.trim();
      if (!complexName) { errorEl.textContent = 'نام مجتمع الزامی است'; return; }
      if (!unitNumber) { errorEl.textContent = 'شماره واحد الزامی است'; return; }

      const area = parseDecimal(areaIn.value);
      if (Number.isNaN(area) || (area !== null && area < 0)) {
        errorEl.textContent = 'متراژ باید عدد نامنفی باشد';
        return;
      }
      const buildYear = parseAmount(yearIn.value);
      if (Number.isNaN(buildYear) || (buildYear !== null && (buildYear < 1300 || buildYear > 1500))) {
        errorEl.textContent = 'سال ساخت باید بین ۱۳۰۰ تا ۱۵۰۰ باشد';
        return;
      }
      const pricePerSqm = parseAmount(priceIn.value);
      if (Number.isNaN(pricePerSqm) || (pricePerSqm !== null && pricePerSqm < 0)) {
        errorEl.textContent = 'قیمت تخمینی هر متر نامعتبر است';
        return;
      }

      const payload = {
        complex_name: complexName,
        unit_number: unitNumber,
        floor: floorIn.value.trim() || null,
        unit_type: typeIn.value.trim() || null,
        area_sqm: area,
        build_year: buildYear,
        has_parking: parkingIn.checked,
        postal_code: postalIn.value.trim() || null,
        electricity_id: elecIn.value.trim() || null,
        water_id: waterIn.value.trim() || null,
        gas_id: gasIn.value.trim() || null,
        phone_line: phoneIn.value.trim() || null,
        estimated_price_per_sqm: pricePerSqm,
        notes: notesIn.value.trim() || null,
      };

      saveBtn.disabled = true;
      try {
        const created = await api.createUnit(payload);
        toast('واحد جدید با موفقیت ثبت شد', 'ok');
        modal.close();
        invalidateData();
        if (onCreated) onCreated(created);
      } catch (err) {
        if (err instanceof ApiError && err.status === 409) {
          errorEl.textContent = 'واحدی با این نام مجتمع و شماره واحد از قبل وجود دارد';
        } else {
          errorEl.textContent = err.message || 'ثبت واحد ممکن نشد';
        }
        saveBtn.disabled = false;
      }
    },
  },
  h('label', { class: 'field' }, h('span', { class: 'label', text: 'نام مجتمع *' }), complexIn),
  h('label', { class: 'field' }, h('span', { class: 'label', text: 'شماره واحد *' }), unitNumIn),
  h('label', { class: 'field' }, h('span', { class: 'label', text: 'طبقه' }), floorIn),
  h('label', { class: 'field' }, h('span', { class: 'label', text: 'کاربری' }), typeIn),
  h('label', { class: 'field' }, h('span', { class: 'label', text: 'متراژ (متر مربع)' }), areaIn),
  h('label', { class: 'field' }, h('span', { class: 'label', text: 'سال ساخت (شمسی)' }), yearIn),
  h('label', { class: 'field' }, h('span', { class: 'label', text: 'قیمت تخمینی هر متر (تومان)' }), priceIn),
  h('label', { class: 'field' }, h('span', { class: 'label', text: 'کد پستی' }), postalIn),
  h('label', { class: 'field' }, h('span', { class: 'label', text: 'شناسه برق' }), elecIn),
  h('label', { class: 'field' }, h('span', { class: 'label', text: 'شناسه آب' }), waterIn),
  h('label', { class: 'field' }, h('span', { class: 'label', text: 'شناسه گاز' }), gasIn),
  h('label', { class: 'field' }, h('span', { class: 'label', text: 'خط تلفن' }), phoneIn),
  h('label', { class: 'check full' }, parkingIn, h('span', { text: 'دارای پارکینگ' })),
  h('label', { class: 'field full' }, h('span', { class: 'label', text: 'یادداشت' }), notesIn),
  h('div', { class: 'full' }, errorEl),
  h('div', { class: 'form-actions full' },
    saveBtn,
    h('button', { class: 'btn ghost', type: 'button', onClick: () => modal.close() }, 'انصراف')));

  const modal = openModal({
    title: 'افزودن واحد جدید',
    size: 'wide',
    content: form,
  });
  complexIn.focus();
  return modal;
}
