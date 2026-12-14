// Standalone Renewal & Vacancy Calculator view (#/calculator).

import { api } from '../api.js';
import { buildCalculatorWidget } from '../calculator.js';
import { h } from '../dom.js';
import { state } from '../state.js';

export async function renderCalculator(container, ctx) {
  const units = state.units || await api.units();
  if (ctx.stale()) return;
  state.units = units;

  const firstUnit = units[0] || {};
  const widget = buildCalculatorWidget(firstUnit);

  const unitSelect = h('select', { class: 'select', 'aria-label': 'انتخاب واحد برای پرکردن خودکار' },
    h('option', { value: '', text: 'ورود دستی بدون انتخاب واحد' }),
    units.map((u) => h('option', {
      value: String(u.id),
      text: `${u.complex_name} · واحد ${u.unit_number} (${u.tenant_name || 'بدون مستاجر'})`,
    })));
  if (firstUnit.id) unitSelect.value = String(firstUnit.id);

  unitSelect.addEventListener('change', () => {
    const selected = units.find((u) => String(u.id) === unitSelect.value);
    widget.applyInitial(selected || {});
  });

  container.replaceChildren(h('div', { class: 'page' },
    h('div', { class: 'page-head' },
      h('div', null,
        h('h1', { text: 'ماشین‌حساب تمدید و مقایسه خالی‌ماندن' }),
        h('p', { text: 'محاسبه اجاره معادل، بازدهی ملک و نقطه سربه‌سر تغییر مستاجر' })),
      unitSelect),
    widget.el));
}
