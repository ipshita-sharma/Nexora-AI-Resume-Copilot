from sqlalchemy.engine import make_url


def normalize_asyncpg_url(database_url: str) -> str:
    """Translate libpq-only URL options before SQLAlchemy calls asyncpg.

    SQLAlchemy's asyncpg dialect passes URL query values as keyword arguments
    to ``asyncpg.connect``.  asyncpg accepts ``ssl`` but not libpq's
    ``sslmode`` or ``channel_binding`` connect keywords.  Neon URLs copied
    from libpq clients can therefore fail before a connection is attempted.
    TLS remains required through ``ssl=require``; unsupported channel-binding
    text is removed rather than passed as an invalid driver argument.
    """
    url = make_url(database_url)
    if url.drivername != "postgresql+asyncpg":
        return database_url

    query = dict(url.query)
    sslmode = query.pop("sslmode", None)
    if sslmode is not None and "ssl" not in query:
        query["ssl"] = sslmode
    query.pop("channel_binding", None)
    return url.set(query=query).render_as_string(hide_password=False)
