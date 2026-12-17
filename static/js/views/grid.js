// 12-month payment grid: every active/legal lease x its 12 lease months.

import { api } from '../api.js';
import { h } from '../dom.js';
import { openUnit } from '../drawer.js';
import {
  STATUS, canonicalStatus, compactToman, faInt, normalizeSearch, splitMonthLabel, statusTone, toman,
} from '../format.js';
import { openPaymentEditor } from '../payment-editor.js';

let filterText = '';

function cellSubLabel(cell) {
  const status = canonicalStatus(cell.status);
  if (status === STATUS.PARTIAL) {
    const shortfall = Number(cell.shortfall_toman) || 0;
    return shortfall > 0 ? `ناقص · ${compactToman(shortfall)}` : 'ناقص';
  }
  if (status === STATUS.AWAIT) return 'در انتظار';
  return null;
}

function pill(cell, lease) {
  const { month, year } = splitMonthLabel(cell.jalali_month_label);
  const sub = cellSubLabel(cell);
  const shortfall = Number(cell.shortfall_toman) || 0;
  const tooltip = canonicalStatus(cell.status) === STATUS.PARTIAL && shortfall > 0
    ? `${cell.jalali_month_label} — ${cell.status} — پرداخت‌شده: ${toman(cell.paid_amount_toman)} · کسری: ${toman(shortfall)} تومان`
    : `${cell.jalali_month_label} — ${cell.status} — اجاره: ${toman(cell.expected_amount_toman)} تومان`;
  return h('button', {
    class: `month ${statusTone(cell.status)}`, type: 'button', dataset: { paymentId: cell.payment_id },
    title: tooltip,
    onClick: () => openPaymentEditor(cell, {
      title: `${lease.complex_name} · واحد ${lease.unit_number} — ${cell.jalali_month_label}`,
    }),
  },
  h('span', { class: 'm', text: month }),
  h('span', { class: 'y num', text: year }),
  sub ? h('span', { class: 's num', text: sub }) : null);
}

export async function renderGrid(container, ctx) {
  const data = await api.grid();
  if (ctx.stale()) return;

  const tbody = h('tbody');
  const countEl = h('span', { class: 'muted num' });

  function drawRows() {
    const tokens = normalizeSearch(filterText).split(/\s+/).filter(Boolean);
    const rows = data.items.filter((lease) => {
      const hay = normalizeSearch(`${lease.unit_number} ${lease.complex_name} ${lease.tenant_name}`);
      return tokens.every((t) => hay.includes(t));
    });
    tbody.replaceChildren(...(rows.length ? rows.map((lease) => {
      const byIndex = new Map(lease.cells.map((c) => [c.month_index, c]));
      const cells = [];
      for (let i = 1; i <= 12; i += 1) {
        const cell = byIndex.get(i);
        cells.push(h('td', null, cell ? pill(cell, lease) : h('span', { class: 'faint', text: '—' })));
      }
      return h('tr', { dataset: { leaseId: lease.lease_id } },
        h('td', { class: 'sticky' },
          h('button', { class: 'btn ghost small', type: 'button', onClick: () => openUnit(lease.unit_id) },
            h('strong', { text: `واحد ${lease.unit_number}` })),
          h('span', { class: 'sub', text: `${lease.complex_name} · ${lease.tenant_name}` })),
        cells);
    }) : [h('tr', null, h('td', { colspan: 13, class: 'empty', text: 'قراردادی پیدا نشد' }))]));
    countEl.textContent = `${faInt(rows.length)} قرارداد`;
  }

  const headers = [h('th', { class: 'sticky', text: 'واحد و مستاجر' })];
  for (let i = 1; i <= 12; i += 1) headers.push(h('th', { text: `ماه ${faInt(i)}` }));

  const legend = h('div', { class: 'legend', role: 'list', 'aria-label': 'راهنمای وضعیت پرداخت‌ها' },
    h('span', { class: 'pill ok', role: 'listitem', text: 'پرداخت‌شده' }),
    h('span', { class: 'pill warn', role: 'listitem', text: 'پرداخت ناقص' }),
    h('span', { class: 'pill info', role: 'listitem', text: 'در انتظار تایید' }),
    h('span', { class: 'pill bad', role: 'listitem', text: 'پرداخت‌نشده' }),
    h('span', { class: 'pill soft', role: 'listitem', text: 'در انتظار سررسید' }));

  const filterInput = h('input', {
    class: 'input', type: 'search', autocomplete: 'off', value: filterText,
    placeholder: 'فیلتر واحد، مجتمع یا مستاجر…', 'aria-label': 'فیلتر جدول',
    onInput: (event) => { filterText = event.target.value; drawRows(); },
  });

  drawRows();

  container.replaceChildren(h('div', { class: 'page' },
    h('div', { class: 'page-head' },
      h('div', null, h('h1', { text: 'جدول ۱۲ ماهه اجاره' }),
        h('p', { text: 'روی هر ماه کلیک کنید تا وضعیت پرداخت را ویرایش کنید' })),
      countEl),
    h('div', { class: 'toolbar' }, h('div', { class: 'grow' }, filterInput), legend),
    h('div', { class: 'table-wrap' }, h('table', { class: 'grid-table', 'aria-label': 'جدول ۱۲ ماهه اجاره' },
      h('thead', null, h('tr', null, headers)), tbody))));
}
