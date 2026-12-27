// Condensed, read-only recording on the overview. The full console owns its
// own player and live connection. Only an explicit "Open full replay" uses it.
import { getJSON } from "../api.js";
import { clear, h, svg } from "../dom.js";
import { highlight } from "../highlight.js";
import { getLang, t } from "../i18n.js";
import { featured, inspectTrace } from "../runData.js";
import { loadReplay, session } from "../session.js";
import { attempt } from "../toast.js";

const paths = {
  code: "m8 7-5 5 5 5m8-10 5 5-5 5M14 4l-4 16",
  branch: "M6 4v11a3 3 0 1 0 .01 0M6 12Q17 12 17 8M17 2a3 3 0 1 0 .01 0",
  terminal: "m4 6 6 6-6 6M13 18h7",
  shield: "M12 2l8 3v6q0 7-8 11-8-4-8-11V5zM8 11l3 3 5-5",
  history: "M4 10a8 8 0 1 1 1 7M4 4v6h6m2-3v6l4 2",
  search: "M10 3a7 7 0 1 1-.01 0M15 15l6 6",
  doc: "M6 3h8l5 5v13H6zM14 3v6h5M9 13h7M9 17h5",
  check: "M5 12l4 4L19 6", cross: "m6 6 12 12M6 18 18 6",
  play: "M7 4v16l13-8Z", pause: "M8 5v14M16 5v14",
  previous: "m14 6-6 6 6 6", next: "m10 6 6 6-6 6", external: "M6 18 18 6M6 6h12v12",
  list: "M8 6h12M8 12h12M8 18h12M4 6h.1M4 12h.1M4 18h.1",
};
function icon(name) {
  return svg("svg", { viewBox: "0 0 24 24", "aria-hidden": "true" }, svg("path", { d: paths[name] }));
}
const text = (key, count) => t(`run.${key}`).replace("{n}", count);
const number = (n) => String(n).padStart(2, "0");
const button = (cls, attrs, ...children) => h("button", { type: "button", class: cls, ...attrs }, ...children);

function codeBlock(lines) {
  return h("div", { class: "ri-code" }, lines.map(({ n, code, kind }) =>
    h("div", { class: `ri-line ${kind || ""}` },
      h("span", { "aria-hidden": "true" }, n), h("code", { html: highlight(code, "py") }))));
}

function panel(title, label, ...body) {
  return [
    h("div", { class: "ri-heading" },
      h("strong", {}, icon("doc"), title), h("span", {}, label)),
    ...body,
  ];
}
const note = (key) => h("p", { class: "ri-note" }, text(key));
const command = (value) => h("span", { class: "ri-command" }, h("b", {}, "$"), value);
const terminal = (run) => h("div", { class: "ri-terminal" }, command(run.command),
  h("strong", { class: "ri-ok" }, icon("check"), run.summary));
const row = (key, value, cls = "") => h("div", { class: "ri-row" }, h("span", {}, key), h("span", { class: cls }, value));

function pageDemo(examples, view) {
  const options = examples.map(({ items, size }, i) =>
    h("option", { value: i }, text(items.length === 1 ? "singleItem" : "exampleOption", items.length)
      .replace("{size}", size)));
  const picker = h("select", { "aria-label": text("example"), onchange: draw }, options);
  const output = h("div", { class: "ri-pages", "aria-live": "polite" });
  picker.selectedIndex = view.input;
  function draw() {
    view.input = picker.selectedIndex;
    const { pages, complete } = examples[view.input];
    function strip(after) {
      const n = after ? pages.length : complete;
      return h("div", { class: "ri-strip" }, h("span", {}, text(after ? "fixed" : "original")),
        h("div", {}, pages.map((batch, i) => {
          const affected = i >= complete;
          const dropped = affected && !after;
          return h("span", { class: affected ? (after ? "gained" : "dropped") : "",
            title: dropped ? text("dropped") : null },
            dropped ? h("span", { class: "ri-sr" }, text("dropped")) : null,
            batch.map((item) => h(dropped ? "s" : "b", {}, item)));
        })),
        h("span", { class: after && n > complete ? "ri-ok" : "" }, text(n === 1 ? "page" : "pages", n)));
    }
    output.replaceChildren(strip(false), strip(true));
  }
  draw();
  return h("div", { class: "ri-example" },
    h("label", {}, h("span", {}, text("example")), picker), output);
}

