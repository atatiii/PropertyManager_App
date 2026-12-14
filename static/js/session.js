// Session token lives only in sessionStorage, so closing the tab locks the app.

const TOKEN_KEY = 'pm_token';
const IDLE_LIMIT_MS = 30 * 60 * 1000;
const IDLE_CHECK_MS = 15 * 1000;

export function getToken() {
  try { return sessionStorage.getItem(TOKEN_KEY); } catch { return null; }
}

export function setToken(token) {
  sessionStorage.setItem(TOKEN_KEY, token);
}

export function clearToken() {
  try { sessionStorage.removeItem(TOKEN_KEY); } catch { /* storage unavailable */ }
}

let lastActivity = Date.now();
let idleTimer = null;
let activityHandler = null;
const ACTIVITY_EVENTS = ['pointerdown', 'keydown', 'wheel', 'touchstart', 'mousemove'];

export function startIdleWatch(onIdle) {
  stopIdleWatch();
  lastActivity = Date.now();
  let lastMark = 0;
  activityHandler = () => {
    const now = Date.now();
    if (now - lastMark > 1000) {
      lastMark = now;
      lastActivity = now;
    }
  };
  for (const ev of ACTIVITY_EVENTS) window.addEventListener(ev, activityHandler, { passive: true });
  // Interval + timestamp (not one long timeout) so sleeping laptops still lock on wake.
  idleTimer = setInterval(() => {
    if (Date.now() - lastActivity >= IDLE_LIMIT_MS) onIdle();
  }, IDLE_CHECK_MS);
}

export function stopIdleWatch() {
  if (idleTimer) clearInterval(idleTimer);
  idleTimer = null;
  if (activityHandler) {
    for (const ev of ACTIVITY_EVENTS) window.removeEventListener(ev, activityHandler);
    activityHandler = null;
  }
}
