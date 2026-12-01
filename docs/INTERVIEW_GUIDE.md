# Interview guide

## One-minute walkthrough

I migrated my Streamlit document chat into a Next.js research workspace backed by FastAPI and PostgreSQL. Uploads go to a lease-based worker that parses files, uses OCR where needed, and stores passages with page or section metadata. LangGraph routes questions to the relevant analysis workflow and searches only the user's selected sources. Hybrid retrieval combines dense similarity with BM25, rank fusion, and cross-encoder reranking. The app verifies citation IDs, shows the contributing passages, and streams the saved response over SSE. On a 14-question synthetic benchmark, reranking improved first-hit ordering, with MRR increasing from 0.8452 to 0.9643 at increased ranking latency.

## Questions to prepare

| Question | Explain |
| --- | --- |
| Why keep a sparse retriever? | BM25 preserves exact matches for identifiers and names. Embeddings capture meaning. Rank fusion combines ranks without having to calibrate raw scores. |
| Why rerank? | A cross-encoder evaluates the question and passage jointly. Scoring a shortlist controls compute. Report the measured latency cost. |
| Why LangGraph? | The graph supports conditional retry, distinct comparison retrieval, and stage updates. Deterministic ingestion stays in a plain worker. |
| How do you prevent cross-user retrieval? | Authorize the workspace and filter database rows before ranking. Test document, chat, and export isolation with two accounts. |
| What happens on a worker restart? | Jobs are recoverable after a lease expires. A lease token guards updates, and one transaction publishes all vectors. |
| What does citation verification prove? | A returned reference resolves to user-owned retrieved text. Stronger evaluation is needed to prove each claim follows from that text. |
| What changes at scale? | Replace in-process corpus scoring with an indexed vector search, move original uploads to object storage, and move limits and telemetry to shared services. |

## Resume bullets

- Migrated a Streamlit document chatbot to a Next.js and FastAPI research workspace with PostgreSQL-backed document and conversation persistence.
- Built an asynchronous ingestion worker with job leases, OCR, content deduplication, and page-level or section-level source references across six document formats.
- Implemented a LangGraph workflow for document Q&A, cross-document comparison, and report export with citation validation and SSE delivery.
- Benchmarked MiniLM, BM25, Reciprocal Rank Fusion, and BGE reranking against a FAISS baseline, increasing MRR from 0.8452 to 0.9643 on 14 synthetic queries.
