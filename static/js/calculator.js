// Reusable Renewal & Vacancy Break-Even Calculator widget.
// Computes property value, equivalent monthly rent (deposit * rate% + rent),
// % of property value, % increase over current lease, and break-even months.

import { h } from './dom.js';
import { faInt, parseAmount, parseDecimal, toman } from './format.js';

export function calculateRenewalMetrics({
  areaSqm = 0,
  pricePerSqm = 0,
  currentDeposit = 0,
  currentRent = 0,
  proposedDeposit = 0,
  proposedRent = 0,
  conversionRatePct = 3,
  vacancyMonths = 1,
  agencyCommission = 0,
}) {
  const propValue = (areaSqm > 0 && pricePerSqm > 0) ? Math.round(areaSqm * pricePerSqm) : 0;
  const rate = Math.max(0, Number(conversionRatePct) || 0) / 100;

  const currentEquiv = Math.round(currentRent + (currentDeposit * rate));
  const proposedEquiv = Math.round(proposedRent + (proposedDeposit * rate));
  const monthlyGain = proposedEquiv - currentEquiv;

  const pctIncrease = currentEquiv > 0 ? (monthlyGain / currentEquiv) * 100 : null;
  const annualYieldPct = propValue > 0 ? ((proposedEquiv * 12) / propValue) * 100 : null;
  const monthlyValuePct = propValue > 0 ? (proposedEquiv / propValue) * 100 : null;

  const vacancyLoss = Math.round(Math.max(0, vacancyMonths) * currentEquiv);
  const switchingCost = vacancyLoss + Math.max(0, agencyCommission);
  const breakEvenMonths = monthlyGain > 0 ? switchingCost / monthlyGain : null;

  return {
    propValue,
    currentEquiv,
    proposedEquiv,
    monthlyGain,
    pctIncrease,
    annualYieldPct,
    monthlyValuePct,
    vacancyLoss,
    switchingCost,
    breakEvenMonths,
  };
}

function metricBox(label, initialVal = '—') {
  const valEl = h('div', { class: 'val num', text: initialVal });
  const box = h('div', { class: 'metric-box' }, h('div', { class: 'label', text: label }), valEl);
  return { box, valEl };
}

