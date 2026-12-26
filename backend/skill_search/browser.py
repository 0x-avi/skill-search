"""The Chromium windows behind the scraper, driven by Playwright.

Public pages open in a hidden browser. Signing in, and searching while signed in, happen in a
visible window with its own profile, so the user types their password into LinkedIn and not here.
"""

from __future__ import annotations

import os
import shutil
import sys
import threading
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Self
from urllib.parse import urlsplit

from playwright.sync_api import (
    BrowserContext,
    Error,
    Playwright,
    Response,
    Route,
    TimeoutError,
    sync_playwright,
)

TIMEOUT = 20_000  # milliseconds
NOT_NEEDED = {"image", "media", "font", "stylesheet"}
SANDBOX = sys.platform != "linux"  # containers rarely allow Chromium's own sandbox
LOGIN_URL = "https://www.linkedin.com/login"
SESSION_COOKIE = "li_at"
# Holds a live LinkedIn session: keep it out of the project and the data folder.
PROFILE = Path(os.getenv("SKILL_SEARCH_PROFILE") or Path.home() / ".skill-search" / "linkedin")
WALL = ("/authwall", "/login", "/uas/login", "/checkpoint")

# The first kind of marker found wins; later ones can also match suggested jobs.
FIND_JOBS = """() => {
  for (const name of ["data-occludable-job-id", "data-job-id"]) {
    const ids = [...document.querySelectorAll(`[${name}]`)].map((e) => e.getAttribute(name))
    const real = ids.filter((id) => /^\\d+$/.test(id))
    if (real.length) return [...new Set(real)]
  }
  const links = document.querySelectorAll('a[href*="/jobs/view/"], a[href*="currentJobId="]')
  const ids = [...links].map((a) => a.href.match(/(?:currentJobId=|\\/jobs\\/view\\/(?:[^/?]*-)?)(\\d+)/)?.[1])
  return [...new Set(ids.filter(Boolean))]
}"""
SHOW_MORE = """() => {
  const all = document.querySelectorAll(
    '[data-occludable-job-id], [data-job-id], a[href*="/jobs/view/"], a[href*="currentJobId="]')
  all[all.length - 1]?.scrollIntoView({ block: "center" })
}"""


class BrowserError(Exception):
    """The page could not be loaded."""


class BrowserMissing(Exception):
    """Chromium could not be started, or its window was closed."""


@dataclass
class Page:
    status: int
    url: str  # after any redirects
    headers: dict[str, str]
    html: str
    job_ids: list[str] = field(default_factory=list)


def is_wall(url: str) -> bool:
    return urlsplit(url).path.startswith(WALL)


def _cannot_start(error: Error) -> BrowserMissing:
    if "Executable doesn't exist" in error.message:
        return BrowserMissing("Chromium is not installed. Run: uv run playwright install chromium")
    if "in use" in error.message or "ProcessSingleton" in error.message:
        return BrowserMissing("The LinkedIn window is already open. Close it and try again")
    return BrowserMissing(f"Chromium could not start: {error.message[:200]}")


def _open_profile(playwright: Playwright, headless: bool) -> BrowserContext:
    PROFILE.mkdir(parents=True, exist_ok=True, mode=0o700)
    return playwright.chromium.launch_persistent_context(
        PROFILE, headless=headless, chromium_sandbox=SANDBOX, locale="en-US", no_viewport=True
    )


# Session


def can_show_windows() -> bool:
    return sys.platform in ("win32", "darwin") or bool(
        os.getenv("DISPLAY") or os.getenv("WAYLAND_DISPLAY")
    )


def _marker() -> Path:
    return PROFILE / "skill-search-signed-in"


def is_signed_in() -> bool:
    return _marker().is_file()


def session_ended() -> None:
    _marker().unlink(missing_ok=True)


def sign_out() -> None:
    """Forget the session on this computer."""
    session_ended()
    if PROFILE.exists():
        shutil.rmtree(PROFILE)


