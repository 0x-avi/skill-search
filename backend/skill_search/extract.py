"""Turn a raw job into an analysis row using plain text rules. No AI model needed."""

from __future__ import annotations

import re
from datetime import date

COLUMNS = [
    "company", "job_title", "location", "domain", "domain_specific_skills", "work_model",
    "min_experience", "max_experience", "number_of_employees", "weeks_since_posting",
    "min_salary", "max_salary", "salary_currency", "salary_period", "no_of_applicants",
    "company_type", "key_responsibilities", "technical_requirements", "education",
    "benefits_culture", "unique_aspects", "application_link", "applicant_insights",
]  # fmt: skip

# Names that match themselves, ignoring case.
_PLAIN = """
Python;Java;JavaScript;TypeScript;C++;C#;Kotlin;Scala;Ruby;PHP;Perl;MATLAB;Bash;PowerShell;SQL;
NoSQL;HTML;CSS;Angular;Vue;Svelte;Next.js;Redux;Tailwind;Bootstrap;jQuery;Django;Flask;FastAPI;
Spring Boot;Laravel;Ruby on Rails;ASP.NET;.NET;GraphQL;gRPC;Microservices;PostgreSQL;MySQL;MongoDB;
Redis;Cassandra;DynamoDB;Elasticsearch;Oracle;SQL Server;SQLite;Snowflake;BigQuery;Redshift;
Databricks;Hadoop;PySpark;Kafka;Airflow;dbt;ETL;Pandas;NumPy;SciPy;scikit-learn;TensorFlow;PyTorch;
Keras;OpenCV;Hugging Face;LangChain;MLflow;Kubeflow;Machine Learning;Deep Learning;NLP;
Computer Vision;Generative AI;LLM;RAG;AWS;Azure;GCP;Docker;Kubernetes;Terraform;Ansible;Jenkins;
GitHub Actions;GitLab;Git;CI/CD;Linux;Unix;Prometheus;Grafana;Datadog;Splunk;Tableau;Power BI;Looker;
Selenium;Cypress;Playwright;JUnit;Postman;Jira;Agile;Scrum;Figma;Android;iOS;Flutter;
React Native;SwiftUI;Unity;Unreal Engine;Salesforce;SAP;ServiceNow;Embedded C;RTOS;FPGA;Verilog;
VHDL;AutoCAD;SolidWorks;PLC;TCP/IP;OAuth;RabbitMQ;Blockchain;Solidity
"""
# Spellings to merge, and names that are also ordinary words so need exact case.
_SPECIAL = {
    "React": r"\bReact(?:\.?[Jj][Ss])?\b(?!\s+Native)",
    "Node.js": r"\bNode(?:\.?js)\b",
    "Go": r"\bGolang\b|\bGo(?=\s*(?:,|/|\)|lang|programming|developer|engineer))",
    "Rust": r"\bRust\b",
    "Swift": r"\bSwift\b(?!UI)",
    "R": r"(?<![\w&.])R(?=\s*(?:,|/|\)|\bprogramming\b))(?!/D)",
    "Spark": r"\b(?:Apache )?Spark\b",
    "Excel": r"\b(?:MS |Microsoft )?Excel\b",
    "REST APIs": r"\bREST(?:ful)?\b",
}
_ALIASES = {
    "PostgreSQL": r"postgres(?:ql)?", "Kubernetes": r"kubernetes|k8s", "Vue": r"vue(?:\.?js)?",
    "GCP": r"gcp|google cloud", "LLM": r"llms?|large language models?", "Angular": r"angular(?:js)?",
    "Next.js": r"next\.?js", "Generative AI": r"gen(?:erative)?[ -]?ai", "Spring Boot": r"spring ?boot",
    "Microservices": r"micro-?services?", "NLP": r"nlp|natural language processing",
    "Tailwind": r"tailwind(?:css)?", "scikit-learn": r"scikit-learn|sklearn", "CSS": r"css3?",
    "HTML": r"html5?", "Power BI": r"power ?bi", "CI/CD": r"ci ?/ ?cd",
}  # fmt: skip


def _build_skills() -> dict[str, re.Pattern]:
    skills = {}
    for name in (s.strip() for s in _PLAIN.replace("\n", "").split(";")):
        body = _ALIASES.get(name, re.escape(name))
        skills[name] = re.compile(rf"(?<![\w.+#])(?:{body})(?![\w+#])", re.IGNORECASE)
    skills.update({name: re.compile(pattern) for name, pattern in _SPECIAL.items()})
    return skills


SKILLS = _build_skills()

