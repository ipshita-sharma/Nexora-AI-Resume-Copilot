# Deployment Guide

## Frontend on Vercel

Project root: `apps/web`

Build command:

```bash
npm run build
```

Required environment variables:

```bash
NEXT_PUBLIC_APP_URL=https://your-domain.vercel.app
NEXT_PUBLIC_API_URL=https://your-api.onrender.com
NEXT_PUBLIC_CLERK_PUBLISHABLE_KEY=pk_live_...
```

## Backend on Render Free

Project root: `apps/api`

Render Blueprint settings:

```bash
runtime: python
plan: free
rootDir: apps/api
buildCommand: pip install --no-cache-dir .
startCommand: uvicorn app.main:app --host 0.0.0.0 --port $PORT
healthCheckPath: /health
```

The free web service does not run a `preDeployCommand`. Apply migrations
manually from a trusted workstation against the fresh deployment database:

```bash
cd apps/api
ALEMBIC_DATABASE_URL='postgresql+asyncpg://USER:PASSWORD@DIRECT-NEON-HOST/DATABASE?sslmode=require' \
  alembic upgrade head
```

Required environment variables:

```bash
APP_ENV=production
DATABASE_URL=postgresql+asyncpg://USER:PASSWORD@POOLER-NEON-HOST/DATABASE?sslmode=require
DB_POOL_SIZE=3
DB_MAX_OVERFLOW=2
BACKEND_CORS_ORIGINS=https://your-domain.vercel.app
CLERK_JWT_ISSUER=https://your-production-clerk-issuer
CLERK_SECRET_KEY=sk_live_...
CLERK_JWT_KEY=<optional PEM public key when secret-key verification is not used>
CLERK_AUTHORIZED_PARTIES=https://your-domain.vercel.app
CLERK_AUDIENCE=
# Set true only for the explicit hosted portfolio demo using Clerk Development keys.
CLERK_HOSTED_DEMO=false
ALLOW_ANONYMOUS_DEMO=false
AI_PROVIDER=groq
GROQ_API_KEY=...
GROQ_MODEL=openai/gpt-oss-120b
GROQ_FAST_MODEL=openai/gpt-oss-20b
AI_USER_REQUESTS_PER_MINUTE=4
AI_GLOBAL_REQUESTS_PER_MINUTE=8
AI_USER_REQUESTS_PER_DAY=20
AI_GLOBAL_REQUESTS_PER_DAY=80
STORAGE_PROVIDER=s3
AWS_ACCESS_KEY_ID=...
AWS_SECRET_ACCESS_KEY=...
AWS_REGION=us-east-1
S3_BUCKET=private-nexora-documents
S3_ENDPOINT_URL=https://<project-ref>.storage.supabase.co/storage/v1/s3
S3_FORCE_PATH_STYLE=true
S3_SERVER_SIDE_ENCRYPTION=false
```

For Supabase Storage, generate S3 credentials in the Supabase Storage S3
configuration and keep them server-side. Use a private bucket and the direct
storage endpoint above. Supabase manages encryption at rest; its S3 endpoint
does not accept the `x-amz-server-side-encryption` header, so keep
`S3_SERVER_SIDE_ENCRYPTION=false`. Do not use Supabase browser, anonymous, or
service-role keys for this S3 adapter.

The adapter passes the configured endpoint, credentials, region, and path-style
addressing to boto3. In production, storage configuration is mandatory and
remote-storage failures never fall back to local disk.

The application also keeps its existing 5 MB per-upload limit. Supabase Free
provides the provider-level storage and egress restrictions; no paid storage
upgrade is required for the configured zero-cost limits.

The `render.yaml` file contains these free-service settings and intentionally
does not run migrations. The service binds to Render's `$PORT` and uses
`/health` for readiness. Never place the direct migration URL in the repo.

OpenAI remains supported:

```bash
AI_PROVIDER=openai
OPENAI_API_KEY=...
OPENAI_MODEL=gpt-4.1-mini
```

Gemini remains supported:

```bash
AI_PROVIDER=gemini
GOOGLE_API_KEY=...
GEMINI_MODEL=gemini-2.0-flash
```

## Database on Neon

Use PostgreSQL. If available, enable:

```sql
CREATE EXTENSION IF NOT EXISTS vector;
CREATE EXTENSION IF NOT EXISTS pg_trgm;
```

Use a fresh Neon database for the hosted demo. The FastAPI app creates tables
automatically only in development and test environments. Production does not
call `Base.metadata.create_all`.

