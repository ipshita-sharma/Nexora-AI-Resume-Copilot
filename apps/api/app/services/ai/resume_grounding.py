"""Deterministic, bounded checks for source-grounded resume rewriting.

This module deliberately does not claim to prove factual correctness. It catches
high-risk additions that are especially likely to turn sparse source material
into invented qualifications, technologies, metrics, project outcomes, or
professional status claims.
"""

import re

_KNOWN_TECHNOLOGY_TERMS = {
    "aws",
    "azure",
    "docker",
    "fastapi",
    "firebase",
    "flask",
    "git",
    "github",
    "graphql",
    "java",
    "javascript",
    "kafka",
    "kubernetes",
    "langchain",
    "mongodb",
    "mysql",
    "next.js",
    "node.js",
    "numpy",
    "pandas",
    "postgresql",
    "pytorch",
    "python",
    "react",
    "redis",
    "rest",
    "scikit-learn",
    "sql",
    "tensorflow",
    "typescript",
}

_CLAIM_VERBS = {
    "automated",
    "built",
    "created",
    "deployed",
    "designed",
    "developed",
    "documented",
    "implemented",
    "improved",
    "integrated",
    "led",
    "managed",
    "optimized",
    "reduced",
    "trained",
}

_SAFE_REWRITE_TERMS = {
    "a",
    "academic",
    "an",
    "and",
    "as",
    "at",
    "by",
    "candidate",
    "clear",
    "content",
    "for",
    "from",
    "functional",
    "in",
    "into",
    "of",
    "on",
    "project",
    "projects",
    "resume",
    "role",
    "section",
    "skill",
    "skills",
    "the",
    "their",
    "to",
    "using",
    "with",
}

_HIGH_RISK_PATTERNS = (
    ("CRUD implementation", re.compile(r"\bcrud\b", re.IGNORECASE)),
    (
        "SQL query optimization",
        re.compile(r"\b(?:optimized|optimizing|improved|improving)\s+(?:sql\s+)?queries?\b", re.IGNORECASE),
    ),
    (
        "database schema design",
        re.compile(r"\b(?:designed|designing)\s+(?:a\s+)?(?:relational\s+)?(?:database\s+)?schema\b", re.IGNORECASE),
    ),
    (
        "task assignment or tracking",
        re.compile(r"\b(?:assign(?:ed|ing)?|track(?:ed|ing)?)\s+tasks?\b", re.IGNORECASE),
    ),
    (
        "API documentation",
        re.compile(r"\b(?:documented|documentation)\s+(?:the\s+)?api\s+endpoints?\b", re.IGNORECASE),
    ),
    (
        "library transactions or inventory",
        re.compile(r"\b(?:library\s+)?(?:inventory|transactions?|user\s+accounts?)\b", re.IGNORECASE),
    ),
    (
        "unsupported education status",
        re.compile(
            r"\b(?:recent\s+)?graduat(?:e|ed)\b|\bcurrently\s+pursuing\b|"
            r"\bfinal[- ]year\b|\bcompleted\s+(?:the\s+|a\s+)?degree\b|"
            r"\b(?:holder\s+of|holds?\s+(?:a|an)\s+degree|degree\s+holder)\b|"
            r"\b(?:earned|obtained)\s+(?:a\s+)?(?:b\.?\s*tech|degree)\b|\bstudent\b",
            re.IGNORECASE,
        ),
    ),
    (
        "unsupported proficiency claim",
        re.compile(
            r"\b(?:proficient|expert|advanced|highly\s+skilled)\b|"
            r"\bextensive\s+knowledge\b|\bstrong\s+expertise\b",
            re.IGNORECASE,
        ),
    ),
    (
        "unsupported education detail",
        re.compile(r"\bcoursework\b", re.IGNORECASE),
    ),
    (
        "unsupported experience characterization",
        re.compile(
            r"\bhands[- ]on\s+experience\b|\bprofessional\s+experience\b|"
            r"\bindustry\s+experience\b|\bextensive\s+experience\b|"
            r"\bproven\s+track\s+record\b|\bexperienced\s+developer\b",
            re.IGNORECASE,
        ),
    ),
    (
        "unsupported professional attribute",
        re.compile(
            r"\bproven\s+leadership\b|\bdemonstrated\s+excellence\b|"
            r"\bstrong\s+problem[- ]solving\s+abilities\b|"
            r"\bexceptional\s+communication\s+skills\b",
            re.IGNORECASE,
        ),
    ),
)

