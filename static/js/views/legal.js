// Legal cases view: Iranian 1376 Act fast-track eviction badge, Article 522 notice anchor,
// refundable court damages toggle, 9-stage court pipeline timeline, and protected PDF attachments.

import { api } from '../api.js';
import { h, mount } from '../dom.js';
import { openUnit } from '../drawer.js';
import { faInt, isValidJalaliDate, normalizeDigits, toman } from '../format.js';
import { openCreateLegalCaseModal } from '../legal-modal.js';
import { toast } from '../overlay.js';
import { openFilePreview } from '../receipt.js';
import { state } from '../state.js';

export const COURT_STAGES = [
  'ارسال اظهارنامه',
  'ابلاغ اظهارنامه (مبنای ماده ۵۲۲)',
  'ثبت دادخواست',
  'ارجاع به شعبه دادگاه صلح',
  'واریز خسارت احتمالی / توقیف حساب',
  'جلسه رسیدگی',
  'صدور رأی',
  'اجراییه / اجرای احکام',
  'مختومه',
];

const FAST_TRACK_CONTRACTS = new Set(['عادی با دو شاهد', 'رسمی / کدرهگیری']);

function fastTrackBadge(c) {
  if (!c.contract_type) {
    return h('span', { class: 'pill neutral', text: 'ماده ۲ قانون ۱۳۷۶: نوع قرارداد تعیین نشده' });
  }
  if (FAST_TRACK_CONTRACTS.has(c.contract_type) && !c.has_sarghofli) {
    return h('span', { class: 'pill ok', text: 'واجد شرایط تخلیه فوری (ماده ۲ قانون ۱۳۷۶)' });
  }
  const reason = c.has_sarghofli ? 'دارای سرقفلی' : c.contract_type;
  return h('span', { class: 'pill warn', text: `مشمول تخلیه فوری ماده ۲ نیست (${reason})` });
}

function highestReachedStage(c, events) {
  let maxIdx = -1;
  if (c.notice_date_jalali) maxIdx = Math.max(maxIdx, 0);
  if (c.notice_served_date_jalali) maxIdx = Math.max(maxIdx, 1);
  if (c.lawsuit_tracking_code) maxIdx = Math.max(maxIdx, 2);
  if (c.branch_number) maxIdx = Math.max(maxIdx, 3);
  if (c.probable_damages_deposit_toman) maxIdx = Math.max(maxIdx, 4);
  if (c.status === 'closed' || c.status === 'settled') maxIdx = 8;

  for (const ev of events) {
    const idx = COURT_STAGES.indexOf(ev.stage);
    if (idx > maxIdx) maxIdx = idx;
  }
  return maxIdx;
}

