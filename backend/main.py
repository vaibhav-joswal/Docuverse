"""DocuMind API and the application entry point."""
import hashlib
import io
import json
import logging
import os
import re
import secrets
import threading
from contextlib import asynccontextmanager
from pathlib import Path
from urllib.parse import quote
from xml.sax.saxutils import escape

from fastapi import Depends, FastAPI, File, HTTPException, Request, Response, UploadFile
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse, StreamingResponse
from reportlab.lib.styles import getSampleStyleSheet
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer
from sqlalchemy import delete, func, select, text
from sqlalchemy.exc import IntegrityError

from .agent import PROVIDER, PROVIDERS, graph
from .ingestion import MAX_BYTES, validate
from .samples import SAMPLES
from .schemas import ChatInput, Credentials, Title
from .security import (
    check_origin,
    cookie_secure,
    create_session,
    digest,
    hasher,
    password_matches,
    rates,
    subject,
)
from .store import (
    Base,
    Chunk,
    Conversation,
    Document,
    Job,
    Message,
    RefreshSession,
    Session,
    User,
    Workspace,
    engine,
    now,
)
from .worker import run_inline

logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(application):
    if PROVIDER not in {"extractive", *PROVIDERS}:
        raise RuntimeError("Unsupported LLM_PROVIDER")
    if os.getenv("APP_ENV") == "production":
        invalid = []
        if engine.dialect.name != "postgresql":
            invalid.append("DATABASE_URL must point to PostgreSQL")
        if len(os.getenv("JWT_SECRET", "")) < 32:
            invalid.append("JWT_SECRET must be at least 32 characters")
        if not cookie_secure:
            invalid.append("COOKIE_SECURE must be 1")
        if invalid:
            raise RuntimeError("Invalid production settings. " + ". ".join(invalid) + ".")
    if os.getenv("INIT_DB", "1") == "1":
        Base.metadata.create_all(engine)
    stop = threading.Event()
    worker = None
    wakeup = threading.Event()
    if os.getenv("INLINE_WORKER", "1") == "1":
        worker = threading.Thread(target=run_inline, args=(stop, wakeup), daemon=True)
        worker.start()
    application.state.ingestion_wakeup = wakeup if worker else None
    try:
        yield
    finally:
        stop.set()
        wakeup.set()
        if worker:
            worker.join(timeout=2)


app = FastAPI(title="DocuMind AI", version="2.0.0", lifespan=lifespan)


@app.exception_handler(RequestValidationError)
async def validation_error(_, error):
    fields = [{"field": ".".join(map(str, item["loc"])), "message": item["msg"]} for item in error.errors()]
    return JSONResponse({"detail": "Check the submitted fields.", "fields": fields}, status_code=422)


@app.middleware("http")
async def request_limits(request: Request, call_next):
    if request.method in {"POST", "PATCH"}:
        is_upload = request.method == "POST" and request.url.path.endswith("/documents")
        length = request.headers.get("content-length")
        max_size = MAX_BYTES + 65536 if is_upload else 32768
        if length is None and not is_upload and not request.headers.get("transfer-encoding"):
            length = "0"
        if length is None or not length.isdecimal() or len(length) > 12:
            return JSONResponse({"detail": "Specify the request content length."}, status_code=411)
        if int(length) > max_size:
            return JSONResponse({"detail": "The request exceeds the allowed size."}, status_code=413)
    result = await call_next(request)
    if request.url.path.startswith("/api/"):
        result.headers["Cache-Control"] = "no-store"
        result.headers["X-Content-Type-Options"] = "nosniff"
    return result


def database():
    with Session() as db:
        yield db


def client_key(request: Request) -> str:
    return request.client.host if request.client else "unknown"


def current_user(user_id=Depends(subject), db=Depends(database)) -> User:
    user = db.get(User, user_id)
    if not user or (user.demo and user.created_at < now() - 86400):
        raise HTTPException(401, "Your session expired.")
    return user


def owned_workspace(db, user, workspace_id):
    result = db.scalar(select(Workspace).where(Workspace.id == workspace_id, Workspace.user_id == user.id))
    if result is None:
        raise HTTPException(404, "Workspace not found.")
    return result


