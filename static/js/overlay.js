// Overlay stack (Esc closes the top-most), focus trap, modal builder and toasts.

import { h } from './dom.js';

const stack = [];

export function registerOverlay(close) {
  const entry = { close };
  stack.push(entry);
  return () => {
    const i = stack.indexOf(entry);
    if (i >= 0) stack.splice(i, 1);
  };
}

export function closeAllOverlays() {
  for (const entry of [...stack].reverse()) entry.close();
}

window.addEventListener('keydown', (event) => {
  if (event.key === 'Escape' && stack.length > 0) {
    event.preventDefault();
    stack[stack.length - 1].close();
  }
});

const FOCUSABLE = 'a[href], button:not([disabled]), input:not([disabled]), select:not([disabled]), textarea:not([disabled]), [tabindex]:not([tabindex="-1"])';

export function trapFocus(container) {
  const handler = (event) => {
    if (event.key !== 'Tab') return;
    const items = [...container.querySelectorAll(FOCUSABLE)].filter((el) => el.offsetParent !== null);
    if (items.length === 0) return;
    const first = items[0];
    const last = items[items.length - 1];
    if (event.shiftKey && document.activeElement === first) {
      event.preventDefault();
      last.focus();
    } else if (!event.shiftKey && document.activeElement === last) {
      event.preventDefault();
      first.focus();
    }
  };
  container.addEventListener('keydown', handler);
  return () => container.removeEventListener('keydown', handler);
}

// Generic modal: returns { el, body, close }.
export function openModal({ title, content, size = '', onClose, initialFocus } = {}) {
  const previouslyFocused = document.activeElement;
  let closed = false;

  const closeBtn = h('button', { class: 'btn ghost small', type: 'button', 'aria-label': 'بستن', onClick: () => close() }, '✕');
  const body = h('div', { class: 'modal-body' }, content);
  const dialog = h(
    'div',
    { class: `modal ${size}`.trim(), role: 'dialog', 'aria-modal': 'true', 'aria-label': title || 'پنجره' },
    title ? h('div', { class: 'modal-head' }, h('h2', { text: title }), closeBtn) : null,
    body,
  );
  const backdrop = h('div', {
    class: 'backdrop',
    onMousedown: (event) => { if (event.target === backdrop) close(); },
  }, dialog);

  document.body.appendChild(backdrop);
  const unregister = registerOverlay(() => close());
  const releaseTrap = trapFocus(dialog);

  function close() {
    if (closed) return;
    closed = true;
    releaseTrap();
    unregister();
    backdrop.remove();
    if (onClose) onClose();
    if (previouslyFocused && previouslyFocused.focus) previouslyFocused.focus();
  }

  const target = initialFocus ? dialog.querySelector(initialFocus) : dialog.querySelector(FOCUSABLE);
  if (target) target.focus();
  return { el: dialog, body, close };
}

export function toast(message, tone = '') {
  const host = document.getElementById('toasts');
  if (!host) return;
  const el = h('div', { class: `toast ${tone}`.trim(), text: message });
  host.appendChild(el);
  setTimeout(() => el.remove(), 4200);
}
