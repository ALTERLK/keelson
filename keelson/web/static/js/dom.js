// Tiny DOM helpers — the whole "framework" this front end uses.

/**
 * h("div", {class: "x", onclick: fn}, child, ...) -> HTMLElement
 * Strings become text nodes, so untrusted text can never be parsed as HTML.
 */
export function h(tag, attrs, ...children) {
  const el = document.createElement(tag);
  for (const [key, value] of Object.entries(attrs || {})) {
    if (value === null || value === undefined || value === false) continue;
    if (key === "class") el.className = value;
    else if (key === "html") el.innerHTML = value; // only for output of markdown.js, which escapes first
    else if (key.startsWith("on")) el.addEventListener(key.slice(2), value);
    else if (value === true) el.setAttribute(key, "");
    else el.setAttribute(key, value);
  }
  append(el, children);
  return el;
}

function append(el, children) {
  for (const child of children) {
    if (child === null || child === undefined || child === false) continue;
    if (Array.isArray(child)) append(el, child);
    else el.append(child instanceof Node ? child : document.createTextNode(String(child)));
  }
}

/** Text with `code spans`, as an array of nodes. */
export function rich(text) {
  return String(text || "").split("`").map((part, i) => (i % 2 ? h("code", {}, part) : part));
}

const SVG_NS = "http://www.w3.org/2000/svg";

export function svg(tag, attrs, ...children) {
  const el = document.createElementNS(SVG_NS, tag);
  for (const [key, value] of Object.entries(attrs || {})) {
    if (value === null || value === undefined || value === false) continue;
    el.setAttribute(key, value);
  }
  for (const child of children.flat()) {
    if (child === null || child === undefined || child === false) continue;
    el.append(child instanceof Node ? child : document.createTextNode(String(child)));
  }
  return el;
}

const ESCAPES = { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" };

export function escapeHtml(text) {
  return String(text).replace(/[&<>"']/g, (ch) => ESCAPES[ch]);
}

export function clear(el) {
  while (el.firstChild) el.removeChild(el.firstChild);
  return el;
}

export function fmtCount(n) {
  n = Number(n) || 0;
  if (n >= 1_000_000) return (n / 1_000_000).toFixed(1) + "M";
  if (n >= 1000) return (n / 1000).toFixed(1) + "k";
  return String(n);
}

export function fmtPct(x, digits = 1) {
  return (Number(x) * 100).toFixed(digits) + "%";
}

export function fmtDuration(seconds) {
  if (seconds === null || seconds === undefined) return "";
  if (seconds < 1) return Math.round(seconds * 1000) + " ms";
  if (seconds < 59.95) return seconds.toFixed(1) + " s";
  const whole = Math.round(seconds);
  return Math.floor(whole / 60) + " min " + (whole % 60) + " s";
}

// One shared tooltip, driven by a `data-tip` attribute on any element. It follows
// the mouse; keyboard focus, Enter and a tap open it next to the element, where it
// stays until the element loses focus, Escape, or a click somewhere else.
export function installTooltips() {
  const tip = document.getElementById("tooltip");
  let current = null;
  let pinned = false;

  function hide() {
    current?.removeAttribute("aria-describedby");
    current = null;
    pinned = false;
    tip.hidden = true;
  }

  function show(target, pin, { x, above, below }) {
    if (target !== current) {
      hide();
      current = target;
      target.setAttribute("aria-describedby", tip.id);
      tip.textContent = target.dataset.tip;
      tip.hidden = false;
    }
    pinned = pin;
    const { width, height } = tip.getBoundingClientRect();
    const y = below + height > window.innerHeight ? above - height : below;
    tip.style.transform = `translate(${Math.max(8, Math.min(x, window.innerWidth - width - 8))}px, ${Math.max(8, y)}px)`;
  }

  const beside = (el) => { const box = el.getBoundingClientRect(); return { x: box.left, above: box.top - 8, below: box.bottom + 8 }; };
  const tipOf = (event) => event.target.closest?.("[data-tip]");

  document.addEventListener("pointermove", (event) => {
    if (current && !current.isConnected) hide();   // redrawn while its text was showing
    const target = tipOf(event);
    if (!target) { if (!pinned) hide(); return; }
    if (event.pointerType === "touch" || (pinned && target === current)) return;
    show(target, false, { x: event.clientX + 14, above: event.clientY - 14, below: event.clientY + 14 });
  });
  document.addEventListener("focusin", (event) => {
    const target = tipOf(event);
    if (target?.matches(":focus-visible")) show(target, true, beside(target));
  });
  document.addEventListener("focusout", hide);
  document.addEventListener("click", (event) => {
    const target = tipOf(event);
    if (target && !(pinned && target === current)) show(target, true, beside(target)); else hide();
  });
  document.addEventListener("keydown", (event) => { if (event.key === "Escape") hide(); });
}
