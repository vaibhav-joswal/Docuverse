# Architecture

The Next.js application proxies API calls to FastAPI through a same-origin path. PostgreSQL persists account data, source bytes, searchable chunks, vectors, processing jobs, and conversations. Docker Compose runs ingestion as a separate process. Local native development can use SQLite and an inline worker.

```mermaid
flowchart LR
  UI[Next.js workspace] --> API[FastAPI]
  API --> DB[(PostgreSQL)]
  Worker[Ingestion worker] --> DB
  API --> Graph[LangGraph]
  Graph --> DB
  Graph --> Provider[Groq or Gemini]
```

## Ingestion and retrieval

An upload creates the source and its job in one transaction. The worker claims a job with a lease, extracts the content, embeds passages in batches, and publishes vectors and completion status in one transaction. Expired leases allow interrupted jobs to be reclaimed. The worker ties progress and writes to the lease token, which prevents a stale attempt from publishing over its successor.

PDFs use PyMuPDF text extraction with OCR on individual scanned pages. DOCX headings, Markdown sections, and spreadsheet tabs supply structural metadata. The chunker uses 150-word windows with 30-word overlap by default. File hashes are unique per workspace. Original downloads require ownership and use an attachment response.

The query pipeline filters completed chunks to the authorized workspace and chosen documents before scoring. Dense cosine similarity and BM25 scores supply independent rankings. Reciprocal Rank Fusion chooses candidates, and the configured cross-encoder or term-coverage scorer reranks them. The comparison workflow retrieves per source to prevent a single document from dominating the output.

```mermaid
flowchart TD
  Q[Question and source scope] --> C[Classify and rewrite]
  C --> Dense[Dense retrieval]
  C --> Sparse[BM25 retrieval]
  Dense --> Fuse[Rank fusion]
  Sparse --> Fuse
  Fuse --> Rank[Rerank]
  Rank --> Mode{Evidence available?}
  Mode -->|Yes| Draft[Generate or quote]
  Mode -->|No| Need[Request stronger evidence]
  Draft --> Verify[Validate source references]
  Verify --> Stream[Save and stream]
```

The graph selects an analysis workflow, rewrites short follow-ups, and retries once with the original query if the rewrite produced no evidence. It emits stage updates while working. The API verifies reference IDs, persists the final result, and streams the validated text in chunks over SSE. Citations identify real source chunks and page or section labels. Reference validation establishes that the source exists. Claim-level entailment remains a separate evaluation task.

## Data model

| Record | Purpose |
| --- | --- |
| Account and refresh session | Argon2id credentials, expiring hashed session token |
| Workspace | Account boundary for source and conversation queries |
| Document and job | Original file bytes, SHA-256 digest, job ownership and progress |
| Chunk | Workspace-scoped indexed text, citation metadata, vector, and model ID |
| Conversation and message | Chat history, evidence links, and workflow trace |

### Portfolio trade-offs

PostgreSQL consolidates the durable queue, uploads, and vectors so the pilot can run with one database. Vector search currently scores an authorized in-process corpus of up to 8,000 passages. Higher document volumes call for an ANN index, dedicated object storage, and distributed rate limiting. A public rollout should scale the relevant bottleneck after load testing and migration planning.
