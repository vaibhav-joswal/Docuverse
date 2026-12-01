import os
from pathlib import Path
from tempfile import mkdtemp

import pytest
from fastapi.testclient import TestClient

os.environ.setdefault("DATABASE_URL", f"sqlite:///{Path(mkdtemp(prefix='documind-tests-')) / 'test.db'}")
os.environ["INLINE_WORKER"] = "0"
os.environ["LLM_PROVIDER"] = "extractive"
os.environ["EMBEDDING_MODEL"] = "hash-v1"
os.environ.pop("RERANK_MODEL", None)

from backend.main import app  # noqa: E402
from backend.security import rates  # noqa: E402
from backend.store import Base, engine  # noqa: E402


@pytest.fixture(autouse=True)
def reset_database():
    Base.metadata.drop_all(engine)
    rates.visits.clear()
    yield


@pytest.fixture
def client():
    with TestClient(app) as test_client:
        yield test_client
