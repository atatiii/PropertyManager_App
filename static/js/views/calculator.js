// Standalone Renewal & Vacancy Calculator view (#/calculator).

import { api } from '../api.js';
import { buildCalculatorWidget } from '../calculator.js';
import { h } from '../dom.js';
import { openRenewalWizard } from '../lease-modal.js';
import { toast } from '../overlay.js';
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

  const renewBtn = h('button', {
    class: 'btn primary', type: 'button', id: 'renew-from-calculator-btn',
    onClick: async () => {
      const selected = units.find((u) => String(u.id) === unitSelect.value);
      if (!selected || !selected.active_lease_id) {
        toast('برای تمدید، واحدی با قرارداد فعال را انتخاب کنید', 'bad');
        return;
      }
      renewBtn.disabled = true;
      try {
        const data = await api.unit(selected.id);
        const lease = data.active_lease;
        if (!lease || !['active', 'legal'].includes(lease.status)) {
          toast('این واحد قرارداد فعالی برای تمدید ندارد', 'bad');
          return;
        }
        openRenewalWizard({
          unit: data.unit,
          lease,
          tenant: data.tenant,
          payments: data.rent_payments,
          prefill: widget.getProposed(),
          onRenewed: () => ctx.reload(),
        });
      } catch (err) {
        if (err.status !== 401) toast(err.message || 'بارگذاری اطلاعات قرارداد ممکن نشد', 'bad');
      } finally {
        renewBtn.disabled = false;
      }
    },
  }, 'تمدید با این شرایط');

  container.replaceChildren(h('div', { class: 'page' },
    h('div', { class: 'page-head' },
      h('div', null,
        h('h1', { text: 'ماشین‌حساب تمدید و مقایسه خالی‌ماندن' }),
        h('p', { text: 'محاسبه اجاره معادل، بازدهی ملک و نقطه سربه‌سر تغییر مستاجر' })),
      h('div', { class: 'row' }, unitSelect, renewBtn)),
    widget.el));
}
