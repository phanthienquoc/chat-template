"""FastAPI dependency for verified bearer tokens."""

from __future__ import annotations

from collections.abc import Callable

from fastapi import Depends, HTTPException, Request, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from jwt.exceptions import InvalidTokenError

from rag_contracts.auth import TenantContext
from rag_contracts.cognito_scopes import configured_cognito_scope_mapper
from rag_contracts.settings import get_settings
from rag_core.auth.jwt_verifier import JwksUnavailable, JwtVerifier


def tenant_dependency(verifier: JwtVerifier) -> Callable[..., TenantContext]:
    settings = get_settings()
    scope_mapper = configured_cognito_scope_mapper(
        settings.oauth_scope_provider,
        settings.cognito_resource_server_identifier,
        settings.cognito_scope_mappings,
    )
    bearer = HTTPBearer(auto_error=False)

    def resolve_tenant(
        request: Request,
        credentials: HTTPAuthorizationCredentials | None = Depends(bearer),
    ) -> TenantContext:
        if credentials is None or credentials.scheme.lower() != "bearer":
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Bearer token required",
                headers={"WWW-Authenticate": "Bearer"},
            )
        try:
            tenant = verifier.verify(credentials.credentials)
            if scope_mapper is not None:
                tenant = tenant.model_copy(
                    update={"scopes": scope_mapper.to_canonical(tenant.scopes)}
                )
            request.state.tenant_context = tenant
            return tenant
        except JwksUnavailable as exc:
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail="OAuth issuer signing keys are unavailable",
            ) from exc
        except InvalidTokenError as exc:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Invalid access token",
                headers={"WWW-Authenticate": "Bearer"},
            ) from exc

    return resolve_tenant


def require_scope(context: TenantContext, scope: str) -> None:
    try:
        context.require_scope(scope)
    except PermissionError as exc:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=f"Missing required scope: {scope}",
        ) from exc
