import io
import json

import pymupdf
import pytest
from docx import Document as WordDocument
from openpyxl import Workbook

from backend.agent import classify, verify
from backend.ingestion import chunk, validate
from backend.retrieval import embed, rank
from backend.store import Chunk, Document, Session
from backend.worker import process_one

AUTH = {"email": "researcher@example.net", "password": "long-test-password"}
FILES = {
    "alpine.txt": b"The Alpine Field Lab budget was $48,000. Samples were collected on Tuesdays.",
    "coastal.txt": b"The Coastal Water Study budget was $62,000. Samples were collected on Thursdays.",
}


def register(client, credentials=AUTH):
    response = client.post("/api/auth/register", json=credentials)
    assert response.status_code == 201, response.text
    headers = {"Authorization": "Bearer " + response.json()["access_token"]}
    spaces = client.get("/api/workspaces", headers=headers).json()
    return headers, spaces[0]["id"]


def upload(client, workspace, headers, name, raw):
    return client.post(f"/api/workspaces/{workspace}/documents", headers=headers, files={"file": (name, raw)})


def ask(client, chat, headers, **settings):
    response = client.post(f"/api/conversations/{chat}/ask", headers=headers, json=settings)
    assert response.status_code == 200, response.text
    events = [item.splitlines() for item in response.text.strip().split("\n\n")]
    return [(lines[0].removeprefix("event: "), json.loads(lines[1].removeprefix("data: "))) for lines in events]


def test_auth_and_rotating_sessions(client):
    assert client.get("/api/workspaces").status_code == 401
    assert client.get("/readyz").json()["status"] == "ready"
    headers, _ = register(client)
    original_cookie = client.cookies.get("dm_refresh")
    assert client.get("/api/settings", headers=headers).json()["email"] == AUTH["email"]
    assert client.post("/api/auth/login", json={**AUTH, "password": "bad-long-password"}).status_code == 401
    assert client.post("/api/auth/refresh", headers={"Origin": "https://unrelated.example"}).status_code == 403
    assert client.post("/api/auth/refresh").status_code == 200
    assert client.cookies.get("dm_refresh") != original_cookie
    assert client.post("/api/auth/logout").status_code == 204
    assert client.post("/api/auth/refresh").status_code == 401
    assert client.post("/api/auth/login", json=AUTH).status_code == 200


def test_ingestion_chat_source_isolation_export_and_deletion(client):
    headers, workspace = register(client)
    documents = []
    for name, raw in FILES.items():
        result = upload(client, workspace, headers, name, raw)
        assert result.status_code == 202, result.text
        assert result.json()["status"] == "queued"
        documents.append(result.json())
    assert upload(client, workspace, headers, "duplicate.txt", FILES["alpine.txt"]).status_code == 409
    assert upload(client, workspace, headers, "not-a-pdf.pdf", b"not a pdf").status_code == 422
    assert process_one() and process_one()
    assert not process_one()
    assert all(item["progress"] == 100 for item in client.get(
        f"/api/workspaces/{workspace}/documents", headers=headers
    ).json())
    first = documents[0]
    other, _ = register(client, {**AUTH, "email": "other@example.net"})
    assert client.get(f"/api/documents/{first['id']}/preview", headers=other).status_code == 404
    assert client.get(f"/api/documents/{first['id']}/download", headers=other).status_code == 404
    assert client.get(f"/api/workspaces/{workspace}/documents", headers=other).status_code == 404
    chat = client.post(f"/api/workspaces/{workspace}/conversations", headers=headers,
                       json={"title": "Research budgets"}).json()["id"]
    assert client.get(f"/api/conversations/{chat}/messages", headers=other).status_code == 404
    events = ask(client, chat, headers, question="Compare the research budgets", mode="compare")
    assert any(name == "delta" for name, _ in events)
    assert events[-1][0] == "done", events
    answer = events[-1][1]
    assert "$48,000" in answer["content"] and "$62,000" in answer["content"]
    assert {citation["document_id"] for citation in answer["citations"]} == {item["id"] for item in documents}
    passage = answer["citations"][0]
    preview = client.get(f"/api/documents/{passage['document_id']}/preview", headers=headers).json()
    assert any(item["id"] == passage["chunk_id"] and item["text"] == passage["excerpt"] for item in preview["passages"])
    assert client.get(f"/api/messages/{answer['id']}/export/md", headers=headers).status_code == 200
    assert client.get(f"/api/messages/{answer['id']}/export/pdf", headers=headers).content.startswith(b"%PDF")
    assert client.get(f"/api/messages/{answer['id']}/export/md", headers=other).status_code == 404
    assert ask(client, chat, headers, question="Compare the research budgets", regenerate=True)[-1][1]["id"] == answer["id"]
    assert len(client.get(f"/api/conversations/{chat}/messages", headers=headers).json()) == 2
    assert client.delete(f"/api/documents/{first['id']}", headers=headers).status_code == 204
    assert client.get(f"/api/documents/{first['id']}/preview", headers=headers).status_code == 404
    with Session() as db:
        assert db.get(Document, first["id"]) is None
        assert db.query(Chunk).filter_by(document_id=first["id"]).count() == 0
    assert not client.get(f"/api/conversations/{chat}/messages", headers=headers).json()[-1]["citations"]


