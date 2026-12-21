import httpx
import pytest
from pydantic import SecretStr

from rag_clients.providers.anthropic import AnthropicLlmProvider
from rag_clients.providers.bedrock import BedrockEmbeddingProvider, BedrockLlmProvider, BedrockRerankProvider
from rag_clients.providers.factory import create_provider_bundle
from rag_clients.providers.openai import OpenAIEmbeddingProvider, OpenAILlmProvider
from rag_clients.providers.pinecone_inference import (
    PineconeInferenceEmbeddingProvider,
    PineconeInferenceRerankProvider,
)
from rag_contracts.settings import Settings


def test_default_bedrock_preset_builds_all_bedrock_adapters():
    settings = Settings(_env_file=None)
    bundle = create_provider_bundle(settings, bedrock_client=object())
    assert isinstance(bundle.llm, BedrockLlmProvider)
    assert isinstance(bundle.embeddings, BedrockEmbeddingProvider)
    assert isinstance(bundle.reranker, BedrockRerankProvider)


def test_anthropic_pinecone_preset_requires_and_uses_pinecone_key():
    settings = Settings(
        _env_file=None,
        llm_provider="anthropic",
        embedding_provider="pinecone",
        rerank_provider="pinecone",
        anthropic_api_key=SecretStr("anthropic-secret"),
        pinecone_api_key=SecretStr("pinecone-secret"),
    )
    bundle = create_provider_bundle(settings, http_client=httpx.AsyncClient())
    assert isinstance(bundle.llm, AnthropicLlmProvider)
    assert isinstance(bundle.embeddings, PineconeInferenceEmbeddingProvider)
    assert isinstance(bundle.reranker, PineconeInferenceRerankProvider)


def test_openai_cohere_preset_requires_all_selected_credentials():
    settings = Settings(
        _env_file=None,
        llm_provider="openai",
        embedding_provider="openai",
        rerank_provider="cohere",
        openai_api_key=SecretStr("openai-secret"),
        cohere_api_key=SecretStr("cohere-secret"),
    )
    bundle = create_provider_bundle(settings, http_client=httpx.AsyncClient())
    assert isinstance(bundle.llm, OpenAILlmProvider)
    assert isinstance(bundle.embeddings, OpenAIEmbeddingProvider)


def test_selected_provider_without_key_fails_fast():
    settings = Settings(_env_file=None, llm_provider="openai")
    with pytest.raises(ValueError, match="OPENAI_API_KEY"):
        create_provider_bundle(settings, http_client=httpx.AsyncClient())
