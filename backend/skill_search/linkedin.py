"""Collect jobs from LinkedIn's public job pages.

A headless Chromium, driven by Playwright, opens the pages LinkedIn shows to visitors who are not
signed in. If the user has signed in, their own window runs the search instead, which lets LinkedIn
apply every filter; each listing is still read from its public page. LinkedIn limits how quickly they can be read; this module waits
between requests, backs off when asked to, and stops (keeping what it has) if told no.
"""

from __future__ import annotations

import re
import threading
from collections.abc import Callable
from urllib.parse import parse_qsl, urlencode, urlsplit

from bs4 import BeautifulSoup, Tag

from .browser import Browser, BrowserError, Page, is_wall, session_ended
from .extract import find_work_model

SEARCH_URL = "https://www.linkedin.com/jobs-guest/jobs/api/seeMoreJobPostings/search"
SIGNED_IN_URL = "https://www.linkedin.com/jobs/search/"
SIGNED_IN_PAGE = 25  # results on each page
DETAIL_URL = "https://www.linkedin.com/jobs-guest/jobs/api/jobPosting/{id}"
# The public pages apply these and quietly ignore every other filter (checked December 2026).
SERVER_FILTERS = {"keywords", "location", "geoId", "distance", "f_TPR", "f_C"}
# So these are checked here instead, against what each listing says.
LOCAL_FILTERS = {
    "f_JT": {
        "F": "Full-time", "P": "Part-time", "C": "Contract", "T": "Temporary",
        "V": "Volunteer", "I": "Internship", "O": "Other",
    },
    "f_E": {
        "1": "Internship", "2": "Entry level", "3": "Associate",
        "4": "Mid-Senior level", "5": "Director", "6": "Executive",
    },
    "f_WT": {"1": "On-site", "2": "Remote", "3": "Hybrid"},
}  # fmt: skip
MAX_RETRIES = 4
MAX_WAIT = 120.0


class Blocked(Exception):
    """LinkedIn refused to serve the page."""


class Cancelled(Exception):
    """The user stopped the run."""


def search_params(url: str) -> dict[str, str]:
    """Read the search out of a LinkedIn jobs URL, or raise ValueError."""
    parts = urlsplit(url.strip())
    host = (parts.hostname or "").lower()
    if parts.scheme != "https" or not (host == "linkedin.com" or host.endswith(".linkedin.com")):
        raise ValueError("Enter a URL that starts with https://www.linkedin.com/jobs/search")
    if not re.fullmatch(r"/jobs/search(-results)?/?", parts.path):
        raise ValueError("That is not a LinkedIn jobs search page")
    params = {
        k: v
        for k, v in parse_qsl(parts.query)
        if k in SERVER_FILTERS or re.fullmatch(r"f_[A-Za-z0-9]+", k)
    }
    if not params:
        raise ValueError("The URL has no search in it. Add keywords, a location or a filter")
    return params


def matches(job: dict, params: dict[str, str]) -> bool:
    """Apply the filters LinkedIn ignores. A listing that does not say is not a match."""
    stated = {
        "f_JT": job.get("employment_type"),
        "f_E": job.get("seniority"),
        "f_WT": find_work_model(f"{job.get('title')}\n{job.get('description')}"),
    }
    for key, names in LOCAL_FILTERS.items():
        wanted = {names[code] for code in params.get(key, "").split(",") if code in names}
        if wanted and stated[key] not in wanted:
            return False
    return True


def _text(node: Tag | None) -> str:
    return " ".join(node.get_text(" ").split()) if node else ""


def parse_cards(html: str) -> list[dict]:
    soup = BeautifulSoup(html, "html.parser")
    jobs = []
    for card in soup.select("[data-entity-urn*='jobPosting:']"):
        job_id = card["data-entity-urn"].rsplit(":", 1)[-1]
        if not job_id.isdigit():
            continue
        time = card.select_one("time")
        jobs.append(
            {
                "id": job_id,
                "title": _text(card.select_one(".base-search-card__title")),
                "company": _text(card.select_one(".base-search-card__subtitle")),
                "location": _text(card.select_one(".job-search-card__location")),
                "posted_date": time.get("datetime") if time else None,
                "url": f"https://www.linkedin.com/jobs/view/{job_id}",
            }
        )
    return jobs


def _description(node: Tag | None) -> str:
    if not node:
        return ""
    for button in node.select("button, icon, svg"):
        button.decompose()
    for br in node.find_all("br"):
        br.replace_with("\n")
    for item in node.find_all("li"):
        item.insert(0, "\n- ")
    for block in node.find_all(["p", "ul", "ol", "div", "h2", "h3", "h4"]):
        block.append("\n")
    lines = [" ".join(line.split()) for line in node.get_text().splitlines()]
    return re.sub(r"\n{3,}", "\n\n", "\n".join(lines)).strip()


