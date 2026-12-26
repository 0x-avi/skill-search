import pytest
from skill_search.extract import (
    extract,
    find_education,
    find_experience,
    find_salary,
    find_skills,
    parse_text_block,
)


def test_skills():
    text = "Java, JavaScript, C++, C#, .NET and Node.js. ReactJS, K8s, Postgres; Go, R, SQL."
    expected = "Java JavaScript C++ C# .NET Node.js React Kubernetes PostgreSQL Go R SQL"
    assert set(find_skills(text)) == set(expected.split())


def test_skills_ignores_ordinary_words():
    assert find_skills("Go above and beyond, excel at work, react quickly. R&D and trust.") == []


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("0-3 years of relevant experience", (0, 3)),
        ("2 to 4+ yrs in Python", (2, 4)),
        ("5+ years of experience", (5, None)),
        ("For over 25 years we have led. Needs 3 years of Java", (3, None)),
        ("Growing for over 15 years. Needs 3 years of Java", (3, None)),
        ("No numbers", (None, None)),
    ],
)
def test_experience(text, expected):
    assert find_experience(text) == expected


@pytest.mark.parametrize(
    ("text", "low", "high", "currency", "period"),
    [
        ("$120,000 - $150,000 per year", 120000, 150000, "USD", "year"),
        ("$120,000.00/yr - $150,000.00/yr", 120000, 150000, "USD", "year"),
        ("$20/hr", 20, 20, "USD", "hour"),
        ("₹12-18 LPA", 1200000, 1800000, "INR", "year"),
        ("£60k - £80k", 60000, 80000, "GBP", "year"),
        ("We manage $4 billion", None, None, None, None),
        ("a $500 bonus", None, None, None, None),
    ],
)
def test_salary(text, low, high, currency, period):
    pay = find_salary(text)
    assert (pay["min_salary"], pay["max_salary"]) == (low, high)
    assert (pay["salary_currency"], pay["salary_period"]) == (currency, period)


def test_education_is_the_minimum():
    assert find_education("Bachelor's or Master's degree") == "Bachelors"
    assert find_education("PhD required") == "Phd"
    assert find_education("Will be a team player") is None


def test_old_text_format():
    job = parse_text_block(
        "JOB #1\n=====\nAcme\nShare\nShow more options\nData Engineer\n"
        "Pune, India · Reposted 2 weeks ago · Over 100 people clicked apply\nHybrid\nAbout the job"
    )
    assert (job["company"], job["title"], job["location"]) == (
        "Acme",
        "Data Engineer",
        "Pune, India",
    )
    assert (job["weeks_since_posting"], job["applicants"]) == (2, 100)
    row = extract(job)
    assert (row["domain"], row["work_model"]) == ("Data engineering", "Hybrid")
