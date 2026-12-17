import time
from io import BytesIO
from types import SimpleNamespace
from unittest.mock import AsyncMock

import jwt
import pytest
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import rsa
from fastapi import HTTPException
from fastapi import UploadFile as FastAPIUploadFile
from starlette.requests import Request

from app.api.v1 import resumes as resumes_api
from app.api.v1.job_matches import ensure_resume_belongs_to_user
from app.core.config import get_settings
from app.services.ai.llm import AIResponseError
from app.services.ai.resume_parser import parse_resume_file
from app.services.security.auth import get_current_user

ISSUER = "https://clerk.example"
AUTHORIZED_PARTY = "http://localhost:3000"


@pytest.fixture
def signing_keys():
    private_key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    public_key = private_key.public_key().public_bytes(
        encoding=serialization.Encoding.PEM,
        format=serialization.PublicFormat.SubjectPublicKeyInfo,
    )
    return private_key, public_key


@pytest.fixture(autouse=True)
def isolated_security_settings(monkeypatch, signing_keys):
    _, public_key = signing_keys
    monkeypatch.setenv("APP_ENV", "test")
    monkeypatch.setenv("ALLOW_ANONYMOUS_DEMO", "false")
    monkeypatch.setenv("CLERK_JWT_ISSUER", ISSUER)
    monkeypatch.setenv("CLERK_JWT_KEY", public_key.decode())
    monkeypatch.setenv("CLERK_AUTHORIZED_PARTIES", AUTHORIZED_PARTY)
    monkeypatch.setenv("CLERK_SECRET_KEY", "")
    monkeypatch.setenv("CLERK_AUDIENCE", "")
    get_settings.cache_clear()
    yield
    get_settings.cache_clear()


def make_request(token: str | None = None) -> Request:
    headers = []
    if token is not None:
        headers.append((b"authorization", f"Bearer {token}".encode()))
    return Request(
        {
            "type": "http",
            "method": "GET",
            "path": "/protected",
            "headers": headers,
        }
    )


def make_token(private_key, **overrides) -> str:
    now = int(time.time())
    claims = {
        "iss": ISSUER,
        "sub": "user_test_123",
        "exp": now + 300,
        "nbf": now - 1,
        "iat": now,
        "azp": AUTHORIZED_PARTY,
    }
    claims.update(overrides)
    return jwt.encode(claims, private_key, algorithm="RS256", headers={"kid": "test-key"})


@pytest.mark.asyncio
async def test_valid_signed_clerk_session_is_accepted(signing_keys):
    private_key, _ = signing_keys

    user = await get_current_user(make_request(make_token(private_key)))

    assert user.id == "user_test_123"


@pytest.mark.asyncio
async def test_forged_and_unsigned_tokens_are_rejected(signing_keys):
    forged_key = rsa.generate_private_key(public_exponent=65537, key_size=2048)

    forged = make_token(forged_key)
    unsigned = jwt.encode(
        {"iss": ISSUER, "sub": "attacker", "exp": int(time.time()) + 300},
        key=None,
        algorithm="none",
    )

    for token in (forged, unsigned):
        with pytest.raises(HTTPException) as error:
            await get_current_user(make_request(token))
        assert error.value.status_code == 401


@pytest.mark.asyncio
async def test_expired_wrong_issuer_and_invalid_audience_are_rejected(signing_keys, monkeypatch):
    private_key, _ = signing_keys

    expired = make_token(private_key, exp=int(time.time()) - 1)
    wrong_issuer = make_token(private_key, iss="https://wrong.example")
    monkeypatch.setenv("CLERK_AUDIENCE", "nexora-api")
    get_settings.cache_clear()
    invalid_audience = make_token(private_key, aud="different-api")

    for token in (expired, wrong_issuer, invalid_audience):
        with pytest.raises(HTTPException) as error:
            await get_current_user(make_request(token))
        assert error.value.status_code == 401


@pytest.mark.asyncio
async def test_missing_authentication_does_not_fall_back_to_demo(monkeypatch):
    with pytest.raises(HTTPException) as error:
        await get_current_user(make_request())
    assert error.value.status_code == 401

    monkeypatch.setenv("ALLOW_ANONYMOUS_DEMO", "true")
    get_settings.cache_clear()
    user = await get_current_user(make_request())
    assert user.id == "demo-user"


@pytest.mark.asyncio
async def test_invalid_token_never_falls_back_to_demo(monkeypatch, signing_keys):
    monkeypatch.setenv("ALLOW_ANONYMOUS_DEMO", "true")
    get_settings.cache_clear()

    forged_key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    with pytest.raises(HTTPException) as error:
        await get_current_user(make_request(make_token(forged_key)))
    assert error.value.status_code == 401


def make_upload(filename: str, content: bytes, content_type: str) -> FastAPIUploadFile:
    return FastAPIUploadFile(
        file=BytesIO(content),
        filename=filename,
        headers={"content-type": content_type},
    )


@pytest.mark.asyncio
async def test_upload_parser_sanitizes_filename_and_reads_text():
    upload = make_upload("../../candidate.txt", b"Python and FastAPI", "text/plain")

    text, filename, content = await parse_resume_file(upload)

    assert text == "Python and FastAPI"
    assert filename == "candidate.txt"
    assert content == b"Python and FastAPI"


@pytest.mark.asyncio
async def test_upload_parser_rejects_invalid_type_and_oversized_file(monkeypatch):
    invalid_pdf = make_upload("resume.pdf", b"not a pdf", "application/pdf")
    with pytest.raises(HTTPException) as invalid_error:
        await parse_resume_file(invalid_pdf)
    assert invalid_error.value.status_code == 415

    monkeypatch.setenv("MAX_UPLOAD_SIZE_BYTES", "1024")
    get_settings.cache_clear()
    oversized = make_upload("resume.txt", b"x" * 1025, "text/plain")
    with pytest.raises(HTTPException) as size_error:
        await parse_resume_file(oversized)
    assert size_error.value.status_code == 413


@pytest.mark.asyncio
async def test_job_match_resume_id_must_belong_to_current_user():
    class FakeDatabase:
        async def get(self, _model, _resume_id):
            return SimpleNamespace(user_id="another-user")

    with pytest.raises(HTTPException) as error:
        await ensure_resume_belongs_to_user(FakeDatabase(), "resume-1", "current-user")
    assert error.value.status_code == 404


@pytest.mark.asyncio
async def test_failed_resume_analysis_does_not_persist_upload_artifact(monkeypatch):
    async def fake_ensure_user(_db, _ctx):
        return SimpleNamespace(id="synthetic-user", target_role=None)

    async def fake_parse_resume_file(_file, _fallback_text):
        return "Synthetic Python resume", "synthetic.pdf", b"%PDF-synthetic"

    async def fake_analyze(self, *_args, **_kwargs):
        raise AIResponseError("synthetic invalid response")

    save_bytes = AsyncMock()
    monkeypatch.setattr(resumes_api, "ensure_user", fake_ensure_user)
    monkeypatch.setattr(resumes_api, "parse_resume_file", fake_parse_resume_file)
    monkeypatch.setattr(resumes_api.ResumeAnalyzer, "analyze", fake_analyze)
    monkeypatch.setattr(resumes_api, "reserve_ai_quota", AsyncMock())
    monkeypatch.setattr(resumes_api.StorageProvider, "save_bytes", save_bytes)

    with pytest.raises(AIResponseError):
        await resumes_api.analyze_resume(
            current_user=SimpleNamespace(id="clerk_synthetic"),
            db=object(),
        )

    save_bytes.assert_not_awaited()

