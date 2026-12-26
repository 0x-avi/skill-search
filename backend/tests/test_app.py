import json
import sys
import time

import pytest
from fastapi.testclient import TestClient
from skill_search import browser, llm, storage, tasks
from skill_search.app import app, main

JOBS = [
    {
        "id": "1",
        "title": "Python Developer",
        "company": "Acme",
        "location": "Pune",
        "description": "3+ years of Python and SQL",
        "url": "https://www.linkedin.com/jobs/view/1",
    },
    {"id": "2", "title": "=cmd()", "company": "Beta", "description": "React"},
]


@pytest.fixture
def api(tmp_path, monkeypatch):
    monkeypatch.setattr(storage, "DATA_DIR", tmp_path)
    monkeypatch.delenv("SKILL_SEARCH_PASSWORD", raising=False)
    tasks.TASKS.clear()
    return TestClient(app, base_url="http://localhost")


def finish(api, task):
    for _ in range(200):
        task = api.get(f"/api/tasks/{task['id']}").json()
        if task["status"] != "running":
            return task
        time.sleep(0.02)
    raise AssertionError("the task never finished")


def upload(api, name, content):
    return api.post("/api/files", params={"name": name}, content=content)


def test_upload_parse_and_read(api):
    file = upload(api, "my jobs.json", json.dumps(JOBS)).json()["id"]
    task = finish(api, api.post("/api/parses", json={"file": file}).json())
    assert (task["status"], task["done"], task["failed"]) == ("done", 2, 0)
    rows = api.get("/api/files/rows", params={"id": task["file"]}).json()
    assert rows[0]["domain_specific_skills"] == ["Python", "SQL"]
    assert rows[0]["min_experience"] == 3
    assert rows[1]["job_title"] == "cmd()"  # not a spreadsheet formula


def test_files_are_never_overwritten(api):
    first, second = (upload(api, "a.json", "[]").json()["id"] for _ in range(2))
    assert first != second


@pytest.mark.parametrize("bad", ["../secret.csv", "C:/Windows/win.ini", "missing.csv"])
def test_cannot_leave_the_data_folder(api, tmp_path, bad):
    (tmp_path.parent / "secret.csv").write_text("company,job_title\n")
    for path in ("rows", "download", "preview"):
        assert api.get(f"/api/files/{path}", params={"id": bad}).status_code == 404


@pytest.mark.parametrize(
    ("name", "content"),
    [
        ("a.exe", "x"),
        ("a.csv", "x,y\n1,2"),
        ("a.json", "{"),
        ("a.json", "{}"),
        ("a.txt", b"\xff\xfe"),
    ],
)
def test_bad_uploads(api, name, content):
    assert upload(api, name, content).status_code == 400


def test_other_sites_are_refused(api):
    assert api.get("/api/files", headers={"origin": "https://evil.com"}).status_code == 403
    assert api.get("/api/files", headers={"host": "evil.com"}).status_code == 400


def test_hosted_copy_needs_the_password(api, monkeypatch):
    monkeypatch.setenv("SKILL_SEARCH_PASSWORD", "pässword")
    hosted = TestClient(app, base_url="https://jobs.example.com")
    assert hosted.get("/healthz").status_code == 200
    for path in ("/", "/api/files", "/docs", "/openapi.json"):
        assert hosted.get(path).status_code == 401
    for header in ("Basic !!!", "Bearer x", "Basic", "Basic eA=="):
        assert hosted.get("/api/files", headers={"authorization": header}).status_code == 401
    assert hosted.get("/api/files", auth=("me", "wrong")).status_code == 401
    good = ("me", "pässword".encode())
    assert hosted.get("/api/files", auth=good).status_code == 200
    for origin, status in (("https://jobs.example.com", 200), ("https://evil.com", 403)):
        answer = hosted.get("/api/files", auth=good, headers={"origin": origin})
        assert answer.status_code == status


