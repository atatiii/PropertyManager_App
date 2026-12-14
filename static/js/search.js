// Ctrl + K quick search over unit number, complex, and tenant name.

import { api } from './api.js';
import { h } from './dom.js';
import { normalizeSearch, toman } from './format.js';
import { openUnit } from './drawer.js';
import { openModal, toast } from './overlay.js';
import { state } from './state.js';

export async function ensureUnits() {
  if (!state.units) state.units = await api.units();
  return state.units;
}

export async function openSearch() {
  let units;
  try {
    units = await ensureUnits();
  } catch (err) {
    if (err.status !== 401) toast(err.message || 'جستجو در دسترس نیست', 'bad');
    return;
  }

  let matches = [];
  let activeIndex = 0;

  const input = h('input', {
    class: 'input search-input', type: 'search', autocomplete: 'off',
    placeholder: 'شماره واحد، مجتمع یا نام مستاجر…', 'aria-label': 'جستجوی سریع',
  });
  const list = h('ul', { class: 'results', role: 'listbox' });
  const hint = h('div', { class: 'hint' },
    h('span', null, h('span', { class: 'kbd', text: '↑ ↓' }), ' حرکت'),
    h('span', null, h('span', { class: 'kbd', text: 'Enter' }), ' باز کردن'),
    h('span', null, h('span', { class: 'kbd', text: 'Esc' }), ' بستن'));

  const modal = openModal({ size: 'search', content: [input, list, hint], initialFocus: 'input' });

  function choose(index) {
    const unit = matches[index];
    if (!unit) return;
    modal.close();
    openUnit(unit.id);
  }

  function draw() {
    const query = normalizeSearch(input.value);
    const tokens = query ? query.split(/\s+/) : [];
    matches = units.filter((u) => {
      const haystack = normalizeSearch(`${u.unit_number} ${u.complex_name} ${u.tenant_name || ''}`);
      return tokens.every((t) => haystack.includes(t));
    }).slice(0, 30);
    if (activeIndex >= matches.length) activeIndex = 0;

    if (matches.length === 0) {
      list.replaceChildren(h('li', { class: 'empty', text: 'نتیجه‌ای پیدا نشد' }));
      return;
    }
    list.replaceChildren(...matches.map((u, i) => h('li', { role: 'presentation' },
      h('button', {
        class: 'result', type: 'button', role: 'option', 'aria-selected': i === activeIndex ? 'true' : 'false',
        onClick: () => choose(i),
        onMousemove: () => { if (activeIndex !== i) { activeIndex = i; draw(); } },
      },
      h('span', null,
        h('strong', { text: `واحد ${u.unit_number}` }), ' · ', u.complex_name,
        h('span', { class: 'sub muted', text: u.tenant_name || 'بدون مستاجر' })),
      Number(u.total_arrears_toman) > 0
        ? h('span', { class: 'pill bad num', text: `${toman(u.total_arrears_toman)} بدهی` })
        : null))));
  }

  input.addEventListener('input', () => { activeIndex = 0; draw(); });
  input.addEventListener('keydown', (event) => {
    if (event.key === 'ArrowDown') {
      event.preventDefault();
      activeIndex = matches.length ? (activeIndex + 1) % matches.length : 0;
      draw();
    } else if (event.key === 'ArrowUp') {
      event.preventDefault();
      activeIndex = matches.length ? (activeIndex - 1 + matches.length) % matches.length : 0;
      draw();
    } else if (event.key === 'Enter') {
      event.preventDefault();
      choose(activeIndex);
    }
  });
  draw();
}
