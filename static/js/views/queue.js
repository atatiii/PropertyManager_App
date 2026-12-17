// Monthly collection queue: who is due / paid / partial / overdue this Jalali month.

import { api } from '../api.js';
import { h } from '../dom.js';
import {
  MONTH_NAMES, STATUS, faInt, isPastDue, splitMonthLabel, statusTone, toman,
} from '../format.js';
import { toast } from '../overlay.js';
import { openPaymentEditor } from '../payment-editor.js';
import { invalidateData, state } from '../state.js';

function summaryCard(label, value, tone = '') {
  return h('div', { class: `card kpi ${tone}` },
    h('div', { class: 'label', text: label }),
    h('div', { class: 'value num', text: value }));
}

export async function renderQueue(container, ctx) {
  const month = state.queueMonth;
  const queryLabel = month ? `${month.year}/${String(month.month).padStart(2, '0')}` : undefined;
  const data = await api.queue(queryLabel);
  if (ctx.stale()) return;

  const { month: monthName, year } = splitMonthLabel(data.jalali_month);
  const monthNumber = MONTH_NAMES.indexOf(monthName) + 1 || 1;
  const items = data.items;

  const counts = { paid: 0, partial: 0, unpaid: 0, pending: 0 };
  let expectedSum = 0;
  let paidSum = 0;
  for (const item of items) {
    expectedSum += Number(item.expected_amount_toman);
    paidSum += Number(item.paid_amount_toman);
    if (item.status === STATUS.PAID) counts.paid += 1;
    else if (item.status === STATUS.PARTIAL) counts.partial += 1;
    else if (item.status === STATUS.UNPAID) counts.unpaid += 1;
    else counts.pending += 1;
  }

  const monthSelect = h('select', { class: 'select', value: String(monthNumber), 'aria-label': 'ماه' },
    MONTH_NAMES.map((name, i) => h('option', { value: String(i + 1), text: name })));
  const yearInput = h('input', {
    class: 'input num', type: 'text', inputmode: 'numeric', value: year, 'aria-label': 'سال', maxlength: 4,
  });
  function applyMonth() {
    const y = Number(String(yearInput.value).replace(/[^\d]/g, ''));
    if (y < 1300 || y > 1500) { toast('سال نامعتبر است', 'bad'); return; }
    state.queueMonth = { year: y, month: Number(monthSelect.value) };
    ctx.reload();
  }
  monthSelect.addEventListener('change', applyMonth);
  yearInput.addEventListener('change', applyMonth);

  async function markPaid(item, button) {
    button.disabled = true;
    try {
      await api.patchPayment(item.payment_id, { status: STATUS.PAID });
      toast('پرداخت ثبت شد', 'ok');
      invalidateData();
    } catch (err) {
      toast(err.message, 'bad');
      button.disabled = false;
    }
  }

  function row(item) {
    const overdueDate = item.status !== STATUS.PAID && isPastDue(item.due_date_gregorian);
    const isOverduePending = item.status === STATUS.PENDING && overdueDate;
    const markBtn = h('button', { class: 'btn ok small', type: 'button' }, 'پرداخت شد');
    markBtn.addEventListener('click', () => markPaid(item, markBtn));
    return h('tr', { dataset: { paymentId: item.payment_id } },
      h('td', { class: 'num', text: `${faInt(item.due_day)}ام` }),
      h('td', null, h('strong', { text: `واحد ${item.unit_number}` }),
        h('span', { class: 'sub', text: `${item.complex_name} · ${item.tenant_name}` })),
      h('td', { class: 'money num', text: toman(item.expected_amount_toman) }),
      h('td', { class: 'money num', text: Number(item.paid_amount_toman) ? toman(item.paid_amount_toman) : '—' }),
      h('td', { class: 'money num', text: Number(item.shortfall_toman) ? toman(item.shortfall_toman) : '—' }),
      h('td', null, h('div', { class: 'row' },
        isOverduePending
          ? h('span', { class: 'pill bad', text: 'سررسید گذشته' })
          : [
            h('span', { class: `pill ${statusTone(item.status)}`, text: item.status }),
            overdueDate ? h('span', { class: 'pill bad', text: 'سررسید گذشته' }) : null,
          ])),
      h('td', null, h('div', { class: 'row' },
        item.status === STATUS.PAID ? null : markBtn,
        h('button', {
          class: 'btn small', type: 'button',
          onClick: () => openPaymentEditor(item, {
            title: `${item.complex_name} · واحد ${item.unit_number} — ${item.jalali_month_label}`,
          }),
        }, 'ویرایش'))));
  }

  const table = h('div', { class: 'table-wrap' }, h('table', { 'aria-label': 'صف وصول ماهانه' },
    h('thead', null, h('tr', null,
      h('th', { text: 'سررسید' }), h('th', { text: 'واحد و مستاجر' }),
      h('th', { class: 'money', text: 'اجاره (تومان)' }), h('th', { class: 'money', text: 'پرداخت‌شده' }),
      h('th', { class: 'money', text: 'کسری' }), h('th', { text: 'وضعیت' }), h('th', { text: 'عملیات' }))),
    h('tbody', null, items.length
      ? items.map(row)
      : h('tr', null, h('td', { colspan: 7, class: 'empty', text: 'برای این ماه پرداختی ثبت نشده است' })))));

  const page = h('div', { class: 'page' },
    h('div', { class: 'page-head' },
      h('div', null, h('h1', { text: 'صف وصول ماهانه' }),
        h('p', { text: `به ترتیب روز سررسید — ${data.jalali_month}` })),
      h('div', { class: 'toolbar' }, monthSelect, yearInput)),
    h('div', { class: 'kpis' },
      summaryCard('وصول‌شده', `${toman(paidSum)} از ${toman(expectedSum)}`, 'ok'),
      summaryCard('پرداخت‌شده / ناقص', `${faInt(counts.paid)} / ${faInt(counts.partial)}`),
      summaryCard('پرداخت‌نشده', faInt(counts.unpaid), counts.unpaid ? 'bad' : ''),
      summaryCard('در انتظار', faInt(counts.pending), counts.pending ? 'warn' : '')),
    table);

  container.replaceChildren(page);
}
