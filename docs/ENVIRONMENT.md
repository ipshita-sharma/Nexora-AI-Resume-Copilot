# Environment Setup

## Required

```bash
DATABASE_URL=postgresql+asyncpg://postgres:postgres@localhost:5432/copilot
# Optional direct URL for a controlled Alembic release; do not use as app runtime URL.
ALEMBIC_DATABASE_URL=
BACKEND_CORS_ORIGINS=http://localhost:3000
NEXT_PUBLIC_API_URL=http://localhost:8000
NEXT_PUBLIC_CLERK_PUBLISHABLE_KEY=pk_test_...
CLERK_SECRET_KEY=sk_test_...
```

## AI Providers

Mock mode works without network credentials:

```bash
AI_PROVIDER=mock
ENABLE_SENTENCE_TRANSFORMERS=false
```

OpenAI:

```bash
AI_PROVIDER=openai
OPENAI_API_KEY=...
OPENAI_MODEL=gpt-4.1-mini
```

Gemini:

```bash
AI_PROVIDER=gemini
GOOGLE_API_KEY=...
GEMINI_MODEL=gemini-2.0-flash
```

Groq:

```bash
AI_PROVIDER=groq
GROQ_API_KEY=your-groq-api-key
GROQ_MODEL=openai/gpt-oss-120b
GROQ_FAST_MODEL=openai/gpt-oss-20b
AI_REQUEST_TIMEOUT_SECONDS=30
AI_RETRY_COUNT=1
AI_USER_REQUESTS_PER_MINUTE=4
AI_GLOBAL_REQUESTS_PER_MINUTE=8
AI_USER_REQUESTS_PER_DAY=20
AI_GLOBAL_REQUESTS_PER_DAY=80
```

`GROQ_MODEL` is the complex-workflow model. `GROQ_FAST_MODEL` is the faster conversational model used by the AI assistant. Keep both model IDs configurable through environment variables; do not commit actual credentials.
AI requests use a bounded timeout and retry policy; keep `AI_REQUEST_TIMEOUT_SECONDS` between 1 and 120 and `AI_RETRY_COUNT` between 0 and 3.
Minute and daily quota values reserve `AI_RETRY_COUNT + 1` provider attempts per
logical request, so they protect shared free-tier limits even when a retry is
needed. The default daily ceilings are 20 attempts per user and 80 attempts
globally.

Enable local Hugging Face sentence-transformer embeddings when the model is available or your runtime can download it:

```bash
ENABLE_SENTENCE_TRANSFORMERS=true
EMBEDDING_MODEL=sentence-transformers/all-MiniLM-L6-v2
```

The default installation omits the ML extra and uses deterministic hashing
embeddings. Install local ML support explicitly with `pip install -e ".[ml]"`.

## Storage

Local:

```bash
STORAGE_PROVIDER=local
LOCAL_UPLOAD_DIR=uploads
```

Cloudinary:

```bash
STORAGE_PROVIDER=cloudinary
CLOUDINARY_URL=cloudinary://...
```

Uploaded Cloudinary raw assets are stored with authenticated delivery. Future
downloads must use Cloudinary's time-limited signed download URL helper; never
publish `secure_url` values as public resume links.

S3:

```bash
STORAGE_PROVIDER=s3
AWS_ACCESS_KEY_ID=...
AWS_SECRET_ACCESS_KEY=...
AWS_REGION=us-east-1
S3_BUCKET=...
S3_ENDPOINT_URL=https://<project-ref>.storage.supabase.co/storage/v1/s3
S3_FORCE_PATH_STYLE=true
S3_SERVER_SIDE_ENCRYPTION=false
```

For Supabase Storage, use the generated S3 access key and secret with the
direct storage endpoint. Keep the bucket private. Supabase provides encryption
at rest; do not send an S3 server-side-encryption header. The API stores
`s3://` references rather than public URLs. In staging/production, remote
storage is mandatory and local fallback is disabled.

## Neon connection split

Use a pooled Neon endpoint in `DATABASE_URL` and a direct endpoint only in
`ALEMBIC_DATABASE_URL` for controlled migrations. For asyncpg, use TLS with
`?sslmode=require`; the application translates it to asyncpg's `ssl=require`
and strips unsupported libpq `channel_binding` query text. Do not pass
`channel_binding` as an asyncpg connection keyword.

For hosted free-tier connection limits:

```bash
DB_POOL_SIZE=3
DB_MAX_OVERFLOW=2
```

## Auth

Backend Clerk verification requires the issuer and either the Clerk secret key or the PEM JWT public key. Configure authorized frontend origins explicitly:

```bash
CLERK_JWT_ISSUER=https://your-instance.clerk.accounts.dev
CLERK_SECRET_KEY=sk_test_...
CLERK_JWT_KEY="-----BEGIN PUBLIC KEY-----\n...\n-----END PUBLIC KEY-----"
CLERK_AUTHORIZED_PARTIES=http://localhost:3000,https://your-production-frontend.example.com
CLERK_AUDIENCE=
CLERK_HOSTED_DEMO=false
ALLOW_ANONYMOUS_DEMO=false
```

Obtain these values from the Clerk Dashboard: the issuer from the instance's Frontend API/session-token configuration, the secret key from API Keys, and the PEM JWT public key from API Keys → Show JWT public key. Never commit the secret key or PEM key. The backend uses Clerk's official Python SDK for signature, expiration, not-before, audience, and authorized-party validation, then checks the configured issuer.

Anonymous demo mode is only permitted when explicitly enabled in local development/test:

```bash
APP_ENV=development
ALLOW_ANONYMOUS_DEMO=true
```

It is rejected for staging and production environments.

For a zero-cost hosted portfolio without an owned custom domain, keep
`APP_ENV=production`, set `CLERK_HOSTED_DEMO=true`, and use the existing Clerk
Development issuer (`https://<instance>.clerk.accounts.dev`) with `pk_test_...`
and `sk_test_...` keys. Authentication remains mandatory and
`ALLOW_ANONYMOUS_DEMO` must remain false. This is a hosted Development-instance
demo rather than Clerk Production deployment.

Upload limits:

```bash
MAX_UPLOAD_SIZE_BYTES=5242880
MAX_RESUME_TEXT_CHARS=50000
```
