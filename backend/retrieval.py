"""Hybrid search over a bounded, workspace-scoped corpus."""
import hashlib
import math
import os
import re
from collections import Counter
from functools import lru_cache
from itertools import islice, zip_longest

import numpy as np
from sqlalchemy import select

from .store import Chunk, Document, Job

MODEL = os.getenv("EMBEDDING_MODEL", "hash-v1")
RERANKER = os.getenv("RERANK_MODEL", "")
STOPWORDS = set(["a", "an", "the", "is", "are", "was", "were", "be", "been", "of", "a", "to", "in", "on", "as", "and", "or", "for", "how", "what", "which", "when", "can", "you", "it", "its", "this", "that", "do", "does", "about", "with", "from", "me", "they", "their", "at", "by", "please", "tell"])


def tokens(text: str) -> list[str]:
    return [word for word in re.findall(r"[^\W_]+", text.casefold()) if word not in STOPWORDS]


@lru_cache(maxsize=1)
def embedding_model():
    from fastembed import TextEmbedding
    return TextEmbedding(model_name=MODEL, threads=2)


@lru_cache(maxsize=1)
def rerank_model():
    from fastembed.rerank.cross_encoder import TextCrossEncoder
    return TextCrossEncoder(model_name=RERANKER, threads=2)


def is_overview_report(question: str) -> bool:
    words = set(tokens(question))
    overview_terms = {
        "write", "create", "generate", "prepare", "draft", "research", "report", "brief",
        "key", "main", "findings", "supporting", "evidence", "limitations",
        "selected", "document", "documents", "source", "sources", "uploaded", "file", "files",
        "based", "using", "summarize", "summary", "overview", "concise", "short", "detailed",
        "overall", "include", "find", "results", "recommendations", "conclusions", "give",
    }
    return bool(words & {"report", "brief"}) and words <= overview_terms


def embed(texts: list[str]) -> list[np.ndarray]:
    if MODEL != "hash-v1":
        return [np.asarray(vector, dtype="<f4") for vector in embedding_model().embed(texts, batch_size=16)]
    vectors = []
    for text in texts:
        words = tokens(text)
        features = words + [" ".join(words[index:index + 2]) for index in range(len(words) - 1)]
        vector = np.zeros(384, dtype="<f4")
        for feature, count in Counter(features).items():
            digest = hashlib.blake2s(feature.encode(), digest_size=5).digest()
            vector[int.from_bytes(digest[:4], "little") % vector.size] += math.log1p(count) * (
                1 if digest[4] % 2 else -1
            )
        length = np.linalg.norm(vector)
        vectors.append(vector / length if length > 0 else vector)
    return vectors


def lexical_scores(query: list[str], passages: list[list[str]]) -> list[float]:
    query_terms = set(query)
    counts = [Counter(passage) for passage in passages]
    frequencies = Counter(term for count in counts for term in count.keys() & query_terms)
    average = sum(map(len, passages)) / len(passages) or 1
    scores = []
    for passage, count in zip(passages, counts, strict=True):
        length_factor = 1.5 * (0.25 + 0.75 * len(passage) / average)
        scores.append(sum(
            math.log1p((len(passages) - frequencies[term] + 0.5) / (frequencies[term] + 0.5))
            * count[term] * 2.5 / (count[term] + length_factor)
            for term in query_terms if count[term]
        ))
    return scores


def rank(question: str, texts: list[str], vectors: list[np.ndarray], strategy="hybrid",
         overview=False, limit=6) -> list[int]:
    if not texts:
        return []
    terms = tokens(question)
    query = embed([question])[0]
    dense = np.stack(vectors) @ query
    dense_order = sorted(range(len(texts)), key=lambda index: -dense[index])
    if strategy == "dense":
        return [index for index in dense_order if dense[index] > 0][:limit]
    tokenized = [tokens(text) for text in texts]
    sparse = lexical_scores(terms, tokenized)
    sparse_order = sorted(range(len(texts)), key=lambda index: -sparse[index])
    fused = Counter()
    dense_threshold = 0.30 if MODEL != "hash-v1" else 0.0
    for order, scores, threshold in ((dense_order, dense, dense_threshold), (sparse_order, sparse, 0)):
        for position, index in enumerate(order[:32], 1):
            if scores[index] > threshold and (MODEL != "hash-v1" or sparse[index] > 0):
                fused[index] += 1 / (30 + position)
    candidates = [index for index, _ in fused.most_common(24)]
    if not candidates:
        return list(range(min(limit, len(texts)))) if overview else []
    if RERANKER:
        predictions = list(rerank_model().rerank(question, [texts[index] for index in candidates]))
        candidates = [index for index, _ in sorted(
            zip(candidates, predictions, strict=True), key=lambda item: (-item[1], -fused[item[0]])
        )]
    else:
        term_set = set(terms)
        candidates.sort(key=lambda index: (
            -(len(term_set.intersection(tokenized[index])) / max(1, len(term_set))),
            -fused[index], -sparse[index],
        ))
    return candidates[:limit]


def retrieve(db, workspace_id: str, document_ids: list[str], question: str, mode: str) -> list[dict]:
    statement = (
        select(Chunk, Document.name)
        .join(Document, Document.id == Chunk.document_id)
        .join(Job, Job.document_id == Document.id)
        .where(Document.workspace_id == workspace_id, Job.status == "completed", Chunk.model == MODEL)
        .order_by(Document.created_at, Document.id, Chunk.position)
        .limit(8000)
    )
    if document_ids:
        statement = statement.where(Document.id.in_(document_ids))
    records = list(db.execute(statement))
    texts = [record.Chunk.text for record in records]
    vectors = [np.frombuffer(record.Chunk.vector, dtype="<f4") for record in records]
    if mode == "report" and is_overview_report(question):
        groups = {}
        for index, record in enumerate(records):
            groups.setdefault(record.Chunk.document_id, []).append(index)
        coverage = []
        for indices in groups.values():
            count = min(6, len(indices))
            coverage.append(
                [indices[0]] if count == 1 else
                [indices[step * (len(indices) - 1) // (count - 1)] for step in range(count)]
            )
        selected = list(islice((item for row in zip_longest(*coverage) for item in row if item is not None), 6))
    elif mode == "compare":
        groups = {}
        for index, record in enumerate(records):
            groups.setdefault(record.Chunk.document_id, []).append(index)
        if len(groups) < 2:
            return []
        selected = []
        for indices in list(groups.values())[:4]:
            local = rank(question, [texts[index] for index in indices],
                         [vectors[index] for index in indices], overview=True, limit=2)
            selected.extend(indices[index] for index in local)
    else:
        selected = rank(question, texts, vectors, overview=mode in {"summary", "quiz"})
    citations = []
    seen = set()
    for index in selected:
        record = records[index]
        passage = record.Chunk
        key = (passage.document_id, passage.text)
        if key in seen:
            continue
        seen.add(key)
        citations.append({
            "id": len(citations) + 1, "chunk_id": passage.id, "document_id": passage.document_id,
            "name": record.name, "page": passage.page, "section": passage.section, "excerpt": passage.text,
        })
    return citations
