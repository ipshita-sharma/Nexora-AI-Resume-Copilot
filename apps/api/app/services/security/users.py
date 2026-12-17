import asyncio
import time

import structlog
from clerk_backend_api import Clerk
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.models.user import User
from app.services.security.auth import UserContext

logger = structlog.get_logger(__name__)
_profile_sync_cache: dict[str, float] = {}
_PROFILE_SYNC_TTL_SECONDS = 300.0


async def _fetch_verified_clerk_profile(ctx: UserContext) -> dict[str, str]:
    settings = get_settings()
    if not settings.clerk_secret_key:
        return {}

    now = time.monotonic()
    if _profile_sync_cache.get(ctx.id, 0) > now:
        return {}
    _profile_sync_cache[ctx.id] = now + _PROFILE_SYNC_TTL_SECONDS

    try:
        client = Clerk(bearer_auth=settings.clerk_secret_key)
        clerk_user = await asyncio.wait_for(
            client.users.get_async(user_id=ctx.id, timeout_ms=5_000),
            timeout=6.0,
        )
    except Exception as exc:  # noqa: BLE001 - external SDK failure is non-fatal
        logger.warning("clerk_profile_sync_failed", error_type=type(exc).__name__)
        return {}

    primary_id = getattr(clerk_user, "primary_email_address_id", None)
    primary_email = next(
        (
            email
            for email in (getattr(clerk_user, "email_addresses", None) or [])
            if getattr(email, "id", None) == primary_id
            and getattr(getattr(email, "verification", None), "status", None) == "verified"
        ),
        None,
    )
    profile: dict[str, str] = {}
    email_address = getattr(primary_email, "email_address", None)
    if isinstance(email_address, str) and email_address:
        profile["email"] = email_address

    first_name = getattr(clerk_user, "first_name", None) or ""
    last_name = getattr(clerk_user, "last_name", None) or ""
    full_name = " ".join(part for part in (first_name, last_name) if part).strip()
    if full_name:
        profile["full_name"] = full_name
    image_url = getattr(clerk_user, "image_url", None) or getattr(clerk_user, "profile_image_url", None)
    if isinstance(image_url, str) and image_url:
        profile["avatar_url"] = image_url
    return profile


async def ensure_user(db: AsyncSession, ctx: UserContext) -> User:
    user = await db.get(User, ctx.id)
    if user:
        synced = {}
        if not user.email and not ctx.email:
            synced = await _fetch_verified_clerk_profile(ctx)
        changed = False
        for key in ("email", "full_name", "avatar_url"):
            value = getattr(ctx, key) or synced.get(key)
            if value and not getattr(user, key):
                setattr(user, key, value)
                changed = True
        if changed:
            await db.commit()
            await db.refresh(user)
        return user

    synced = await _fetch_verified_clerk_profile(ctx) if not ctx.email else {}
    user = User(
        id=ctx.id,
        email=ctx.email or synced.get("email"),
        full_name=ctx.full_name or synced.get("full_name"),
        avatar_url=ctx.avatar_url or synced.get("avatar_url"),
        skills=[],
        profile={},
    )
    db.add(user)
    await db.commit()
    await db.refresh(user)
    return user
