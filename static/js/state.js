// Shared UI state and a tiny event bus.

export const state = {
  units: null,
  username: '',
  filters: { search: '', complex: '' },
  queueMonth: null,
};

export const bus = new EventTarget();

export function emit(name, detail) {
  bus.dispatchEvent(new CustomEvent(name, { detail }));
}

export function invalidateData() {
  state.units = null;
  emit('data:changed');
}

export function resetState() {
  state.units = null;
  state.username = '';
  state.filters = { search: '', complex: '' };
  state.queueMonth = null;
}
