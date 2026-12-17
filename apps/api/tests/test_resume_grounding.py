from types import SimpleNamespace
from unittest.mock import Mock

import pytest

from app.core.config import get_settings
from app.services.ai import resume_engine
from app.services.ai.llm import AIResponseError
from app.services.ai.resume_grounding import find_unsupported_claims

SOURCE = """
NEXORA_PHASE72_SYNTH_20261217_A
EDUCATION
B.Tech Computer Science, Example University
TECHNICAL SKILLS
Java, Python, SQL, Git, REST APIs
ACADEMIC PROJECTS
Library Management System - academic project using Java and SQL.
Task Management API - academic project using Python and REST APIs.
EXPERIENCE
Academic projects only; no professional employment claimed.
"""


def fake_response(content: str) -> SimpleNamespace:
    return SimpleNamespace(
        choices=[SimpleNamespace(message=SimpleNamespace(content=content))]
    )


@pytest.fixture(autouse=True)
def isolated_groq_settings(monkeypatch):
    monkeypatch.setenv("AI_PROVIDER", "groq")
    monkeypatch.setenv("GROQ_API_KEY", "phase7-grounding-test-key")
    monkeypatch.setenv("GROQ_MODEL", "openai/gpt-oss-120b")
    get_settings.cache_clear()
    yield
    get_settings.cache_clear()


@pytest.mark.parametrize(
    "claim",
    [
        "Implemented CRUD operations.",
        "Optimized SQL queries.",
        "Designed a relational database schema.",
        "Built task assignment and tracking functionality.",
        "Documented API endpoints.",
        "Built a FastAPI service.",
        "Worked at Acme Corp.",
        "AWS Certified Developer.",
        "Improved performance by 40%.",
    ],
)
def test_unsupported_claims_are_rejected(claim):
    findings = find_unsupported_claims(SOURCE, f"PROJECTS\n• {claim}")

    assert findings


def test_sparse_project_and_legitimate_paraphrase_are_allowed():
    assert not find_unsupported_claims(
        SOURCE,
        "PROJECTS\n• Developed a project using Java and REST APIs.",
    )


def test_job_description_technology_does_not_become_a_resume_fact():
    findings = find_unsupported_claims(
        SOURCE,
        "TECHNICAL SKILLS\nJava, Python, SQL, Git, REST APIs, Kubernetes",
    )

    assert "unsupported technology or framework" in findings


@pytest.mark.parametrize(
    "summary",
    [
        "Recent Computer Science graduate with Java and Python skills.",
        "Currently pursuing a B.Tech degree.",
        "Final-year student building academic projects.",
        "Holder of a B.Tech in Computer Science.",
        "Earned a B.Tech in Computer Science.",
        "Coursework in software engineering and databases.",
        "Proficient in Git and Python.",
        "Expert in Java.",
        "Hands-on experience developing applications.",
        "Professional experience building APIs.",
        "Proven leadership and strong problem-solving abilities.",
    ],
)
def test_unsupported_status_competency_and_attribute_claims_are_rejected(summary):
    findings = find_unsupported_claims(SOURCE, f"SUMMARY\n{summary}")

    assert findings


def test_degree_entry_does_not_establish_graduation_status():
    findings = find_unsupported_claims(
        SOURCE,
        "SUMMARY\nComputer Science graduate with Java and Python skills.",
    )

    assert "unsupported education status" in findings


def test_explicitly_supported_graduation_and_proficiency_are_allowed():
    source = SOURCE + "Graduated with a B.Tech in Computer Science. Proficient in Git.\n"
    improved = "SUMMARY\nComputer Science graduate proficient in Git."

    assert not find_unsupported_claims(source, improved)


def test_explicitly_supported_degree_holder_wording_is_allowed():
    source = SOURCE + "Holder of a B.Tech in Computer Science.\n"

    assert not find_unsupported_claims(source, "SUMMARY\nHolder of a B.Tech in Computer Science.")


