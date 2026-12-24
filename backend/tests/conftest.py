import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import Session
from sqlalchemy.pool import StaticPool

from app.core.config import settings
from app.core.db import Base
from app.modules.auth import models as auth_models  # noqa: F401
from app.modules.chat import models as chat_models  # noqa: F401
from app.modules.documents import models as document_models  # noqa: F401
from app.modules.retrieval import models as retrieval_models  # noqa: F401
from app.modules.workflows import models as workflow_models  # noqa: F401


@pytest.fixture
def db(monkeypatch):
    monkeypatch.setattr(settings, "secret_key", "test-secret-only")
    engine = create_engine(
        "sqlite+pysqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(engine)
    with Session(engine) as session:
        yield session
    engine.dispose()
