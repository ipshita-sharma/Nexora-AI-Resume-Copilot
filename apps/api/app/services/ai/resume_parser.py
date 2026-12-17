import re
from io import BytesIO
from pathlib import Path
from zipfile import BadZipFile, ZipFile

from fastapi import HTTPException, UploadFile, status
from pypdf.errors import PdfReadError

from app.core.config import get_settings

SECTION_ALIASES = {
    "summary": ["summary", "profile", "objective"],
    "experience": ["experience", "work experience", "employment", "projects"],
    "education": ["education", "academics"],
    "skills": ["skills", "technical skills", "technologies"],
    "certifications": ["certifications", "certificates", "achievements"],
}

ALLOWED_EXTENSIONS = {".pdf", ".docx", ".txt"}
GENERIC_CONTENT_TYPES = {"", "application/octet-stream"}
CONTENT_TYPES = {
    ".pdf": {"application/pdf"},
    ".docx": {
        "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
        "application/zip",
    },
    ".txt": {"text/plain"},
}


def _safe_original_filename(filename: str) -> str:
    return Path(filename.replace("\\", "/")).name


def _validate_upload(filename: str, content_type: str, content: bytes) -> str:
    safe_filename = _safe_original_filename(filename)
    suffix = Path(safe_filename).suffix.lower()
    if not safe_filename or suffix not in ALLOWED_EXTENSIONS:
        raise HTTPException(status_code=status.HTTP_415_UNSUPPORTED_MEDIA_TYPE, detail="Unsupported resume format")

    if content_type not in GENERIC_CONTENT_TYPES and content_type not in CONTENT_TYPES[suffix]:
        raise HTTPException(status_code=status.HTTP_415_UNSUPPORTED_MEDIA_TYPE, detail="Invalid resume content type")

    if suffix == ".pdf" and not content.startswith(b"%PDF-"):
        raise HTTPException(status_code=status.HTTP_415_UNSUPPORTED_MEDIA_TYPE, detail="Invalid PDF file")

    if suffix == ".docx":
        if not content.startswith(b"PK"):
            raise HTTPException(status_code=status.HTTP_415_UNSUPPORTED_MEDIA_TYPE, detail="Invalid DOCX file")
        try:
            with ZipFile(BytesIO(content)) as archive:
                names = set(archive.namelist())
                if "[Content_Types].xml" not in names or "word/document.xml" not in names:
                    raise HTTPException(status_code=status.HTTP_415_UNSUPPORTED_MEDIA_TYPE, detail="Invalid DOCX file")
                if archive.testzip() is not None:
                    raise HTTPException(status_code=status.HTTP_415_UNSUPPORTED_MEDIA_TYPE, detail="Invalid DOCX file")
        except BadZipFile as exc:
            raise HTTPException(status_code=status.HTTP_415_UNSUPPORTED_MEDIA_TYPE, detail="Invalid DOCX file") from exc

    return safe_filename


async def parse_resume_file(
    file: UploadFile | None,
    fallback_text: str | None = None,
) -> tuple[str, str | None, bytes | None]:
    settings = get_settings()
    if file is None:
        text = (fallback_text or "").strip()
        if len(text) > settings.max_resume_text_chars:
            raise HTTPException(status_code=status.HTTP_413_CONTENT_TOO_LARGE, detail="Resume text is too large")
        return text, None, None

    filename = file.filename or ""
    content = await file.read(settings.max_upload_size_bytes + 1)
    if len(content) > settings.max_upload_size_bytes:
        raise HTTPException(status_code=status.HTTP_413_CONTENT_TOO_LARGE, detail="Resume file is too large")

    safe_filename = _validate_upload(filename, (file.content_type or "").lower(), content)
    suffix = Path(safe_filename).suffix.lower()
    if suffix == ".pdf":
        try:
            from pypdf import PdfReader

            reader = PdfReader(BytesIO(content))
            text = "\n".join(page.extract_text() or "" for page in reader.pages)
            text = text.strip()
        except (KeyError, OSError, PdfReadError, ValueError):
            text = ""
    elif suffix == ".docx":
        try:
            from docx import Document

            document = Document(BytesIO(content))
            text = "\n".join(paragraph.text for paragraph in document.paragraphs).strip()
        except (BadZipFile, KeyError, OSError, ValueError):
            text = ""
    else:
        try:
            text = content.decode("utf-8").strip()
        except UnicodeDecodeError:
            text = ""

    if len(text) > settings.max_resume_text_chars:
        raise HTTPException(status_code=status.HTTP_413_CONTENT_TOO_LARGE, detail="Resume text is too large")

    return text, safe_filename, content


def extract_sections(text: str) -> dict[str, str]:
    normalized = text.replace("\r", "\n")
    matches: list[tuple[str, int, int]] = []

    for canonical, aliases in SECTION_ALIASES.items():
        for alias in aliases:
            pattern = rf"(?im)^\s*({re.escape(alias)})\s*:?\s*$"
            for match in re.finditer(pattern, normalized):
                matches.append((canonical, match.start(), match.end()))

    matches.sort(key=lambda item: item[1])
    sections: dict[str, str] = {}
    for index, (name, _, end) in enumerate(matches):
        next_start = matches[index + 1][1] if index + 1 < len(matches) else len(normalized)
        value = normalized[end:next_start].strip()
        if value and name not in sections:
            sections[name] = value[:6000]

    if not sections:
        sections["summary"] = normalized[:6000].strip()
    return sections
