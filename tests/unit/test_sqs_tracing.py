import pytest
from opentelemetry import trace
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export import SimpleSpanProcessor
from opentelemetry.sdk.trace.export.in_memory_span_exporter import InMemorySpanExporter
from opentelemetry.trace import StatusCode

from rag_core.sqs_tracing import sqs_consumer_span


VALID_TRACEPARENT = "00-4bf92f3577b34da6a3ce929d0e0e4736-00f067aa0ba902b7-01"


@pytest.fixture
def tracing():
    exporter = InMemorySpanExporter()
    provider = TracerProvider()
    provider.add_span_processor(SimpleSpanProcessor(exporter))
    yield provider.get_tracer("tests.sqs"), exporter
    provider.shutdown()


@pytest.mark.asyncio
async def test_sqs_consumer_span_extracts_w3c_parent_and_marks_success(tracing):
    tracer, exporter = tracing

    async with sqs_consumer_span(
        tracer,
        event_id="evt-1",
        source_type="PDF",
        carrier={"TraceParent": VALID_TRACEPARENT, "baggage": "must-not-propagate"},
    ):
        current = trace.get_current_span().get_span_context()
        assert current.is_valid
        assert f"{current.trace_id:032x}" == "4bf92f3577b34da6a3ce929d0e0e4736"
        assert f"{current.span_id:016x}" != "00f067aa0ba902b7"

    spans = exporter.get_finished_spans()
    assert len(spans) == 1
    span = spans[0]
    assert span.parent is not None
    assert f"{span.parent.span_id:016x}" == "00f067aa0ba902b7"
    assert span.kind.name == "CONSUMER"
    assert span.attributes["messaging.system"] == "aws_sqs"
    assert span.attributes["messaging.operation.name"] == "process"
    assert span.attributes["messaging.message.id"] == "evt-1"
    assert span.attributes["rag.ingest.source_type"] == "PDF"
    assert span.attributes["rag.ingest.outcome"] == "success"


@pytest.mark.asyncio
async def test_sqs_consumer_span_records_error_and_preserves_exception(tracing):
    tracer, exporter = tracing

    with pytest.raises(RuntimeError, match="processor failed"):
        async with sqs_consumer_span(
            tracer, event_id="evt-2", source_type="CSV"
        ):
            raise RuntimeError("processor failed")

    span = exporter.get_finished_spans()[0]
    assert span.attributes["error.type"] == "RuntimeError"
    assert span.status.status_code is StatusCode.ERROR
    assert "rag.ingest.outcome" not in span.attributes


@pytest.mark.asyncio
async def test_invalid_w3c_parent_starts_a_new_trace(tracing):
    tracer, exporter = tracing

    async with sqs_consumer_span(
        tracer,
        event_id="evt-3",
        source_type="PDF",
        carrier={"traceparent": "invalid"},
    ):
        assert trace.get_current_span().get_span_context().is_valid

    span = exporter.get_finished_spans()[0]
    assert span.parent is None


def test_sqs_consumer_span_rejects_empty_identity(tracing):
    tracer, _ = tracing

    with pytest.raises(ValueError):
        async with sqs_consumer_span(tracer, event_id=" ", source_type="PDF"):
            pass
