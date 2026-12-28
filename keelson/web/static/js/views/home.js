// Overview page: what Keelson is, an example run, its features and how to install it.

import { getJSON, isStatic } from "../api.js";
import { features, intro, pick, stages } from "../content.js";
import { clear, h, rich } from "../dom.js";
import { t } from "../i18n.js";
import { loadReplay, session } from "../session.js";
import { mountInspector } from "./runInspector.js";

const REPO = "https://github.com/ALTERLK/keelson";
const RELEASES = `${REPO}/releases/latest`;

async function startTour() {
  const trace = session.traces[0];
  if (!trace) { location.hash = "#/console"; return; }
  await loadReplay(trace.id, { guided: true });
  location.hash = "#/console";
}

const external = (href, attrs, ...children) => h("a", { href, target: "_blank", rel: "noopener", ...attrs }, ...children);

function section(title, ...body) {
  return h("section", {}, h("h2", { class: "section-title" }, title), ...body);
}

// How to get Keelson, for a visitor of the hosted page.
function installSection() {
  const [before, after] = t("home.install.windows").split("{releases}");
  return section(t("home.install"),
    h("div", { class: "split-2" },
      h("div", { class: "install" },
        h("h3", {}, "Windows"),
        h("p", {}, rich(before), external(RELEASES, {}, t("home.install.releases")), rich(after)),
        h("p", {}, rich(t("home.install.git")))),
      h("div", { class: "install" },
        h("h3", {}, "Windows, Linux, macOS"),
        h("p", {}, t("home.install.pip")),
        h("pre", { class: "code", tabindex: 0 }, [
          `git clone ${REPO}.git`,
          "cd keelson",
          'pip install -e ".[web,desktop]"',
          `keelson init     # ${t("home.install.init")}`,
          `keelson          # ${t("home.install.terminal")}`,
        ].join("\n")))));
}

// The state of this install, for someone who has it running.
function setupSection(checks) {
  const hasKey = checks.some((check) => check.id === "key" && check.status === "ok");
  return section(t("home.setup.title"),
    h("div", { class: "card" },
      h("p", { class: "card-note" }, t(session.server.live ? "home.setup.live" : hasKey ? "home.setup.replayFlag" : "home.setup.replay")),
      checks.length
        ? h("ul", { class: "checks" }, checks.map((check) =>
            h("li", { class: check.status },
              h("span", { class: "check-mark" }, check.status === "ok" ? "✓" : check.status === "warn" ? "!" : "✗"),
              h("div", {},
                h("div", {}, h("strong", {}, t(`doctor.${check.id}`, check.label)), " ", h("span", { class: "muted" }, check.detail)),
                check.fix ? h("div", { class: "check-fix" }, check.fix) : null))))
        : null,
      session.server.live || hasKey ? null
        : h("pre", { class: "code", tabindex: 0 }, `keelson init      # ${t("home.setup.init")}\nkeelson doctor    # ${t("home.setup.doctor")}`)));
}

function introduction() {
  return h("header", { class: "intro" },
    h("h1", {}, pick(intro)),
    h("div", { class: "intro-actions" },
      isStatic
        ? external(RELEASES, { class: "btn" }, t("home.download"))
        : h("a", { class: "btn", href: "#/console" }, t("home.console")),
      session.traces.length ? h("button", { type: "button", class: "btn", onclick: startTour }, t("home.tour")) : null));
}

export function mount(root) {
  // boot() supplies the list of shipped recordings, then the router remounts us.
  if (session.booting) {
    root.append(h("div", { class: "page muted", role: "status" }, t("common.loading")));
    return () => {};
  }
  const inspector = h("section", { class: "ri" });
  const install = h("div", {}, isStatic ? installSection() : setupSection([]));
  root.append(h("div", { class: "page home" },
    introduction(),
    inspector,
    section(t("home.features"), h("div", { class: "entries" }, features.map((feature) =>
      h("article", { class: "entry" },
        h("h3", {}, pick(feature.name)),
        h("div", {}, h("p", {}, rich(pick(feature.what))), h("p", { class: "entry-how" }, rich(pick(feature.how)))))))),
    install,
    section(t("home.loop"), h("div", { class: "entries" }, stages.map((stage) =>
      h("article", { class: "entry" },
        h("h3", {}, pick(stage.name)),
        h("div", {}, h("p", {}, rich(pick(stage.what))),
          h("p", { class: "entry-how" }, stage.code.map((path) => external(`${REPO}/blob/main/${path}`, {}, h("code", {}, path)))))))))));
  const dispose = mountInspector(inspector);
  inspector.hidden = !inspector.childElementCount;

  let alive = true;
  if (!isStatic) {
    getJSON("doctor").then(({ checks }) => { if (alive) clear(install).append(setupSection(checks)); }).catch(() => {});
  }
  return () => { alive = false; dispose(); };
}
