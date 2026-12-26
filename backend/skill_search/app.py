"""The web API, which also serves the built interface."""

from __future__ import annotations

import argparse
import base64
import binascii
import json
import os
import secrets
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Literal
from urllib.parse import urlsplit

from dotenv import load_dotenv
from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field
from starlette.concurrency import run_in_threadpool

from . import browser, linkedin, llm, storage, tasks

load_dotenv()

DIST = Path(__file__).resolve().parents[2] / "frontend" / "dist"
MAX_UPLOAD = 25 * 1024 * 1024
LOCAL = {"localhost", "127.0.0.1", "::1"}


@asynccontextmanager
async def lifespan(_: FastAPI):
    yield
    await run_in_threadpool(tasks.stop_all)


app = FastAPI(title="Skill Search", lifespan=lifespan)


def password() -> str:
    return os.getenv("SKILL_SEARCH_PASSWORD", "")


def signed_in(header: str) -> bool:
    """Check an HTTP Basic header. Any user name is accepted."""
    scheme, _, encoded = header.partition(" ")
    if scheme.lower() != "basic":
        return False
    try:
        given = base64.b64decode(encoded, validate=True).partition(b":")[2]
    except (binascii.Error, ValueError):
        return False
    return secrets.compare_digest(given, password().encode())


@app.middleware("http")
async def guard(request: Request, call_next):
    """With a password the app can be hosted; without one it only answers this computer."""
    if request.url.path == "/healthz":
        return await call_next(request)
    host = request.headers.get("host", "")
    origin = request.headers.get("origin")
    if password():
        same_site = not origin or urlsplit(origin).netloc.lower() == host.lower()
    else:
        if urlsplit(f"//{host}").hostname not in LOCAL:
            return JSONResponse({"detail": "Set SKILL_SEARCH_PASSWORD to host this app"}, 400)
        same_site = not origin or urlsplit(origin).hostname in LOCAL
    if not same_site:
        return JSONResponse({"detail": "Requests from other sites are not allowed"}, 403)
    if password() and not signed_in(request.headers.get("authorization", "")):
        return JSONResponse(
            {"detail": "Sign in to continue"},
            401,
            {"WWW-Authenticate": 'Basic realm="Skill Search", charset="UTF-8"'},
        )
    return await call_next(request)


@app.exception_handler(ValueError)
async def bad_value(_: Request, error: ValueError):
    return JSONResponse({"detail": str(error)}, 400)


@app.exception_handler(FileNotFoundError)
async def missing(_: Request, __: FileNotFoundError):
    return JSONResponse({"detail": "That file does not exist"}, 404)


@app.exception_handler(tasks.Busy)
async def busy(_: Request, error: tasks.Busy):
    return JSONResponse({"detail": str(error)}, 409)


class ScrapeRequest(BaseModel):
    url: str
    name: str
    max_jobs: int = Field(50, ge=1, le=500)
    delay: float = Field(3, ge=2, le=60)
    signed_in: bool = False


class ParseRequest(BaseModel):
    file: str
    provider: Literal["rules", "groq", "ollama"] = "rules"
    model: str = ""
    api_key: str | None = None
    api_base: str | None = None
    separator: str = storage.SEPARATOR
    delay: float = Field(2, ge=0, le=300)


class ModelsRequest(BaseModel):
    provider: Literal["groq", "ollama"]
    api_key: str | None = None
    api_base: str | None = None


@app.get("/healthz")
def health():
    return {"ok": True}


@app.get("/api/files")
def files():
    return storage.list_files()


@app.get("/api/files/download")
def download(id: str):
    path = storage.resolve(id)
    return FileResponse(path, filename=path.name)


@app.get("/api/files/rows")
def rows(id: str):
    path = storage.resolve(id)
    if path.suffix.lower() != ".csv":
        raise ValueError("Parse this file before charting it")
    return storage.read_parsed(path.read_text(encoding="utf-8-sig"))


@app.get("/api/files/preview")
def preview(id: str, separator: str = storage.SEPARATOR):
    jobs = storage.read_raw(storage.resolve(id), separator)
    keys = ("title", "company", "location")
    return {"count": len(jobs), "jobs": [{k: j.get(k) for k in keys} for j in jobs[:5]]}


