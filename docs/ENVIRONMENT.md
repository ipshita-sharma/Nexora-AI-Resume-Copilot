# Environment Setup

## Required

```bash
DATABASE_URL=postgresql+asyncpg://postgres:postgres@localhost:5432/copilot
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
```

`GROQ_MODEL` is the complex-workflow model. `GROQ_FAST_MODEL` is the faster conversational model used by the AI assistant. Keep both model IDs configurable through environment variables; do not commit actual credentials.
AI requests use a bounded timeout and retry policy; keep `AI_REQUEST_TIMEOUT_SECONDS` between 1 and 120 and `AI_RETRY_COUNT` between 0 and 3.

Enable local Hugging Face sentence-transformer embeddings when the model is available or your runtime can download it:

```bash
ENABLE_SENTENCE_TRANSFORMERS=true
EMBEDDING_MODEL=sentence-transformers/all-MiniLM-L6-v2
```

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

S3:

```bash
STORAGE_PROVIDER=s3
AWS_ACCESS_KEY_ID=...
AWS_SECRET_ACCESS_KEY=...
AWS_REGION=us-east-1
S3_BUCKET=...
```

## Auth

Backend Clerk verification requires the issuer and either the Clerk secret key or the PEM JWT public key. Configure authorized frontend origins explicitly:

```bash
CLERK_JWT_ISSUER=https://your-instance.clerk.accounts.dev
CLERK_SECRET_KEY=sk_test_...
CLERK_JWT_KEY="-----BEGIN PUBLIC KEY-----\n...\n-----END PUBLIC KEY-----"
CLERK_AUTHORIZED_PARTIES=http://localhost:3000,https://your-production-frontend.example.com
CLERK_AUDIENCE=
ALLOW_ANONYMOUS_DEMO=false
```

Obtain these values from the Clerk Dashboard: the issuer from the instance's Frontend API/session-token configuration, the secret key from API Keys, and the PEM JWT public key from API Keys → Show JWT public key. Never commit the secret key or PEM key. The backend uses Clerk's official Python SDK for signature, expiration, not-before, audience, and authorized-party validation, then checks the configured issuer.

Anonymous demo mode is only permitted when explicitly enabled in local development/test:

```bash
APP_ENV=development
ALLOW_ANONYMOUS_DEMO=true
```

It is rejected for staging and production environments.

Upload limits:

```bash
MAX_UPLOAD_SIZE_BYTES=5242880
MAX_RESUME_TEXT_CHARS=50000
```
