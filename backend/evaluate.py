"""Run the same labeled corpus through original-style FAISS and upgraded retrieval."""
import argparse
import json
from pathlib import Path
from statistics import mean
from time import perf_counter

import faiss
import numpy as np

from .ingestion import chunk
from .retrieval import MODEL, RERANKER, embed, rank
from .samples import SAMPLES

CASES = [
    ("Who led the Alpine Field Lab?", {("Field Research.md", "Field Research")}),
    ("How much was budgeted for the Coastal Water Study?", {("Coastal Study.md", "Coastal Study")}),
    ("What was the Coastal Water Study pH?", {("Coastal Study.md", "Findings")}),
    ("What temperatures were the water samples stored at?", {
        ("Field Research.md", "Collection protocol"), ("Coastal Study.md", "Collection protocol"),
    }),
    ("Which study collected duplicate samples for quality assurance?", {("Coastal Study.md", "Collection protocol")}),
    ("When did the committee review submissions?", {("Operations Notes.md", "Reporting")}),
    ("What equipment measured pH?", {("Operations Notes.md", "Equipment")}),
    ("What was the Alpine Field Lab budget?", {("Field Research.md", "Field Research")}),
    ("Which team sampled 18 sites?", {("Coastal Study.md", "Findings")}),
    ("What was the final submission deadline?", {("Operations Notes.md", "Reporting")}),
    ("Which researchers checked the collection log?", {("Field Research.md", "Collection protocol")}),
    ("What instruments did the Alpine Field Lab use?", {("Operations Notes.md", "Equipment")}),
    ("When did the Coastal Study finish?", {("Coastal Study.md", "Findings")}),
    ("Which lead researchers are named?", {("Field Research.md", "Field Research"), ("Coastal Study.md", "Coastal Study")}),
]


def benchmark():
    corpus = [(name, item) for name, source in SAMPLES.items() for item in chunk(".md", source.encode())]
    texts = [item.text for _, item in corpus]
    labels = [(name, item.section) for name, item in corpus]
    vectors = embed(texts)
    faiss.omp_set_num_threads(1)
    index = faiss.IndexFlatL2(vectors[0].size)
    index.add(np.ascontiguousarray(vectors, dtype=np.float32))
    if RERANKER:
        rank(CASES[0][0], texts, vectors, limit=3)
    runs = []
    for hybrid in (False, True):
        precision, recall, reciprocal_rank, timings = [], [], [], []
        for question, expected in CASES:
            start = perf_counter()
            if hybrid:
                found = rank(question, texts, vectors, limit=3)
            else:
                _, indices = index.search(np.asarray(embed([question]), dtype=np.float32), 3)
                found = indices[0]
            timings.append((perf_counter() - start) * 1000)
            outcomes = [labels[item] in expected for item in found]
            precision.append(sum(outcomes) / 3)
            recall.append(sum(outcomes) / len(expected))
            reciprocal_rank.append(next((1 / position for position, hit in enumerate(outcomes, 1) if hit), 0))
        runs.append({
            "name": "Hybrid + rerank" if hybrid else "FAISS dense baseline",
            "precision_at_3": round(mean(precision), 4), "recall_at_3": round(mean(recall), 4),
            "mrr": round(mean(reciprocal_rank), 4), "latency_ms": round(mean(timings), 3),
        })
    return {"cases": len(CASES), "passages": len(texts), "embedding": MODEL,
            "reranker": RERANKER or "term coverage", "runs": runs}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    payload = json.dumps(benchmark(), indent=2) + "\n"
    if args.output:
        args.output.write_text(payload)
    print(payload, end="")
