from __future__ import annotations

from typing import Any

import pytest
from opentelemetry.context import Context
from opentelemetry.trace import SpanKind, StatusCode

from rag_core.sqs_tracing import sqs_consumer_span


class RecordingSpan:
    def __init__(self, *, fail_updates: bool = False) -> None:
        self.attributes: dict[str, Any] = {}
        self.status = None
        self.fail_updates = fail_updates

    def set_attribute(self, key: str, value: Any) -> None:
        if self.fail_updates:
            raise RuntimeError("telemetry unavailable")
        self.attributes[key] = value

    def set_status(self, status: Any) -> None:
        if self.fail_updates:
            raise RuntimeError("telemetry unavailable")
        self.status = status


class RecordingSpanManager:
    def __init__(self, span: RecordingSpan, *, fail_exit: bool = False) -> None:
        self.span = span
        self.fail_exit = fail_exit
        self.exit_args = None

    def __enter__(self) -> RecordingSpan:
        return self.span

    def __exit__(self, exc_type, exc, traceback) -> bool:
        self.exit_args = (exc_type, exc, traceback)
        if self.fail_exit:
            raise RuntimeError("telemetry shutdown failed")
        return False


class RecordingTracer:
    def __init__(self, manager: RecordingSpanManager) -> None:
        self.manager = manager
        self.kwargs = None

    def start_as_current_span(self, name: str, **kwargs: Any) -> RecordingSpanManager:
        self.kwargs = {"name": name, **kwargs}
        return self.manager


class BrokenTracer:
    def start_as_current_span(self, *args: Any, **kwargs: Any) -> Any:
        raise RuntimeError("tracer unavailable")


def test_sqs_consumer_span_records_consumer_attributes_and_success() -> None:
    span = RecordingSpan()
    manager = RecordingSpanManager(span)
    tracer = RecordingTracer(manager)

    with sqs_consumer_span(
        tracer, event_id="evt-1", source_type="pdf"
    ) as active_span:
        assert active_span is span

    assert tracer.kwargs["name"] == "ingest.process"
    assert tracer.kwargs["kind"] is SpanKind.CONSUMER
    assert tracer.kwargs["record_exception"] is False
    assert tracer.kwargs["set_status_on_exception"] is False
    assert tracer.kwargs["attributes"] == {
        "messaging.system": "aws_sqs",
        "messaging.operation.name": "process",
        "messaging.message.id": "evt-1",
        "rag.ingest.source_type": "pdf",
    }
    assert span.attributes == {"rag.ingest.outcome": "success"}
    assert manager.exit_args == (None, None, None)


def test_sqs_consumer_span_forwards_explicit_remote_parent_context() -> None:
    span = RecordingSpan()
    tracer = RecordingTracer(RecordingSpanManager(span))
    parent = Context()

    with sqs_consumer_span(
        tracer, event_id="evt-2", source_type="csv", context=parent
    ):
        pass

    assert tracer.kwargs["context"] is parent


def test_sqs_consumer_span_marks_error_and_preserves_original_exception() -> None:
    span = RecordingSpan()
    manager = RecordingSpanManager(span)
    tracer = RecordingTracer(manager)
    error = ValueError("provider failure")

    with pytest.raises(ValueError, match="provider failure"):
        with sqs_consumer_span(
            tracer, event_id="evt-3", source_type="pdf"
        ):
            raise error

    assert span.attributes["error.type"] == "ValueError"
    assert span.status.status_code is StatusCode.ERROR
    assert manager.exit_args[0] is ValueError
    assert manager.exit_args[1] is error


def test_sqs_consumer_span_is_noop_when_tracer_start_fails() -> None:
    reached = False

    with sqs_consumer_span(
        BrokenTracer(), event_id="evt-4", source_type="pdf"
    ) as span:
        reached = True
        assert span is None

    assert reached is True


def test_sqs_consumer_span_telemetry_failures_do_not_mask_business_errors() -> None:
    span = RecordingSpan(fail_updates=True)
    manager = RecordingSpanManager(span, fail_exit=True)
    tracer = RecordingTracer(manager)

    with pytest.raises(RuntimeError, match="processor failed"):
        with sqs_consumer_span(
            tracer, event_id="evt-5", source_type="pdf"
        ):
            raise RuntimeError("processor failed")

    assert manager.exit_args[1].args == ("processor failed",)