function repairPanel(data, step, view) {
  if (step === 0) return panel("test_pager.py", text("excerpt"), codeBlock(data.tests), note("note.test"));
  if (step === 3) return panel(text("check"), text("independent"),
    h("div", { class: "ri-logs" }, command(data.verified.command),
      data.names.map((name) => row(name, icon("check"), "ri-ok")),
      h("strong", { class: "ri-ok" }, data.verified.summary)), note("note.verify"));
  const code = codeBlock(data.diff);
  const disclosure = button("ri-link ri-context", { onclick: () => {
    view.context = !view.context;
    setContext();
  } });
  function setContext() {
    code.classList.toggle("compact", !view.context);
    disclosure.setAttribute("aria-expanded", String(view.context));
    disclosure.replaceChildren(text(view.context ? "collapse" : "expand"), icon("next"));
  }
  setContext();
  return panel("pager.py", data.examples.length ? disclosure : text("logic"),
    code,
    data.examples.length ? pageDemo(data.examples, view) : null,
    step === 1 ? note("note.edit") : terminal(data.targeted));
}

function rollbackPanel(data, step) {
  const done = step === 3;
  const files = [
    ...data.restored.map((path) => row(path, text(done ? "restored" : "modified"), done ? "ri-ok" : "")),
    ...data.removed.map((path) => row(path, text(done ? "removed" : "created"), done ? "ri-ok" : "")),
  ];
  return panel(text("checkpoint"), step === 1 ? text("noGit") : text(done ? "after" : "before"),
    h("div", { class: "ri-logs" }, step === 1
      ? [command(data.command), h("pre", { class: "ri-error" }, data.error)] : files),
    step === 2 ? terminal(data.verified) : note(`rollback.${step}.note`));
}

function gatePanel(data, step) {
  const caption = note(`gate.${step}.note`);
  if (step === 0) return panel("stats.py", text("sourceFile"), codeBlock(data.source), caption);
  return panel(text("request"), text("requestMeta"),
    h("div", { class: "ri-logs" }, command(data.command),
      row(text("tool"), data.tool),
      row(text("decision"), text(["", "proposed", "waiting", "denied"][step]), "ri-warn")), caption);
}

function presentation(key, data) {
  switch (key) {
    case "repair": {
      const passed = text("passed", data.verified.count);
      return {
        icons: ["code", "branch", "terminal", "shield"],
        details: [text("read"), "pager.py", passed, passed],
        result: text("tests", data.verified.count), symbol: "check", panel: repairPanel,
      };
    }
    case "rollback":
      return {
        icons: ["terminal", "search", "check", "history"],
        details: [text("edits"), text("noGit"), text("passed", data.verified.count), text("noConflicts")],
        result: text("rollback.result", data.restored.length + data.removed.length), symbol: "history", panel: rollbackPanel,
      };
    case "gate":
      return {
        icons: ["code", "terminal", "shield", "cross"],
        details: ["stats.py", "numpy", text("waiting"), text("denied")],
        result: text("gate.result"), symbol: "shield", panel: gatePanel,
      };
  }
}

const keyEvents = new Set(["tool_call", "tool_result", "permission", "confirm_request", "confirm_resolved", "verify", "undo", "turn_end"]);

// A mark is a recorded event. Buttons occupy the time nearest each of the
// four stops, while the arrow controls can resolve stops milliseconds apart.
function eventTrack(data, segments, labels, seek) {
  const duration = data.duration || 1;
  const position = (event) => Math.max(0, Math.min(1, event.t / duration));
  const ends = data.stops.map((stop, i) => {
    const next = data.stops[i + 1];
    return next ? (position(stop) + position(next)) / 2 : 1;
  });
  segments.forEach((segment, i) => {
    segment.style.width = (ends[i] - (ends[i - 1] || 0)) * 100 + "%";
    segment.title = labels[i] + " · " + data.stops[i].t + " s";
  });
  const ticks = svg("svg", { viewBox: "0 0 800 32", preserveAspectRatio: "none", "aria-hidden": "true" });
  for (const event of data.events) {
    const x = position(event) * 800;
    const h = keyEvents.has(event.type) ? 12 : event.type === "span" ? 8 : 5;
    ticks.append(svg("path", { d: `M${x} ${16 - h}v${h * 2}`, class: h === 12 ? "key" : "" }));
  }
  // Small screens get one scrub target rather than narrow time slices.
  const scrub = h("input", {
    type: "range", class: "ri-scrub", min: 0, max: 1000, step: 1, "aria-label": text("timeline"),
    oninput: () => {
      const nearest = ends.findIndex((end) => end >= scrub.valueAsNumber / 1000);
      seek(nearest < 0 ? ends.length - 1 : nearest);
    },
  });
  const strip = h("div", { class: "ri-segments", title: text("timing") },
    ticks, ticks.cloneNode(true), h("div", { class: "ri-pin" }), segments, scrub);
  return {
    strip,
    update(i) {
      const fraction = position(data.stops[i]);
      strip.style.setProperty("--at", fraction * 100 + "%");
      scrub.value = Math.round(fraction * 1000);
      scrub.setAttribute("aria-valuetext", segments[i].title);
    },
  };
}

