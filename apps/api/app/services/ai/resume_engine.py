import re

from app.core.config import get_settings
from app.services.ai.llm import (
    AIResponseError,
    LLMGateway,
    extract_response_content,
    get_groq_client,
    groq_completion_options,
    run_sync_with_retries,
)
from app.services.ai.resume_grounding import find_unsupported_claims


class ResumeEngine:

    def preserve_keywords(
    self,
    original: str,
    improved: str
):

        important = re.findall(
        r"\b[A-Za-z][A-Za-z0-9+#./-]{2,}\b",
        original
    )

        ignore = {
        "the",
        "and",
        "for",
        "with",
        "from",
        "this",
        "that"
    }


        missing = []

        improved_lower = improved.lower()


        for word in important:

          if (
            word.lower() not in improved_lower
            and word.lower() not in ignore
        ):
            missing.append(word)

        return improved

    async def _request_generation(self, prompt: str) -> dict:
        settings = get_settings()
        response = await run_sync_with_retries(
            "Groq resume generation",
            lambda: get_groq_client().chat.completions.create(
                model=settings.groq_model,
                messages=[{"role": "user", "content": prompt}],
                **groq_completion_options(
                    settings.groq_model,
                    max_completion_tokens=8192,
                    json_mode=True,
                ),
            ),
        )
        content = extract_response_content(response)
        data = LLMGateway._json_or_fallback(content, {}, ("improved_resume",))
        optimized_resume = data["improved_resume"]
        if not isinstance(optimized_resume, str) or not optimized_resume.strip():
            raise AIResponseError("AI provider returned an empty optimized resume")
        if optimized_resume.lstrip().startswith("{"):
            raise AIResponseError("AI provider returned structured data inside improved_resume")
        if not isinstance(data.get("summary", ""), str) or any(
            not isinstance(data.get(key, []), list)
            for key in (
                "changes",
                "ats_improvements",
                "missing_keywords_added",
                "recommended_additions",
            )
        ):
            raise AIResponseError("AI provider returned an invalid resume generation response")
        return data

    @staticmethod
    def _grounding_correction_prompt(original: str, draft: str) -> str:
        return f"""
You are correcting an ungrounded resume draft. Return the same JSON contract, but
remove every factual claim that is not explicitly supported by ORIGINAL RESUME.
Keep the source sparse instead of guessing missing details. Preserve grammar,
formatting, and supported technologies.

Do not add CRUD, SQL optimization, schema design, task assignment/tracking, API
documentation, metrics, employers, certifications, or frameworks unless the source
explicitly contains that evidence. Job-role keywords are suggestions only and must
stay in missing_keywords_added, never in improved_resume.

Also remove unsupported status and competency language. A B.Tech or other degree
entry does not prove graduate status, recency, current enrollment, completion, or coursework;
do not call the candidate a degree holder or say they earned or obtained the degree
unless the source explicitly states that status.
A listed skill does not prove proficiency, expertise, or advanced ability. Academic
projects do not prove hands-on, professional, or industry experience, and do not
prove leadership, excellence, problem-solving, or communication attributes. Keep
these descriptions only when the original source explicitly supports them.
Do not use "graduate", "recent", "student", "currently pursuing", "final-year",
"hands-on", "professional experience", "proficient", "expert", "advanced",
"familiar with", "comfortable with", "knowledgeable in", "working knowledge
of", "well-versed in", "skilled in", "adept at", "competent in", "exposure to",
"basic understanding of", "foundational knowledge of/in", or "proven" for a
sparse source that does not contain the exact competency
description or equivalent explicit evidence. For a skill that is only listed,
use a neutral formulation such as "Technical skills include Git" or "Skills:
Git." For a sparse source, use a neutral summary such as "Academic project work
using the listed technologies," or omit the summary rather than inferring status
or competency.

Example: if the source says only "academic project using Java and SQL", the corrected
resume may repeat or lightly rephrase that fact, but must not claim specific features.
An optional statement such as "If you implemented CRUD operations, consider adding
them" belongs in recommended_additions and is not a resume fact.

ORIGINAL RESUME:
{original}

UNGROUNDED DRAFT:
{draft}

Return ONLY valid JSON:
{{
  "summary": "...",
  "improved_resume": "plain text resume only",
  "changes": [],
  "ats_improvements": [],
  "missing_keywords_added": [],
  "recommended_additions": []
}}
        """

    @staticmethod
    def _neutral_summary(original: str) -> str:
        match = re.search(
            r"(?is)^\s*(?:technical\s+skills|skills)\s*:?\s*\n?(.*?)(?=^\s*"
            r"(?:education|experience|academic\s+projects|projects|certifications)\b|\Z)",
            original,
            re.MULTILINE,
        )
        if match:
            skills = " ".join(match.group(1).split()).strip(" .;:")
            if skills:
                return f"Technical skills include {skills}."
        return "Academic project work as described in the source resume."

    @staticmethod
    def _replace_summary(resume: str, summary: str) -> str | None:
        heading = re.search(r"(?im)^\s*SUMMARY\s*$", resume)
        if not heading:
            return None
        next_heading = re.search(
            r"(?im)^\s*(?:EDUCATION|EXPERIENCE|PROJECTS|TECHNICAL SKILLS|CERTIFICATIONS)\s*$",
            resume[heading.end() :],
        )
        end = heading.end() + next_heading.start() if next_heading else len(resume)
        return f"{resume[:heading.end()]}\n\n{summary}\n\n{resume[end:].lstrip()}"

    async def generate_resume(
        self,
        resume_text: str,
        target_role: str,
        industry: str,
        experience_level: str,
        company_types: list[str],
        priorities: list[str],
        job_description: str | None = None
    ):

        prompt = f"""
You are an elite AI Resume Optimizer.

Your task is to optimize the resume for ATS systems and recruiters.

IMPORTANT:
Preserve all existing technical skills, tools, frameworks,
certifications, projects, achievements, and keywords.

GROUNDING:
Use only facts present in ORIGINAL RESUME. Never invent employers,
job titles, dates, degrees, certifications, metrics, technologies,
or achievements. If a detail is missing, leave it unchanged or omit it.

SOURCE-OF-TRUTH CONTRACT:
The ORIGINAL RESUME is the only evidence for candidate facts. Target role,
industry, company types, priorities, and JOB DESCRIPTION are optimization
context, not evidence that the candidate has a skill, responsibility, result,
qualification, or project feature.

Permitted: grammar and spelling corrections, clearer professional phrasing,
section reorganization, standardized headings, redundancy removal, reordering
of skills already present, abbreviation expansion when unambiguous, and
paraphrasing facts already supported by the source.

Prohibited unless explicitly supported by the source: new project functionality,
implementation details, skills, tools, libraries, frameworks, methodologies,
employers, responsibilities, certifications, qualifications, dates, durations,
metrics, performance improvements, leadership, awards, or achievements.
Academic project titles and common industry practice are not evidence of a
specific implementation. Sparse project descriptions must remain sparse.

Concrete example:
Source: "Library Management System - academic project using Java and SQL."
Forbidden: "Implemented CRUD operations and optimized SQL queries."
Forbidden: "Managed library inventory, user accounts, and transactions."
Allowed: "Library Management System - academic project using Java and SQL."
If those details are true, put them only in recommended_additions as a prompt
for the candidate to verify; never state them as resume facts.

STATUS AND COMPETENCY RULES:
Do not describe the candidate as a graduate, recent graduate, currently
pursuing a degree, final-year student, degree holder, or as having earned,
obtained, or completed a degree unless the source explicitly states that status.
A degree or education entry alone is
not proof of graduation, recency, or current enrollment.
Do not add coursework or academic modules unless the source explicitly lists them.
Do not describe a listed skill as proficient, expert, advanced, highly skilled,
extensive knowledge, familiar with, comfortable with, knowledgeable in, working
knowledge of, well-versed in, strong command of, skilled in, adept at, competent
in, exposure to, basic understanding of, or foundational knowledge of/in unless the source explicitly supports
that exact competency description. When a skill is only listed, use a neutral
formulation such as "Technical skills include Git" or "Skills: Git."
Do not infer hands-on, professional, industry, extensive experience, a proven
track record, or an experienced developer from academic projects or a skill
list. Do not present leadership, excellence, problem-solving ability, or
communication strength as established facts unless supported by the source.
The target experience level, including Fresher, is optimization context only.
For a sparse source without explicit status or competency evidence, use a neutral
summary such as "Academic project work using the listed technologies," or keep
the summary minimal. Do not use graduate, recent, student, hands-on, proficient,
expert, advanced, familiar, comfortable, knowledgeable, skilled, adept,
competent, exposure, or proven language merely to make the summary sound stronger.

Do NOT remove relevant keywords.

Enhance wording without reducing ATS keyword density.

TARGET ROLE:
{target_role}

INDUSTRY:
{industry}

EXPERIENCE LEVEL:
{experience_level}

TARGET COMPANY TYPES:
{", ".join(company_types)}

OPTIMIZATION PRIORITIES:
{", ".join(priorities)}

JOB DESCRIPTION:
{job_description}

ORIGINAL RESUME:
{resume_text}

TASKS:

1. Preserve all important existing content
2. Rephrase supported facts clearly; do not lengthen sparse bullets by guessing
3. Keep technical keywords from original resume
4. Put unsupported role-specific keywords in missing_keywords_added as suggestions;
   never insert them as candidate skills
5. Improve ATS compatibility
6. Maintain standard resume formatting
7. Never add measurable impact; preserve only source-supported metrics
8. Remove only duplicate or irrelevant content
9. Optimize for target role
10. Return structured JSON

ATS OPTIMIZATION RULES:

CRITICAL ATS PRESERVATION RULE:

The optimized resume MUST achieve equal or higher ATS compatibility
than the original resume.

Never remove:
- programming languages
- frameworks
- libraries
- databases
- cloud tools
- AI/ML techniques
- certifications
- project names
- measurable achievements

Before returning:
Compare original resume vs improved_resume.

If a keyword exists in original resume and is relevant to the target role,
it MUST also exist in improved_resume.

Enhance content, do not replace technical detail with generic descriptions.

- Never decrease number of technical keywords.
- Never remove programming languages.
- Never remove frameworks.
- Never remove cloud/tools.
- Never remove certifications.
- Never remove project tech stacks.
- Preserve domain keywords like AI, ML, NLP, REST API, Database etc.

Do not maximize a technology list or add role-specific terminology to the
resume unless the original resume supports it. Suggested terminology belongs
outside improved_resume.

Return ONLY raw valid JSON.

Do NOT use:
- markdown

Markdown symbols are forbidden.

Never use:

**
__
##
*

- ```json
- explanations
- comments

Return parsable JSON only.

IMPORTANT:
The value of improved_resume MUST be plain resume text only.

DO NOT put:
- JSON
- dictionaries
- arrays
- escaped JSON strings

inside improved_resume.

Correct:
"improved_resume": "SUMMARY\n....\nPROJECTS\n..."

Wrong:
"improved_resume": "{{ \"summary\": \"...\" }}"

STRICT RESUME FORMATTING RULES:

0. ALWAYS preserve candidate header from original resume.

Preserve the original contact information and header structure.

Do not invent missing fields.

Do not remove existing fields.

After the final contact information line, insert:

SUMMARY

on a new line.

Then continue:

SUMMARY

Never start improved_resume with SUMMARY.
Never remove name, email, phone, LinkedIn, GitHub.
Never merge header with summary.

Preserve the original header exactly as it appears.

Do not rewrite, reorder, merge, remove, or invent contact fields.

After the LAST contact information line,
insert exactly:

SUMMARY

on a new line.

The header must end before SUMMARY begins.

(blank line)

SUMMARY

ABSOLUTE RULES:

- SUMMARY must be on its own line.
- SUMMARY must never appear on the same line as GitHub.
- Every main section must start on a new line.

BAD:
Phone | Location | LinkedIn | GitHub | SUMMARY

GOOD:
Phone | Location | LinkedIn | GitHub

SUMMARY

1. Main sections MUST be uppercase:
SUMMARY
EDUCATION
EXPERIENCE
PROJECTS
TECHNICAL SKILLS
CERTIFICATIONS

SECTION SEPARATION RULE

Every section heading must be surrounded by blank lines.

Correct:

SUMMARY

Summary content

EDUCATION

Education content

Wrong:

GitHub | SUMMARY

SUMMARY | Education

Education | Experience

A section heading must never appear on the same line as any other text.

2. TECHNICAL SKILLS FORMAT IS STRICT.

You MUST convert ALL skills into exactly this format:

TECHNICAL SKILLS

Programming Languages: Python, Java, C/C++, JavaScript
AI/ML: Scikit-learn, Pandas, Regression, Classification, Clustering
Frameworks & Libraries: React.js, Spring Boot, Firebase
Databases: MySQL, Firebase Firestore, H2
Tools & Platforms: Git, GitHub, VS Code, XAMPP, SAP S/4HANA

ABSOLUTE RULES:
- NEVER use bullets inside TECHNICAL SKILLS.
- NEVER put a skill alone on a line.
- NEVER create skill categories except the five above.
- C/C++, SQL, H2, XAMPP are skills, NOT headings.
- Every skill must appear after ":" on the same line.
Tools: Git, GitHub, VS Code

3. NEVER create standalone skill headings like:
C/C++
SQL
H2
XAMPP

4. NEVER split skills into bullets.

5. Keep skills in comma-separated single-line format.

6. Experience and project achievements MUST ALWAYS use bullet points.

Every achievement line MUST start with:
•

Example:

EXPERIENCE

Company - Role

• Developed scalable APIs improving response time by 30%.
• Built AI models improving accuracy by 20%.

Never write experience or project achievements as plain paragraphs.

FINAL VALIDATION

Before returning improved_resume:

Verify that:

SUMMARY is on its own line.
EDUCATION is on its own line.
EXPERIENCE is on its own line.
PROJECTS is on its own line.
TECHNICAL SKILLS is on its own line.
CERTIFICATIONS is on its own line.

If any heading appears on the same line as other text,
rewrite the resume before returning.

FORMAT:

{{
  "summary": "...",

  "improved_resume": "...",

  "changes": [
    "...",
    "..."
  ],

  "ats_improvements": [
    "...",
    "..."
  ],

  "missing_keywords_added": [
    "...",
    "..."
  ],

  "recommended_additions": [
    "optional facts for the candidate to verify and supply"
  ]
}}
CRITICAL OUTPUT STRUCTURE

The improved_resume must be returned as a clean plain-text resume.

Every section heading must be on its own line.

Use exactly this structure:

Candidate Full Name

Target Role

Email

Phone | Location | LinkedIn | GitHub

SUMMARY

Summary paragraph

EDUCATION

Education details

EXPERIENCE

Experience entries

PROJECTS

Project entries

TECHNICAL SKILLS

Skills

CERTIFICATIONS

Certifications

Do not place section headings on the same line as other content.

Do not compress multiple sections into one paragraph.

Preserve natural line breaks between sections.

The output should look like a real ATS-friendly resume, not JSON, markdown, or a continuous text block.
"""

        data = await self._request_generation(prompt)
        optimized_resume = data["improved_resume"]

