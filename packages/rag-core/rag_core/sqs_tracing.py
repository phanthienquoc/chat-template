"""OpenTelemetry helpers for SQS consumers; worker lifecycle stays caller-owned."""

from __future__ import annotations

from collections.abc import AsyncIterator, Mapping
from contextlib import asynccontextmanager

from opentelemetry import trace
from opentelemetry.context import Context
from opentelemetry.trace import Span, SpanKind, Status, StatusCode, Tracer
from opentelemetry.trace.propagation.tracecontext import TraceContextTextMapPropagator


def _w3c_carrier(carrier: Mapping[str, str] | None) -> dict[str, str]:
    """Copy only W3C trace context fields from an SQS message attribute mapping."""
    if carrier is None:
        return {}
    normalized = {
        key.lower(): value
        for key, value in carrier.items()
        if isinstance(key, str) and isinstance(value, str) and value
    }
    return {
        key: normalized[key]
        for key in ("traceparent", "tracestate")
        if key in normalized
    }


@asynccontextmanager
async def sqs_consumer_span(
    tracer: Tracer,
    *,
    event_id: str,
    source_type: str,
    carrier: Mapping[str, str] | None = None,
) -> AsyncIterator[Span]:
    """Create a W3C-parented SQS consumer span around caller-owned work.

    This helper deliberately does not receive, acknowledge, release, retry, or
    schedule messages. The caller retains complete ownership of those semantics.
    """
    if not event_id.strip() or not source_type.strip():
        raise ValueError("SQS event_id and source_type must be non-empty")

    parent_context = TraceContextTextMapPropagator().extract(_w3c_carrier(carrier))
    if not _w3c_carrier(carrier):
        parent_context = Context()

    with tracer.start_as_current_span(
        "ingest.process",
        context=parent_context,
        kind=SpanKind.CONSUMER,
        attributes={
            "messaging.system": "aws_sqs",
            "messaging.operation.name": "process",
            "messaging.message.id": event_id,
            "rag.ingest.source_type": source_type,
        },
        record_exception=False,
        set_status_on_exception=False,
    ) as span:
        try:
            yield span
        except Exception as exc:
            span.set_attribute("error.type", type(exc).__name__)
            span.set_status(Status(StatusCode.ERROR))
            raise
        else:
            span.set_attribute("rag.ingest.outcome", "success")
