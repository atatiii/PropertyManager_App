// Dashboard: KPI cards, needs-attention strip, and the units table.

import { api } from '../api.js';
import { h } from '../dom.js';
import { openUnit } from '../drawer.js';
import { faInt, normalizeSearch, toman } from '../format.js';
import { state } from '../state.js';
import { openAddUnitModal } from '../unit-modal.js';

function kpi(key, label, valueText, raw, sub, tone) {
  return h('div', { class: `card kpi ${tone}`, dataset: { kpi: key, raw } },
    h('div', { class: 'label', text: label }),
    h('div', { class: 'value num', text: valueText }),
    h('div', { class: 'sub', text: sub }));
}

function attentionItem(primary, secondary, trailing, unitId) {
  return h('button', { class: 'attn-item', type: 'button', onClick: () => openUnit(unitId) },
    h('span', null, h('div', { class: 't', text: primary }), h('div', { class: 's', text: secondary })),
    trailing);
}

function attentionColumn(title, count, tone, items, emptyText) {
  return h('div', { class: 'attn-col' },
    h('h3', null, title, h('span', { class: `pill ${count > 0 ? tone : 'neutral'} num`, text: faInt(count) })),
    items.length > 0 ? items : h('div', { class: 'muted', text: emptyText }));
}

function unitStatusPill(unit) {
  if (!unit.active_lease_id) return h('span', { class: 'pill neutral', text: 'بدون قرارداد' });
  if (unit.lease_status === 'legal') return h('span', { class: 'pill bad', text: 'حقوقی' });
  if (Number(unit.total_arrears_toman) > 0) return h('span', { class: 'pill bad', text: 'دارای بدهی' });
  return h('span', { class: 'pill ok', text: 'منظم' });
}

function unitRow(unit) {
  const badges = [];
  if (unit.area_sqm === null || unit.area_sqm === undefined) badges.push(h('span', { class: 'badge-missing', text: 'بدون متراژ' }));
  if (!unit.postal_code) badges.push(h('span', { class: 'badge-missing', text: 'بدون کد پستی' }));

  return h('tr', {
    class: 'clickable', tabindex: '0', dataset: { unitId: unit.id },
    onClick: () => openUnit(unit.id),
    onKeydown: (event) => { if (event.key === 'Enter') openUnit(unit.id); },
  },
  h('td', null, h('strong', { text: `واحد ${unit.unit_number}` }),
    badges.length ? h('div', { class: 'badges' }, badges) : null),
  h('td', { text: unit.complex_name }),
  h('td', null, unit.tenant_name || h('span', { class: 'badge-missing', text: 'بدون مستاجر' }),
    unit.tenant_phone ? h('span', { class: 'sub ltr', text: unit.tenant_phone }) : null),
  h('td', { class: 'money num', text: unit.deposit_toman === null ? '—' : toman(unit.deposit_toman) }),
  h('td', { class: 'money num', text: unit.monthly_rent_toman === null ? '—' : toman(unit.monthly_rent_toman) }),
  h('td', { class: 'money num', text: Number(unit.total_arrears_toman) > 0 ? toman(unit.total_arrears_toman) : '—' }),
  h('td', null, unitStatusPill(unit)));
}

