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

## Backend on Render or Railway

Project root: `apps/api`

Build command:

```bash
pip install -e .
```

Pre-deploy command:

```bash
alembic upgrade head
```

Start command:

```bash
uvicorn app.main:app --host 0.0.0.0 --port $PORT
```

Required environment variables:

```bash
DATABASE_URL=postgresql+asyncpg://...
BACKEND_CORS_ORIGINS=https://your-domain.vercel.app
CLERK_JWT_ISSUER=https://your-instance.clerk.accounts.dev
CLERK_SECRET_KEY=sk_live_...
CLERK_JWT_KEY=<PEM public key if secret-key JWKS verification is not used>
CLERK_AUTHORIZED_PARTIES=https://your-domain.vercel.app
CLERK_AUDIENCE=
ALLOW_ANONYMOUS_DEMO=false
AI_PROVIDER=groq
GROQ_API_KEY=...
GROQ_MODEL=openai/gpt-oss-120b
GROQ_FAST_MODEL=openai/gpt-oss-20b
```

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

## Database on Neon or Supabase

Use PostgreSQL. If available, enable:

```sql
CREATE EXTENSION IF NOT EXISTS vector;
CREATE EXTENSION IF NOT EXISTS pg_trgm;
```

The FastAPI app creates tables automatically only in development and test environments. Production does not call `Base.metadata.create_all`.

Production deployments must run the migration command as a single release/pre-deploy step before starting application workers:

```bash
alembic upgrade head
```

On Render this is configured as `preDeployCommand` in `infra/render.yaml`. Render availability for `preDeployCommand` depends on the selected service configuration and plan. A failed pre-deploy command must stop the deployment before application traffic is served. If the selected deployment does not support it, run the same command once as a dedicated release job before starting the web containers; do not run migrations independently from every worker.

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
