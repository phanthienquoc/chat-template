from dataclasses import dataclass

import pytest

from rag_core.sql.text_to_sql import (
    DatasetSqlSchema,
    SqlColumn,
    TextToSqlGenerator,
)


@dataclass
class Result:
    text: str
    model: str = "fake"
    input_tokens: int = 0
    output_tokens: int = 0


class FakeLlm:
    def __init__(self, response: str):
        self.response = response
        self.calls = []

    async def generate(self, prompt, *, system_prompt=None, temperature=0.0, max_tokens=2048):
        self.calls.append((prompt, system_prompt, temperature, max_tokens))
        return Result(self.response)


def schema():
    return DatasetSqlSchema(
        dataset_id="sales-2026",
        table_name="csv_dataset_0123456789abcdef01234567",
        columns=(
            SqlColumn("region", "text", "Sales region"),
            SqlColumn("amount", "numeric", "Net sales amount"),
            SqlColumn("created_at", "timestamptz"),
        ),
    )


@pytest.mark.asyncio
async def test_generator_uses_only_supplied_schema_and_returns_sql():
    llm = FakeLlm("```sql\nSELECT region, SUM(amount) FROM csv_dataset_0123456789abcdef01234567 GROUP BY region\n```")
    generator = TextToSqlGenerator(llm=llm)
    statement = await generator.generate("Total sales by region", datasets=[schema()])
    assert statement.startswith("SELECT")
    assert statement.endswith(";")
    prompt, system_prompt, temperature, _ = llm.calls[0]
    assert "csv_dataset_0123456789abcdef01234567" in prompt
    assert "created_at (timestamptz)" in prompt
    assert "Total sales by region" in prompt
    assert system_prompt and temperature == 0.0


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("question", "datasets"),
    [
        ("", [schema()]),
        ("Show sales", []),
        ("Show sales", [DatasetSqlSchema("x", "sales;drop", (SqlColumn("amount", "numeric"),))]),
        ("Show sales", [DatasetSqlSchema("x", "sales", (SqlColumn("amount;drop", "numeric"),))]),
        ("Show sales", [DatasetSqlSchema("x", "sales", (SqlColumn("amount", "money"),))]),
    ],
)
async def test_generator_rejects_invalid_question_or_schema(question, datasets):
    generator = TextToSqlGenerator(llm=FakeLlm("SELECT 1"))
    with pytest.raises(ValueError):
        await generator.generate(question, datasets=datasets)
    assert not generator.llm.calls


@pytest.mark.asyncio
async def test_generator_rejects_empty_or_unterminated_provider_output():
    for response in ("", "```sql\nSELECT 1"):
        generator = TextToSqlGenerator(llm=FakeLlm(response))
        with pytest.raises(ValueError):
            await generator.generate("Count rows", datasets=[schema()])


@pytest.mark.asyncio
async def test_generator_caps_schema_count_and_rejects_duplicate_columns():
    generator = TextToSqlGenerator(llm=FakeLlm("SELECT 1"))
    duplicated = DatasetSqlSchema(
        "x", "sales", (SqlColumn("amount", "numeric"), SqlColumn("amount", "numeric"))
    )
    with pytest.raises(ValueError, match="unique"):
        await generator.generate("Count", datasets=[duplicated])
