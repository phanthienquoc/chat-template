"""Environment-driven provider selection for presets A, B and C."""

from __future__ import annotations

from dataclasses import dataclass

import boto3
import httpx
from botocore.config import Config
from pydantic import SecretStr

from rag_contracts.ports.interfaces import EmbeddingProvider, LlmProvider, RerankProvider
from rag_contracts.settings import Settings
from rag_clients.providers.anthropic import AnthropicLlmProvider
from rag_clients.providers.bedrock import (
    BedrockEmbeddingProvider,
    BedrockLlmProvider,
    BedrockRerankProvider,
)
from rag_clients.providers.cohere import CohereRerankProvider
from rag_clients.providers.openai import OpenAIEmbeddingProvider, OpenAILlmProvider
from rag_clients.providers.pinecone_inference import (
    PineconeInferenceEmbeddingProvider,
    PineconeInferenceRerankProvider,
)


@dataclass(frozen=True, slots=True)
class ProviderBundle:
    llm: LlmProvider
    embeddings: EmbeddingProvider
    reranker: RerankProvider


def _required_secret(value: SecretStr | None, name: str) -> str:
    if value is None or not value.get_secret_value():
        raise ValueError(f"{name} is required for the selected provider")
    return value.get_secret_value()


def create_provider_bundle(
    settings: Settings,
    *,
    http_client: httpx.AsyncClient | None = None,
    bedrock_client: object | None = None,
) -> ProviderBundle:
    needs_bedrock = any(
        (
            settings.llm_provider == "bedrock",
            settings.embedding_provider == "bedrock",
            settings.rerank_provider == "bedrock",
        )
    )
    if needs_bedrock and bedrock_client is None:
        # A finite per-read bound prevents a blocked event-stream iterator worker
        # from living indefinitely if closing the response cannot interrupt recv().
        bedrock_client = boto3.client(
            "bedrock-runtime",
            region_name=settings.aws_region,
            config=Config(read_timeout=60),
        )

    if settings.llm_provider == "bedrock":
        llm: LlmProvider = BedrockLlmProvider(
            client=bedrock_client, model=settings.llm_model_id
        )
    elif settings.llm_provider == "anthropic":
        llm = AnthropicLlmProvider(
            api_key=_required_secret(settings.anthropic_api_key, "ANTHROPIC_API_KEY"),
            model=settings.llm_model_id,
            client=http_client,
        )
    else:
        llm = OpenAILlmProvider(
            api_key=_required_secret(settings.openai_api_key, "OPENAI_API_KEY"),
            model=settings.llm_model_id,
            client=http_client,
        )

    if settings.embedding_provider == "bedrock":
        embeddings: EmbeddingProvider = BedrockEmbeddingProvider(
            client=bedrock_client,
            model=settings.embedding_model_id,
            dimension=settings.embedding_dimension,
        )
    elif settings.embedding_provider == "pinecone":
        embeddings = PineconeInferenceEmbeddingProvider(
            api_key=_required_secret(settings.pinecone_api_key, "PINECONE_API_KEY"),
            model=settings.embedding_model_id,
            dimension=settings.embedding_dimension,
            client=http_client,
        )
    else:
        embeddings = OpenAIEmbeddingProvider(
            api_key=_required_secret(settings.openai_api_key, "OPENAI_API_KEY"),
            model=settings.embedding_model_id,
            dimension=settings.embedding_dimension,
            client=http_client,
        )

    if settings.rerank_provider == "bedrock":
        reranker: RerankProvider = BedrockRerankProvider(
            client=bedrock_client, model=settings.rerank_model_id
        )
    elif settings.rerank_provider == "pinecone":
        reranker = PineconeInferenceRerankProvider(
            api_key=_required_secret(settings.pinecone_api_key, "PINECONE_API_KEY"),
            model=settings.rerank_model_id,
            client=http_client,
        )
    else:
        reranker = CohereRerankProvider(
            api_key=_required_secret(settings.cohere_api_key, "COHERE_API_KEY"),
            model=settings.rerank_model_id,
            client=http_client,
        )
    return ProviderBundle(llm=llm, embeddings=embeddings, reranker=reranker)
