import threading
from urllib.parse import parse_qs, urlsplit

import pytest
from skill_search import linkedin
from skill_search.browser import Page
from skill_search.linkedin import Blocked, Cancelled, LinkedIn, parse_detail, search_params


def card(i):
    return f"""<li><div data-entity-urn="urn:li:jobPosting:{i}">
      <h3 class="base-search-card__title"> Engineer {i} </h3>
      <h4 class="base-search-card__subtitle"><a>Acme</a></h4>
      <span class="job-search-card__location">Pune, India</span>
      <time datetime="2026-12-01">3 weeks ago</time></div></li>"""


DETAIL = """<h2 class="topcard__title">Python Engineer</h2>
<a class="topcard__org-name-link x">Acme &amp; Co</a>
<span class="topcard__flavor topcard__flavor--bullet">Pune, India</span>
<span class="num-applicants__caption topcard__flavor--bullet">1,250 applicants</span>
<div class="description__text"><div class="show-more-less-html__markup">
Intro<br><ul><li>Use <b>Python</b></li><li>Use SQL</li></ul></div><button>Show more</button></div>
<ul><li class="description__job-criteria-item"><h3>Employment type</h3><span>Full-time</span></li>
</ul>"""


class FakeBrowser:
    def __init__(self, handler):
        self.open = self.search = handler

    def __enter__(self):
        return self

    def __exit__(self, *_):
        pass


def client(handler, **kwargs):
    return LinkedIn(delay=0, browser=FakeBrowser(handler), **kwargs)


@pytest.fixture(autouse=True)
def no_waiting(monkeypatch):
    waits = []

    def wait(self, seconds):
        waits.append(seconds)
        if self.cancel.is_set():
            raise Cancelled

    monkeypatch.setattr(LinkedIn, "_wait", wait)
    return waits


def site(total):
    def handler(url):
        if "seeMore" in url:
            start = int(parse_qs(urlsplit(url).query)["start"][0])
            cards = (card(i) for i in range(start, min(start + 10, total)))
            return Page(200, url, {}, "".join(cards))
        return Page(200, url, {}, DETAIL)

    return handler


def test_search_params():
    url = "https://www.linkedin.com/jobs/search/?currentJobId=1&f_WT=3%2C2&keywords=eng&origin=X"
    assert search_params(url) == {"f_WT": "3,2", "keywords": "eng"}


@pytest.mark.parametrize(
    "url",
    [
        "http://www.linkedin.com/jobs/search/?keywords=a",
        "https://evil-linkedin.com/jobs/search/?keywords=a",
        "https://linkedin.com.evil.com/jobs/search/?keywords=a",
        "https://www.linkedin.com/feed/?keywords=a",
        "https://www.linkedin.com/jobs/search/",
    ],
)
def test_search_params_rejects(url):
    with pytest.raises(ValueError):
        search_params(url)


def test_parse_detail():
    job = parse_detail(DETAIL)
    assert job["company"] == "Acme & Co"
    assert job["location"] == "Pune, India"
    assert job["applicants"] == 1250
    assert job["employment_type"] == "Full-time"
    assert "- Use Python\n" in job["description"]
    assert "Show more" not in job["description"]


def test_reads_every_page_then_stops():
    jobs = []
    client(site(23)).scrape({"keywords": "x"}, 100, jobs.append)
    assert [int(j["id"]) for j in jobs] == list(range(23))


def test_respects_max_jobs():
    jobs = []
    client(site(50)).scrape({"keywords": "x"}, 12, jobs.append)
    assert len(jobs) == 12


@pytest.mark.parametrize(
    ("params", "count"),
    [({"f_JT": "F"}, 23), ({"f_JT": "C,P"}, 0), ({"f_WT": "2"}, 0), ({"f_JT": "F", "f_E": "4"}, 0)],
)
def test_checks_the_filters_linkedin_ignores(params, count):
    jobs = []
    client(site(23)).scrape({"keywords": "x", **params}, 100, jobs.append)
    assert len(jobs) == count


def test_signed_in_search_leaves_filtering_to_linkedin():
    searches, jobs = [], []

    def handler(url):
        if "/jobs/search/" not in url:
            return Page(200, url, {}, DETAIL)
        query = parse_qs(urlsplit(url).query)
        searches.append(query)
        start = int(query["start"][0])
        return Page(200, url, {}, "", [str(i) for i in range(start, min(start + 25, 30))])

    params = {"keywords": "x", "f_E": "4", "f_EA": "true"}
    client(handler, signed_in=True).scrape(params, 100, jobs.append)
    assert len(jobs) == 30
    assert jobs[0]["title"] == "Python Engineer"
    assert (searches[0]["f_E"], searches[0]["f_EA"]) == (["4"], ["true"])


def test_filtering_has_a_limit():
    log = []
    client(site(10_000), log=log.append).scrape({"keywords": "x", "f_JT": "C"}, 4, print)
    assert "Checked 20 listings" in log[-1]


def test_backs_off_then_recovers(no_waiting):
    url = "https://www.linkedin.com/x"
    answers = iter([Page(429, url, {"retry-after": "30"}, ""), Page(200, url, {}, "ok")])
    assert client(lambda _: next(answers))._get(url) == "ok"
    assert 30 in no_waiting


def test_gives_up_when_still_limited():
    calls = []

    def handler(url):
        calls.append(url)
        return Page(429, url, {}, "")

    with pytest.raises(Blocked, match="limiting"):
        client(handler)._get("https://www.linkedin.com/x")
    assert len(calls) == linkedin.MAX_RETRIES + 1


def test_sign_in_wall_is_not_retried():
    def handler(_):
        return Page(200, "https://www.linkedin.com/authwall?x=1", {}, "sign in")

    with pytest.raises(Blocked, match="sign-in"):
        client(handler)._get("https://www.linkedin.com/x")


def test_cancel():
    cancel = threading.Event()
    jobs = []

    def on_job(job):
        jobs.append(job)
        cancel.set()

    with pytest.raises(Cancelled):
        client(site(50), cancel=cancel).scrape({"keywords": "x"}, 50, on_job)
    assert len(jobs) == 1