def parse_detail(html: str) -> dict:
    """Read one job page. Only includes the fields the page actually has."""
    soup = BeautifulSoup(html, "html.parser")
    criteria = {
        _text(li.select_one("h3")).lower(): _text(li.select_one("span"))
        for li in soup.select(".description__job-criteria-item")
    }
    applicants = _text(soup.select_one("[class*='num-applicants']"))
    count = re.search(r"\d[\d,]*", applicants)
    job = {
        "title": _text(soup.select_one(".topcard__title")),
        "company": _text(soup.select_one(".topcard__org-name-link")),
        "location": _text(soup.select_one(".topcard__flavor--bullet")),
        "applicants": int(count.group().replace(",", "")) if count else None,
        "seniority": criteria.get("seniority level"),
        "employment_type": criteria.get("employment type"),
        "industries": criteria.get("industries"),
        "salary_text": _text(soup.select_one("[class*='compensation__salary']")),
        "description": _description(
            soup.select_one(".show-more-less-html__markup") or soup.select_one(".description__text")
        ),
    }
    return {k: v for k, v in job.items() if v}


class LinkedIn:
    def __init__(
        self,
        delay: float = 3.0,
        cancel: threading.Event | None = None,
        log: Callable[[str], None] = lambda _: None,
        browser: Browser | None = None,
        signed_in: bool = False,
    ):
        self.delay = delay
        self.cancel = cancel or threading.Event()
        self.log = log
        self.signed_in = signed_in
        self.browser = browser or Browser(signed_in)

    def _wait(self, seconds: float) -> None:
        if self.cancel.wait(seconds):
            raise Cancelled

    def _get(self, url: str, params: dict | None = None) -> str | None:
        page = self._open(self.browser.open, url, params)
        return page.html if page else None

    def _open(
        self, visit: Callable[[str], Page], url: str, params: dict | None = None
    ) -> Page | None:
        """Open a page. None means it no longer exists."""
        if params:
            url = f"{url}?{urlencode(params)}"
        self._wait(self.delay)
        reason = ""
        for attempt in range(MAX_RETRIES + 1):
            retry_after = None
            try:
                page = visit(url)
            except BrowserError as error:
                reason = f"Could not reach LinkedIn ({error})"
            else:
                if is_wall(page.url):
                    if self.signed_in:
                        session_ended()
                        raise Blocked("LinkedIn asked you to sign in again")
                    raise Blocked("LinkedIn asked for a sign-in")
                if page.status in (404, 410):
                    return None
                if page.status < 400:
                    return page
                if page.status != 429 and page.status < 500:
                    raise Blocked(f"LinkedIn refused the request (HTTP {page.status})")
                reason = f"LinkedIn is limiting requests (HTTP {page.status})"
                retry_after = page.headers.get("retry-after")
            if attempt < MAX_RETRIES:
                wait = max(self.delay, 5.0) * 2**attempt
                if retry_after and retry_after.isdigit():
                    wait = max(wait, float(retry_after))
                if wait > MAX_WAIT:
                    break
                self.log(f"{reason}. Waiting {wait:.0f} seconds")
                self._wait(wait)
        raise Blocked(f"{reason}. Try again later, or use a longer delay")

    def _results(self, params: dict[str, str], start: int) -> tuple[list[dict], int]:
        """One page of results, and how many results to move on by."""
        query = {**params, "start": str(start)}
        if not self.signed_in:
            cards = parse_cards(self._get(SEARCH_URL, query) or "")
            return cards, len(cards)
        page = self._open(self.browser.search, SIGNED_IN_URL, query)
        cards = [
            {"id": i, "url": f"https://www.linkedin.com/jobs/view/{i}"}
            for i in (page.job_ids if page else [])
        ]
        return cards, SIGNED_IN_PAGE

    def scrape(self, params: dict[str, str], max_jobs: int, on_job: Callable[[dict], None]) -> None:
        """Call on_job for each job found. Raises Blocked or Cancelled if it ends early."""
        seen: set[str] = set()
        start = found = 0
        local = {} if self.signed_in else {k: v for k, v in params.items() if k in LOCAL_FILTERS}
        ignored = [] if self.signed_in else sorted(params.keys() - SERVER_FILTERS - local.keys())
        query = {k: v for k, v in params.items() if k not in local and k not in ignored}
        if ignored:
            self.log(f"Without a sign-in, LinkedIn does not support: {', '.join(ignored)}")
        # Checking filters costs one request per listing, so give up at some point.
        most_checked = max_jobs * 5 if local else max_jobs * 2
        with self.browser:
            while found < max_jobs and len(seen) < most_checked:
                cards, step = self._results(query, start)
                new = [c for c in cards if c["id"] not in seen]
                if not new:
                    self.log("No more results for this search")
                    return
                self.log(f"Found {len(new)} listings, starting at result {start + 1}")
                start += step
                for card in new:
                    if found >= max_jobs or len(seen) >= most_checked:
                        return
                    seen.add(card["id"])
                    page = self._get(DETAIL_URL.format(id=card["id"]))
                    detail = parse_detail(page) if page else {}
                    if not detail.get("description"):
                        self.log(
                            f"Skipped {card.get('title', card['id'])}: the listing has no description"
                        )
                        continue
                    job = {**card, **detail}
                    if not matches(job, local):
                        self.log(f"Skipped {job['title']}: does not state your filters")
                        continue
                    on_job(job)
                    found += 1
            if found < max_jobs:
                self.log(f"Checked {len(seen)} listings and found {found} that match")
