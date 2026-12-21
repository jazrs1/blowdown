"""Screenshots of the site at 1440 and 390 px in every state worth looking at. Starts its own server.
  python scripts/site_shots.py [out_dir]      default out_dir: data/shots (not in git)
Needs `pip install playwright` and Chrome. States: the whole page, the map in three views, and the map with the pieces it
depends on taken away (no WebGL, no map data, no Leaflet) and the charts without their data."""
import functools
import http.server
import sys
import threading
from pathlib import Path

from playwright.sync_api import sync_playwright

SITE = Path(__file__).parents[1] / "site"
SIZES = {"1440": (1440, 900, False), "390": (390, 844, True)}
STATES = {   # name: (section, query, blocked requests, WebGL)
    "page": (None, "", (), True), "map": ("#map-section", "", (), True), "map-nisar": ("#map-section", "?view=nisar", (), True),
    "map-compare": ("#map-section", "?view=compare", (), True), "map-no-webgl": ("#map-section", "", (), False),
    "map-no-data": ("#map-section", "", ("/data/",), True), "map-no-leaflet": ("#map-section", "", ("leaflet.js",), True),
    "charts-no-data": ("#storm", "", ("charts.json", "results.json"), True)}


class Quiet(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *a):
        pass


def main(out):
    out.mkdir(parents=True, exist_ok=True)
    srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), functools.partial(Quiet, directory=SITE))
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    failed = False
    with sync_playwright() as p:
        for webgl in (True, False):
            b = p.chromium.launch(channel="chrome", args=["--use-angle=swiftshader", "--enable-unsafe-swiftshader"] if webgl else ["--disable-gpu", "--disable-3d-apis"])
            for size, (w, h, phone) in SIZES.items():
                for name, (section, query, block, gl) in STATES.items():
                    if gl != webgl:
                        continue
                    ctx = b.new_context(viewport={"width": w, "height": h}, is_mobile=phone, has_touch=phone, reduced_motion="reduce")
                    pg, errors = ctx.new_page(), []
                    pg.on("pageerror", lambda e, errors=errors: errors.append(str(e)))
                    if block:
                        pg.route(lambda u, block=block: any(x in u for x in block), lambda r: r.abort())
                    pg.goto(f"http://127.0.0.1:{srv.server_port}/{query}")
                    # walk down the page once so that lazy parts load and fade in
                    pg.evaluate("async () => { for (let y = 0; y < document.body.scrollHeight; y += 600) { scrollTo({top: y, behavior: 'instant'}); await new Promise(r => setTimeout(r, 80)); } scrollTo({top: 0, behavior: 'instant'}); }")
                    if section:
                        pg.evaluate("s => document.querySelector(s).scrollIntoView({behavior: 'instant'})", section)
                    pg.wait_for_timeout(2500)
                    pg.screenshot(path=out / f"{name}-{size}.png", full_page=section is None)
                    wide = pg.evaluate("document.documentElement.scrollWidth > innerWidth")
                    failed |= bool(errors or wide)
                    print(f"{name}-{size}", "wider than the screen" if wide else "", *errors, sep="  ")
                    ctx.close()
            b.close()
    srv.shutdown()
    sys.exit(failed)


if __name__ == "__main__":
    main(Path(sys.argv[1] if len(sys.argv) > 1 else "data/shots"))