DOMAINS = [
    (
        "AI and machine learning",
        r"machine learning|\bml\b|\bai\b|deep learning|nlp|computer vision|llm",
    ),
    ("Data engineering", r"data engineer|etl|big data|data platform"),
    ("Data and analytics", r"data (?:analy|scien)|analytics|business intelligence|\bbi\b|analyst"),
    ("Cloud and DevOps", r"devops|\bsre\b|site reliability|cloud|platform engineer|infrastructure"),
    ("Security", r"security|penetration|\bsoc\b"),
    ("Mobile", r"android|\bios\b|mobile|flutter|react native"),
    ("Quality and testing", r"\bqa\b|\btest|quality|sdet|automation engineer"),
    ("Full-stack", r"full[ -]?stack"),
    ("Front-end", r"front[ -]?end|\bui\b|react|angular"),
    ("Back-end", r"back[ -]?end|\bapi\b|server[ -]side"),
    ("Embedded and hardware", r"embedded|firmware|fpga|vlsi|hardware|electronics|robotics"),
    ("Networking", r"network"),
    ("Design", r"designer|\bux\b"),
    ("Product and project", r"product (?:manager|owner)|project manager|scrum master"),
    ("Mechanical and civil", r"mechanical|civil|structur|manufacturing|compressor"),
    ("Electrical and controls", r"electrical|instrumentation|controls"),
    ("IT support", r"support|citrix|windows|\bnoc\b|field service"),
    ("Sales and marketing", r"sales|marketing|account (?:manager|executive)"),
    ("Software development", r"software|developer|programmer|\bsde\b|web|python|java|\.net|php"),
]

_YEARS = r"(?:years?|yrs?)"
_RANGE = re.compile(
    rf"(\d{{1,2}})\s*\+?\s*(?:-|–|—|to)\s*(\d{{1,2}})\s*\+?\s*{_YEARS}", re.IGNORECASE
)
_SINGLE = re.compile(rf"(?<![\d.\-–])(\d{{1,2}})\s*(?:\+|plus|or more)?\s*{_YEARS}", re.IGNORECASE)
_COMPANY_AGE = re.compile(
    r"(?:over|past|last|for|than|our|next|a)\W*(?:the )?(?:last |past )?$", re.IGNORECASE
)

_CURRENCY = {"$": "USD", "₹": "INR", "£": "GBP", "€": "EUR", "rs": "INR", "rs.": "INR"}
_MONEY = r"(\d[\d,]*(?:\.\d+)?)\s*(k|lpa|lakhs?|lacs?|l)?"
_SALARY = re.compile(
    rf"(₹|£|€|\$|\b(?:USD|INR|GBP|EUR|CAD|AUD|SGD|AED)\b|\bRs\.?)\s*{_MONEY}"
    rf"(?:\s*(?:/|per )\s*\w+)?"
    rf"(?:\s*(?:-|–|—|to)\s*(?:₹|£|€|\$|USD|INR|GBP|EUR|CAD|AUD|SGD|AED|Rs\.?)?\s*{_MONEY}\b)?",
    re.IGNORECASE,
)
_LPA = re.compile(
    r"(\d+(?:\.\d+)?)\s*(?:(?:-|–|to)\s*(\d+(?:\.\d+)?))?\s*(?:LPA|lakhs? per annum)\b",
    re.IGNORECASE,
)


def find_skills(text: str) -> list[str]:
    return [name for name, pattern in SKILLS.items() if pattern.search(text)]


def find_experience(text: str) -> tuple[int | None, int | None]:
    match = _RANGE.search(text)
    if match and int(match[1]) <= int(match[2]) <= 40:
        return int(match[1]), int(match[2])
    for match in _SINGLE.finditer(text):
        years = int(match[1])
        # Skip "over the last 20 years" style company history.
        if years <= 20 and not _COMPANY_AGE.search(
            text[max(0, match.start() - 24) : match.start()]
        ):
            return years, None
    return None, None


def _amount(number: str, unit: str | None) -> float:
    value = float(number.replace(",", ""))
    unit = (unit or "").lower()
    if unit == "k":
        return value * 1_000
    return value * 100_000 if unit else value


def find_salary(text: str) -> dict:
    empty = dict.fromkeys(("min_salary", "max_salary", "salary_currency", "salary_period"))
    if match := _LPA.search(text):
        low, high = float(match[1]) * 1e5, float(match[2] or match[1]) * 1e5
        return {
            "min_salary": low,
            "max_salary": high,
            "salary_currency": "INR",
            "salary_period": "year",
        }
    for match in _SALARY.finditer(text):
        symbol, low, low_unit, high, high_unit = match.groups()
        after = text[match.start() : match.end() + 25].lower()
        if re.search(r"\b(?:million|billion|crores?|mn|bn)\b|\d\s*[mb]\b", after):
            continue
        low_value = _amount(low, low_unit or high_unit)
        high_value = _amount(high, high_unit or low_unit) if high else low_value
        period = next(
            (name for name, pattern in (
                ("hour", r"/\s*h|hour|hourly"), ("month", r"/\s*mo|month"),
                ("year", r"/\s*y|year|annum|annual|p\.a"),
            ) if re.search(pattern, after)),
            None,
        )  # fmt: skip
        if period is None:
            # A lone amount with no period is usually a bonus or a fee, not pay.
            if not high or low_value < 10_000:
                continue
            period = "year"
        if low_value <= 0 or high_value < low_value:
            continue
        currency = _CURRENCY.get(symbol.lower(), symbol.upper())
        return {
            "min_salary": low_value, "max_salary": high_value,
            "salary_currency": currency, "salary_period": period,
        }  # fmt: skip
    return empty