def test_failure_retry_and_demo(client):
    headers, workspace = register(client)
    doc = upload(client, workspace, headers, "empty.txt", b" \n ").json()
    assert process_one()
    result = client.get(f"/api/workspaces/{workspace}/documents", headers=headers).json()[0]
    assert result["status"] == "failed"
    assert client.post(f"/api/documents/{doc['id']}/retry", headers=headers).json()["status"] == "queued"
    assert client.post(f"/api/documents/{doc['id']}/retry", headers=headers).status_code == 409
    assert process_one()
    demo = client.post("/api/auth/demo")
    assert demo.status_code == 201
    demo_headers = {"Authorization": f"Bearer {demo.json()['access_token']}"}
    space_id = client.get("/api/workspaces", headers=demo_headers).json()[0]["id"]
    assert len(client.get(f"/api/workspaces/{space_id}/documents", headers=demo_headers).json()) == 3
    assert client.get(f"/api/workspaces/{workspace}/documents", headers=demo_headers).status_code == 404


def pdf_bytes(scanned=False):
    with pymupdf.open() as pdf:
        first = pdf.new_page()
        first.insert_text((72, 100), "The first page describes research instruments.")
        if scanned:
            second = pdf.new_page()
            with pymupdf.open() as raster:
                sheet = raster.new_page(width=500, height=260)
                sheet.insert_text((40, 90), "Second page budget is 48000 dollars.", fontsize=22)
                second.insert_image(second.rect, pixmap=sheet.get_pixmap(dpi=140))
        return pdf.tobytes()


def test_pdf_page_numbers_and_scanned_page_ocr():
    raw = pdf_bytes(scanned=True)
    validate(".pdf", raw)
    items = chunk(".pdf", raw)
    assert items[0].page == 1
    assert items[1].page == 2 and "48000" in items[1].text


@pytest.mark.parametrize(("extension", "raw", "section"), [
    (".md", b"## Protocol\nCollect the water samples on Tuesday.", "Protocol"),
    (".csv", b"Date,Sample\n2024-01-03,water", "CSV"),
    (".txt", b"Collect samples on Tuesday.", None),
])
def test_text_parsers_and_chunk_boundaries(extension, raw, section):
    validate(extension, raw)
    result = chunk(extension, raw, size=8, overlap=2)
    assert result[0].section == section
    assert result[0].page is None
    parts = chunk(".txt", b"one two three four five six seven", size=4, overlap=1)
    assert [part.text for part in parts] == ["one two three four", "four five six seven"]


def test_office_formats():
    docx = WordDocument()
    docx.add_heading("Research methods", level=1)
    docx.add_paragraph("Collect samples at the coastline.")
    xlsx = Workbook()
    xlsx.active.title = "Measurements"
    xlsx.active.append(["sample", "temperature"])
    xlsx.active.append(["water", 7])
    for suffix, office, title in ((".docx", docx, "Research methods"), (".xlsx", xlsx, "Measurements")):
        stream = io.BytesIO()
        office.save(stream)
        raw = stream.getvalue()
        validate(suffix, raw)
        assert chunk(suffix, raw)[0].section == title


def test_retrieval_citation_validation_and_routing():
    assert classify({"requested": "auto", "question": "Compare outcomes."})["mode"] == "compare"
    texts = ["Research budget was $48,000.", "Cold water samples arrived early.", "The materials were returned."]
    assert rank("What was the research budget?", texts, embed(texts))[0] == 0
    assert rank("Saturn rings", texts, embed(texts)) == []
    citation = {"id": 1, "name": "budget.txt", "excerpt": texts[0]}
    verified = verify({"draft": "The answer is [990]", "trace": [], "citations": [citation],
                       "question": "What was the budget?", "mode": "chat"})
    assert "[990]" not in verified["answer"] and "[1]" in verified["answer"]


