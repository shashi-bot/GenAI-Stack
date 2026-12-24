"""Optional error reporting and distributed traces without request content."""

from fastapi import FastAPI

from app.core.config import settings
from app.core.db import engine


def _scrub_event(event, hint):
    request = event.get("request")
    if request:
        request.pop("data", None)
        request.pop("headers", None)
        request.pop("cookies", None)
        request.pop("query_string", None)
        request.pop("url", None)
    for exception in event.get("exception", {}).get("values", []):
        for frame in exception.get("stacktrace", {}).get("frames", []):
            frame.pop("vars", None)
    return event


def configure_observability(app: FastAPI | None = None,
                            service_name: str = "genai-stack-api") -> None:
    if settings.sentry_dsn:
        import sentry_sdk
        from sentry_sdk.integrations.fastapi import FastApiIntegration
        from sentry_sdk.integrations.celery import CeleryIntegration

        sentry_sdk.init(
            dsn=settings.sentry_dsn,
            environment=settings.environment,
            send_default_pii=False,
            default_integrations=False,
            auto_enabling_integrations=False,
            integrations=[FastApiIntegration()] if app is not None else [CeleryIntegration()],
            max_request_body_size="never",
            traces_sample_rate=0.0,
            enable_logs=True,
            before_send=_scrub_event,
        )

    if settings.otel_exporter_otlp_endpoint:
        from opentelemetry import trace
        from opentelemetry.exporter.otlp.proto.http.trace_exporter import OTLPSpanExporter
        from opentelemetry.instrumentation.fastapi import FastAPIInstrumentor
        from opentelemetry.instrumentation.sqlalchemy import SQLAlchemyInstrumentor
        from opentelemetry.sdk.resources import Resource
        from opentelemetry.sdk.trace import TracerProvider
        from opentelemetry.sdk.trace.export import BatchSpanProcessor

        provider = TracerProvider(resource=Resource.create({"service.name": service_name}))
        provider.add_span_processor(BatchSpanProcessor(OTLPSpanExporter(
            endpoint=settings.otel_exporter_otlp_endpoint.rstrip("/") + "/v1/traces"
        )))
        trace.set_tracer_provider(provider)
        if app is not None:
            FastAPIInstrumentor.instrument_app(app)
        SQLAlchemyInstrumentor().instrument(engine=engine)
