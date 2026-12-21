import pytest
from pydantic import ValidationError

from rag_contracts.settings import Settings


def test_settings_have_safe_local_defaults():
    settings = Settings(_env_file=None)
    assert settings.app_env == "local"
    assert settings.acl_cache_ttl_seconds == 30
    assert settings.embedding_dimension == 1024


@pytest.mark.parametrize("field,value", [
    ("embedding_dimension", 0), ("acl_cache_ttl_seconds", 0),
    ("query_cache_ttl_seconds", 4000), ("app_env", "production-ish"),
])
def test_settings_reject_invalid_values(field, value):
    with pytest.raises(ValidationError):
        Settings(_env_file=None, **{field: value})