@pytest.mark.parametrize("provider,key_name,budget_field", [
    ("groq", "GROQ_API_KEY", "max_completion_tokens"),
    ("gemini", "GEMINI_API_KEY", "max_tokens"),
])
def test_provider_request_and_evidence_validation(monkeypatch, provider, key_name, budget_field):
    from backend import agent

    citation = {"id": 1, "name": "budget.txt", "excerpt": "The budget was $48,000."}
    state = {"citations": [citation], "question": "What was the budget?", "mode": "chat", "trace": []}
    monkeypatch.setattr(agent, "PROVIDER", provider)
    monkeypatch.delenv(key_name, raising=False)
    with pytest.raises(RuntimeError, match="missing its API key"):
        agent.generate(state)
    monkeypatch.setenv(key_name, "local-test-key")

    def provider_post(url, *, headers, timeout, json):
        assert url == agent.PROVIDERS[provider][0]
        assert headers["Authorization"] == "Bearer local-test-key"
        assert timeout == 30 and json[budget_field] > 0
        assert json["messages"][0]["role"] == "system"
        assert citation["excerpt"] in json["messages"][1]["content"]
        return agent.httpx.Response(200, request=agent.httpx.Request("POST", url),
                                    json={"choices": [{"message": {"content": "The budget was $48,000. [1]"}}]})

    monkeypatch.setattr(agent.httpx, "post", provider_post)
    result = agent.verify({**state, **agent.generate(state)})
    assert result["answer"] == "The budget was $48,000. [1]"
    assert result["citations"] == [citation]


def test_inline_worker_parks_until_committed_work_wakes_it(monkeypatch):
    from threading import Event, Thread

    from backend import worker
    from backend.store import Base, engine

    Base.metadata.create_all(engine)
    stop = Event()
    parked = Event()
    resumed = Event()
    calls = []

    class ObservedWakeup(Event):
        def wait(self, timeout=None):
            if timeout is None:
                parked.set()
            return super().wait(timeout)

    def process():
        calls.append(True)
        if len(calls) == 2:
            resumed.set()
        return False

    monkeypatch.setattr(worker, "process_one", process)
    wakeup = ObservedWakeup()
    thread = Thread(target=worker.run_inline, args=(stop, wakeup), daemon=True)
    thread.start()
    try:
        assert parked.wait(3)
        assert len(calls) == 1
        wakeup.set()
        assert resumed.wait(3)
        assert len(calls) == 2
    finally:
        stop.set()
        wakeup.set()
        thread.join(3)
    assert not thread.is_alive()


def test_generic_report_uses_indexed_pdfs_when_provider_abstains(client, monkeypatch):
    from backend import agent

    headers, workspace = register(client)
    indexed = []
    for name, paragraph in (
        ("sample-layout.pdf", "Lorem ipsum dolor sit amet. This page demonstrates paragraph typography."),
        ("sample-table.pdf", "The template contains a heading and two empty columns."),
    ):
        with pymupdf.open() as pdf:
            page = pdf.new_page()
            page.insert_text((48, 60), paragraph)
            result = upload(client, workspace, headers, name, pdf.tobytes())
        assert result.status_code == 202
        indexed.append(result.json()["id"])
        assert process_one()

    monkeypatch.setenv("GROQ_API_KEY", "test-key")
    monkeypatch.setattr(agent, "PROVIDER", "groq")

    def provider_abstains(url, **kwargs):
        return agent.httpx.Response(200, request=agent.httpx.Request("POST", url),
                                    json={"choices": [{"message": {"content": "INSUFFICIENT_EVIDENCE"}}]})

    monkeypatch.setattr(agent.httpx, "post", provider_abstains)
    chat = client.post(f"/api/workspaces/{workspace}/conversations", headers=headers,
                       json={"title": "Sample PDF report"}).json()["id"]
    prompt = "Write a research report on the key findings, supporting evidence, and limitations."
    events = ask(client, chat, headers, question=prompt, mode="report", document_ids=indexed)
    assert events[-1][0] == "done"
    answer = events[-1][1]
    assert "### Limitations" in answer["content"] and "paragraph typography" in answer["content"]
    assert {item["document_id"] for item in answer["citations"]} == set(indexed)

    focused = ask(client, chat, headers, question="Write a research report on dragon migration.",
                  mode="report", document_ids=indexed)[-1][1]
    assert "couldn't find enough evidence" in focused["content"]
    assert focused["citations"] == []
