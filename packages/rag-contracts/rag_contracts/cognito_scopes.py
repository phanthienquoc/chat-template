"""Exact, finite Cognito custom-scope wire mapping.

Application authorization and signed identity assertions use canonical scopes.
Only OAuth provider boundaries translate to/from Cognito resource-server scopes.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from types import MappingProxyType
from typing import Iterable, Mapping


class UnknownCognitoScopeMapping(ValueError):
    """A canonical scope has no explicitly configured Cognito mapping."""


@dataclass(frozen=True, slots=True)
class CognitoScopeMapper:
    resource_server_identifier: str
    canonical_to_scope_name: Mapping[str, str]

    def __post_init__(self) -> None:
        identifier = self.resource_server_identifier
        # Match the Cognito ResourceServerType.Identifier API constraint:
        # printable ASCII except double quote and backslash, 1..256 chars.
        # URL-style identifiers (for example https://api.example.com) are valid.
        if (
            not isinstance(identifier, str)
            or not 1 <= len(identifier) <= 256
            or re.fullmatch(r"[\x21\x23-\x5B\x5D-\x7E]+", identifier) is None
            or identifier.casefold() == "aws.cognito"
            or identifier.casefold().startswith("aws.cognito/")
        ):
            raise ValueError("Cognito resource-server identifier is invalid")

        normalized: dict[str, str] = {}
        wire_values: set[str] = set()
        for canonical, scope_name in self.canonical_to_scope_name.items():
            if (
                not canonical
                or canonical.strip() != canonical
                or ":" not in canonical
                or any(char.isspace() for char in canonical)
            ):
                raise ValueError("canonical Cognito scope must be an exact colon-delimited scope")
            if (
                not isinstance(scope_name, str)
                or not 1 <= len(scope_name) <= 256
                or re.fullmatch(r"[\x21\x23-\x2E\x30-\x5B\x5D-\x7E]+", scope_name) is None
            ):
                raise ValueError("Cognito scope name is invalid")
            wire = f"{identifier}/{scope_name}"
            if canonical in normalized or wire in wire_values:
                raise ValueError("Cognito scope mappings must be one-to-one")
            normalized[canonical] = scope_name
            wire_values.add(wire)
        if not normalized:
            raise ValueError("at least one explicit Cognito scope mapping is required")
        object.__setattr__(self, "canonical_to_scope_name", MappingProxyType(normalized))

    @classmethod
    def from_entries(
        cls, resource_server_identifier: str, entries: Iterable[str]
    ) -> "CognitoScopeMapper":
        mappings: dict[str, str] = {}
        for entry in entries:
            canonical, separator, scope_name = entry.partition("=")
            if not separator or not canonical or not scope_name or "=" in scope_name:
                raise ValueError("Cognito scope entries must use canonical=scope-name format")
            if canonical in mappings:
                raise ValueError("duplicate canonical Cognito scope mapping")
            mappings[canonical] = scope_name
        return cls(resource_server_identifier, mappings)

    def to_provider(self, canonical_scopes: Iterable[str]) -> tuple[str, ...]:
        mapped: set[str] = set()
        for canonical in canonical_scopes:
            scope_name = self.canonical_to_scope_name.get(canonical)
            if scope_name is None:
                raise UnknownCognitoScopeMapping(
                    f"no Cognito wire mapping is configured for canonical scope: {canonical}"
                )
            mapped.add(f"{self.resource_server_identifier}/{scope_name}")
        if not mapped:
            raise ValueError("at least one canonical scope is required")
        return tuple(sorted(mapped))

    def to_canonical(self, provider_scopes: Iterable[str]) -> frozenset[str]:
        reverse = {
            f"{self.resource_server_identifier}/{scope_name}": canonical
            for canonical, scope_name in self.canonical_to_scope_name.items()
        }
        # Unknown provider scopes never create application permissions. Valid
        # configured scopes remain usable under the existing partial-scope contract.
        return frozenset(
            canonical for wire in provider_scopes
            if (canonical := reverse.get(wire)) is not None
        )


def configured_cognito_scope_mapper(
    provider: str,
    resource_server_identifier: str | None,
    entries: Iterable[str],
) -> CognitoScopeMapper | None:
    if provider != "cognito":
        return None
    if not resource_server_identifier:
        raise ValueError("COGNITO_RESOURCE_SERVER_IDENTIFIER is required for Cognito")
    return CognitoScopeMapper.from_entries(resource_server_identifier, entries)
