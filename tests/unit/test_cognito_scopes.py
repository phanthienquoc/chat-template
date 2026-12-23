from __future__ import annotations

import pytest

from rag_contracts.cognito_scopes import (
    CognitoScopeMapper,
    UnknownCognitoScopeMapping,
    configured_cognito_scope_mapper,
)


def mapper() -> CognitoScopeMapper:
    return CognitoScopeMapper.from_entries(
        "rag",
        ("rag:query=query", "rag:documents:read=documents:read"),
    )


def test_mapping_is_explicit_and_round_trips_only_configured_scopes():
    configured = mapper()
    assert configured.to_provider(("rag:query", "rag:documents:read")) == (
        "rag/documents:read",
        "rag/query",
    )
    assert configured.to_canonical(
        ("rag/query", "rag/documents:read", "rag/admin", "pdf/search")
    ) == frozenset({"rag:query", "rag:documents:read"})


def test_unknown_requested_scope_fails_closed_without_generic_delimiter_rewrite():
    with pytest.raises(UnknownCognitoScopeMapping):
        mapper().to_provider(("rag:query", "pdf:search"))


def test_unmapped_provider_scope_never_grants_canonical_permission():
    assert mapper().to_canonical(("rag/query", "rag/unknown")) == frozenset({"rag:query"})
    assert mapper().to_canonical(("rag/unknown",)) == frozenset()


def test_mapping_rejects_duplicate_or_ambiguous_entries():
    with pytest.raises(ValueError, match="duplicate canonical"):
        CognitoScopeMapper.from_entries("rag", ("rag:query=query", "rag:query=other"))
    with pytest.raises(ValueError, match="one-to-one"):
        CognitoScopeMapper.from_entries("rag", ("rag:query=query", "rag:read=query"))
    with pytest.raises(ValueError):
        CognitoScopeMapper.from_entries("rag", ("rag:query",))


def test_cognito_mode_requires_explicit_resource_server_and_mapping():
    assert configured_cognito_scope_mapper("generic", None, ()) is None
    with pytest.raises(ValueError, match="RESOURCE_SERVER_IDENTIFIER"):
        configured_cognito_scope_mapper("cognito", None, ())
    with pytest.raises(ValueError, match="at least one explicit"):
        configured_cognito_scope_mapper("cognito", "rag", ())



def test_url_style_resource_server_identifier_round_trips_exact_wire_scope():
    configured = CognitoScopeMapper.from_entries(
        "https://rag-api.example.com",
        ("rag:query=query",),
    )
    assert configured.to_provider(("rag:query",)) == (
        "https://rag-api.example.com/query",
    )
    assert configured.to_canonical(
        ("https://rag-api.example.com/query",)
    ) == frozenset({"rag:query"})


@pytest.mark.parametrize(
    "identifier",
    (
        "",
        "aws.cognito",
        "AWS.COGNITO",
        "aws.cognito/internal",
        "rag api",
        'rag"api',
        "rag\\\\api",
        "x" * 257,
    ),
)
def test_resource_server_identifier_rejects_values_outside_cognito_api_contract(
    identifier,
):
    with pytest.raises(ValueError, match="resource-server identifier"):
        CognitoScopeMapper.from_entries(identifier, ("rag:query=query",))


@pytest.mark.parametrize(
    "scope_name",
    (
        "",
        'read"all',
        r"read\all",
        "read/all",
        "read all",
        "x" * 257,
    ),
)
def test_scope_name_rejects_values_outside_cognito_api_contract(scope_name):
    with pytest.raises(ValueError, match="Cognito scope name"):
        CognitoScopeMapper.from_entries("rag", (f"rag:query={scope_name}",))


def test_scope_name_accepts_cognito_punctuation_and_colons():
    configured = CognitoScopeMapper.from_entries(
        "rag", ("rag:query=documents:read",)
    )
    assert configured.to_provider(("rag:query",)) == ("rag/documents:read",)