function eventLog(host, id, events, selected) {
  const list = h("div", { class: "ri-events" });
  const toggle = h("input", { type: "checkbox", onchange: render });
  const dialog = h("dialog", { class: "ri-log", "aria-labelledby": "ri-log-title" },
    h("header", {}, h("h2", { id: "ri-log-title" }, text("log")),
      h("label", { class: "toggle" }, toggle, text("all")),
      button("ghost", { "aria-label": text("close"), onclick: () => dialog.close() }, icon("cross"))),
    h("p", {}, id + ".jsonl"), list);
  function render() {
    const rows = toggle.checked ? events : events.filter((e) => keyEvents.has(e.type));
    list.scrollTop = 0;
    clear(list).append(...rows.map((event) => {
      const { t, type, data } = event;
      return h("details", { "aria-current": event === selected ? "step" : null },
        h("summary", {}, h("time", {}, t.toFixed(3) + "s"), h("span", {}, type),
          h("small", {}, [data.name, data.action || data.phase || data.choice].filter(Boolean).join(" · ")),
          event === selected ? h("b", {}, text("current")) : null),
        h("pre", {}, JSON.stringify(data, null, 2)));
    }));
    list.querySelector("[aria-current]")?.scrollIntoView({ block: "center", behavior: "instant" });
  }
  host.append(dialog);
  dialog.addEventListener("close", () => dialog.remove(), { once: true });
  dialog.showModal();
  render();
}

function controls(example, data, initialStep, save) {
  const { key, id } = example;
  const info = presentation(key, data);
  const labels = data.stops.map((_, i) => text(`${key}.${i}`));
  const last = labels.length - 1;
  let step = initialStep;
  let timer = null;
  let paused = false;
  const view = exampleViews.get(id) || { input: 0, context: !data.examples?.length };
  if (!data.examples?.[view.input]) view.input = 0;
  if (!data.examples?.length) view.context = true;
  exampleViews.set(id, view);

  const precision = data.stops.some((e, i, stops) => i && e.t - stops[i - 1].t < 0.01) ? 3 : 2;
  const steps = data.stops.map((event, i) => button("ri-step", { onclick: () => seek(i) },
    h("i", {}, icon(info.icons[i])),
    h("span", {}, labels[i], h("small", {}, info.details[i])),
    h("time", {}, event.t.toFixed(precision) + "s")));
  const segments = labels.map((label, i) => button("", { "aria-label": label, onclick: () => seek(i) }));
  const track = eventTrack(data, segments, labels, seek);
  const timestamp = h("time", { class: "ri-clock" });
  const pane = h("section", { class: "ri-pane" });
  const play = button("btn primary ri-play", { onclick: toggle });
  const pos = h("span", { role: "status" });
  const prev = button("btn", { "aria-label": text("previous"), onclick: () => seek(step - 1) }, icon("previous"));
  const next = button("btn", { "aria-label": text("next"), onclick: () => seek(step + 1) }, icon("next"));
  const main = h("div", { class: "ri-window" },
    h("div", { class: "ri-main" },
      h("section", { class: "ri-track" },
        h("div", { class: "ri-heading", title: text("timing") },
          h("strong", {}, icon("branch"), text("timeline")), h("span", {}, `${data.duration.toFixed(2)} s`)),
        h("div", { class: "ri-steps", role: "group", "aria-label": text("timeline") }, steps),
        h("div", { class: "ri-meta" }, h("span", {}, `${data.tools} ${t("traces.tools")}`), h("span", {}, data.meta.model))),
      pane),
    h("div", { class: "ri-player" }, play, timestamp, track.strip,
      h("div", { class: "ri-arrows" }, prev, pos, next)),
    h("div", { class: "ri-result" },
      h("div", {}, h("strong", { class: "ri-ok" }, icon(info.symbol), info.result),
        h("span", {}, text(`${key}.summary`))),
      button("ri-link", { onclick: () => { pause(); eventLog(main, id, data.events, data.stops[step]); } }, text("log"), icon("list"))));
  pane.addEventListener("focusin", pause);
  main.addEventListener("keydown", (event) => {
    if (event.altKey || event.ctrlKey || event.metaKey || event.shiftKey ||
        !event.target.closest(".ri-steps, .ri-segments, .ri-player")) return;
    const offset = event.key === "ArrowLeft" ? -1 : event.key === "ArrowRight" ? 1 : 0;
    if (!offset) return;
    event.preventDefault();
    seek(Math.min(last, Math.max(0, step + offset)));
    if (event.target.closest(".ri-steps")) steps[step].focus();
    else if (event.target.closest(".ri-segments button")) segments[step].focus();
    else if (event.target.disabled) play.focus();
  });
  const recorded = new Date(data.meta.recorded_at);
  const formatted = recorded.toLocaleDateString(getLang() === "zh" ? "zh-CN" : "en-GB", {
    day: "numeric", month: "short", year: "numeric", timeZone: "UTC",
  });
  const footer = h("footer", { class: "ri-footer" },
    h("div", {}, h("time", { datetime: data.meta.recorded_at }, formatted), "·",
      h("a", { class: "ri-link", target: "_blank", rel: "noopener", href: `https://github.com/ALTERLK/keelson/blob/main/demo/traces/${id}.jsonl` },
        text("source"), icon("external"))),
    button("ri-link", { onclick: () => attempt(async () => {
      pause();
      await loadReplay(id);
      location.hash = "#/console";
    }) }, text("full"), icon("next")));

  function paint() {
    steps.forEach((item, i) => {
      item.setAttribute("aria-pressed", String(i === step));
      segments[i].setAttribute("aria-pressed", String(i === step));
    });
    track.update(step);
    timestamp.textContent = data.stops[step].t.toFixed(precision) + " s";
    pane.setAttribute("aria-label", labels[step]);
    pane.replaceChildren(...info.panel(data, step, view).filter(Boolean));
    pos.textContent = `${number(step + 1)} / ${number(last + 1)}`;
    pos.setAttribute("aria-label", labels[step]);
    prev.disabled = step === 0;
    next.disabled = step === last;
    playLabel();
    save(step);
  }
  function playLabel() {
    play.replaceChildren(timer ? icon("pause") : icon("play"),
      timer ? t("replay.pause") : paused ? text("resume") : t("traces.play"));
  }

  function stop() {
    clearTimeout(timer);
    timer = null;
  }
  function pause() {
    if (timer) { stop(); paused = true; playLabel(); }
  }
  function seek(index) {
    stop();
    paused = false;
    step = index;
    paint();
  }
  function tick() {
    // Equal reading time, even when two events arrived milliseconds apart.
    timer = step < last ? setTimeout(() => { step++; tick(); }, 2300) : null;
    paint();
  }
  function toggle() {
    if (timer) return pause();
    if (!paused) step = 0;
    paused = false;
    tick();
  }
  function onVisibility() { if (document.hidden) pause(); }
  document.addEventListener("visibilitychange", onVisibility);
  paint();
  return { main, footer, destroy() {
    stop();
    document.removeEventListener("visibilitychange", onVisibility);
    main.querySelector("dialog")?.close();
  } };
}

