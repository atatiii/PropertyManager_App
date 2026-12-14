// 1-Click Printable RTL Persian Account Statement (@media print).
// Dynamically builds #print-sheet using XSS-safe dom.js helpers (zero innerHTML).

import { h } from './dom.js';
import { LEASE_STATUS_LABELS, toman } from './format.js';

export function printAccountStatement(data) {
  const existing = document.getElementById('print-sheet');
  if (existing) existing.remove();

  const { unit, active_lease: lease, tenant, rent_payments: payments = [] } = data;
  const totalExpected = payments.reduce((s, p) => s + Number(p.expected_amount_toman || 0), 0);
  const totalPaid = payments.reduce((s, p) => s + Number(p.paid_amount_toman || 0), 0);
  const currentShortfall = payments.reduce((s, p) => s + Number(p.shortfall_toman || 0), 0);
  const priorDebt = Number(lease?.prior_debt_toman || 0);
  const grandTotal = priorDebt + currentShortfall;

  const todayStr = new Intl.DateTimeFormat('fa-IR').format(new Date());

  const sheet = h('section', { id: 'print-sheet', dir: 'rtl', lang: 'fa' },
    h('header', { class: 'stmt-header' },
      h('div', null,
        h('div', { class: 'stmt-title', text: 'صورت‌حساب اجاره‌بها' }),
        h('div', { text: `${unit.complex_name} — واحد ${unit.unit_number}` })),
      h('div', { text: `تاریخ صدور: ${todayStr}` })),

    h('div', { class: 'stmt-meta' },
      h('div', { text: `مستاجر: ${tenant?.full_name || '—'}` }),
      h('div', { text: `تلفن: ${tenant?.phone || '—'}` }),
      h('div', { text: `مدت قرارداد: ${lease ? `${lease.start_date_jalali} تا ${lease.end_date_jalali}` : '—'}` }),
      h('div', { text: `وضعیت قرارداد: ${lease ? (LEASE_STATUS_LABELS[lease.status] || lease.status) : '—'}` }),
      h('div', { text: `مبلغ رهن: ${lease ? `${toman(lease.deposit_toman)} تومان` : '—'}` }),
      h('div', { text: `اجاره ماهانه: ${lease ? `${toman(lease.monthly_rent_toman)} تومان` : '—'}` })),

    h('table', { class: 'stmt-table' },
      h('thead', null, h('tr', null,
        h('th', { text: 'ردیف' }),
        h('th', { text: 'ماه' }),
        h('th', { class: 'num', text: 'مبلغ مورد انتظار (تومان)' }),
        h('th', { class: 'num', text: 'پرداخت‌شده (تومان)' }),
        h('th', { class: 'num', text: 'کسری / مانده (تومان)' }),
        h('th', { text: 'وضعیت' }),
        h('th', { text: 'تاریخ پرداخت' }))),
      h('tbody', null, payments.map((p) => h('tr', null,
        h('td', { class: 'num', text: String(p.month_index) }),
        h('td', { text: p.jalali_month_label }),
        h('td', { class: 'num', text: toman(p.expected_amount_toman) }),
        h('td', { class: 'num', text: toman(p.paid_amount_toman) }),
        h('td', { class: 'num', text: toman(p.shortfall_toman) }),
        h('td', { text: p.status }),
        h('td', { text: p.paid_date_jalali || '—' }))))),

    h('div', { class: 'stmt-totals' },
      h('div', { class: 'stmt-totals-row' },
        h('span', { text: 'جمع اجاره دوره ۱۲ ماهه:' }),
        h('span', { class: 'num', text: `${toman(totalExpected)} تومان` })),
      h('div', { class: 'stmt-totals-row' },
        h('span', { text: 'جمع پرداختی‌های ثبت‌شده:' }),
        h('span', { class: 'num', text: `${toman(totalPaid)} تومان` })),
      h('div', { class: 'stmt-totals-row' },
        h('span', { text: 'جمع کسری دوره جاری:' }),
        h('span', { class: 'num', text: `${toman(currentShortfall)} تومان` })),
      h('div', { class: 'stmt-totals-row' },
        h('span', { text: 'بدهی معوق دوره قبل:' }),
        h('span', { class: 'num', text: `${toman(priorDebt)} تومان` })),
      h('div', { class: 'stmt-totals-row stmt-totals-grand' },
        h('span', { text: 'جمع کل بدهی قابل پرداخت:' }),
        h('span', { class: 'num', text: `${toman(grandTotal)} تومان` }))),

    h('footer', { class: 'stmt-footer' },
      h('span', { text: 'این صورت‌حساب به‌صورت سیستمی از سامانه مدیریت املاک صادر شده است.' }),
      h('span', { text: 'مهر و امضای موجر / مدیر ساختمان' })));

  document.body.appendChild(sheet);

  const cleanup = () => {
    window.removeEventListener('afterprint', cleanup);
    const el = document.getElementById('print-sheet');
    if (el) el.remove();
  };
  window.addEventListener('afterprint', cleanup);
  window.print();
}
