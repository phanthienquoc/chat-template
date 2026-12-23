from rag_core.retrieval.sparse import HashingSparseEncoder


def test_sparse_encoder_is_deterministic_and_normalized():
    encoder = HashingSparseEncoder()
    first = encoder.encode("Policy access access")
    second = encoder.encode("policy access access")
    assert first == second
    assert len(first.indices) == len(first.values)
    assert abs(sum(value * value for value in first.values) - 1.0) < 1e-9


def test_sparse_encoder_returns_empty_vector_for_punctuation():
    result = HashingSparseEncoder().encode("... -- !!")
    assert result.indices == ()
    assert result.values == ()


def test_sparse_encoder_respects_configured_feature_space():
    encoder = HashingSparseEncoder(dimensions=17)
    result = encoder.encode("tenant finance report")
    assert all(0 <= index < 17 for index in result.indices)
