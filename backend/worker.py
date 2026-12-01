"""Run separately with python -m backend.worker, or alongside an API preview."""
import logging
import os
import time

from sqlalchemy import delete, func, or_, select, update

from .ingestion import chunk
from .retrieval import MODEL, embed
from .store import Base, Chunk, Document, Job, Session, engine, identifier, now

logger = logging.getLogger(__name__)
MAX_ATTEMPTS = 3
LEASE_SECONDS = 180


def queued():
    return or_(Job.status == "queued", (Job.status == "running") & (Job.lease_until < now()))


def claim() -> tuple[str, str, str, int] | None:
    token = identifier()
    with Session.begin() as db:
        db.execute(update(Job).where(queued(), Job.attempts >= MAX_ATTEMPTS).values(
            status="failed", error="The worker exceeded its processing limit.", lease_token=None
        ))
        candidate = select(Job.id).where(queued(), Job.attempts < MAX_ATTEMPTS).order_by(
            Job.created_at, Job.id
        ).limit(1).scalar_subquery()
        row = db.execute(
            update(Job).where(Job.id == candidate, queued(), Job.attempts < MAX_ATTEMPTS)
            .values(status="running", progress=10, attempts=Job.attempts + 1,
                    lease_until=now() + LEASE_SECONDS, lease_token=token, error=None)
            .returning(Job.id, Job.document_id, Job.attempts)
        ).one_or_none()
        if row:
            return row.id, row.document_id, token, row.attempts
    return None


def update_owned(db, job_id: str, token: str, **values) -> bool:
    return bool(db.execute(update(Job).where(Job.id == job_id, Job.lease_token == token).values(
        **values
    )).rowcount)


def process_one() -> bool:
    claimed = claim()
    if not claimed:
        return False
    job_id, document_id, token, attempts = claimed
    try:
        with Session() as db:
            doc = db.get(Document, document_id)
            if doc is None:
                return True
            raw, extension = doc.content, doc.extension
        passages = chunk(extension, raw)
        with Session.begin() as db:
            if not update_owned(db, job_id, token, progress=50, lease_until=now() + LEASE_SECONDS):
                return True
        vectors = []
        for start in range(0, len(passages), 16):
            vectors.extend(embed([item.text for item in passages[start:start + 16]]))
            with Session.begin() as db:
                if not update_owned(db, job_id, token, progress=50 + 45 * len(vectors) // len(passages),
                                    lease_until=now() + LEASE_SECONDS):
                    return True
        with Session.begin() as db:
            if not update_owned(db, job_id, token, status="completed", progress=100,
                                lease_token=None, error=None):
                return True
            db.execute(delete(Chunk).where(Chunk.document_id == document_id))
            db.add_all([
                Chunk(document_id=document_id, position=index, page=passage.page, section=passage.section,
                      text=passage.text, vector=vector.tobytes(), model=MODEL)
                for index, (passage, vector) in enumerate(zip(passages, vectors, strict=True))
            ])
        logger.info("ingestion completed job=%s passages=%s", job_id, len(passages))
    except Exception as error:
        logger.warning("ingestion failed job=%s type=%s", job_id, type(error).__name__)
        permanent = isinstance(error, (ValueError, UnicodeError))
        with Session.begin() as db:
            update_owned(db, job_id, token, status="failed" if permanent or attempts >= MAX_ATTEMPTS else "queued",
                         progress=0, lease_token=None,
                         error=str(error) if permanent else "Document processing failed. Try again.")
    return True


def run_inline(stop, wakeup) -> None:
    """Drain committed work on demand and recover interrupted jobs at lease expiry."""
    next_check = 0.0
    while not stop.is_set():
        wakeup.wait(timeout=next_check)
        wakeup.clear()
        if stop.is_set():
            return
        try:
            while not stop.is_set() and process_one():
                pass
            if stop.is_set():
                return
            with Session() as db:
                lease_until = db.scalar(select(func.min(Job.lease_until)).where(Job.status == "running"))
            next_check = max(1, lease_until - now() + 1) if lease_until is not None else None
        except Exception as error:
            logger.error("queue error type=%s", type(error).__name__)
            next_check = 30


def run(stop=None) -> None:
    while stop is None or not stop.is_set():
        try:
            if process_one():
                continue
        except Exception as error:
            logger.error("queue error type=%s", type(error).__name__)
        if stop is None:
            time.sleep(1)
        else:
            stop.wait(1)


if __name__ == "__main__":
    logging.basicConfig(level=os.getenv("LOG_LEVEL", "INFO"))
    if os.getenv("INIT_DB", "1") == "1":
        Base.metadata.create_all(engine)
    run()