function buildCaseCard(c, ctx) {
  const eventsHost = h('div', { class: 'stack' }, h('div', { class: 'muted', text: 'در حال بارگذاری رویدادها…' }));
  const pipelineHost = h('div', { class: 'pipeline' });
  const refunded = Boolean(c.probable_damages_refunded);

  const refundBtn = h('button', {
    class: `btn small ${refunded ? 'ok' : ''}`.trim(),
    type: 'button',
    onClick: async () => {
      refundBtn.disabled = true;
      try {
        await api.patchLegalCase(c.id, { probable_damages_refunded: !refunded });
        toast('وضعیت خسارت احتمالی به‌روزرسانی شد', 'ok');
        ctx.reload();
      } catch (err) {
        toast(err.message || 'خطا در به‌روزرسانی', 'bad');
        refundBtn.disabled = false;
      }
    },
  }, refunded ? 'خسارت احتمالی مسترد شد ✓' : 'ثبت استرداد خسارت احتمالی');

  const dateInput = h('input', {
    class: 'input ltr-input', type: 'text', placeholder: '1405/09/15', 'aria-label': 'تاریخ رویداد',
  });
  const stageSelect = h('select', { class: 'select', 'aria-label': 'مرحله دادرسی' },
    COURT_STAGES.map((st) => h('option', { value: st, text: st })));
  const titleInput = h('input', {
    class: 'input', type: 'text', placeholder: 'عنوان رویداد (مثلاً صدور اخطاریه)', 'aria-label': 'عنوان رویداد',
  });
  const notesInput = h('input', {
    class: 'input', type: 'text', placeholder: 'توضیحات (اختیاری)', 'aria-label': 'توضیحات رویداد',
  });
  const fileInput = h('input', {
    class: 'input', type: 'file', accept: '.pdf', 'aria-label': 'فایل PDF دادگاه',
  });
  const errEl = h('div', { class: 'error-text', role: 'alert' });
  const addBtn = h('button', { class: 'btn primary small', type: 'submit' }, 'افزودن به تایم‌لاین');

  async function refreshEvents() {
    const events = await api.legalEvents(c.id);
    const maxStageIdx = highestReachedStage(c, events);

    mount(pipelineHost, COURT_STAGES.map((st, idx) => {
      const cls = idx < maxStageIdx ? 'stage-step done' : (idx === maxStageIdx ? 'stage-step current' : 'stage-step');
      return h('div', { class: cls },
        h('span', { class: 'num faint', text: `مرحله ${faInt(idx + 1)}` }),
        h('strong', { text: st }));
    }));

    if (events.length === 0) {
      mount(eventsHost, h('div', { class: 'muted', text: 'هنوز رویدادی در تایم‌لاین ثبت نشده است.' }));
      return;
    }

    mount(eventsHost, h('div', { class: 'timeline' }, events.map((ev) => h('div', { class: 'timeline-item' },
      h('div', { class: 'row' },
        h('div', { class: 'row' },
          h('span', { class: 'pill neutral', text: ev.stage }),
          h('strong', { text: ev.title })),
        h('div', { class: 'row' },
          h('span', { class: 'muted num', text: ev.event_date_jalali }),
          ev.document_file_path
            ? h('button', {
              class: 'btn small', type: 'button',
              onClick: () => openFilePreview(ev.document_file_path, ev.title),
            }, 'مشاهده PDF')
            : null,
          h('button', {
            class: 'btn danger small', type: 'button',
            onClick: async () => {
              try {
                await api.deleteLegalEvent(c.id, ev.id);
                toast('رویداد حذف شد', 'ok');
                await refreshEvents();
              } catch (err) {
                toast(err.message || 'حذف رویداد ممکن نشد', 'bad');
              }
            },
          }, 'حذف'))),
      ev.notes ? h('div', { class: 'muted', text: ev.notes }) : null))));
  }

  const addForm = h('form', {
    class: 'form-grid',
    onSubmit: async (event) => {
      event.preventDefault();
      errEl.textContent = '';
      const dateVal = normalizeDigits(dateInput.value.trim());
      if (!isValidJalaliDate(dateVal)) {
        errEl.textContent = 'تاریخ شمسی معتبر نیست (مثال: 1405/09/15)';
        return;
      }
      const titleVal = titleInput.value.trim();
      if (!titleVal) {
        errEl.textContent = 'عنوان رویداد الزامی است';
        return;
      }
      const formData = new FormData();
      formData.append('event_date_jalali', dateVal);
      formData.append('stage', stageSelect.value);
      formData.append('title', titleVal);
      if (notesInput.value.trim()) formData.append('notes', notesInput.value.trim());
      if (fileInput.files && fileInput.files[0]) {
        const f = fileInput.files[0];
        if (!f.name.toLowerCase().endsWith('.pdf')) {
          errEl.textContent = 'فقط فایل PDF مجاز است';
          return;
        }
        formData.append('file', f);
      }

      addBtn.disabled = true;
      try {
        await api.createLegalEvent(c.id, formData);
        dateInput.value = '';
        titleInput.value = '';
        notesInput.value = '';
        fileInput.value = '';
        toast('رویداد به تایم‌لاین اضافه شد', 'ok');
        await refreshEvents();
      } catch (err) {
        errEl.textContent = err.message || 'ثبت رویداد با خطا مواجه شد';
      } finally {
        addBtn.disabled = false;
      }
    },
  },
  h('div', { class: 'field' }, h('label', { text: 'تاریخ رویداد (شمسی)' }), dateInput),
  h('div', { class: 'field' }, h('label', { text: 'مرحله دادرسی' }), stageSelect),
  h('div', { class: 'field' }, h('label', { text: 'عنوان رویداد' }), titleInput),
  h('div', { class: 'field' }, h('label', { text: 'توضیحات' }), notesInput),
  h('div', { class: 'field full' }, h('label', { text: 'پیوست PDF دادگاه (اختیاری)' }), fileInput),
  h('div', { class: 'full' }, errEl),
  h('div', { class: 'form-actions full' }, addBtn));

  refreshEvents().catch(() => {
    mount(eventsHost, h('div', { class: 'error-text', text: 'خطا در بارگذاری رویدادهای پرونده' }));
  });

  return h('article', { class: 'card case-card', dataset: { caseId: c.id } },
    h('div', { class: 'row' },
      h('div', null,
        h('h2', { text: `${c.complex_name} · واحد ${c.unit_number} — ${c.case_type}` }),
        h('div', { class: 'muted' }, `مستاجر: ${c.tenant_name}`)),
      h('div', { class: 'row' },
        h('button', { class: 'btn small', type: 'button', onClick: () => openUnit(c.unit_id) }, 'پرونده واحد'),
        c.document_file_path
          ? h('button', { class: 'btn small', type: 'button', onClick: () => openFilePreview(c.document_file_path, 'سند پرونده') }, 'سند اصلی PDF')
          : null)),

    h('div', { class: 'case-badges' },
      fastTrackBadge(c),
      c.notice_served_date_jalali
        ? h('span', { class: 'pill neutral num', text: `مبنای ماده ۵۲۲ (ابلاغ اظهارنامه): ${c.notice_served_date_jalali}` })
        : h('span', { class: 'badge-missing', text: 'تاریخ ابلاغ اظهارنامه ثبت نشده' }),
      c.probable_damages_deposit_toman
        ? h('span', {
          class: `pill ${refunded ? 'ok' : 'warn'} num`,
          text: `ودیعه خسارت احتمالی: ${toman(c.probable_damages_deposit_toman)} تومان (${refunded ? 'مسترد شده' : 'در حساب دادگستری'})`,
        })
        : h('span', { class: 'pill neutral', text: 'خسارت احتمالی: ثبت نشده' }),
      refundBtn),

    h('dl', { class: 'kv' },
      h('dt', { text: 'دادگاه / شعبه' }),
      h('dd', { text: [c.court_name, c.branch_number].filter(Boolean).join(' · ') || 'در انتظار ارجاع به شعبه' }),
      h('dt', { text: 'شماره اظهارنامه' }),
      h('dd', null, c.notice_number ? h('span', { class: 'ltr', text: c.notice_number }) : '—'),
      h('dt', { text: 'کد رهگیری دادخواست' }),
      h('dd', null, c.lawsuit_tracking_code ? h('span', { class: 'ltr', text: c.lawsuit_tracking_code }) : '—'),
      h('dt', { text: 'مبلغ خواسته' }),
      h('dd', { class: 'num', text: `${toman(c.claimed_amount_toman)} تومان` }),
      c.daily_eviction_penalty_toman
        ? [h('dt', { text: 'وجه التزام روزانه تاخیر تخلیه' }), h('dd', { class: 'num', text: `${toman(c.daily_eviction_penalty_toman)} تومان` })]
        : null,
      c.notes ? [h('dt', { text: 'یادداشت' }), h('dd', { text: c.notes })] : null),

    h('div', { class: 'section' },
      h('h3', { text: 'روند ۹ مرحله‌ای دادگاه' }),
      pipelineHost),

    h('div', { class: 'section' },
      h('h3', { text: 'تایم‌لاین رویدادهای پرونده' }),
      eventsHost),

    h('details', { class: 'card flat' },
      h('summary', { class: 'btn small', text: 'افزودن رویداد جدید به پرونده' }),
      h('div', { style: { 'margin-top': '14px' } }, addForm)));
}

