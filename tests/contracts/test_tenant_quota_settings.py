import pytest
from pydantic import ValidationError

from rag_contracts.settings import Settings


def test_tenant_quota_defaults_are_documented_and_positive():
    settings = Settings(_env_file=None, _env_prefix="__RAG_TEST_ONLY__")
    assert settings.tenant_rpm_limit == 60
    assert settings.tenant_tpm_limit == 60_000
    assert settings.tenant_ocr_pages_monthly_limit == 5_000


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("tenant_rpm_limit", 0),
        ("tenant_tpm_limit", 0),
        ("tenant_ocr_pages_monthly_limit", 0),
    ],
)
def test_tenant_quota_settings_reject_zero_limits(field, value):
    with pytest.raises(ValidationError):
        Settings(_env_file=None, **{field: value})
