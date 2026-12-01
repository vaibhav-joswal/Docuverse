# DocuMind AI 2.0

DocuMind is a private document research workspace for asking questions, comparing sources, and exporting evidence-backed research briefs. It evolves Docuverse's Streamlit application into a Next.js frontend, FastAPI backend, independent ingestion worker, and LangGraph retrieval workflow.

## Try it locally

Use Docker Compose with PostgreSQL and a separate worker.

```bash
docker compose up --build
```

Open [DocuMind](http://localhost:3000) and choose **Open demo workspace**. The demo contains three synthetic research documents. Try “What was the Alpine Field Lab budget?”, select two sources to compare them, or generate and export a research brief. Click a citation to highlight the indexed passage. The local backend exposes [Swagger UI](http://localhost:8000/docs), [liveness](http://localhost:8000/healthz), and [readiness](http://localhost:8000/readyz).

For a native setup, install Tesseract with the English language pack, Python 3.12+, and Node 22+. Then run each service in a separate terminal.

```bash
python -m pip install -r backend/requirements.txt -r backend/requirements-dev.txt
python -m uvicorn backend.main:app --port 8000
```

```bash
npm --prefix frontend ci
npm --prefix frontend run dev
```

Development uses SQLite, deterministic CPU retrieval, and extractive evidence by default. To enable semantic retrieval and cross-encoder reranking, install `backend/requirements-models.txt` and configure both the API and the worker.

```bash
export EMBEDDING_MODEL=sentence-transformers/all-MiniLM-L6-v2
export RERANK_MODEL=BAAI/bge-reranker-base
```

Set `WITH_MODELS=1` when building Docker images with semantic models. Use a fresh workspace or reupload documents when changing the embedding model. Both services must use the same model ID.

To enable generated answers, set `LLM_PROVIDER=groq` or `LLM_PROVIDER=gemini` and configure the matching key through the deployment environment. `LLM_MODEL` overrides the default model. Use a provider account and plan appropriate for the documents you process.

## Workspace preview

![DocuMind comparing two uploaded studies and showing their citations](docs/screenshots/cited-comparison.png)

[View the landing page](docs/screenshots/landing.png)

## Use cases

| Use case | Workflow |
| --- | --- |
| Research synthesis | Upload sources, generate a brief, verify its citations, and export the result |
| Document comparison | Select two or more documents and compare the relevant evidence |
| Structured review | Use JSON extraction, study questions, quizzes, timelines, or table analysis |
| AI engineering evaluation | Compare dense FAISS and hybrid retrieval using shared relevance labels |

## Architecture and operations

- [Architecture and data model](docs/ARCHITECTURE.md)
- [Render deployment and cost profile](docs/DEPLOYMENT.md)
- [Methods and measured retrieval results](docs/EVALUATION.md)
- [Security controls and open issues](docs/SECURITY.md)
- [Interview walkthrough and resume bullets](docs/INTERVIEW_GUIDE.md)
- [Delivery checklist](docs/STATUS.md)

The legacy Streamlit files are retained for the original entry point. The v2 backend preserves the original choice of PyMuPDF and FastEmbed while recording actual page or section metadata and filtering evidence by workspace ownership.

## Run checks

```bash
ruff check backend
python -m pytest -q
python -m backend.evaluate
npm --prefix frontend run lint
npm --prefix frontend run build
npm --prefix frontend run typecheck
cd frontend
npx playwright install chromium
npm run test:e2e
```

To test a deployed instance, give Playwright its public URL through `DOCUMIND_TEST_URL`. Tests create synthetic demo workspaces. GitHub Actions checks PostgreSQL migrations, backend tests, frontend build and types, browser workflows, Docker images, and configured deployment health endpoints.

Public links depend on publishing the feature branch and provisioning the deployment. This repository stores source and measurements only. Runtime secrets belong in environment settings.
