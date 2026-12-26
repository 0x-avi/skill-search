"""Read and write the files in the data folder."""

from __future__ import annotations

import csv
import io
import json
import math
import os
import re
from pathlib import Path

from .extract import COLUMNS, parse_text_block

DATA_DIR = Path(os.getenv("SKILL_SEARCH_DATA") or Path(__file__).resolve().parents[2] / "data")
SEPARATOR = "-" * 80
TYPES = {".csv": "parsed", ".json": "raw", ".txt": "raw"}
NUMBERS = {
    "min_experience", "max_experience", "weeks_since_posting", "min_salary", "max_salary",
    "no_of_applicants",
}  # fmt: skip
EMPTY = {"", "none", "nan", "null", "n/a", "not specified", "not mentioned", "unknown"}


def safe_name(name: str) -> str:
    stem = re.sub(r"[^\w-]+", "-", name.strip(), flags=re.ASCII).strip("-")[:80]
    if not stem:
        raise ValueError("Enter a file name with letters or numbers in it")
    return f"{stem}-file" if re.fullmatch(r"(?i)con|prn|aux|nul|com\d|lpt\d", stem) else stem


def resolve(file_id: str) -> Path:
    path = (DATA_DIR / file_id).resolve()
    if not path.is_relative_to(DATA_DIR.resolve()) or path.suffix.lower() not in TYPES:
        raise FileNotFoundError(file_id)
    if not path.is_file():
        raise FileNotFoundError(file_id)
    return path


def new_path(folder: str, name: str, suffix: str) -> Path:
    """A path that does not exist yet, so nothing is ever overwritten."""
    directory = DATA_DIR / folder
    directory.mkdir(parents=True, exist_ok=True)
    stem = safe_name(name)
    path, n = directory / f"{stem}{suffix}", 2
    while path.exists():
        path, n = directory / f"{stem}-{n}{suffix}", n + 1
    return path


def file_id(path: Path) -> str:
    return path.resolve().relative_to(DATA_DIR.resolve()).as_posix()


def list_files() -> list[dict]:
    files = []
    for path in DATA_DIR.rglob("*") if DATA_DIR.exists() else []:
        if path.is_file() and path.suffix.lower() in TYPES:
            stat = path.stat()
            files.append(
                {
                    "id": file_id(path),
                    "kind": TYPES[path.suffix.lower()],
                    "size": stat.st_size,
                    "modified": stat.st_mtime,
                }
            )
    return sorted(files, key=lambda f: f["modified"], reverse=True)


def read_raw(path: Path, separator: str = SEPARATOR) -> list[dict]:
    text = path.read_text(encoding="utf-8-sig")
    if path.suffix.lower() == ".json":
        jobs = json.loads(text)
        if not isinstance(jobs, list) or not all(isinstance(job, dict) for job in jobs):
            raise ValueError("The JSON file must be a list of jobs")
        return jobs
    return [
        parse_text_block(chunk) for chunk in text.split(separator or SEPARATOR) if chunk.strip()
    ]


def write_raw(path: Path, jobs: list[dict]) -> None:
    path.write_text(json.dumps(jobs, ensure_ascii=False, indent=2), encoding="utf-8")


def _number(value) -> float | int | None:
    try:
        number = float(str(value).replace(",", ""))
    except ValueError:
        return None
    if not math.isfinite(number):
        return None
    return int(number) if number.is_integer() else number


def split_skills(value) -> list[str]:
    parts = value if isinstance(value, list) else re.split(r"[,;]\s*(?![^()]*\))", str(value or ""))
    cleaned = (str(part).strip(" []'\"").rstrip(".") for part in parts)
    return list(dict.fromkeys(s for s in cleaned if s.lower() not in EMPTY))


def normalise(row: dict) -> dict:
    """Give every row the same columns and types, whatever version wrote it."""
    if "number_of_employeees" in row:  # misspelled by earlier versions
        row = {**row, "number_of_employees": row["number_of_employeees"]}
    out: dict = {}
    for column in COLUMNS:
        value = row.get(column)
        if column == "domain_specific_skills":
            out[column] = split_skills(value)
        elif column in NUMBERS:
            out[column] = _number(value)
        else:
            text = str(value).strip() if value is not None else ""
            out[column] = None if text.lower() in EMPTY else text
    return out


def read_parsed(text: str) -> list[dict]:
    rows, header = [], None
    for cells in csv.reader(io.StringIO(text.lstrip("\ufeff"))):
        # Earlier versions appended runs to one file, each with its own header row.
        if header is None or ("company" in cells and "job_title" in cells):
            header = cells
            if "company" not in header or "job_title" not in header:
                raise ValueError("The CSV needs at least company and job_title columns")
            continue
        if any(cells):
            rows.append(normalise(dict(zip(header, cells, strict=False))))
    if header is None:
        raise ValueError("The CSV file is empty")
    return rows


def _cell(value):
    if isinstance(value, list):
        value = ", ".join(value)
    # Listings are written by strangers; do not let a cell start a spreadsheet formula.
    return value.lstrip("=+-@\t\r ") if isinstance(value, str) else value


def write_parsed(path: Path, rows: list[dict]) -> None:
    with path.open("w", encoding="utf-8", newline="") as file:
        writer = csv.DictWriter(file, COLUMNS)
        writer.writeheader()
        writer.writerows({k: _cell(row.get(k)) for k in COLUMNS} for row in rows)