export async function renderLegal(container, ctx) {
  const cases = await api.legalCases();
  if (ctx.stale()) return;

  const page = h('div', { class: 'page' },
    h('div', { class: 'page-head' },
      h('div', null,
        h('h1', { text: 'پرونده‌های قضایی' }),
        h('p', { text: 'پیگیری مراحل دادرسی، ابلاغ اظهارنامه (ماده ۵۲۲)، تخلیه فوری (قانون ۱۳۷۶) و ودیعه خسارت احتمالی' })),
      h('div', { class: 'row' },
        h('span', { class: 'pill neutral num', text: `${faInt(cases.length)} پرونده` }),
        h('button', {
          class: 'btn primary', type: 'button', id: 'add-legal-case-btn',
          onClick: async () => {
            try {
              const units = state.units || await api.units();
              state.units = units;
              openCreateLegalCaseModal({ units, onCreated: () => ctx.reload() });
            } catch (err) {
              toast(err.message || 'بارگذاری فهرست واحدها ممکن نشد', 'bad');
            }
          },
        }, '+ ثبت پرونده قضایی'))),
    cases.length === 0
      ? h('div', { class: 'card empty', text: 'هیچ پرونده قضایی ثبت نشده است.' })
      : h('div', { class: 'stack' }, cases.map((c) => buildCaseCard(c, ctx))),
    h('footer', {
      class: 'legal-disclaimer',
      text: 'صرفاً ابزار مدیریت پرونده است و جایگزین مشاوره وکیل دادگستری نیست.',
    }));

  container.replaceChildren(page);
}
