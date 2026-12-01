# Retrieval evaluation

The test corpus contains nine indexed passages from three synthetic water-research documents. Fourteen questions have hand-labeled relevant document sections. Both configurations use the same passages and MiniLM embeddings. The original-style baseline builds a FAISS IndexFlatL2 and returns the top three matches, mirroring Docuverse's dense retrieval stage. The upgraded run adds BM25, Reciprocal Rank Fusion, and the BGE cross-encoder.

| Pipeline | Precision@3 | Recall@3 | MRR | Mean rank latency |
| --- | ---: | ---: | ---: | ---: |
| FAISS + MiniLM | 0.3810 | 1.0000 | 0.8452 | 4.375 ms |
| MiniLM + BM25 + BGE reranker | 0.3810 | 1.0000 | 0.9643 | 136.221 ms |

Source labels and executable benchmark are in [evaluate.py](../backend/evaluate.py). The UI loads [the measured result](../backend/evaluation_results.json) from the API. Precision and recall were unchanged, while the first relevant result ranked higher on average. The workload is too small and homogeneous to infer performance on real customer documents. Timing reflects warm local retrieval, excludes generation and network time, and will vary by machine.

```bash
python -m pip install -r backend/requirements.txt -r backend/requirements-dev.txt -r backend/requirements-models.txt
EMBEDDING_MODEL=sentence-transformers/all-MiniLM-L6-v2 \
RERANK_MODEL=BAAI/bge-reranker-base \
python -m backend.evaluate --output backend/evaluation_results.json
```

Model cache initialization is excluded from ranking timings. The comparison holds ingestion constant and evaluates retrieval, not the whole legacy Streamlit product. Citation linkage is covered by integration tests. Claim faithfulness, answer relevancy, end-to-end latency, token counts, model cost, and live failure rates require provider-backed evaluation and are pending.
