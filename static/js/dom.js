// Safe DOM builder. Text is always set through textContent / text nodes,
// never through innerHTML, so database-sourced strings cannot inject markup.

const SAFE_ATTRS = new Set([
  'id', 'type', 'placeholder', 'title', 'role', 'tabindex', 'for', 'name', 'min', 'max', 'step',
  'autocomplete', 'dir', 'lang', 'colspan', 'rowspan', 'alt', 'accept', 'inputmode', 'maxlength',
  'scope', 'rel', 'download',
]);

const SAFE_HREF = /^(#|\/(?!\/)|blob:)/;
const SAFE_SRC = /^(blob:|data:image\/)/;

function appendChildren(parent, children) {
  for (const child of children) {
    if (child === null || child === undefined || child === false) continue;
    if (Array.isArray(child)) {
      appendChildren(parent, child);
    } else if (child instanceof Node) {
      parent.appendChild(child);
    } else {
      parent.appendChild(document.createTextNode(String(child)));
    }
  }
}

export function h(tag, props, ...children) {
  const el = document.createElement(tag);
  let deferredValue;
  let hasDeferredValue = false;

  for (const [key, val] of Object.entries(props || {})) {
    if (val === null || val === undefined || val === false) continue;

    if (key === 'class') {
      el.className = val;
    } else if (key === 'text') {
      el.textContent = String(val);
    } else if (key === 'dataset') {
      for (const [dk, dv] of Object.entries(val)) el.dataset[dk] = String(dv);
    } else if (key === 'style' && typeof val === 'object') {
      for (const [sk, sv] of Object.entries(val)) el.style.setProperty(sk, String(sv));
    } else if (key.startsWith('on') && typeof val === 'function') {
      el.addEventListener(key.slice(2).toLowerCase(), val);
    } else if (key === 'value') {
      deferredValue = val;
      hasDeferredValue = true;
    } else if (key === 'checked' || key === 'disabled' || key === 'selected' || key === 'hidden' || key === 'readOnly') {
      el[key] = Boolean(val);
    } else if (key === 'href') {
      if (SAFE_HREF.test(String(val))) el.setAttribute('href', String(val));
    } else if (key === 'src') {
      if (SAFE_SRC.test(String(val))) el.setAttribute('src', String(val));
    } else if (SAFE_ATTRS.has(key) || key.startsWith('aria-') || key.startsWith('data-')) {
      el.setAttribute(key, val === true ? '' : String(val));
    }
  }

  appendChildren(el, children);
  if (hasDeferredValue) el.value = String(deferredValue);
  return el;
}

export function mount(parent, ...children) {
  const frag = document.createDocumentFragment();
  appendChildren(frag, children);
  parent.replaceChildren(frag);
}

export function fragment(...children) {
  const frag = document.createDocumentFragment();
  appendChildren(frag, children);
  return frag;
}
