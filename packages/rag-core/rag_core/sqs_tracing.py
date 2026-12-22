"""Reusable SQS consumer-span boundary; no queue lifecycle ownership."""

from __future__ import annotations

from contextlib import contextmanager
from typing import Any, Iterator

from opentelemetry.context import Context
from opentelemetry.trace import SpanKind, Status, StatusCode


@contextmanager
def sqs_consumer_span(
    tracer: Any,
    *,
    event_id: str,
    source_type: str,
    context: Context | None = None,
) -> Iterator[Any | None]:
    """Create a W3C-context-aware SQS consumer span without owning message flow.

    The caller retains responsibility for processing, acknowledgement, retries and
    ordering. Telemetry failures are best-effort and must never change that flow.
    When supplied, context is the extracted remote parent context; otherwise
    the tracer inherits the current OpenTelemetry context.
    """
    manager = None
    span = None
    try:
        manager = tracer.start_as_current_span(
            "ingest.process",
            context=context,
            kind=SpanKind.CONSUMER,
            attributes={
                "messaging.system": "aws_sqs",
                "messaging.operation.name": "process",
                "messaging.message.id": event_id,
                "rag.ingest.source_type": source_type,
            },
            record_exception=False,
            set_status_on_exception=False,
        )
        span = manager.__enter__()
    except Exception:
        # A broken exporter/tracer must not prevent ingestion.
        manager = None
        span = None

    try:
        yield span
    except BaseException as exc:
        if span is not None:
            try:
                span.set_attribute("error.type", type(exc).__name__)
                span.set_status(Status(StatusCode.ERROR))
            except Exception:
                pass
        if manager is not None:
            try:
                manager.__exit__(type(exc), exc, exc.__traceback__)
            except Exception:
                pass
        raise
    else:
        if span is not None:
            try:
                span.set_attribute("rag.ingest.outcome", "success")
            except Exception:
                pass
        if manager is not None:
            try:
                manager.__exit__(None, None, None)
            except Exception:
                pass