def owned_document(db, user, document_id):
    result = db.scalar(select(Document).join(Workspace).where(
        Document.id == document_id, Workspace.user_id == user.id
    ))
    if result is None:
        raise HTTPException(404, "Document not found.")
    return result


def owned_conversation(db, user, conversation_id):
    result = db.scalar(select(Conversation).join(Workspace).where(
        Conversation.id == conversation_id, Workspace.user_id == user.id
    ))
    if result is None:
        raise HTTPException(404, "Conversation not found.")
    return result


def workspace_view(workspace):
    return {"id": workspace.id, "title": workspace.title}


def conversation_view(conversation):
    return {"id": conversation.id, "title": conversation.title}


def message_view(message):
    return {"id": message.id, "role": message.role, "content": message.content,
            "citations": message.citations, "trace": message.trace}


def document_view(document, job):
    return {"id": document.id, "name": document.name, "size": document.size,
            "extension": document.extension, "job_id": job.id, "status": job.status,
            "progress": job.progress, "error": job.error}


def wake_ingestion(request: Request) -> None:
    if request.app.state.ingestion_wakeup is not None:
        request.app.state.ingestion_wakeup.set()


def queue_document(db, workspace, filename, contents):
    doc = Document(workspace_id=workspace.id, name=filename, extension=Path(filename).suffix.lower(),
                   size=len(contents), digest=hashlib.sha256(contents).hexdigest(), content=contents)
    db.add(doc)
    db.flush()
    job = Job(document_id=doc.id)
    db.add(job)
    db.flush()
    return doc, job


@app.get("/healthz")
def health():
    return {"status": "ok"}


@app.get("/readyz")
def readiness(db=Depends(database)):
    db.execute(select(Workspace.id).limit(1))
    db.execute(text("SELECT 1"))
    if PROVIDER != "extractive" and not os.getenv(PROVIDERS[PROVIDER][1]):
        raise HTTPException(503, "AI provider configuration is incomplete.")
    return {"status": "ready", "generation": PROVIDER}


@app.post("/api/auth/register", status_code=201)
def register(payload: Credentials, request: Request, response: Response, db=Depends(database)):
    check_origin(request)
    rates.check(("register", client_key(request)), 8, 900)
    try:
        user = User(email=payload.email, password=hasher.hash(payload.password))
        db.add(user)
        db.flush()
        db.add(Workspace(user_id=user.id, title="My research workspace"))
        session = create_session(db, user, response)
        db.commit()
        return session
    except IntegrityError as error:
        db.rollback()
        raise HTTPException(409, "An account already uses this email.") from error


@app.post("/api/auth/login")
def login(payload: Credentials, request: Request, response: Response, db=Depends(database)):
    check_origin(request)
    rates.check(("login", client_key(request)), 15, 900)
    user = db.scalar(select(User).where(User.email == payload.email, User.demo.is_(False)))
    if not password_matches(user.password if user else None, payload.password):
        raise HTTPException(401, "Email or password is incorrect.")
    session = create_session(db, user, response)
    db.commit()
    return session


@app.post("/api/auth/demo", status_code=201)
def demo(request: Request, response: Response, db=Depends(database)):
    check_origin(request)
    rates.check(("demo", client_key(request)), 8, 900)
    db.execute(delete(User).where(User.demo.is_(True), User.created_at < now() - 86400))
    user = User(email=f"{secrets.token_hex(12)}@demo.documind.invalid", password="!", demo=True)
    db.add(user)
    db.flush()
    workspace = Workspace(user_id=user.id, title="Water Research Demo")
    db.add(workspace)
    db.flush()
    for name, contents in SAMPLES.items():
        queue_document(db, workspace, name, contents.encode())
    session = create_session(db, user, response)
    db.commit()
    wake_ingestion(request)
    return session


@app.post("/api/auth/refresh")
def refresh(request: Request, response: Response, db=Depends(database)):
    check_origin(request)
    rates.check(("refresh", client_key(request)), 120, 300)
    refresh_cookie = request.cookies.get("dm_refresh")
    if not refresh_cookie:
        raise HTTPException(401, "Sign in to continue.")
    row = db.execute(delete(RefreshSession).where(
        RefreshSession.token_hash == digest(refresh_cookie), RefreshSession.expires_at > now()
    ).returning(RefreshSession.user_id)).scalar_one_or_none()
    user = db.get(User, row) if row else None
    if not user or (user.demo and user.created_at < now() - 86400):
        raise HTTPException(401, "Your session expired.")
    db.execute(delete(RefreshSession).where(RefreshSession.expires_at < now()))
    session = create_session(db, user, response)
    db.commit()
    return session


