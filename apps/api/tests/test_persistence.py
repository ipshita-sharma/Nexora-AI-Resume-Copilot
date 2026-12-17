from types import SimpleNamespace

import pytest

from app.api.v1.interviews import _append_transcript_turn
from app.core.config import get_settings
from app.services.persistence.learning import replace_learning_recommendations
from app.services.security import users as user_service
from app.services.security.auth import UserContext
from app.services.security.users import ensure_user


class FakeResult:
    def scalar_one_or_none(self):
        return SimpleNamespace(id="user-1")


class FakeTransaction:
    def __init__(self, db):
        self.db = db

    async def __aenter__(self):
        self.db.transaction_started = True
        return self.db

    async def __aexit__(self, exc_type, _exc, _tb):
        self.db.transaction_rolled_back = exc_type is not None
        self.db.transaction_committed = exc_type is None
        return False


class FakeDatabase:
    def __init__(self, fail_on_add=False):
        self.fail_on_add = fail_on_add
        self.added = []
        self.transaction_started = False
        self.transaction_committed = False
        self.transaction_rolled_back = False

    def begin(self):
        return FakeTransaction(self)

    async def execute(self, _statement):
        return FakeResult()

    def add(self, value):
        if self.fail_on_add:
            raise RuntimeError("synthetic write failure")
        self.added.append(value)


class FakeUserDatabase:
    def __init__(self, user=None):
        self.user = user
        self.added = None
        self.commit_count = 0

    async def get(self, _model, _user_id):
        return self.user

    def add(self, value):
        self.added = value
        self.user = value

    async def commit(self):
        self.commit_count += 1

    async def refresh(self, _value):
        return None


def test_interview_transcript_append_returns_new_list_for_json_persistence():
    existing = [{"question": "first"}]
    updated = _append_transcript_turn(existing, {"question": "second"})

    assert existing == [{"question": "first"}]
    assert updated == [{"question": "first"}, {"question": "second"}]
    assert updated is not existing


@pytest.mark.asyncio
async def test_learning_replacement_commits_as_one_transaction():
    db = FakeDatabase()
    await replace_learning_recommendations(
        db,
        "user-1",
        [{"topic": "Synthetic topic", "priority": 1, "reason": "Synthetic", "actions": []}],
    )

    assert db.transaction_started
    assert db.transaction_committed
    assert not db.transaction_rolled_back
    assert len(db.added) == 1


@pytest.mark.asyncio
async def test_learning_replacement_rolls_back_when_insert_fails():
    db = FakeDatabase(fail_on_add=True)

    with pytest.raises(RuntimeError, match="synthetic write failure"):
        await replace_learning_recommendations(
            db,
            "user-1",
            [{"topic": "Synthetic topic", "priority": 1, "reason": "Synthetic", "actions": []}],
        )

    assert db.transaction_rolled_back
    assert not db.transaction_committed


@pytest.mark.asyncio
async def test_existing_profile_fields_are_not_overwritten(monkeypatch):
    user = SimpleNamespace(
        id="user-1",
        email="existing@example.invalid",
        full_name="User chosen name",
        avatar_url="https://example.invalid/avatar.png",
    )
    db = FakeUserDatabase(user)
    monkeypatch.setattr(
        user_service,
        "_fetch_verified_clerk_profile",
        lambda _ctx: pytest.fail("profile sync should not run for a complete profile"),
    )

    result = await ensure_user(
        db,
        UserContext(
            id="user-1",
            email="new-claim@example.invalid",
            full_name="New Clerk name",
            avatar_url="https://example.invalid/new.png",
        ),
    )

    assert result.full_name == "User chosen name"
    assert result.email == "existing@example.invalid"
    assert db.commit_count == 0


@pytest.mark.asyncio
async def test_user_provisioning_is_idempotent(monkeypatch):
    db = FakeUserDatabase()
    monkeypatch.setattr(
        user_service,
        "_fetch_verified_clerk_profile",
        lambda _ctx: pytest.fail("profile lookup is unnecessary when trusted claims include email"),
    )
    context = UserContext(
        id="user-1",
        email="verified@example.invalid",
        full_name="Verified User",
    )

    created = await ensure_user(db, context)
    second = await ensure_user(db, context)

    assert created.id == second.id == "user-1"
    assert db.commit_count == 1


@pytest.mark.asyncio
async def test_missing_profile_fields_sync_from_mocked_verified_clerk(monkeypatch):
    user = SimpleNamespace(id="user-1", email=None, full_name=None, avatar_url=None)
    db = FakeUserDatabase(user)

    async def fake_profile(_ctx):
        return {
            "email": "verified@example.invalid",
            "full_name": "Verified User",
            "avatar_url": "https://example.invalid/avatar.png",
        }

    monkeypatch.setattr(
        user_service,
        "_fetch_verified_clerk_profile",
        fake_profile,
    )

    result = await ensure_user(db, UserContext(id="user-1"))

    assert result.email == "verified@example.invalid"
    assert result.full_name == "Verified User"
    assert result.avatar_url == "https://example.invalid/avatar.png"
    assert db.commit_count == 1


@pytest.mark.asyncio
async def test_clerk_profile_fetch_accepts_only_verified_primary_email(monkeypatch):
    monkeypatch.setenv("CLERK_SECRET_KEY", "synthetic-clerk-secret")
    get_settings.cache_clear()
    user_service._profile_sync_cache.clear()

    class FakeUsers:
        async def get_async(self, *, user_id, timeout_ms):
            assert user_id == "user-1"
            assert timeout_ms == 5_000
            return SimpleNamespace(
                primary_email_address_id="email-1",
                email_addresses=[
                    SimpleNamespace(
                        id="email-1",
                        email_address="verified@example.invalid",
                        verification=SimpleNamespace(status="verified"),
                    ),
                    SimpleNamespace(
                        id="email-2",
                        email_address="unverified@example.invalid",
                        verification=SimpleNamespace(status="unverified"),
                    ),
                ],
                first_name="Verified",
                last_name="User",
                image_url="https://example.invalid/avatar.png",
            )

    monkeypatch.setattr(
        user_service,
        "Clerk",
        lambda bearer_auth: SimpleNamespace(users=FakeUsers()),
    )

    profile = await user_service._fetch_verified_clerk_profile(UserContext(id="user-1"))

    assert profile == {
        "email": "verified@example.invalid",
        "full_name": "Verified User",
        "avatar_url": "https://example.invalid/avatar.png",
    }
    get_settings.cache_clear()
