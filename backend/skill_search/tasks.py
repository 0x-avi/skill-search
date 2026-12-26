"""Run scrapes and parses in the background and report on their progress."""

from __future__ import annotations

import logging
import threading
import time
import uuid
from collections.abc import Callable
from dataclasses import dataclass, field

from . import browser, extract, llm, storage
from .browser import BrowserMissing
from .linkedin import Blocked, Cancelled, LinkedIn

logger = logging.getLogger(__name__)


@dataclass
class Task:
    kind: str
    total: int
    id: str = field(default_factory=lambda: uuid.uuid4().hex)
    status: str = "running"  # running, done, stopped, failed
    failed: int = 0
    message: str = ""
    file: str | None = None
    log: list[str] = field(default_factory=list)
    rows: list[dict] = field(default_factory=list)
    started: float = field(default_factory=time.time)
    ended: float | None = None
    cancel: threading.Event = field(default_factory=threading.Event)
    thread: threading.Thread | None = None

    def say(self, text: str) -> None:
        self.log.append(f"{time.strftime('%H:%M:%S')}  {text}")

    def view(self) -> dict:
        return {
            "id": self.id, "kind": self.kind, "status": self.status, "total": self.total,
            "done": len(self.rows), "failed": self.failed, "message": self.message,
            "file": self.file, "log": self.log[-200:],
            "elapsed": (self.ended or time.time()) - self.started,
        }  # fmt: skip


TASKS: dict[str, Task] = {}
_lock = threading.Lock()


class Busy(Exception):
    pass


NAMES = {"scrape": "search", "parse": "parse", "signin": "LinkedIn sign-in"}
USES_LINKEDIN = {"scrape", "signin"}  # they share one browser profile


def check_free(kind: str) -> None:
    kinds = USES_LINKEDIN if kind in USES_LINKEDIN else {kind}
    for task in list(TASKS.values()):
        if task.kind in kinds and task.status == "running":
            raise Busy(f"A {NAMES[task.kind]} is already running. Stop it first")


def start(task: Task, work: Callable[[Task], None]) -> Task:
    with _lock:
        check_free(task.kind)
        for old in [t.id for t in TASKS.values() if t.status != "running"][:-10]:
            del TASKS[old]
        TASKS[task.id] = task

    def run() -> None:
        status, message = "failed", ""
        try:
            work(task)
            status = "done"
        except Cancelled:
            status, message = "stopped", "Stopped"
        except (Blocked, BrowserMissing) as error:
            message = str(error)
        except Exception as error:  # a background thread must always report back
            logger.exception("%s failed", task.kind)
            message = f"{type(error).__name__}: {error}"[:300]
        if message:
            task.say(message)
        task.message = message
        task.ended = time.time()
        task.status = status

    task.thread = threading.Thread(target=run, daemon=True)
    task.thread.start()
    return task


def stop_all(timeout: float = 8) -> None:
    """Let running work save what it has before the server shuts down."""
    running = [t for t in list(TASKS.values()) if t.status == "running"]
    for task in running:
        task.cancel.set()
    deadline = time.monotonic() + timeout
    for task in running:
        if task.thread:
            task.thread.join(max(0, deadline - time.monotonic()))


def start_sign_in() -> Task:
    def work(task: Task) -> None:
        task.say("Sign in to LinkedIn in the window that opened")
        if browser.sign_in(task.cancel):
            task.say("Signed in")
        elif task.cancel.is_set():
            raise Cancelled
        else:
            raise Blocked("The sign-in window closed after 10 minutes")

    return start(Task("signin", 1), work)


def sign_out() -> None:
    with _lock:
        check_free("signin")
        browser.sign_out()


def start_scrape(
    params: dict[str, str], name: str, max_jobs: int, delay: float, signed_in: bool = False
) -> Task:
    storage.safe_name(name)

    def work(task: Task) -> None:
        def on_job(job: dict) -> None:
            task.rows.append(job)
            task.say(f"{job['title']} at {job['company']}")

        client = LinkedIn(delay=delay, cancel=task.cancel, log=task.say, signed_in=signed_in)
        try:
            client.scrape(params, max_jobs, on_job)
        finally:
            if task.rows:
                path = storage.new_path("scrapes", name, ".json")
                storage.write_raw(path, task.rows)
                task.file = storage.file_id(path)
                task.say(f"Saved {len(task.rows)} jobs to {task.file}")

    return start(Task("scrape", max_jobs), work)


def start_parse(
    file: str, provider: str, model: str, api_key: str | None, api_base: str | None,
    separator: str, delay: float,
) -> Task:  # fmt: skip
    path = storage.resolve(file)
    jobs = storage.read_raw(path, separator)
    if not jobs:
        raise ValueError("That file has no jobs in it")
    lm = None if provider == "rules" else llm.make_lm(provider, model, api_key, api_base)

    def work(task: Task) -> None:
        parse = extract.extract if lm is None else llm.make_parser(lm)
        in_a_row = 0
        try:
            for index, job in enumerate(jobs):
                if task.cancel.is_set() or (lm and index and task.cancel.wait(delay)):
                    raise Cancelled
                try:
                    row = storage.normalise(parse(job))
                except Exception as error:
                    task.failed += 1
                    in_a_row += 1
                    task.say(f"Job {index + 1} failed: {str(error)[:200]}")
                    if in_a_row >= 5:
                        raise Blocked(
                            "Stopped after 5 failures in a row. Check the model"
                        ) from error
                    continue
                in_a_row = 0
                task.rows.append(row)
                if lm:
                    task.say(f"{row['job_title']} at {row['company']}")
        finally:
            if task.rows:
                output = storage.new_path("parsed", path.stem, ".csv")
                storage.write_parsed(output, task.rows)
                task.file = storage.file_id(output)
                task.say(f"Saved {len(task.rows)} rows to {task.file}")

    return start(Task("parse", len(jobs)), work)
