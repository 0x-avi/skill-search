"""Drive the real Chromium against a small local site."""

import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import ClassVar

import pytest
from skill_search import browser as windows
from skill_search.browser import Browser, BrowserError, BrowserMissing

JOBS = b"""<a href="/jobs/view/999">Suggested</a><ul></ul><script>
const add = (id) => document.querySelector('ul').insertAdjacentHTML(
  'beforeend', `<li data-occludable-job-id="${id}">job</li>`)
setTimeout(() => { add(11); add(12) }, 300)
</script>"""


class Site(BaseHTTPRequestHandler):
    seen: ClassVar[list[str]] = []

    def do_GET(self):
        self.seen.append(self.path)
        status, headers, body = {
            "/ok": (200, {}, b"<li>caf\xc3\xa9<img src='/image.png'></li>"),
            "/limited": (429, {"Retry-After": "7"}, b""),
            "/gone": (404, {}, b"<p>gone</p>"),
            "/moved": (302, {"Location": "/authwall?from=x"}, b""),
            "/authwall?from=x": (200, {}, b"sign in"),
            "/login": (200, {}, b"<script>setTimeout(() => location = '/welcome', 700)</script>"),
            "/welcome": (200, {"Set-Cookie": "li_at=x; Max-Age=999"}, b"hello"),
            "/jobs": (200, {}, JOBS),
        }.get(self.path, (404, {}, b""))
        self.send_response(status)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        for name, value in headers.items():
            self.send_header(name, value)
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *_):
        pass


@pytest.fixture(scope="module")
def site():
    server = ThreadingHTTPServer(("127.0.0.1", 0), Site)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{server.server_port}"
    server.shutdown()
    server.server_close()


@pytest.fixture(scope="module")
def browser():
    try:
        with Browser() as running:
            yield running
    except BrowserMissing as error:
        pytest.skip(str(error))


def test_reads_a_page_without_its_images(browser, site):
    page = browser.open(f"{site}/ok")
    assert page.status == 200
    assert "café" in page.html
    assert "/image.png" not in Site.seen


def test_reports_errors_and_then_carries_on(browser, site):
    limited = browser.open(f"{site}/limited")
    assert (limited.status, limited.headers["retry-after"]) == (429, "7")
    assert browser.open(f"{site}/gone").status == 404
    assert browser.open(f"{site}/ok").status == 200


def test_follows_redirects(browser, site):
    page = browser.open(f"{site}/moved")
    assert (page.status, page.url) == (200, f"{site}/authwall?from=x")


def test_sign_in_is_remembered_until_sign_out(site, tmp_path, monkeypatch):
    monkeypatch.setattr(windows, "PROFILE", tmp_path / "profile")
    assert not windows.is_signed_in()
    # Playwright allows one session per thread, and the browser fixture holds this one.
    results = []

    def run():
        results.append(windows.sign_in(threading.Event(), f"{site}/login", 20, headless=True))
        with Browser(signed_in=True, headless_search=True) as both:
            results.append(both.search(f"{site}/jobs").job_ids)

    thread = threading.Thread(target=run)
    thread.start()
    thread.join(60)
    assert results == [True, ["11", "12"]]
    assert windows.is_signed_in()
    windows.sign_out()
    assert not (tmp_path / "profile").exists()


def test_unreachable(browser):
    with pytest.raises(BrowserError):
        browser.open("http://127.0.0.1:9/")
