# Deployment

The `render.yaml` Blueprint configures two Docker web services on the feature branch. The API is directly accessible for Swagger. The frontend proxies API requests through Next.js so refresh cookies remain first-party. This profile runs the ingestion worker in the API process and uses external PostgreSQL for persistence.

## Render setup

1. Publish `feature/documind-v2` and run the GitHub workflow. Install the Render GitHub app for this repository if linking the two services to CI-gated deploys.
2. Create the Blueprint in the intended Render workspace. Use the exact assigned public frontend URL for API `WEB_ORIGIN` and the public API URL for frontend `API_ORIGIN`. The frontend URL has no trailing slash. `API_ORIGIN` is compiled during the frontend Docker build, so rebuild after changing it.
3. Supply `DATABASE_URL` for a durable PostgreSQL database. Generate or use the generated `JWT_SECRET` and retain it across deployments. Keep `APP_ENV=production` and `COOKIE_SECURE=1`.
4. Optional provider configuration uses `LLM_PROVIDER`, one corresponding API key, and an optional `LLM_MODEL`. Set the values in Render alongside the database connection. For external model mode, allow the required egress and verify that the provider plan and retention terms suit your workload.
5. The backend container runs `alembic upgrade head` before startup. Check `/readyz` and `/docs`. Open the frontend and run the [browser workflow](../frontend/tests/workspace.spec.ts) with `DOCUMIND_TEST_URL` set to its public URL.
6. Set GitHub repository variables `DOCUMIND_PUBLIC_API` and `DOCUMIND_PUBLIC_WEB` after both origins are reachable to enable future health checks.

For a separate Render worker, use the API image and start it with `python -m backend.worker`. Set `INLINE_WORKER=0` on the web API after verifying the worker can consume jobs. The worker needs the same database and embedding model, and it must start after the migration. Use `WITH_MODELS=1` to install the optional model runtime during container builds. The MiniLM/BGE benchmark required approximately 2 GiB of peak memory on the test machine. Benchmark model memory under representative traffic and size the instance with headroom.

## Costs and availability

| Component | Configured portfolio profile | Cost or constraint |
| --- | --- | --- |
| Frontend/API compute | Two free Render web instances | $0 within included usage. They share workspace quotas and can sleep. |
| PostgreSQL | External database URL | Provider-dependent. Render's free database expires after 30 days. |
| Worker | Inline with the free API | Included in the API instance. A separate Render worker requires paid compute. |
| Storage and vectors | PostgreSQL | Included within the database quota and billed with its storage use. |
| Generation | Local extractive mode | No token charges. Configured Groq or Gemini usage follows the provider plan. |

Check [Render free-tier terms](https://render.com/docs/free), [Render pricing](https://render.com/pricing), and the selected provider's quota and billing terms before enabling hosted features. No cloud resources were provisioned for this implementation.

## Smoke tests

Verify account registration and demo entry, upload two files, observe jobs reach Ready, ask for a comparison, open a cited passage, export a PDF, and reload to verify history. Check that a second account cannot preview or retrieve the original account's files. If a service fails to deploy, check the source branch, build logs, and readiness result before retrying.