Use Neon’s pooled endpoint for the running application and its direct endpoint
for Alembic. The application uses SQLAlchemy’s asyncpg dialect and translates
`sslmode=require` to asyncpg’s `ssl=require`. asyncpg does not accept libpq’s
`channel_binding` keyword through SQLAlchemy, so do not append
`channel_binding=require` to an asyncpg URL; the normalizer removes it if a
provider-generated URL contains it. TLS remains required.

```bash
DATABASE_URL='postgresql+asyncpg://USER:PASSWORD@POOLER-NEON-HOST/DATABASE?sslmode=require'
ALEMBIC_DATABASE_URL='postgresql+asyncpg://USER:PASSWORD@DIRECT-NEON-HOST/DATABASE?sslmode=require'
```

Run `ALEMBIC_DATABASE_URL=... alembic upgrade head` once from the trusted
workstation. Do not run migrations independently from every worker.

The default pool is intentionally conservative (`DB_POOL_SIZE=3`,
`DB_MAX_OVERFLOW=2`) for a free backend and Neon connection limits. Local
PostgreSQL URLs remain supported.

The existing local `copilot` database was adopted at baseline revision `22ca288a56d8` only after backup and isolated-restore verification. The integrity-constraint revision `31bc43bc1d08` was subsequently applied after backup, isolated-restore, schema-equivalence, and data-integrity verification. Any future migration must still follow the same backup and deployment review process.

## Docker

Local stack:

```bash
cp .env.example .env
docker compose up --build
```

Services:

- Web: `http://localhost:3000`
- API: `http://localhost:8000`
- Docs: `http://localhost:8000/docs`
- PostgreSQL: `localhost:5432`

## Storage and free-tier limits

Render's local filesystem is ephemeral. Keep `STORAGE_PROVIDER=local` only for
development/test. In hosted environments use a private S3-compatible bucket
with public access blocked, or Cloudinary uploads with `type=authenticated` and
time-limited signed download URLs. The API stores S3 objects as private `s3://`
references and never exposes a public resume URL. Cloudinary authenticated raw
assets likewise require signed access. A remote provider failure returns a
sanitized 503; production never silently falls back to local disk.

DOCX exports are streamed and removed from the temporary `exports/` directory
after the response completes. PDF reports are generated in memory.

Sentence-transformer/PyTorch support is optional because it is too heavy for a
512 MB free instance. The default install uses deterministic hashing
embeddings. For local ML development, install the optional extra:

```bash
pip install -e ".[dev,ml]"
```

## Public-demo safeguards

Keep Clerk authentication enabled, set `ALLOW_ANONYMOUS_DEMO=false`, restrict
`BACKEND_CORS_ORIGINS` and `CLERK_AUTHORIZED_PARTIES` to the deployed Vercel
origin. AI requests are authenticated and reserved in PostgreSQL-backed
per-user and global minute and daily windows before provider retries, returning
HTTP 429 when limits are reached.

The public demo should use synthetic resumes only. Do not migrate local
uploads, exports, database dumps, or personal records into Neon or remote
storage.

### Zero-cost hosted Clerk Development demo

Clerk Production requires a domain owned and configured by the operator. If a
custom domain is not available, the hosted portfolio can explicitly use the
existing Clerk Development instance while retaining `APP_ENV=production` and
all authentication safeguards:

```bash
# Vercel frontend
NEXT_PUBLIC_APP_URL=https://your-project.vercel.app
NEXT_PUBLIC_API_URL=https://your-api.onrender.com
NEXT_PUBLIC_CLERK_PUBLISHABLE_KEY=pk_test_...

# Render backend
APP_ENV=production
CLERK_HOSTED_DEMO=true
CLERK_JWT_ISSUER=https://your-instance.clerk.accounts.dev
CLERK_SECRET_KEY=sk_test_...
CLERK_AUTHORIZED_PARTIES=https://your-project.vercel.app
BACKEND_CORS_ORIGINS=https://your-project.vercel.app
ALLOW_ANONYMOUS_DEMO=false
```

`CLERK_HOSTED_DEMO=true` is accepted only with `APP_ENV=production`, an
HTTPS `.clerk.accounts.dev` issuer, and a Clerk Development secret key. It does
not enable anonymous access or automatic schema creation. This is a hosted
development-instance demo, not Clerk Production certification. For Clerk
Production, set `CLERK_HOSTED_DEMO=false` and use production keys and issuer
after configuring an owned domain.