@app.post("/api/files")
async def upload(name: str, request: Request):
    suffix = Path(name).suffix.lower()
    if suffix not in storage.TYPES:
        raise ValueError("Choose a .json, .txt or .csv file")
    body = bytearray()
    async for chunk in request.stream():
        body += chunk
        if len(body) > MAX_UPLOAD:
            raise HTTPException(413, "The file is larger than 25 MB")

    def save() -> str:
        try:
            text = body.decode("utf-8-sig")
        except UnicodeDecodeError as error:
            raise ValueError("The file is not UTF-8 text") from error
        if suffix == ".csv":
            storage.read_parsed(text)
        elif suffix == ".json":
            try:
                data = json.loads(text)
            except json.JSONDecodeError as error:
                raise ValueError("The file is not valid JSON") from error
            if not isinstance(data, list) or not all(isinstance(job, dict) for job in data):
                raise ValueError("The JSON file must be a list of jobs")
        path = storage.new_path("uploads", Path(name).stem, suffix)
        path.write_text(text, encoding="utf-8", newline="")
        return storage.file_id(path)

    return {"id": await run_in_threadpool(save)}


@app.post("/api/models")
def models(request: ModelsRequest):
    return llm.list_models(request.provider, request.api_key, request.api_base)


def can_sign_in() -> bool:
    """The window opens where the app runs, so only offer it to someone at that computer."""
    return not password() and browser.can_show_windows()


@app.get("/api/linkedin")
def linkedin_session():
    return {"available": can_sign_in(), "signed_in": can_sign_in() and browser.is_signed_in()}


@app.post("/api/linkedin", status_code=202)
def linkedin_sign_in():
    if not can_sign_in():
        raise ValueError("Signing in only works when the app runs on your own computer")
    return tasks.start_sign_in().view()


@app.delete("/api/linkedin")
def linkedin_sign_out():
    tasks.sign_out()
    return linkedin_session()


@app.post("/api/scrapes", status_code=202)
def scrape(request: ScrapeRequest):
    params = linkedin.search_params(request.url)
    if request.signed_in and not linkedin_session()["signed_in"]:
        raise ValueError("Sign in to LinkedIn first")
    return tasks.start_scrape(
        params, request.name, request.max_jobs, request.delay, request.signed_in
    ).view()


@app.post("/api/parses", status_code=202)
def parse(request: ParseRequest):
    if request.provider != "rules" and not request.model.strip():
        raise ValueError("Choose a model")
    return tasks.start_parse(
        request.file, request.provider, request.model.strip(), request.api_key,
        request.api_base, request.separator, request.delay,
    ).view()  # fmt: skip


def _task(task_id: str) -> tasks.Task:
    if task := tasks.TASKS.get(task_id):
        return task
    raise HTTPException(404, "That run no longer exists")


@app.get("/api/tasks")
def all_tasks():
    return [task.view() for task in list(tasks.TASKS.values())]


@app.get("/api/tasks/{task_id}")
def task(task_id: str):
    return _task(task_id).view()


@app.get("/api/tasks/{task_id}/rows")
def task_rows(task_id: str):
    return list(_task(task_id).rows)


@app.post("/api/tasks/{task_id}/stop")
def stop(task_id: str):
    found = _task(task_id)
    found.cancel.set()
    return found.view()


if DIST.is_dir():
    app.mount("/", StaticFiles(directory=DIST, html=True), name="interface")


def main() -> None:
    import uvicorn

    parser = argparse.ArgumentParser(prog="skill-search")
    parser.add_argument("--host", default=os.getenv("HOST") or "127.0.0.1")
    parser.add_argument("--port", type=int, default=int(os.getenv("PORT") or 8000))
    args = parser.parse_args()
    if args.host not in LOCAL and not password():
        parser.error("Set SKILL_SEARCH_PASSWORD before making the app reachable by others")
    if not DIST.is_dir():
        print("The interface is not built yet. Run: npm --prefix frontend run build")
    # One process on purpose: running tasks are kept in memory.
    uvicorn.run(app, host=args.host, port=args.port)