def test_explicitly_supported_coursework_is_allowed():
    source = SOURCE + "Coursework: Software Engineering and Databases.\n"

    assert not find_unsupported_claims(
        source,
        "SUMMARY\nCoursework in Software Engineering and Databases.",
    )


def test_explicitly_supported_professional_experience_is_allowed():
    source = SOURCE + "Two years of professional experience building APIs with Python.\n"
    improved = "SUMMARY\nProfessional experience building APIs with Python."

    assert not find_unsupported_claims(source, improved)


def test_academic_projects_do_not_establish_experience_level():
    findings = find_unsupported_claims(
        SOURCE,
        "SUMMARY\nHands-on experience delivering production software.",
    )

    assert "unsupported experience characterization" in findings


def test_neutral_summary_with_supported_facts_is_allowed():
    improved = "SUMMARY\nAcademic project work using Java, Python, SQL, Git, and REST APIs."

    assert not find_unsupported_claims(SOURCE, improved)


@pytest.mark.parametrize(
    "expression",
    [
        "Familiar with Git.",
        "Comfortable with Git.",
        "Knowledgeable in Git.",
        "Working knowledge of Git.",
        "Well-versed in Git.",
        "Strong command of Git.",
        "Skilled in Git.",
        "Adept at Git.",
        "Competent in Git.",
        "Exposure to Git.",
        "Basic understanding of Git.",
        "Foundational knowledge of Git.",
        "Foundational knowledge in Git.",
    ],
)
def test_listed_skill_does_not_establish_equivalent_competency_expressions(expression):
    findings = find_unsupported_claims(SOURCE, f"SUMMARY\n{expression}")

    assert "unsupported competency expression" in findings


@pytest.mark.parametrize(
    "summary",
    ["Technical skills include Git.", "Skills: Git."],
)
def test_neutral_skill_descriptions_are_allowed(summary):
    assert not find_unsupported_claims(SOURCE, f"SUMMARY\n{summary}")


def test_explicitly_supported_competency_expression_is_allowed():
    source = SOURCE + "Familiar with Git and Python.\n"

    assert not find_unsupported_claims(source, "SUMMARY\nFamiliar with Git and Python.")


def test_project_based_technology_description_is_allowed():
    improved = "PROJECTS\nAcademic project using Java and SQL."

    assert not find_unsupported_claims(SOURCE, improved)


@pytest.mark.asyncio
async def test_bounded_correction_removes_unsupported_summary_status(monkeypatch):
    client = Mock()
    client.chat.completions.create.side_effect = [
        fake_response(
            '{"summary":"Recent Computer Science graduate proficient in Git.",'
            '"improved_resume":"SUMMARY\\nRecent Computer Science graduate proficient in Git.\\n'
            'PROJECTS\\nLibrary Management System - academic project using Java and SQL.",'
            '"changes":[],"ats_improvements":[],"missing_keywords_added":[],'
            '"recommended_additions":[]}'
        ),
        fake_response(
            '{"summary":"Academic project work using the listed technologies.",'
            '"improved_resume":"SUMMARY\\nAcademic project work using Java, Python, SQL, Git, and REST APIs.\\n'
            'PROJECTS\\nLibrary Management System - academic project using Java and SQL.",'
            '"changes":[],"ats_improvements":[],"missing_keywords_added":[],'
            '"recommended_additions":[]}'
        ),
    ]
    monkeypatch.setattr(resume_engine, "get_groq_client", lambda: client)

    result = await resume_engine.ResumeEngine().generate_resume(
        resume_text=SOURCE,
        target_role="Junior Software Engineer",
        industry="Software Development",
        experience_level="Fresher",
        company_types=[],
        priorities=[],
    )

    assert client.chat.completions.create.call_count == 2
    assert "graduate" not in result["improved_resume"].lower()
    assert "proficient" not in result["improved_resume"].lower()


