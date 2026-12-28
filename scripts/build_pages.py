"""Export the web console as a static, replay-only site (for GitHub Pages).

The console reads everything through ``getJSON(name)``. Served by
``keelson web`` that is ``/api/<name>``; here the same JSON is written to
``data/<name>.json`` next to a copy of the static files, and ``index.html`` is
marked ``static`` so the front end reads from there. No server is involved, so
the hosted page can only replay recorded traces.

    python scripts/build_pages.py            # writes ./site
    python scripts/build_pages.py --out dist
"""

from __future__ import annotations

import argparse
import json
import re
import shutil
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from keelson.web import data  # noqa: E402
from keelson.web.recorder import list_traces, load_trace  # noqa: E402
from keelson.web.server import STATIC_DIR  # noqa: E402

LIVE_META = '<meta name="keelson-mode" content="live">'
STATIC_META = '<meta name="keelson-mode" content="static">'

# Keep the public URL, preview and replay instructions out of local installations.
PAGES_URL = "https://alterlk.github.io/keelson/"
DESCRIPTION = (
    "Recorded runs of Keelson, a coding agent with a Windows desktop app and a command line. "
    "Inspect its commands, file changes and test results, and see it undo edits made through PowerShell."
)
PAGES_META = f"""<meta name="description" content="{DESCRIPTION}">
  <link rel="canonical" href="{PAGES_URL}">
  <meta property="og:type" content="website">
  <meta property="og:title" content="Keelson · Coding agent replays">
  <meta property="og:description" content="{DESCRIPTION}">
  <meta property="og:url" content="{PAGES_URL}">
  <meta property="og:image" content="{PAGES_URL}social-preview.png">
  <meta property="og:image:width" content="1600">
  <meta property="og:image:height" content="900">
  <meta property="og:image:alt" content="The overview page with a recorded run: one undo restores stats.py and removes the two new files.">
  <meta name="twitter:card" content="summary_large_image">
  <noscript><style>body > .app {{ display: none; }}</style></noscript>"""

NOSCRIPT = """<noscript>
    <div class="page" role="main">
      <h1>Keelson · Coding agent replays</h1>
      <p>A coding agent uses PowerShell to write a report, back up <code>stats.py</code> and edit the original.
        One <code>/undo</code> restores the file and removes the report and backup.</p>
      <p>Enable JavaScript to replay the recorded commands and inspect the file changes.</p>
      <p><a href="https://github.com/ALTERLK/keelson">View Keelson on GitHub</a></p>
    </div>
  </noscript>"""


def _write_json(path: Path, value) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, ensure_ascii=False), encoding="utf-8", newline="\n")


def build(out: Path) -> dict[str, int]:
    if out.exists():
        shutil.rmtree(out)
    shutil.copytree(STATIC_DIR, out, ignore=shutil.ignore_patterns("__pycache__"))
    shutil.copyfile(ROOT / "docs" / "assets" / "pages-preview.png", out / "social-preview.png")

    index = out / "index.html"
    html = index.read_text(encoding="utf-8")
    if LIVE_META not in html:
        raise SystemExit("index.html no longer carries the keelson-mode meta tag")
    html, count = re.subn(r'<meta name="description"[^>]*>', PAGES_META, html)
    if count != 1 or "<body>" not in html:
        raise SystemExit("expected one description and a body in index.html")
    html = html.replace(LIVE_META, STATIC_META).replace("<body>", f"<body>\n  {NOSCRIPT}", 1)
    index.write_text(html, encoding="utf-8", newline="\n")

    traces = list_traces([data.DEMO_TRACES_DIR])
    if not traces:
        raise SystemExit("no traces under demo/traces — the hosted demo would be empty")
    _write_json(out / "data" / "traces.json", traces)
    for row in traces:
        _write_json(out / "data" / "traces" / f"{row['id']}.json", load_trace(data.DEMO_TRACES_DIR / f"{row['id']}.jsonl"))

    bench = data.bench_overview()
    lineages = data.evolution_lineages()
    _write_json(out / "data" / "bench.json", bench)
    _write_json(out / "data" / "evolution.json", lineages)
    _write_json(out / "data" / "casestudy.json", data.case_study())
    _write_json(out / "data" / "perf.json", data.perf_summary([data.DEMO_TRACES_DIR]))

    (out / ".nojekyll").write_text("", encoding="utf-8")  # serve files as they are
    return {"traces": len(traces), "lineages": len(lineages), "bench": int(bool(bench.get("available")))}


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--out", default="site")
    args = parser.parse_args()
    out = (ROOT / args.out).resolve()
    counts = build(out)
    files = sum(1 for p in out.rglob("*") if p.is_file())
    print(f"built {out.relative_to(ROOT)}: {files} files, {counts['traces']} traces, {counts['lineages']} lineages")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