export async function renderDashboard(container, ctx) {
  const [summary, units] = await Promise.all([api.summary(), api.units()]);
  if (ctx.stale()) return;
  state.units = units;

  const needs = summary.needs_attention;
  const kpis = h('div', { class: 'kpis' },
    kpi('deposits', 'مجموع ودیعه', toman(summary.total_deposits_toman), summary.total_deposits_toman, 'تومان', 'ok'),
    kpi('rent', 'اجاره ماهانه', toman(summary.total_monthly_rent_toman), summary.total_monthly_rent_toman, 'تومان', ''),
    kpi('arrears', 'بدهی معوق', toman(summary.total_arrears_toman), summary.total_arrears_toman,
      `${faInt(summary.unpaid_months_count)} ماه پرداخت‌نشده`, 'bad'),
    kpi('expiring', 'نزدیک به سررسید', faInt(summary.expiring_soon_count), summary.expiring_soon_count,
      'قرارداد با کمتر از ۶۰ روز مانده', 'warn'));

  const overdue = needs.overdue_leases.map((l) => attentionItem(
    `${l.complex_name} · واحد ${l.unit_number}`, l.tenant_name,
    h('span', { class: 'pill bad num', text: `${toman(l.total_arrears_toman)} تومان` }), l.unit_id));

  const expiring = needs.expiring_leases.map((l) => {
    const days = Number(l.days_remaining);
    const label = days < 0 ? 'منقضی شده' : `${faInt(days)} روز`;
    return attentionItem(
      `${l.complex_name} · واحد ${l.unit_number}`, `پایان: ${l.end_date_jalali}`,
      h('span', { class: `pill ${days <= 30 ? 'bad' : 'warn'} num`, text: label }), l.unit_id);
  });

  const legal = needs.active_legal_cases.map((c) => attentionItem(
    `${c.complex_name} · واحد ${c.unit_number}`, `${c.case_type} — ${c.tenant_name}`,
    h('span', { class: 'pill bad num', text: `${toman(c.claimed_amount_toman)} تومان` }), c.unit_id));

  const attention = h('div', { class: 'attention' },
    attentionColumn('بدهی معوق', overdue.length, 'bad', overdue, 'بدهی معوقی وجود ندارد'),
    attentionColumn('نزدیک به پایان قرارداد', expiring.length, 'warn', expiring, 'قراردادی در ۶۰ روز آینده تمام نمی‌شود'),
    attentionColumn('پرونده‌های حقوقی فعال', legal.length, 'bad', legal, 'پرونده فعالی وجود ندارد'));

  // Units table with search + complex filter
  const complexes = [...new Set(units.map((u) => u.complex_name))].sort((a, b) => a.localeCompare(b, 'fa'));
  const tbody = h('tbody');
  const countEl = h('span', { class: 'muted num' });

  function drawRows() {
    const tokens = normalizeSearch(state.filters.search).split(/\s+/).filter(Boolean);
    const rows = units.filter((u) => {
      if (state.filters.complex && u.complex_name !== state.filters.complex) return false;
      const hay = normalizeSearch(`${u.unit_number} ${u.complex_name} ${u.tenant_name || ''}`);
      return tokens.every((t) => hay.includes(t));
    });
    tbody.replaceChildren(...(rows.length
      ? rows.map(unitRow)
      : [h('tr', null, h('td', { colspan: 7, class: 'empty', text: 'واحدی با این مشخصات پیدا نشد' }))]));
    countEl.textContent = `${faInt(rows.length)} از ${faInt(units.length)} واحد`;
  }

  const searchInput = h('input', {
    class: 'input', type: 'search', autocomplete: 'off', value: state.filters.search,
    placeholder: 'جستجو در شماره واحد، مجتمع یا مستاجر…', 'aria-label': 'جستجوی واحدها',
    onInput: (event) => { state.filters.search = event.target.value; drawRows(); },
  });
  const complexSelect = h('select', {
    class: 'select', value: state.filters.complex, 'aria-label': 'فیلتر مجتمع',
    onChange: (event) => { state.filters.complex = event.target.value; drawRows(); },
  }, h('option', { value: '', text: 'همه مجتمع‌ها' }), complexes.map((c) => h('option', { value: c, text: c })));

  const table = h('div', { class: 'table-wrap' }, h('table', { 'aria-label': 'فهرست واحدها' },
    h('thead', null, h('tr', null,
      h('th', { text: 'واحد' }), h('th', { text: 'مجتمع' }), h('th', { text: 'مستاجر' }),
      h('th', { class: 'money', text: 'ودیعه (تومان)' }), h('th', { class: 'money', text: 'اجاره ماهانه (تومان)' }),
      h('th', { class: 'money', text: 'بدهی (تومان)' }), h('th', { text: 'وضعیت' }))),
    tbody));

  drawRows();

  const page = h('div', { class: 'page' },
    h('div', { class: 'page-head' },
      h('div', null,
        h('h1', { text: 'داشبورد و واحدها' }),
        h('p', { text: 'نمای کلی پورتفوی و مواردی که نیاز به توجه دارند' })),
      h('button', {
        class: 'btn primary', type: 'button', id: 'add-unit-btn',
        onClick: () => openAddUnitModal({ complexes }),
      }, '+ افزودن واحد جدید')),
    kpis,
    h('section', { class: 'section' }, h('h2', { text: 'نیازمند توجه' }), attention),
    h('section', { class: 'section' },
      h('div', { class: 'section-title' }, h('h2', { text: 'واحدها' }), countEl),
      h('div', { class: 'toolbar' }, h('div', { class: 'grow' }, searchInput), complexSelect),
      table));

  container.replaceChildren(page);
}
