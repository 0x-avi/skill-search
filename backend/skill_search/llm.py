"""Parse jobs with an AI model, through Groq (cloud) or Ollama (on this computer)."""

from __future__ import annotations

import os
from collections.abc import Callable
from typing import Literal
from urllib.parse import urlsplit

import httpx

from .extract import COLUMNS, known_facts

GROQ_BASE = "https://api.groq.com/openai/v1"
DEFAULT_OLLAMA = "http://localhost:11434"
NOT_CHAT = ("whisper", "tts", "guard", "safeguard", "orpheus")


def ollama_base(api_base: str | None) -> str:
    base = (api_base or os.getenv("OLLAMA_API_BASE") or DEFAULT_OLLAMA).rstrip("/")
    if urlsplit(base).scheme not in ("http", "https") or not urlsplit(base).hostname:
        raise ValueError("The Ollama address must start with http:// or https://")
    return base


def groq_key(api_key: str | None) -> str:
    key = (api_key or os.getenv("GROQ_API_KEY") or "").strip()
    if not key:
        raise ValueError("Add a Groq API key, or set GROQ_API_KEY in .env")
    return key


def list_models(
    provider: str, api_key: str | None = None, api_base: str | None = None
) -> list[str]:
    """Ask the provider what it offers now, so the app never lists a retired model."""
    try:
        if provider == "groq":
            response = httpx.get(
                f"{GROQ_BASE}/models",
                headers={"Authorization": f"Bearer {groq_key(api_key)}"},
                timeout=15,
            )
            if response.status_code == 401:
                raise ValueError("Groq did not accept that API key")
            response.raise_for_status()
            names = [m["id"] for m in response.json()["data"] if m.get("active", True)]
            return sorted(n for n in names if not any(word in n.lower() for word in NOT_CHAT))
        response = httpx.get(f"{ollama_base(api_base)}/api/tags", timeout=5)
        response.raise_for_status()
        return sorted(m["name"] for m in response.json()["models"])
    except httpx.HTTPError as error:
        if provider == "ollama":
            raise ValueError("Could not reach Ollama. Check that it is running") from error
        raise ValueError("Could not get the model list from Groq") from error


def make_lm(provider: str, model: str, api_key: str | None = None, api_base: str | None = None):
    import dspy  # slow to import, so only load it when AI parsing is used

    # Both speak the OpenAI format, which "openai/" selects; nothing here goes to OpenAI.
    if provider == "groq":
        return dspy.LM(
            f"openai/{model}", model_type="chat", api_base=GROQ_BASE, api_key=groq_key(api_key)
        )
    # Ollama ignores the key, but DSPy refuses an empty one.
    base = f"{ollama_base(api_base)}/v1"
    return dspy.LM(f"openai/{model}", model_type="chat", api_base=base, api_key="ollama")


def make_parser(lm) -> Callable[[dict], dict]:
    import dspy

    class JobDetails(dspy.Signature):
        """Extract detailed job information from a listing. Use null when it is not stated."""

        job_text: str = dspy.InputField()
        company: str = dspy.OutputField(desc="Name of the company")
        job_title: str = dspy.OutputField(
            desc="Short standard title: seniority, field, role. Example: Senior Full-stack Engineer"
        )
        location: str | None = dspy.OutputField(desc="Job location")
        domain: str = dspy.OutputField(desc="One domain of work, such as AI, Web or Full-stack")
        domain_specific_skills: list[str] = dspy.OutputField(
            desc="Technical skills named in the listing, one per item, such as pandas or React"
        )
        work_model: str | None = dspy.OutputField(desc="Remote, Hybrid or On-site")
        min_experience: int | None = dspy.OutputField(desc="Minimum experience in years")
        max_experience: int | None = dspy.OutputField(desc="Maximum experience in years")
        number_of_employees: str | None = dspy.OutputField(desc="Company size, such as 51-200")
        weeks_since_posting: int | None = dspy.OutputField(desc="Weeks since the job was posted")
        min_salary: float | None = dspy.OutputField(desc="Lowest pay, as a plain number")
        max_salary: float | None = dspy.OutputField(desc="Highest pay, as a plain number")
        salary_currency: str | None = dspy.OutputField(desc="Three-letter currency code")
        salary_period: Literal["hour", "month", "year"] | None = dspy.OutputField()
        no_of_applicants: int | None = dspy.OutputField(desc="Number of applicants")
        company_type: str | None = dspy.OutputField(desc="Industry, size, funding stage")
        key_responsibilities: str | None = dspy.OutputField(desc="Main tasks")
        technical_requirements: str | None = dspy.OutputField(desc="Required technologies")
        education: Literal["Bachelors", "Masters", "Phd"] | None = dspy.OutputField(
            desc="Minimum required education"
        )
        benefits_culture: str | None = dspy.OutputField(desc="Culture, benefits, perks")
        unique_aspects: str | None = dspy.OutputField(desc="What is unusual about the role")
        application_link: str | None = dspy.OutputField(desc="URL to apply")
        applicant_insights: str | None = dspy.OutputField(desc="Who typically applies")

    predict = dspy.Predict(JobDetails)

    def parse(job: dict) -> dict:
        header = "\n".join(
            f"{name}: {job[key]}"
            for name, key in (
                ("Title", "title"), ("Company", "company"), ("Location", "location"),
                ("Employment type", "employment_type"), ("Seniority", "seniority"),
                ("Pay", "salary_text"),
            )
            if job.get(key)
        )  # fmt: skip
        with dspy.context(lm=lm):
            result = predict(job_text=f"{header}\n\n{job.get('description', '')}").toDict()
        result.update(known_facts(job))
        return {column: result.get(column) for column in COLUMNS}

    return parse