@app.post("/api/auth/logout", status_code=204)
def logout(request: Request, response: Response, db=Depends(database)):
    check_origin(request)
    if cookie := request.cookies.get("dm_refresh"):
        db.execute(delete(RefreshSession).where(RefreshSession.token_hash == digest(cookie)))
        db.commit()
    response.delete_cookie("dm_refresh", path="/api/auth", secure=cookie_secure, httponly=True)


@app.get("/api/settings")
def settings(user=Depends(current_user)):
    return {"email": None if user.demo else user.email, "demo": user.demo, "generation": PROVIDER}


@app.get("/api/workspaces")
def workspaces(user=Depends(current_user), db=Depends(database)):
    return [workspace_view(item) for item in db.scalars(
        select(Workspace).where(Workspace.user_id == user.id).order_by(Workspace.created_at, Workspace.id)
    )]


@app.post("/api/workspaces", status_code=201)
def add_workspace(payload: Title, user=Depends(current_user), db=Depends(database)):
    rates.check(("workspace", user.id), 12, 300)
    if db.scalar(select(func.count()).select_from(Workspace).where(Workspace.user_id == user.id)) >= 10:
        raise HTTPException(409, "Each account can have up to 10 workspaces.")
    workspace = Workspace(user_id=user.id, title=payload.title)
    db.add(workspace)
    db.commit()
    return workspace_view(workspace)


@app.patch("/api/workspaces/{workspace_id}")
def rename_workspace(workspace_id: str, payload: Title, user=Depends(current_user), db=Depends(database)):
    workspace = owned_workspace(db, user, workspace_id)
    workspace.title = payload.title
    db.commit()
    return workspace_view(workspace)


@app.get("/api/workspaces/{workspace_id}/documents")
def documents(workspace_id: str, user=Depends(current_user), db=Depends(database)):
    owned_workspace(db, user, workspace_id)
    return [document_view(doc, job) for doc, job in db.execute(
        select(Document, Job).join(Job).where(Document.workspace_id == workspace_id)
        .order_by(Document.created_at, Document.id)
    )]


@app.post("/api/workspaces/{workspace_id}/documents", status_code=202)
def upload(workspace_id: str, request: Request, file: UploadFile = File(), user=Depends(current_user), db=Depends(database)):
    workspace = owned_workspace(db, user, workspace_id)
    rates.check(("upload", user.id), 20, 300)
    filename = re.sub(r"[\x00-\x1f\x7f]", "", (file.filename or "").replace("\\", "/").split("/")[-1])
    if not filename or len(filename) > 180:
        raise HTTPException(422, "File names must contain between 1 and 180 characters.")
    contents = file.file.read(MAX_BYTES + 1)
    try:
        validate(Path(filename).suffix.lower(), contents)
    except ValueError as error:
        raise HTTPException(422, str(error)) from error
    db.execute(select(Workspace.id).where(Workspace.id == workspace_id).with_for_update())
    count = db.scalar(select(func.count()).select_from(Document).where(Document.workspace_id == workspace_id))
    if count >= 20:
        raise HTTPException(409, "Each workspace can contain up to 20 documents.")
    try:
        doc, job = queue_document(db, workspace, filename, contents)
        db.commit()
        wake_ingestion(request)
        return document_view(doc, job)
    except IntegrityError as error:
        db.rollback()
        raise HTTPException(409, "This file is already in the workspace.") from error


@app.get("/api/documents/{document_id}/preview")
def preview(document_id: str, user=Depends(current_user), db=Depends(database)):
    doc = owned_document(db, user, document_id)
    passages = db.scalars(select(Chunk).where(Chunk.document_id == doc.id).order_by(Chunk.position)).all()
    return {"name": doc.name, "document_id": doc.id, "passages": [
        {"id": item.id, "page": item.page, "section": item.section, "text": item.text} for item in passages
    ]}


@app.get("/api/documents/{document_id}/download")
def download(document_id: str, user=Depends(current_user), db=Depends(database)):
    doc = owned_document(db, user, document_id)
    return Response(doc.content, media_type="application/octet-stream", headers={
        "Content-Disposition": f"attachment; filename*=UTF-8''{quote(doc.name, safe='')}",
    })


