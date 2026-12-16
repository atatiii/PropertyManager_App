// Generic inline-edit card: read-only view with a toggle to an editable form.

import { h, mount } from './dom.js';
import { parseAmount, parseDecimal, toman } from './format.js';
import { toast } from './overlay.js';

const missing = () => h('span', { class: 'badge-missing', text: 'ثبت نشده' });

function displayValue(field, value) {
  if (value === null || value === undefined || value === '') return missing();
  switch (field.type) {
    case 'money': return `${toman(value)} تومان`;
    case 'bool': return value ? 'بله' : 'خیر';
    case 'select': {
      const option = (field.options || []).find((o) => o.value === value);
      return option ? option.label : String(value);
    }
    default:
      return field.ltr ? h('span', { class: 'ltr', text: String(value) }) : String(value);
  }
}

function buildControl(field, value) {
  switch (field.type) {
    case 'textarea':
      return h('textarea', { class: 'textarea', value: value ?? '' });
    case 'bool':
      return h('input', { type: 'checkbox', checked: Boolean(value) });
    case 'select':
      return h('select', { class: 'select', value: value ?? '' },
        (field.options || []).map((o) => h('option', { value: o.value, text: o.label })));
    case 'money':
    case 'int':
      return h('input', { class: 'input num', type: 'text', inputmode: 'numeric', autocomplete: 'off', value: value ?? '' });
    case 'decimal':
      return h('input', { class: 'input num', type: 'text', inputmode: 'decimal', autocomplete: 'off', value: value ?? '' });
    default:
      return h('input', { class: field.ltr ? 'input ltr-input' : 'input', type: 'text', autocomplete: 'off', value: value ?? '' });
  }
}

function collectPatch(fields, controls, data) {
  const patch = {};
  for (const field of fields) {
    const control = controls[field.key];
    const original = data[field.key];
    switch (field.type) {
      case 'bool': {
        if (control.checked !== Boolean(original)) patch[field.key] = control.checked;
        break;
      }
      case 'select': {
        if (control.value !== original) patch[field.key] = control.value;
        break;
      }
      case 'money':
      case 'int': {
        const n = parseAmount(control.value);
        if (Number.isNaN(n)) throw new Error(`«${field.label}» باید عدد باشد`);
        if (n === null && field.required) throw new Error(`«${field.label}» الزامی است`);
        if (n !== (original ?? null)) patch[field.key] = n;
        break;
      }
      case 'decimal': {
        const n = parseDecimal(control.value);
        if (Number.isNaN(n)) throw new Error(`«${field.label}» باید عدد باشد`);
        const orig = original === null || original === undefined ? null : Number(original);
        if (n !== orig) patch[field.key] = n;
        break;
      }
      default: {
        const text = control.value.trim();
        if (text === '' && field.required) throw new Error(`«${field.label}» الزامی است`);
        const next = text === '' ? null : text;
        if ((next ?? '') !== (original ?? '')) patch[field.key] = next;
      }
    }
  }
  return patch;
}

// extra: optional read-only [label, value] rows shown above the fields.
export function editCard({ title, fields, data, onSave, extra = [], badge = null }) {
  const card = h('section', { class: 'card' });
  let editing = false;

  function renderView() {
    const rows = [];
    for (const [label, value] of extra) rows.push(h('dt', { text: label }), h('dd', null, value));
    for (const field of fields) {
      rows.push(h('dt', { text: field.label }), h('dd', null, displayValue(field, data[field.key])));
    }
    mount(card,
      h('div', { class: 'card-head' }, h('h3', { text: title }),
        h('div', { class: 'row' }, badge, h('button', {
          class: 'btn small', type: 'button', onClick: () => { editing = true; render(); },
        }, 'ویرایش'))),
      h('dl', { class: 'kv' }, rows));
  }

  function renderForm() {
    const controls = {};
    const errorEl = h('div', { class: 'error-text', role: 'alert' });
    const saveBtn = h('button', { class: 'btn primary small', type: 'submit' }, 'ذخیره');

    const extraRows = extra.map(([label, value]) =>
      h('div', { class: 'field' }, h('span', { class: 'label', text: label }), h('div', null, value)));

    const fieldRows = fields.map((field) => {
      const control = buildControl(field, data[field.key]);
      controls[field.key] = control;
      const wide = field.type === 'textarea';
      if (field.type === 'bool') {
        return h('label', { class: 'check full' }, control, h('span', { text: field.label }));
      }
      return h('label', { class: `field${wide ? ' full' : ''}` }, h('span', { class: 'label', text: field.label }), control);
    });

    const form = h('form', {
      class: 'form-grid',
      onSubmit: async (event) => {
        event.preventDefault();
        errorEl.textContent = '';
        let patch;
        try {
          patch = collectPatch(fields, controls, data);
        } catch (err) {
          errorEl.textContent = err.message;
          return;
        }
        if (Object.keys(patch).length === 0) {
          toast('تغییری برای ذخیره وجود ندارد');
          editing = false;
          render();
          return;
        }
        saveBtn.disabled = true;
        try {
          await onSave(patch);
          toast('ذخیره شد', 'ok');
        } catch (err) {
          errorEl.textContent = err.message;
          saveBtn.disabled = false;
        }
      },
    }, extraRows, fieldRows,
    h('div', { class: 'full' }, errorEl),
    h('div', { class: 'form-actions full' }, saveBtn,
      h('button', { class: 'btn ghost small', type: 'button', onClick: () => { editing = false; render(); } }, 'انصراف')));

    mount(card, h('div', { class: 'card-head' }, h('h3', { text: `ویرایش — ${title}` })), form);
  }

  function render() { if (editing) renderForm(); else renderView(); }
  render();
  return card;
}
