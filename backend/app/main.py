"""FastAPI entry point. The frontend is deployed independently."""

import logging
import time
import uuid

from fastapi import Depends, FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.db import get_db
from app.core.logging import configure_logging
from app.core.observability import configure_observability
from app.modules.auth.router import router as auth_router
from app.modules.chat.router import router as chat_router
from app.modules.documents.router import router as document_router
from app.modules.retrieval.router import router as retrieval_router

configure_logging(settings.log_level)
logger = logging.getLogger(__name__)

app = FastAPI(title="GenAI Stack API", version="1.0.0")
configure_observability(app)
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins,
    allow_credentials=True,
    allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
    allow_headers=["Authorization", "Content-Type", "X-Request-ID", "traceparent", "tracestate"],
)

app.include_router(auth_router)
app.include_router(document_router, prefix="/api/documents", tags=["documents"])
app.include_router(retrieval_router, prefix="/api/retrieval", tags=["retrieval"])
app.include_router(chat_router, prefix="/api/chat", tags=["chat"])


@app.middleware("http")
async def request_log(request: Request, call_next):
    request_id = request.headers.get("x-request-id") or str(uuid.uuid4())
    started = time.monotonic()
    response = await call_next(request)
    response.headers["x-request-id"] = request_id
    route = request.scope.get("route")
    logger.info(
        "http_request",
        extra={
            "request_id": request_id,
            "method": request.method,
            "route": getattr(route, "path", request.url.path),
            "status": response.status_code,
            "duration_ms": round((time.monotonic() - started) * 1000, 2),
        },
    )
    return response


@app.get("/health")
def health():
    return {"status": "healthy"}


@app.get("/ready")
def ready(db: Session = Depends(get_db)):
    db.execute(text("SELECT 1"))
    return {"status": "ready"}


@app.get("/api")
def api_root():
    return {"message": "GenAI Stack API", "version": "1.0.0"}