@app.delete("/api/documents/{document_id}", status_code=204)
def remove_document(document_id: str, user=Depends(current_user), db=Depends(database)):
    doc = owned_document(db, user, document_id)
    db.execute(select(Workspace.id).where(Workspace.id == doc.workspace_id).with_for_update())
    messages = db.scalars(select(Message).where(Message.conversation_id.in_(select(Conversation.id).where(
        Conversation.workspace_id == doc.workspace_id
    )), Message.role == "assistant"))
    for item in messages:
        if any(citation["document_id"] == doc.id for citation in item.citations):
            item.content = "This response was removed because a source document was deleted."
            item.citations = []
            item.trace = []
    db.delete(doc)
    db.commit()


@app.post("/api/documents/{document_id}/retry", status_code=202)
def retry_document(document_id: str, request: Request, user=Depends(current_user), db=Depends(database)):
    doc = owned_document(db, user, document_id)
    rates.check(("retry", user.id), 10, 300)
    job = db.scalar(select(Job).where(Job.document_id == doc.id).with_for_update())
    if job.status != "failed":
        raise HTTPException(409, "Only failed jobs can be retried.")
    job.status, job.attempts, job.progress, job.error = "queued", 0, 0, None
    db.commit()
    wake_ingestion(request)
    return document_view(doc, job)


@app.get("/api/workspaces/{workspace_id}/conversations")
def conversations(workspace_id: str, user=Depends(current_user), db=Depends(database)):
    owned_workspace(db, user, workspace_id)
    return [conversation_view(item) for item in db.scalars(
        select(Conversation).where(Conversation.workspace_id == workspace_id)
        .order_by(Conversation.created_at.desc(), Conversation.id.desc())
    )]


@app.post("/api/workspaces/{workspace_id}/conversations", status_code=201)
def add_conversation(workspace_id: str, payload: Title, user=Depends(current_user), db=Depends(database)):
    owned_workspace(db, user, workspace_id)
    rates.check(("conversation", user.id), 20, 300)
    if db.scalar(select(func.count()).select_from(Conversation).where(
        Conversation.workspace_id == workspace_id
    )) >= 100:
        raise HTTPException(409, "Each workspace can contain up to 100 conversations.")
    item = Conversation(workspace_id=workspace_id, title=payload.title)
    db.add(item)
    db.commit()
    return conversation_view(item)


@app.patch("/api/conversations/{conversation_id}")
def rename_conversation(conversation_id: str, payload: Title, user=Depends(current_user), db=Depends(database)):
    item = owned_conversation(db, user, conversation_id)
    item.title = payload.title
    db.commit()
    return conversation_view(item)


@app.delete("/api/conversations/{conversation_id}", status_code=204)
def remove_conversation(conversation_id: str, user=Depends(current_user), db=Depends(database)):
    db.delete(owned_conversation(db, user, conversation_id))
    db.commit()


@app.get("/api/conversations/{conversation_id}/messages")
def messages(conversation_id: str, user=Depends(current_user), db=Depends(database)):
    owned_conversation(db, user, conversation_id)
    return [message_view(item) for item in db.scalars(select(Message).where(
        Message.conversation_id == conversation_id
    ).order_by(Message.created_at, Message.id))]


def sse(event: str, data) -> str:
    return f"event: {event}\ndata: {json.dumps(data, ensure_ascii=False)}\n\n"


