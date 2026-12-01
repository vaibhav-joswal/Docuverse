# Deployment

## Free portfolio setup

The Render Blueprint provisions one free Docker API. Vercel serves the Next.js frontend, Neon stores the data, and Groq generates answers. Next.js proxies browser API calls to Render so the refresh cookie remains first-party.

1. Create a Neon Free project and copy its PostgreSQL connection string with TLS enabled. Keep the value in the deployment secret settings.
2. Deploy the API from `feature/documind-v2` in the intended Render workspace. Use the Blueprint or a free Docker web service with `backend/Dockerfile` and the repository root as the build context. The container runs `alembic upgrade head` before starting.
3. Use `DATABASE_URL`, a generated `JWT_SECRET`, `APP_ENV=production`, `COOKIE_SECURE=1`, `INLINE_WORKER=1`, `LLM_PROVIDER=groq`, and the Free tier's `GROQ_API_KEY` on Render. Keep `EMBEDDING_MODEL` and `RERANK_MODEL` at their lightweight defaults on this profile.
   The Docker API also accepts a Render Secret File named for each of `DATABASE_URL`, `JWT_SECRET`, `GROQ_API_KEY`, and `GEMINI_API_KEY`. Store only the raw value in each file. An explicitly set environment variable takes precedence.
4. Import the repository into Vercel Hobby with `frontend` as the root directory and `feature/documind-v2` as the production branch for the demo. Set Vercel's `API_ORIGIN` to the public Render API origin. Use the stable Vercel origin for Render's `WEB_ORIGIN`, without a trailing slash.
5. Verify the API at `/readyz` and `/docs`, then run the [browser workflow](../frontend/tests/workspace.spec.ts) with `DOCUMIND_TEST_URL` set to the Vercel origin.
6. Set GitHub repository variables `DOCUMIND_PUBLIC_API` and `DOCUMIND_PUBLIC_WEB` after both origins are reachable to enable future health checks.

The inline worker wakes when a committed upload, demo, or retry creates work. It also recovers interrupted work on startup and at lease expiry. When the queue is empty it waits without querying PostgreSQL, allowing Neon compute to go idle.

For a separate Render worker, use the API image and start it with `python -m backend.worker`. Set `INLINE_WORKER=0` on the web API after verifying the worker can consume jobs. The worker needs the same database and embedding model, and it must start after the migration. Use `WITH_MODELS=1` to install the optional model runtime during container builds. The MiniLM/BGE benchmark required approximately 2 GiB of peak memory on the test machine. Benchmark model memory under representative traffic and size the instance with headroom.

## Costs and availability

| Component | Configured portfolio profile | Cost or constraint |
| --- | --- | --- |
| Frontend/API compute | Vercel Hobby and one free Render web instance | $0 within included usage. The Render API can sleep and shares workspace quotas. |
| PostgreSQL | Neon Free | Governed by the Neon Free project's storage and compute allowances. |
| Worker | Inline with the free API | Included in the API instance. A separate Render worker requires paid compute. |
| Storage and vectors | PostgreSQL | Included within the database quota and billed with its storage use. |
| Generation | Groq Free | Governed by the account's free rate and token limits. |

Check [Render free-tier terms](https://render.com/docs/free), [Render pricing](https://render.com/pricing), and the selected provider's quota and billing terms before enabling hosted features.

## Smoke tests

Verify account registration and demo entry, upload two files, observe jobs reach Ready, ask for a comparison, open a cited passage, export a PDF, and reload to verify history. Check that a second account cannot preview or retrieve the original account's files. If a service fails to deploy, check the source branch, build logs, and readiness result before retrying.
