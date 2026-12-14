// App bootstrap: lock screen, top bar, routing, session lifecycle, keyboard shortcuts.

import { ApiError, api, downloadBlob } from './api.js';
import { closeDrawer, openUnit } from './drawer.js';
import { h, mount } from './dom.js';
import { closeAllOverlays, toast } from './overlay.js';
import { openSearch } from './search.js';
import {
  clearToken, getToken, setToken, startIdleWatch, stopIdleWatch,
} from './session.js';
import { bus, resetState, state } from './state.js';
import { renderDashboard } from './views/dashboard.js';
import { renderGrid } from './views/grid.js';
import { renderLegal } from './views/legal.js';
import { renderCalculator } from './views/calculator.js';
import { renderQueue } from './views/queue.js';

const root = document.getElementById('app');

const ROUTES = [
  { id: 'dashboard', label: 'داشبورد و واحدها', render: renderDashboard },
  { id: 'queue', label: 'صف وصول ماهانه', render: renderQueue },
  { id: 'grid', label: 'جدول ۱۲ ماهه اجاره', render: renderGrid },
  { id: 'legal', label: 'پرونده‌های قضایی', render: renderLegal },
  { id: 'calculator', label: 'ماشین‌حساب تمدید', render: renderCalculator },
];

let authed = false;
let renderSeq = 0;
let viewHost = null;
let tabButtons = [];

function currentRoute() {
  const id = location.hash.replace(/^#\//, '');
  return ROUTES.find((r) => r.id === id) || ROUTES[0];
}

// ---------- Lock screen ----------

function showLock(message = '') {
  authed = false;
  renderSeq += 1;
  stopIdleWatch();
  closeAllOverlays();
  closeDrawer();
  clearToken();
  resetState();

  const errorEl = h('div', { class: 'error-text', role: 'alert', text: message });
  const userInput = h('input', {
    class: 'input', type: 'text', autocomplete: 'username', required: true, 'aria-label': 'نام کاربری',
  });
  const passInput = h('input', {
    class: 'input', type: 'password', autocomplete: 'current-password', required: true, 'aria-label': 'گذرواژه',
  });
  const submitBtn = h('button', { class: 'btn primary', type: 'submit' }, 'ورود');

  const form = h('form', {
    class: 'lock-card',
    onSubmit: async (event) => {
      event.preventDefault();
      errorEl.textContent = '';
      submitBtn.disabled = true;
      try {
        const username = userInput.value.trim();
        const result = await api.login(username, passInput.value);
        setToken(result.access_token);
        passInput.value = '';
        await enterApp();
      } catch (err) {
        if (err instanceof ApiError && err.status === 401) errorEl.textContent = 'نام کاربری یا گذرواژه نادرست است';
        else if (err instanceof ApiError && err.status === 429) errorEl.textContent = 'تلاش‌های ناموفق زیاد بود؛ یک دقیقه صبر کنید';
        else errorEl.textContent = err.message || 'ورود ممکن نشد';
        clearToken();
        submitBtn.disabled = false;
        passInput.select();
      }
    },
  },
  h('div', { class: 'lock-badge', 'aria-hidden': 'true' }, 'م'),
  h('div', null, h('h1', { text: 'مدیریت املاک' }), h('p', { class: 'sub', text: 'برای ادامه وارد شوید' })),
  h('div', { class: 'field' }, h('label', { text: 'نام کاربری' }), userInput),
  h('div', { class: 'field' }, h('label', { text: 'گذرواژه' }), passInput),
  errorEl,
  submitBtn);

  mount(root, h('main', { class: 'lock' }, form));
  userInput.focus();
}

// ---------- Shell ----------

async function doExport(button) {
  button.disabled = true;
  try {
    const blob = await api.exportExcel();
    downloadBlob(blob, 'property_portfolio_export.xlsx');
    toast('فایل اکسل آماده شد', 'ok');
  } catch (err) {
    if (err.status !== 401) toast(err.message || 'خروجی اکسل ممکن نشد', 'bad');
  } finally {
    button.disabled = false;
  }
}

function renderShell() {
  viewHost = h('main', { id: 'view' });
  tabButtons = ROUTES.map((route) => h('button', {
    class: 'tab', type: 'button', dataset: { route: route.id },
    onClick: () => { location.hash = `#/${route.id}`; },
  }, route.label));

  const searchBtn = h('button', { class: 'btn', type: 'button', onClick: () => openSearch() },
    'جستجو', h('span', { class: 'kbd', text: 'Ctrl K' }));
  const exportBtn = h('button', { class: 'btn', type: 'button', id: 'export-btn' }, 'خروجی اکسل');
  exportBtn.addEventListener('click', () => doExport(exportBtn));
  const lockBtn = h('button', { class: 'btn', type: 'button', id: 'lock-btn', onClick: () => showLock() }, 'قفل');

  mount(root,
    h('header', { class: 'topbar' },
      h('div', { class: 'brand', text: 'مدیریت املاک' }),
      h('nav', { class: 'tabs', 'aria-label': 'بخش‌ها' }, tabButtons),
      h('div', { class: 'topbar-actions' }, searchBtn, exportBtn, lockBtn)),
    viewHost);
}

function updateTabs(activeId) {
  for (const btn of tabButtons) {
    if (btn.dataset.route === activeId) btn.setAttribute('aria-current', 'page');
    else btn.removeAttribute('aria-current');
  }
}

async function renderCurrent({ keepScroll = false } = {}) {
  if (!authed || !viewHost) return;
  renderSeq += 1;
  const seq = renderSeq;
  const route = currentRoute();
  updateTabs(route.id);

  const scrollY = window.scrollY;
  const ctx = {
    stale: () => seq !== renderSeq || !authed,
    reload: () => renderCurrent({ keepScroll: true }),
  };

  if (!keepScroll) mount(viewHost, h('div', { class: 'loading', text: 'در حال بارگذاری…' }));
  try {
    await route.render(viewHost, ctx);
  } catch (err) {
    if (err instanceof ApiError && err.status === 401) return;
    if (!ctx.stale()) {
      mount(viewHost, h('div', { class: 'page' }, h('div', { class: 'card empty' },
        h('p', { text: err.message || 'بارگذاری با خطا روبه‌رو شد' }),
        h('button', { class: 'btn', type: 'button', onClick: () => renderCurrent() }, 'تلاش دوباره'))));
    }
    return;
  }
  if (keepScroll && !ctx.stale()) window.scrollTo(0, scrollY);
}

async function enterApp() {
  const me = await api.me();
  state.username = me.username;
  authed = true;
  startIdleWatch(() => showLock('به دلیل عدم فعالیت، برنامه قفل شد'));
  renderShell();
  await renderCurrent();
}

// ---------- Global events ----------

window.addEventListener('session:expired', () => {
  if (authed) showLock('نشست منقضی شد؛ دوباره وارد شوید');
});
window.addEventListener('hashchange', () => { if (authed) renderCurrent(); });
bus.addEventListener('data:changed', () => { if (authed) renderCurrent({ keepScroll: true }); });

window.addEventListener('keydown', (event) => {
  const isK = event.code === 'KeyK' || String(event.key).toLowerCase() === 'k';
  if (authed && isK && (event.ctrlKey || event.metaKey)) {
    event.preventDefault();
    openSearch();
  }
});

// ---------- Boot ----------

async function boot() {
  if (getToken()) {
    try {
      await enterApp();
      return;
    } catch {
      /* fall through to lock screen */
    }
  }
  showLock();
}

boot();
export { openUnit };
