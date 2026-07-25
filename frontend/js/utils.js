/* ─────────────────────────────────────────────────────────────
   Compliance Intelligence — utils.js
   Global API Layer, Shared Helpers, Error Boundary & Toast System
───────────────────────────────────────────────────────────── */

const API = (window.location.protocol === 'file:' ? 'http://localhost:8000' : window.location.origin);
window.API = API;

const $ = id => document.getElementById(id);
const $$ = sel => document.querySelectorAll(sel);

function safeExec(fn, label) {
  try {
    return fn();
  } catch (err) {
    console.error(`[Compliance Engine] Error in ${label || 'module'}:`, err);
    toast(err.message || 'Component warning encountered.', 'warning');
  }
}

function escHtml(str) {
  if (!str) return '';
  return String(str).replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;').replace(/"/g, '&quot;');
}
// dashboard.js calls this name — keep both so neither call site breaks.
const escapeHtml = escHtml;
window.escapeHtml = escapeHtml;

function fmtDate(isoStr) {
  if (!isoStr) return '';
  try {
    const d = new Date(isoStr);
    return d.toLocaleDateString('en-US', { month: 'short', day: 'numeric', year: 'numeric' });
  } catch (e) {
    return isoStr;
  }
}

function sleep(ms) {
  return new Promise(resolve => setTimeout(resolve, ms));
}

function toast(msg, type = 'info') {
  const container = $('toast-container');
  if (!container) return;
  const t = document.createElement('div');
  t.className = `toast toast-${type}`;
  t.textContent = msg;
  container.appendChild(t);
  setTimeout(() => {
    t.style.opacity = '0';
    t.style.transform = 'translateY(10px)';
    setTimeout(() => t.remove(), 300);
  }, 3500);
}

/* Mouse Move Event Listener Placeholder to eliminate any ReferenceError */
function handleRootMouseMove(e) {
  if (window.AppState && typeof window.AppState.onMouseMove === 'function') {
    window.AppState.onMouseMove(e);
  }
}
window.handleRootMouseMove = handleRootMouseMove;