def find_education(text: str) -> str | None:
    for name, pattern in (
        ("Bachelors", r"(?i:\bbachelor|\bundergraduate degree|\bb\.?\s?tech\b)|\bB\.?(?:E|Sc)\b"),
        ("Masters", r"(?i:\bmaster[’']?s\b|\bm\.?\s?tech\b)|\bM\.?Sc\b|\bMBA\b"),
        ("Phd", r"(?i:\bph\.?\s?d\b)"),
    ):
        if re.search(pattern, text):
            return name
    return None


def find_work_model(text: str) -> str | None:
    for name, pattern in (
        ("Hybrid", r"\bhybrid\b"),
        ("Remote", r"\bremote\b|work from home|\bwfh\b"),
        ("On-site", r"\bon-?site\b|in[- ]office|work from office"),
    ):
        if re.search(pattern, text, re.IGNORECASE):
            return name
    return None


def find_domain(title: str, skills: list[str]) -> str:
    for text in (title, " ".join(skills)):
        for name, pattern in DOMAINS:
            if text and re.search(pattern, text, re.IGNORECASE):
                return name
    return "Other"


def weeks_since(posted: str | None) -> int | None:
    try:
        return max(0, (date.today() - date.fromisoformat(posted or "")).days // 7)
    except ValueError:
        return None


def parse_text_block(block: str) -> dict:
    """Read a block from the .txt files that earlier versions of this app saved."""
    block = re.sub(r"^\s*JOB #\d+\s*\n=+\s*\n", "", block).strip()
    lines = [line.strip() for line in block.splitlines() if line.strip()]
    job: dict = {"description": block}
    if not lines:
        return job
    job["company"] = lines[0]
    for i, line in enumerate(lines[1:14], 1):
        meta = [part.strip() for part in line.split("·")]
        if len(meta) >= 2 and re.search(r"\bago\b|applicant|clicked apply", line):
            job["location"] = meta[0]
            job["title"] = lines[i - 1]
            if ago := re.search(r"(\d+) (hour|day|week|month|year)s? ago", line):
                weeks = {"hour": 0, "day": 1 / 7, "week": 1, "month": 4.345, "year": 52}[ago[2]]
                job["weeks_since_posting"] = int(int(ago[1]) * weeks)
            if people := re.search(r"([\d,]+) (?:applicants|people)", line):
                job["applicants"] = int(people[1].replace(",", ""))
            break
    if size := re.search(r"([\d,]+(?:-[\d,]+|\+)) employees", block):
        job["employees"] = size[1]
    # Keep the listing itself, not LinkedIn's applicant statistics and company blurb around it.
    body = block.split("\nAbout the job\n", 1)[-1]
    job["description"] = re.split(
        r"\n(?:Applicant seniority level|Applicant education level|About the company)\b", body
    )[0].strip()
    header = block.split("\nAbout the job\n", 1)[0]
    if kind := re.search(
        r"^(Full-time|Part-time|Contract|Internship|Temporary)$", header, re.MULTILINE
    ):
        job["employment_type"] = kind[1]
    job["workplace"] = find_work_model(header)
    return job


def known_facts(job: dict) -> dict:
    """Facts the listing page states outright, which no parser should override."""
    facts = {
        "company": job.get("company"),
        "location": job.get("location"),
        "number_of_employees": job.get("employees"),
        "no_of_applicants": job.get("applicants"),
        "weeks_since_posting": job.get("weeks_since_posting", weeks_since(job.get("posted_date"))),
        "application_link": job.get("url"),
        "company_type": job.get("industries"),
    }
    return {k: v for k, v in facts.items() if v not in (None, "")}


def extract(job: dict) -> dict:
    title, text = job.get("title", ""), job.get("description", "")
    skills = find_skills(f"{title}\n{text}")
    low, high = find_experience(text)
    model = job.get("workplace") or find_work_model(f"{title}\n{job.get('location', '')}\n{text}")
    row = {
        "job_title": title,
        "domain": find_domain(title, skills),
        "domain_specific_skills": skills,
        "work_model": ", ".join(filter(None, [model, job.get("employment_type")])) or None,
        "min_experience": low,
        "max_experience": high,
        "education": find_education(text),
        **find_salary(job.get("salary_text") or text),
        **known_facts(job),
    }
    return {column: row.get(column) for column in COLUMNS}