@app.post("/api/conversations/{conversation_id}/ask")
def ask(conversation_id: str, payload: ChatInput, user=Depends(current_user), db=Depends(database)):
    conversation = owned_conversation(db, user, conversation_id)
    rates.check(("ask", user.id), 20, 300)
    if payload.document_ids and not payload.regenerate:
        allowed = set(db.scalars(select(Document.id).where(
            Document.workspace_id == conversation.workspace_id, Document.id.in_(payload.document_ids)
        )))
        if allowed != set(payload.document_ids):
            raise HTTPException(404, "One or more selected documents were not found.")
    history = list(db.scalars(select(Message).where(
        Message.conversation_id == conversation_id, Message.role == "user"
    ).order_by(Message.created_at.desc(), Message.id.desc()).limit(2)))
    if payload.regenerate and (not history or history[0].content != payload.question):
        raise HTTPException(409, "Only the latest question can be regenerated.")
    previous = history[1 if payload.regenerate else 0].content if len(history) > int(payload.regenerate) else ""
    if db.scalar(select(func.count()).select_from(Message).where(Message.conversation_id == conversation_id)) >= 200:
        raise HTTPException(409, "Start a new conversation to continue.")
    if payload.regenerate:
        question = history[0]
        requested = question.request_options.get("mode", "auto")
        doc_ids = question.request_options.get("document_ids", [])
    else:
        requested, doc_ids = payload.mode, payload.document_ids
        question = Message(conversation_id=conversation_id, role="user", content=payload.question,
                           request_options={"mode": requested, "document_ids": doc_ids})
        db.add(question)
        db.flush()
    question_id = question.id
    state = {"workspace": conversation.workspace_id, "documents": doc_ids, "question": payload.question,
             "previous": previous, "requested": requested, "trace": []}
    db.commit()

    def stream():
        yield sse("status", "Preparing evidence")
        try:
            result = {}
            for update_state in graph.stream(state, config={"recursion_limit": 12}, stream_mode="updates"):
                for name, values in update_state.items():
                    result.update(values)
                    if name != "verify":
                        yield sse("status", values["trace"][-1])
            answer, citations, trace = result["answer"], result["citations"], result["trace"]
            with Session.begin() as writer:
                workspace = writer.scalar(select(Workspace).where(Workspace.id == state["workspace"]).with_for_update())
                if workspace is None or writer.get(Conversation, conversation_id) is None:
                    raise RuntimeError("The conversation was deleted.")
                source_ids = {item["document_id"] for item in citations}
                if source_ids != set(writer.scalars(select(Document.id).where(Document.id.in_(source_ids)))):
                    raise RuntimeError("A source document was removed.")
                message = writer.scalar(select(Message).where(Message.reply_to == question_id))
                if message is None:
                    message = Message(conversation_id=conversation_id, role="assistant", reply_to=question_id)
                    writer.add(message)
                message.content, message.citations, message.trace = answer, citations, trace
                writer.flush()
            for start in range(0, len(answer), 72):
                yield sse("delta", answer[start:start + 72])
            yield sse("done", message_view(message))
        except Exception as error:
            logger.warning("generation failed type=%s", type(error).__name__)
            yield sse("failure", "The answer could not be generated. Try again or check the AI provider configuration.")

    return StreamingResponse(stream(), media_type="text/event-stream", headers={
        "Cache-Control": "no-cache, no-transform", "X-Accel-Buffering": "no",
    })


@app.get("/api/messages/{message_id}/export/{format}")
def export(message_id: str, format: str, user=Depends(current_user), db=Depends(database)):
    item = db.scalar(select(Message).join(Conversation).join(Workspace).where(
        Message.id == message_id, Workspace.user_id == user.id, Message.role == "assistant"
    ))
    if not item or format not in {"md", "pdf"}:
        raise HTTPException(404, "Export not found.")
    sources = [
        f"[{citation['id']}] {citation['name']}"
        + (f", page {citation['page']}" if citation["page"] else "")
        + f" — {citation['excerpt'][:420]}" for citation in item.citations
    ]
    content = "\n\n".join([item.content, "## Sources", *sources])
    headers = {"Content-Disposition": f'attachment; filename="documind-report.{format}"'}
    if format == "md":
        return Response(content, media_type="text/markdown", headers=headers)
    target = io.BytesIO()
    styles = getSampleStyleSheet()
    story = [Paragraph("DocuMind Research Report", styles["Title"])]
    for line in content.splitlines():
        if line.strip():
            style = styles["Heading2"] if line.startswith("## ") else styles["BodyText"]
            story.extend([Paragraph(escape(line.removeprefix("## ")), style), Spacer(1, 4)])
    SimpleDocTemplate(target, title="DocuMind Research Report").build(story)
    return Response(target.getvalue(), media_type="application/pdf", headers=headers)


@app.get("/api/evaluation")
def evaluation(_=Depends(current_user)):
    results = Path(__file__).with_name("evaluation_results.json")
    return json.loads(results.read_text()) if results.is_file() else {"runs": []}
