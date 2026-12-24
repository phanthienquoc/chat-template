from dataclasses import FrozenInstanceError

import pytest

from rag_contracts.ports.interfaces import LlmStreamDelta, LlmStreamFinal


def test_stream_delta_is_immutable_and_preserves_incremental_text():
    event = LlmStreamDelta(text="partial answer")

    assert event.text == "partial answer"
    with pytest.raises(FrozenInstanceError):
        event.text = "mutated"


def test_stream_final_carries_only_successful_terminal_usage():
    event = LlmStreamFinal(model="provider-model", input_tokens=12, output_tokens=8)

    assert event.model == "provider-model"
    assert event.input_tokens == 12
    assert event.output_tokens == 8
