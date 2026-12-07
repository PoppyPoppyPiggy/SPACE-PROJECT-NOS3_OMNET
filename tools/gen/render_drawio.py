#!/usr/bin/env python3
"""Renders a draw.io file to PNG (headless Chromium + the official draw.io viewer).

    python3 tools/gen/render_drawio.py docs/diagrams/ot_target.drawio --page 0 -o out.png

Meant for making previews without draw.io desktop. The viewer script is fetched from
https://viewer.diagrams.net/js/viewer-static.min.js, so an Internet connection is needed.
"""
import argparse
import html
import json
import sys
from pathlib import Path

from playwright.sync_api import sync_playwright

VIEWER = "https://viewer.diagrams.net/js/viewer-static.min.js"
TIMEOUT_MS = 120000   # time limit for fetching the viewer script and drawing the diagram


def render(drawio: Path, out: Path, page: int, scale: float) -> None:
    xml = drawio.read_text(encoding="utf-8")
    cfg = {"xml": xml, "page": page, "highlight": "none", "nav": False, "toolbar": "",
           "lightbox": False, "resize": True, "border": 20}
    doc = f"""<!doctype html><html><head><meta charset="utf-8">
<style>body{{margin:0;background:#ffffff}}</style></head><body>
<div class="mxgraph" style="max-width:none" data-mxgraph="{html.escape(json.dumps(cfg))}"></div>
<script src="{VIEWER}"></script></body></html>"""
    with sync_playwright() as p:
        browser = p.chromium.launch()
        pg = browser.new_page(viewport={"width": 1600, "height": 1000}, device_scale_factor=scale)
        errors = []
        pg.on("pageerror", lambda e: errors.append(str(e)))
        pg.set_content(doc, wait_until="networkidle", timeout=TIMEOUT_MS)
        pg.wait_for_selector("div.mxgraph svg", timeout=TIMEOUT_MS)
        pg.wait_for_timeout(1500)
        pg.locator("div.mxgraph svg").first.screenshot(path=str(out))
        browser.close()
    if errors:
        print("page errors:", *errors, sep="\n  ", file=sys.stderr)


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("drawio", type=Path)
    ap.add_argument("-o", "--out", type=Path, required=True)
    ap.add_argument("--page", type=int, default=0)
    ap.add_argument("--scale", type=float, default=1.5)
    args = ap.parse_args()
    render(args.drawio, args.out, args.page, args.scale)
    print(args.out)
    return 0


if __name__ == "__main__":
    sys.exit(main())
