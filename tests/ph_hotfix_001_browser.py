"""Run: PH_CHROMIUM_PATH=/path/to/chromium python tests/ph_hotfix_001_browser.py
Use --baseline on b5ab680 to reproduce the original UI markup and date mismatch.
"""
import argparse
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
import os
from pathlib import Path
from threading import Thread

from playwright.sync_api import sync_playwright, expect

parser = argparse.ArgumentParser()
parser.add_argument("--baseline", action="store_true")
args = parser.parse_args()
root = Path(__file__).resolve().parents[1]

class QuietHandler(SimpleHTTPRequestHandler):
    def log_message(self, *_):
        pass

with ThreadingHTTPServer(("127.0.0.1", 0), partial(QuietHandler, directory=root)) as http, sync_playwright() as pw:
    Thread(target=http.serve_forever, daemon=True).start()
    origin = f"http://127.0.0.1:{http.server_port}"
    browser = pw.chromium.launch(executable_path=os.getenv("PH_CHROMIUM_PATH"),
                                 args=["--no-sandbox", "--disable-dev-shm-usage"])
    print("Chromium", browser.version)
    for width, touch in ((1440, False), (390, True), (820, True)):
        context = browser.new_context(viewport={"width": width, "height": 900}, has_touch=touch,
                                      is_mobile=touch, locale="pl-PL", service_workers="block")
        context.route("**/*", lambda route: route.continue_() if route.request.url.startswith(origin + "/") else route.abort())
        # Test-only visibility into the IIFE. Do not alter production scripts on disk.
        script = (root / "v3/app.js").read_text().replace(
            "\ninit();", "\nObject.assign(window,{openEditor,openDetails,gameRow,gameTile,readForm,parseRelease,state});\ninit();")
        context.route(lambda url: url.split("?")[0] == origin + "/v3/app.js", lambda route: route.fulfill(content_type="text/javascript", body=script))
        page = context.new_page()
        page.set_default_timeout(5000)
        errors = []
        page.on("pageerror", lambda exc: errors.append(str(exc)))
        page.goto(origin + "/v3/?demo=1")
        control = page.locator("#mobile-nav .add-mobile" if width < 681 else "#add")
        (control.tap if touch else control.click)()
        expect(page.locator("#editor")).to_be_visible()
        select = page.locator("#game-platform")
        if args.baseline:
            assert select.evaluate("(e) => e.tagName") == "INPUT"
            assert select.input_value() == "PS5"
            assert select.evaluate("(e) => [...e.list.options].filter(o => o.value.toLowerCase().includes(e.value.toLowerCase())).map(o=>o.value)") == ["PS5"]
            page.locator("#editor-cancel").click()
            page.evaluate("openEditor({title:'Baseline',platform:'PS5',release_date:'2027-03-15',delivery_date:'2027-03-16'})")
            expect(page.locator("#game-date")).to_have_value("2027-03-15")
            assert page.locator("#hub-delivery-date").get_attribute("type") == "date"
            assert page.evaluate("gameRow({title:'Baseline',platform:'PS5',release_date:'2027-03-15',delivery_date:'2027-03-16'}).innerText").find("Dostawa: 2027-03-16") >= 0
            print(f"BASELINE {width}: INPUT+datalist with PS5 prefilled; ISO text for release, locale-driven delivery picker; ISO delivery in row")
            context.close()
            continue
        assert select.evaluate("(e) => e.tagName") == "SELECT"
        platforms = [["PS5", "PlayStation 5"], ["Xbox", "Xbox"], ["PC", "PC"],
                     ["Switch", "Nintendo Switch"], ["NS2", "Nintendo Switch 2"]]
        assert select.locator("option").evaluate_all("(opts) => opts.map(o => [o.value,o.textContent])") == platforms
        expect(page.locator("#editor input[id^=game-platform]")).to_have_count(0)
        if touch:
            select.tap()
            select.select_option("NS2")
        else:
            select.focus()
            select.press("End")
            select.press("Enter")
        expect(select).to_have_value("NS2")
        page.locator("#game-title").fill("Test hotfix")
        page.locator("#game-date").fill("29-02-2027")
        page.locator("#game-save").click()
        expect(page.locator("#editor-error")).to_contain_text("Nieprawidłowa data")
        page.locator("#game-date").fill("15-03-2027")
        page.locator("#hub-delivery-date").fill("2027-03-16")
        payload = page.evaluate("readForm()")
        assert (payload["platform"], payload["release_date"], payload["delivery_date"]) == ("NS2", "2027-03-15", "2027-03-16")
        page.locator("#game-save").click()
        expect(page.locator("#editor")).to_be_hidden()
        g = page.evaluate("state.games.find(g => g.title==='Test hotfix')")
        assert g["release_date"] == "2027-03-15"
        assert g["delivery_date"] == "2027-03-16"
        for render in ("gameRow", "gameTile"):
            result = page.evaluate("([r,g]) => ({gameRow,gameTile}[r])(g).textContent", [render, g])
            assert "15-03-2027" in result and "Dostawa: 16-03-2027" in result
        page.evaluate("g => openDetails(g)", g)
        expect(page.locator("#details-body")).to_contain_text("15-03-2027")
        expect(page.locator("#details-body")).to_contain_text("Dostawa: 16-03-2027")
        page.get_by_role("button", name="Edytuj", exact=True).click()
        expect(page.locator("#game-date")).to_have_value("15-03-2027")
        page.locator("#game-date").fill("2027-Q2")
        assert page.evaluate("readForm().release_date") == "2027-Q2"
        page.locator("#editor-cancel").click()
        # Seed an existing unsupported platform; do not make it available for new records.
        page.evaluate("state.games.find(g=>g.title==='Test hotfix').platform='PS4'; openEditor(state.games.find(g=>g.title==='Test hotfix'))")
        expect(select).to_have_value("PS4")
        expect(select.locator("option[data-legacy]")).to_have_text("PS4 (zapisana platforma)")
        expect(select.locator("option")).to_have_count(6)
        page.locator("#game-date").fill("2027-Q2")
        page.locator("#game-save").click()
        expect(page.locator("#editor")).to_be_hidden()
        assert page.evaluate("state.games.find(g=>g.title==='Test hotfix').platform") == "PS4"
        (control.tap if touch else control.click)()
        expect(select).to_have_value("PS5")
        expect(select.locator("option[data-legacy]")).to_have_count(0)
        assert select.locator("option").evaluate_all("(opts) => opts.map(o => [o.value,o.textContent])") == platforms
        page.locator("#editor-cancel").click()
        page.evaluate("openEditor(state.games.find(g=>g.title==='Test hotfix'))")
        select.select_option("Switch")
        page.locator("#game-save").click()
        expect(page.locator("#editor")).to_be_hidden()
        assert page.evaluate("state.games.find(g=>g.title==='Test hotfix').platform") == "Switch"
        page.evaluate("openEditor(state.games.find(g=>g.title==='Test hotfix'))")
        expect(select).to_have_value("Switch")
        expect(select.locator("option")).to_have_count(5)
        assert page.evaluate("['5.3.2027','05-03-2027','2027-03-05'].every(x=>parseRelease(x).iso==='2027-03-05')")
        assert not errors, errors
        print(f"PASS {width}: native select, exact five options, preserve/change old platform, exact dates ISO in payload, DD-MM-YYYY in UI, invalid day and quarter")
        context.close()
    browser.close()
    http.shutdown()