_COMPETENCY_EXPRESSION_PATTERN = re.compile(
    r"\b(?:familiar\s+with|comfortable\s+with|knowledgeable\s+in|"
    r"working\s+knowledge\s+of|well[- ]versed\s+in|strong\s+command\s+of|"
    r"skilled\s+in|adept\s+at|competent\s+in|proficient\s+in|expert\s+in|"
    r"advanced\s+(?:knowledge\s+(?:of|in)|skills?\s+in)?|"
    r"foundational\s+knowledge\s+(?:of|in)|highly\s+skilled\s+in|"
    r"extensive\s+knowledge\s+of|strong\s+expertise\s+in|exposure\s+to|"
    r"basic\s+understanding\s+of)\s+[a-z][a-z0-9+#./-]*(?:\s+(?:and|&|[a-z][a-z0-9+#./-]*)){0,4}",
    re.IGNORECASE,
)


def _canonical(text: str) -> str:
    value = text.lower()
    value = value.replace("restful", "rest")
    value = value.replace("apis", "api")
    return value


def _tokens(text: str) -> set[str]:
    return set(re.findall(r"[a-z][a-z0-9+#./-]*", _canonical(text)))


def _technology_terms(text: str) -> set[str]:
    canonical = _canonical(text)
    return {
        term
        for term in _KNOWN_TECHNOLOGY_TERMS
        if re.search(rf"(?<![a-z0-9]){re.escape(term)}(?![a-z0-9])", canonical)
    }


def _number_markers(text: str) -> set[str]:
    return set(re.findall(r"\b(?:\d+(?:[.,]\d+)?%?|(?:19|20)\d{2})\b", text))


def _competency_expressions(text: str) -> list[str]:
    return [
        re.sub(r"\s+", " ", match.group(0).lower()).strip(" .,;:")
        for match in _COMPETENCY_EXPRESSION_PATTERN.finditer(text)
    ]


def _has_new_employer_or_certification(original: str, improved: str) -> bool:
    original_lower = original.lower()
    improved_lower = improved.lower()
    organization_suffixes = ("inc", "corp", "corporation", "llc", "ltd", "company")
    if any(
        re.search(rf"\b{re.escape(suffix)}\b", improved_lower)
        and not re.search(rf"\b{re.escape(suffix)}\b", original_lower)
        for suffix in organization_suffixes
    ):
        return True
    if re.search(r"\b(?:certified|certificate)\b", improved_lower) and not re.search(
        r"\b(?:certified|certificate)\b", original_lower
    ):
        return True
    return bool(
        re.search(r"\bat\s+[A-Z][A-Za-z0-9&.-]+(?:\s+[A-Z][A-Za-z0-9&.-]+)*", improved)
        and " at " not in original_lower
    )


def find_unsupported_claims(
    original: str,
    improved: str,
    *,
    context: tuple[str, ...] = (),
) -> list[str]:
    """Return safe labels for high-risk claims absent from the source.

    The validator permits ordinary paraphrasing and formatting changes. It is
    intentionally conservative around concrete project responsibilities,
    technologies, metrics, employers, certifications, status, proficiency, and
    professional attributes. It is a review gate, not a guarantee of truth.
    """

    findings: list[str] = []

    for label, pattern in _HIGH_RISK_PATTERNS:
        if pattern.search(improved) and not pattern.search(original):
            findings.append(label)

    original_tech = _technology_terms(original)
    unsupported_tech = _technology_terms(improved) - original_tech
    if unsupported_tech:
        findings.append("unsupported technology or framework")

    original_numbers = _number_markers(original)
    if _number_markers(improved) - original_numbers:
        findings.append("unsupported numeric or date claim")

    source_competency = _competency_expressions(original)
    output_competency = _competency_expressions(improved)
    if output_competency and any(
        expression not in " ".join(source_competency) for expression in output_competency
    ):
        findings.append("unsupported competency expression")

    if _has_new_employer_or_certification(original, improved):
        findings.append("unsupported employer or certification")

    source_tokens = _tokens(original)
    context_tokens = _tokens(" ".join(context))
    for raw_line in improved.splitlines():
        line = raw_line.strip(" •\t")
        if not line or line.lower() in {"summary", "education", "experience", "projects", "technical skills", "certifications"}:
            continue
        line_tokens = _tokens(line)
        if not line_tokens or not (line_tokens & _CLAIM_VERBS):
            continue
        unknown = {
            token
            for token in line_tokens
            if token not in source_tokens
            and token not in context_tokens
            and token not in _SAFE_REWRITE_TERMS
            and len(token) >= 4
        }
        if len(unknown) >= 3:
            findings.append("unsupported project or experience detail")
            break

    return list(dict.fromkeys(findings))