export function buildCalculatorWidget(initial = {}) {
  const areaIn = h('input', {
    class: 'input num', type: 'text', inputmode: 'decimal', value: initial.area_sqm ?? '', placeholder: 'مثلاً 70',
  });
  const priceIn = h('input', {
    class: 'input num', type: 'text', inputmode: 'numeric', value: initial.estimated_price_per_sqm ?? '', placeholder: 'مثلاً 150000000',
  });
  const curDepIn = h('input', {
    class: 'input num', type: 'text', inputmode: 'numeric', value: initial.deposit_toman ?? 0,
  });
  const curRentIn = h('input', {
    class: 'input num', type: 'text', inputmode: 'numeric', value: initial.monthly_rent_toman ?? 0,
  });
  const propDepIn = h('input', {
    class: 'input num', type: 'text', inputmode: 'numeric', value: initial.deposit_toman ?? 0,
  });
  const propDepRange = h('input', {
    class: 'range', type: 'range', min: 0, max: Math.max(500_000_000, (initial.deposit_toman || 100_000_000) * 3), step: 5_000_000,
    value: initial.deposit_toman ?? 0, 'aria-label': 'اسلایدر ودیعه پیشنهادی',
  });
  const propRentIn = h('input', {
    class: 'input num', type: 'text', inputmode: 'numeric',
    value: initial.monthly_rent_toman ? Math.round(initial.monthly_rent_toman * 1.25) : 0,
  });
  const propRentRange = h('input', {
    class: 'range', type: 'range', min: 0, max: Math.max(100_000_000, (initial.monthly_rent_toman || 20_000_000) * 3), step: 500_000,
    value: initial.monthly_rent_toman ? Math.round(initial.monthly_rent_toman * 1.25) : 0, 'aria-label': 'اسلایدر اجاره پیشنهادی',
  });
  const rateIn = h('input', {
    class: 'input num', type: 'text', inputmode: 'decimal', value: '3', 'aria-label': 'نرخ تبدیل رهن به اجاره (درصد)',
  });
  const vacRange = h('input', {
    class: 'range', type: 'range', min: 0, max: 3, step: 0.5, value: 1, 'aria-label': 'ماه‌های احتمالی خالی ماندن',
  });
  const vacLabel = h('strong', { class: 'num', text: '۱ ماه' });
  const commIn = h('input', {
    class: 'input num', type: 'text', inputmode: 'numeric',
    value: initial.monthly_rent_toman ? Math.round(initial.monthly_rent_toman * 0.5) : 0,
  });

  const mValue = metricBox('ارزش تخمینی ملک');
  const mCurEquiv = metricBox('اجاره معادل فعلی');
  const mPropEquiv = metricBox('اجاره معادل پیشنهادی');
  const mPctInc = metricBox('درصد افزایش اجاره کل');
  const mPctVal = metricBox('نسبت اجاره ماهانه / بازده سالانه به ارزش ملک');
  const mBreakEven = metricBox('نقطه سربه‌سر (تغییر مستاجر)');
  const verdictEl = h('div', { class: 'shortfall' });

  function readNum(el, decimal = false) {
    const fn = decimal ? parseDecimal : parseAmount;
    const v = fn(el.value);
    return Number.isFinite(v) && v !== null ? v : 0;
  }

  function update() {
    const res = calculateRenewalMetrics({
      areaSqm: readNum(areaIn, true),
      pricePerSqm: readNum(priceIn),
      currentDeposit: readNum(curDepIn),
      currentRent: readNum(curRentIn),
      proposedDeposit: readNum(propDepIn),
      proposedRent: readNum(propRentIn),
      conversionRatePct: readNum(rateIn, true),
      vacancyMonths: Number(vacRange.value) || 0,
      agencyCommission: readNum(commIn),
    });

    vacLabel.textContent = `${vacRange.value} ماه`;
    mValue.valEl.textContent = res.propValue > 0 ? `${toman(res.propValue)} تومان` : 'نامشخص (متراژ یا قیمت/متر ناقص)';
    mCurEquiv.valEl.textContent = `${toman(res.currentEquiv)} تومان`;
    mPropEquiv.valEl.textContent = `${toman(res.proposedEquiv)} تومان`;
    mPctInc.valEl.textContent = res.pctIncrease === null
      ? '—'
      : `${res.pctIncrease >= 0 ? '+' : ''}${res.pctIncrease.toFixed(1)}٪ (${toman(res.monthlyGain)} تومان)`;
    mPctVal.valEl.textContent = res.propValue > 0
      ? `${res.monthlyValuePct.toFixed(2)}٪ ماهانه / ${res.annualYieldPct.toFixed(1)}٪ سالانه`
      : '—';

    if (res.breakEvenMonths === null) {
      mBreakEven.valEl.textContent = 'افزایش خالص ندارد';
      verdictEl.replaceChildren(
        h('span', { text: 'تحلیل جابه‌جایی' }),
        h('strong', { class: 'pill warn', text: 'افزایش پیشنهادی جبران هزینه خالی‌ماندن و کمیسیون را نمی‌کند' }),
      );
    } else {
      const rounded = res.breakEvenMonths.toFixed(1);
      mBreakEven.valEl.textContent = `${rounded} ماه`;
      const tone = res.breakEvenMonths > 12 ? 'bad' : (res.breakEvenMonths > 6 ? 'warn' : 'ok');
      verdictEl.replaceChildren(
        h('span', { text: `هزینه کل تغییر مستاجر: ${toman(res.switchingCost)} تومان` }),
        h('strong', { class: `pill ${tone}`, text: `جبران هزینه پس از ${rounded} ماه` }),
      );
    }
  }

  propDepRange.addEventListener('input', () => { propDepIn.value = propDepRange.value; update(); });
  propDepIn.addEventListener('input', () => { const v = readNum(propDepIn); propDepRange.value = String(v); update(); });
  propRentRange.addEventListener('input', () => { propRentIn.value = propRentRange.value; update(); });
  propRentIn.addEventListener('input', () => { const v = readNum(propRentIn); propRentRange.value = String(v); update(); });

  for (const el of [areaIn, priceIn, curDepIn, curRentIn, rateIn, vacRange, commIn]) {
    el.addEventListener('input', update);
  }

  function applyInitial(next) {
    areaIn.value = next.area_sqm ?? '';
    priceIn.value = next.estimated_price_per_sqm ?? '';
    const dep = Number(next.deposit_toman) || 0;
    const rent = Number(next.monthly_rent_toman) || 0;
    const pRent = rent ? Math.round(rent * 1.25) : 0;
    curDepIn.value = String(dep);
    curRentIn.value = String(rent);
    propDepIn.value = String(dep);
    propDepRange.max = String(Math.max(500_000_000, dep * 3));
    propDepRange.value = String(dep);
    propRentIn.value = String(pRent);
    propRentRange.max = String(Math.max(100_000_000, rent * 3));
    propRentRange.value = String(pRent);
    commIn.value = rent ? String(Math.round(rent * 0.5)) : '0';
    update();
  }

  update();

  const inputsCard = h('div', { class: 'card form-grid' },
    h('div', { class: 'field' }, h('label', { text: 'متراژ (متر مربع)' }), areaIn),
    h('div', { class: 'field' }, h('label', { text: 'قیمت تخمینی هر متر (تومان)' }), priceIn),
    h('div', { class: 'field' }, h('label', { text: 'ودیعه فعلی (تومان)' }), curDepIn),
    h('div', { class: 'field' }, h('label', { text: 'اجاره فعلی (تومان)' }), curRentIn),
    h('div', { class: 'field full' },
      h('label', { text: 'ودیعه پیشنهادی (تومان)' }),
      propDepIn, propDepRange),
    h('div', { class: 'field full' },
      h('label', { text: 'اجاره ماهانه پیشنهادی (تومان)' }),
      propRentIn, propRentRange),
    h('div', { class: 'field' }, h('label', { text: 'نرخ تبدیل رهن (پیش‌فرض صدی ۳)' }), rateIn),
    h('div', { class: 'field' }, h('label', { text: 'حق کمیسیون مشاور املاک (تومان)' }), commIn),
    h('div', { class: 'field full' },
      h('div', { class: 'row' }, h('span', { class: 'label', text: 'احتمال خالی ماندن ملک (۰ تا ۳ ماه)' }), vacLabel),
      vacRange));

  const resultsCard = h('div', { class: 'card stack' },
    h('h3', { text: 'تحلیل اقتصادی تمدید و جابه‌جایی' }),
    h('div', { class: 'calc-metrics' },
      mValue.box, mCurEquiv.box, mPropEquiv.box, mPctInc.box, mPctVal.box, mBreakEven.box),
    verdictEl,
    h('p', { class: 'faint', text: `شمارش واحدهای مرجع: نرخ صدی ${faInt(3)} یعنی هر ۱۰۰ میلیون ودیعه معادل ۳ میلیون اجاره ماهانه.` }));

  const el = h('div', { class: 'calc-layout' }, inputsCard, resultsCard);
  // Proposed terms currently entered in the calculator (used to pre-fill the Renewal Wizard).
  function getProposed() {
    return {
      deposit_toman: readNum(propDepIn),
      monthly_rent_toman: readNum(propRentIn),
    };
  }

  return { el, applyInitial, getProposed };
}