def sign_in(
    cancel: threading.Event, url: str = LOGIN_URL, timeout: float = 600, headless: bool = False
) -> bool:
    """Open a window and wait for the user to sign in. False means they did not."""
    with sync_playwright() as playwright:
        try:
            context = _open_profile(playwright, headless)
        except Error as error:
            raise _cannot_start(error) from error
        try:
            tab = context.pages[0] if context.pages else context.new_page()
            tab.goto(url, timeout=TIMEOUT, wait_until="domcontentloaded")
            deadline = time.monotonic() + timeout
            while time.monotonic() < deadline and not cancel.is_set():
                names = {cookie["name"] for cookie in context.cookies(url)}
                if SESSION_COOKIE in names and not all(is_wall(p.url) for p in context.pages):
                    _marker().touch()
                    return True
                context.pages[0].wait_for_timeout(500)
            return False
        except (Error, IndexError) as error:
            if isinstance(error, IndexError) or "closed" in error.message:
                raise BrowserMissing(
                    "The sign-in window was closed before you signed in"
                ) from error
            raise BrowserMissing("Could not open LinkedIn's sign-in page") from error
        finally:
            try:
                context.close()
            except Error:
                pass  # already closed by the user


# Reading pages


class _Tab:
    def __init__(self, context: BrowserContext):
        self.page = context.pages[0] if context.pages else context.new_page()
        self.response: Response | None = None
        self.page.on("response", self._remember)

    def _remember(self, response: Response) -> None:
        request = response.request
        if request.is_navigation_request() and request.frame == self.page.main_frame:
            self.response = response

    def open(self, url: str, find_jobs: bool = False) -> Page:
        self.response = None
        try:
            try:
                self.page.goto(url, timeout=TIMEOUT, wait_until="domcontentloaded")
            except Error:
                # Chromium reports an error status with an empty body as a failed load.
                if not self.response or self.response.status < 400:
                    raise
            response = self.response
            if not response:
                raise BrowserError("no response")
            if response.status >= 400:
                return Page(response.status, response.url, response.headers, "")
            ids = self._find_jobs() if find_jobs else []
            html = "" if find_jobs else self.page.content()
            return Page(response.status, self.page.url, response.headers, html, ids)
        except TimeoutError as error:
            raise BrowserError("the page took too long") from error
        except Error as error:
            if self.page.is_closed():
                raise BrowserMissing("The browser window was closed") from error
            raise BrowserError(error.message.splitlines()[0][:120]) from error

    def _find_jobs(self, patience: float = 15) -> list[str]:
        """Wait for the results, then scroll until no more of them load."""
        deadline = time.monotonic() + patience
        ids: list[str] = []
        while time.monotonic() < deadline and not is_wall(self.page.url):
            found = self.page.evaluate(FIND_JOBS)
            if found and len(found) == len(ids):
                break
            ids = found
            self.page.evaluate(SHOW_MORE)
            self.page.wait_for_timeout(1000)
        return ids


class Browser:
    """Use as a context manager, from a single thread (Playwright requires it)."""

    def __init__(self, signed_in: bool = False, headless_search: bool = False):
        self.signed_in = signed_in
        self.headless_search = headless_search

    def __enter__(self) -> Self:
        self._playwright = sync_playwright().start()
        self._close = []
        try:
            chromium = self._playwright.chromium.launch(chromium_sandbox=SANDBOX)
            self._close.append(chromium.close)
            context = chromium.new_context(locale="en-US")
            context.route("**/*", self._skip_extras)
            self._public = _Tab(context)
            if self.signed_in:
                window = _open_profile(self._playwright, self.headless_search)
                self._close.append(window.close)
                self._search = _Tab(window)
        except Error as error:
            self.__exit__()
            raise _cannot_start(error) from error
        return self

    def __exit__(self, *_) -> None:
        for close in reversed(self._close):
            try:
                close()
            except Error:
                pass  # already closed by the user
        self._playwright.stop()

    @staticmethod
    def _skip_extras(route: Route) -> None:
        if route.request.resource_type in NOT_NEEDED:
            route.abort()
        else:
            route.continue_()

    def open(self, url: str) -> Page:
        """Open a public page, signed out."""
        return self._public.open(url)

    def search(self, url: str) -> Page:
        """Open a results page in the signed-in window and list its jobs."""
        return self._search.open(url, find_jobs=True)
