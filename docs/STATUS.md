# Delivery status

| Area | Status |
| --- | --- |
| Migration | Implemented on the `feature/documind-v2` branch based on Docuverse `main`. |
| Accounts and workspaces | Implemented and tested for registration, login, refresh, isolated demos, ownership, and settings. |
| Document ingestion | Implemented. Verified upload, dedupe, processing, retry, deletion, mixed text/scanned PDF, and Office parsing. |
| Storage and queue | Implemented using PostgreSQL for source bytes, vectors, and job state. Verified with an independent local worker. |
| Hybrid search | Implemented and benchmarked with MiniLM, BM25, RRF, and BGE. Hash-vector mode is available for constrained compute. |
| Graph and generation | Implemented LangGraph routing, follow-up rewrite, bounded fallback, trace, reference validation, and extractive answers. Groq and Gemini configuration and request tests exist. Hosted provider verification awaits credentials. |
| UI and intelligence | Implemented desktop and mobile workspaces, scoped chat, preview highlights, report export, and evaluation. Provider-backed analysis quality awaits a live provider run. |
| Build and tests | Backend tests, Alembic schema checks, frontend lint and type checks, frontend production build, and local browser tests passed. Docker image builds and GitHub Actions execution remain unverified. |
| GitHub publication | Repository authorization is confirmed and the feature branch has been created. Use the pull request and commit checks to review publishing and CI status. |
| Public deployment | Pending durable PostgreSQL access and deployment settings. An independent Render worker needs a paid plan. Public endpoint URLs are pending. |
| Open items | Provider-backed end-to-end evaluation, visual and chart understanding, claim-level verification, dedicated vector and object stores at higher volumes, centralized telemetry, and long-running research jobs. |

A complete production sign-off requires the public URL workflow, live model verification, and a successful deployment smoke test. Review the [deployment guide](DEPLOYMENT.md) and the [security notes](SECURITY.md) before processing private documents on a public instance.