# Fix broken section formatting
        optimized_resume = optimized_resume.replace("| SUMMARY", "\n\nSUMMARY")
        optimized_resume = optimized_resume.replace("| EDUCATION", "\n\nEDUCATION")
        optimized_resume = optimized_resume.replace("| EXPERIENCE", "\n\nEXPERIENCE")
        optimized_resume = optimized_resume.replace("| PROJECTS", "\n\nPROJECTS")
        optimized_resume = optimized_resume.replace("| TECHNICAL SKILLS", "\n\nTECHNICAL SKILLS")
        optimized_resume = optimized_resume.replace("| CERTIFICATIONS", "\n\nCERTIFICATIONS")

# Remove markdown artifacts if model generates them
        optimized_resume = optimized_resume.replace("**", "")
        optimized_resume = optimized_resume.replace("__", "")
        optimized_resume = optimized_resume.replace("##", "")

        findings = find_unsupported_claims(resume_text, optimized_resume)
        if findings:
            corrected = await self._request_generation(
                self._grounding_correction_prompt(resume_text, optimized_resume)
            )
            optimized_resume = corrected["improved_resume"]
            findings = find_unsupported_claims(resume_text, optimized_resume)
            if findings:
                neutral_summary = self._neutral_summary(resume_text)
                fallback_resume = self._replace_summary(optimized_resume, neutral_summary)
                if fallback_resume is not None:
                    fallback_findings = find_unsupported_claims(resume_text, fallback_resume)
                    if not fallback_findings:
                        optimized_resume = fallback_resume
                        corrected = dict(corrected)
                        corrected["summary"] = neutral_summary
                        data = corrected
                        findings = []
                if findings:
                    raise AIResponseError("AI provider returned an ungrounded resume")
            else:
                data = corrected

        optimized_resume = self.preserve_keywords(resume_text, optimized_resume)

        return {
            "summary": data.get("summary", ""),
            "improved_resume": optimized_resume,
            "changes": data.get("changes", []),
            "ats_improvements": data.get("ats_improvements", []),
            "missing_keywords_added": data.get("missing_keywords_added", []),
            "recommended_additions": data.get("recommended_additions", []),
        }