@pytest.mark.asyncio
async def test_neutral_summary_fallback_replaces_unsupported_competency_only(monkeypatch):
    client = Mock()
    response = fake_response(
        '{"summary":"Candidate familiar with Git.",'
        '"improved_resume":"SUMMARY\\nCandidate familiar with Git.\\n'
        'PROJECTS\\nLibrary Management System - academic project using Java and SQL.",'
        '"changes":[],"ats_improvements":[],"missing_keywords_added":[],'
        '"recommended_additions":[]}'
    )
    client.chat.completions.create.side_effect = [response, response]
    monkeypatch.setattr(resume_engine, "get_groq_client", lambda: client)

    result = await resume_engine.ResumeEngine().generate_resume(
        resume_text=SOURCE,
        target_role="Junior Software Engineer",
        industry="Software Development",
        experience_level="Fresher",
        company_types=[],
        priorities=[],
    )

    assert client.chat.completions.create.call_count == 2
    assert "familiar with" not in result["improved_resume"].lower()
    assert "PROJECTS" in result["improved_resume"]
    assert not find_unsupported_claims(SOURCE, result["improved_resume"])


@pytest.mark.asyncio
async def test_bounded_correction_retries_once_and_keeps_recommendations_separate(monkeypatch):
    client = Mock()
    client.chat.completions.create.side_effect = [
        fake_response(
            '{"summary":"optimized","improved_resume":"PROJECTS\\n• Implemented CRUD operations.",'
            '"changes":[],"ats_improvements":[],"missing_keywords_added":["Kubernetes"],'
            '"recommended_additions":["If true, describe verified project features."]}'
        ),
        fake_response(
            '{"summary":"formatted supported facts","improved_resume":"PROJECTS\\n'
            'Library Management System - academic project using Java and SQL.","changes":[],'
            '"ats_improvements":[],"missing_keywords_added":["Kubernetes"],'
            '"recommended_additions":["If true, describe verified project features."]}'
        ),
    ]
    monkeypatch.setattr(resume_engine, "get_groq_client", lambda: client)

    result = await resume_engine.ResumeEngine().generate_resume(
        resume_text=SOURCE,
        target_role="Junior Software Engineer",
        industry="Software Development",
        experience_level="Fresher",
        company_types=["Product Based"],
        priorities=["ATS Optimization"],
    )

    assert client.chat.completions.create.call_count == 2
    assert "CRUD" not in result["improved_resume"]
    assert result["missing_keywords_added"] == ["Kubernetes"]
    assert result["recommended_additions"]


@pytest.mark.asyncio
async def test_grounding_failure_returns_safe_error_after_bounded_retry(monkeypatch):
    client = Mock()
    response = fake_response(
        '{"summary":"optimized","improved_resume":"PROJECTS\\n• Implemented CRUD operations.",'
        '"changes":[],"ats_improvements":[],"missing_keywords_added":[],'
        '"recommended_additions":[]}'
    )
    client.chat.completions.create.side_effect = [response, response]
    monkeypatch.setattr(resume_engine, "get_groq_client", lambda: client)

    with pytest.raises(AIResponseError, match="ungrounded resume"):
        await resume_engine.ResumeEngine().generate_resume(
            resume_text=SOURCE,
            target_role="Junior Software Engineer",
            industry="Software Development",
            experience_level="Fresher",
            company_types=[],
            priorities=[],
        )

    assert client.chat.completions.create.call_count == 2


@pytest.mark.asyncio
async def test_malformed_structured_response_still_fails_closed(monkeypatch):
    client = Mock()
    client.chat.completions.create.return_value = fake_response("not json")
    monkeypatch.setattr(resume_engine, "get_groq_client", lambda: client)

    with pytest.raises(AIResponseError, match="invalid structured data"):
        await resume_engine.ResumeEngine().generate_resume(
            resume_text=SOURCE,
            target_role="Junior Software Engineer",
            industry="Software Development",
            experience_level="Fresher",
            company_types=[],
            priorities=[],
        )