def test_sign_in_is_not_offered_when_hosted(api, monkeypatch):
    monkeypatch.setenv("SKILL_SEARCH_PASSWORD", "x")
    assert api.get("/api/linkedin", auth=("me", "x")).json() == {
        "available": False,
        "signed_in": False,
    }
    assert api.post("/api/linkedin", auth=("me", "x")).status_code == 400


def test_signed_in_search_needs_a_session(api, monkeypatch, tmp_path):
    monkeypatch.setattr(browser, "PROFILE", tmp_path / "profile")
    body = {
        "url": "https://www.linkedin.com/jobs/search/?keywords=a",
        "name": "x",
        "signed_in": True,
    }
    assert api.post("/api/scrapes", json=body).status_code == 400


def test_will_not_open_up_without_a_password(monkeypatch):
    monkeypatch.delenv("SKILL_SEARCH_PASSWORD", raising=False)
    monkeypatch.setattr(sys, "argv", ["skill-search", "--host", "0.0.0.0"])
    with pytest.raises(SystemExit):
        main()


def test_shutting_down_saves_a_running_scrape(api, monkeypatch):
    def scrape(self, params, max_jobs, on_job):
        on_job(JOBS[0])
        self._wait(30)

    monkeypatch.setattr(tasks.LinkedIn, "scrape", scrape)
    url = "https://www.linkedin.com/jobs/search/?keywords=python"
    with api:
        task = api.post("/api/scrapes", json={"url": url, "name": "x"}).json()
    ended = tasks.TASKS[task["id"]]
    assert ended.status == "stopped"
    assert storage.resolve(ended.file).is_file()


def test_old_csv_quirks():
    rows = storage.read_parsed(
        "company,job_title,number_of_employeees,min_salary\nA,Dev,51-200,None\n"
        "company,job_title,number_of_employeees,min_salary\nB,Dev,Not specified,20.0\n"
    )
    assert [r["company"] for r in rows] == ["A", "B"]
    assert [r["number_of_employees"] for r in rows] == ["51-200", None]
    assert [r["min_salary"] for r in rows] == [None, 20]
    assert storage.split_skills("C#, .NET, Go.") == ["C#", ".NET", "Go"]


def test_scrape_saves_what_it_has_when_blocked(api, monkeypatch):
    def scrape(self, params, max_jobs, on_job):
        on_job(JOBS[0])
        raise tasks.Blocked("LinkedIn is limiting requests")

    monkeypatch.setattr(tasks.LinkedIn, "scrape", scrape)
    url = "https://www.linkedin.com/jobs/search/?keywords=python"
    task = finish(api, api.post("/api/scrapes", json={"url": url, "name": "x"}).json())
    assert (task["status"], task["message"]) == ("failed", "LinkedIn is limiting requests")
    assert api.get("/api/files/preview", params={"id": task["file"]}).json()["count"] == 1


def test_ai_parser_keeps_stated_facts():
    from dspy.utils import DummyLM

    answer = dict.fromkeys(storage.COLUMNS, "null")
    answer.update(
        company="Wrong Name",
        job_title="Junior Python Engineer",
        domain="Web",
        domain_specific_skills='["Python"]',
        min_experience="3",
    )
    row = llm.make_parser(DummyLM([answer]))(JOBS[0])
    assert row["company"] == "Acme"
    assert row["job_title"] == "Junior Python Engineer"
    assert row["domain_specific_skills"] == ["Python"]
    assert row["education"] is None


def test_ai_parse_stops_after_repeated_failures(api, monkeypatch):
    def broken(_):
        def parse(job):
            raise RuntimeError("bad key")

        return parse

    monkeypatch.setattr(llm, "make_lm", lambda *a: object())
    monkeypatch.setattr(llm, "make_parser", broken)
    file = upload(api, "a.json", json.dumps(JOBS * 10)).json()["id"]
    body = {"file": file, "provider": "ollama", "model": "m", "delay": 0}
    task = finish(api, api.post("/api/parses", json=body).json())
    assert (task["status"], task["failed"]) == ("failed", 5)