// Retain the selected case and stop when switching languages or returning
// from the console. No recording or player state is written to storage.
let selection;
const positions = new Map();
const exampleViews = new Map();

export function mountInspector(host) {
  const available = featured.filter(({ id }) => session.traces.some((r) => r.id === id));
  if (!available.length) return () => {};
  const cache = new Map();
  let current = null;
  let generation = 0;
  const title = h("div", { class: "ri-title" });
  const content = h("div");
  const tabs = available.map((example) => button("", { onclick: () => select(example) },
    h("span", { "aria-hidden": "true" }, example.id.slice(0, 2)), text(`${example.key}.tab`)));
  host.append(h("div", { class: "ri-intro" }, title,
    h("div", { class: "ri-tabs", role: "group", "aria-label": text("recorded") }, tabs)), content);

  async function select(example) {
    const { id, key } = example;
    if (current && selection === id) return;
    const version = ++generation;
    selection = id;
    current?.destroy();
    current = null;
    tabs.forEach((tab, i) => tab.setAttribute("aria-pressed", String(available[i] === example)));
    title.replaceChildren(h("p", { class: "ri-path" },
      icon("branch"), h("span", {}, session.server.live ? text("recorded") : "demo/traces"), h("code", {}, id + ".jsonl")),
      h("h1", {}, text(`${key}.title`)), h("p", {}, text(`${key}.desc`)));
    if (!cache.has(id)) {
      content.replaceChildren(h("div", { class: "ri-placeholder", role: "status" }, t("common.loading")));
      try {
        const data = inspectTrace(example, await getJSON(`traces/${id}`));
        if (version !== generation) return;
        cache.set(id, data);
      } catch {
        if (version !== generation) return;
        content.replaceChildren(h("div", { class: "ri-placeholder", role: "alert" },
          h("p", {}, text("unavailable")), button("btn", { onclick: () => select(example) }, text("retry")),
          h("a", { class: "btn", href: "#/traces" }, t("nav.traces"))));
        return;
      }
    }
    current = controls(example, cache.get(id), positions.get(id) ?? (key === "repair" ? 2 : 3), (step) => positions.set(id, step));
    content.replaceChildren(current.main, current.footer);
  }
  select(available.find(({ id }) => id === selection) || available[0]);
  return () => { generation++; current?.destroy(); };
}
