"""Resources and prompts through a real MCP client (in memory)."""

import json
from collections.abc import AsyncIterator
from pathlib import Path
from typing import Any

import pytest
from mcp.client import Client
from mcp.shared.exceptions import MCPError
from mcp.types import INVALID_PARAMS, GetPromptResult, TextContent, TextResourceContents

from pme_finance_mcp.server.app import build_server

EXPECTED_RESOURCES = {
    "company://profile": "application/json",
    "company://data-dictionary": "text/markdown",
    "company://glossary": "text/markdown",
}
CLOSE_TOOLS = (
    "get_income_statement",
    "get_cash_flow",
    "detect_anomalies",
    "compute_fator_r",
)
HEALTH_TOOLS = (
    "list_available_periods",
    "get_margin_by_client",
    "get_receivables_aging",
)


@pytest.fixture
def anyio_backend() -> str:
    return "asyncio"


@pytest.fixture
async def client(demo_dir: Path) -> AsyncIterator[Client]:
    async with Client(build_server(demo_dir)) as connected:
        yield connected


async def read_text(client: Client, uri: str) -> str:
    result = await client.read_resource(uri)
    assert len(result.contents) == 1
    content = result.contents[0]
    assert isinstance(content, TextResourceContents)
    return content.text


def prompt_text(result: GetPromptResult) -> str:
    return "\n".join(
        message.content.text
        for message in result.messages
        if isinstance(message.content, TextContent)
    )


def assert_in_order(text: str, names: tuple[str, ...]) -> None:
    positions = [text.index(name) for name in names]
    assert positions == sorted(positions)


@pytest.mark.anyio
async def test_resources_are_listed_with_mime_types(client: Client) -> None:
    resources = {
        str(item.uri): item.mime_type for item in (await client.list_resources()).resources
    }
    assert resources == EXPECTED_RESOURCES


@pytest.mark.anyio
async def test_profile_resource(client: Client) -> None:
    payload: dict[str, Any] = json.loads(await read_text(client, "company://profile"))
    assert payload["company"]["name"] == "Ipê Studio Digital Ltda."
    assert "Simples Nacional" in payload["tax_regime"]
    assert (payload["first_month"], payload["last_month"]) == ("2025-01", "2026-12")
    assert len(payload["data_version"]) == 12
    disclaimer = payload["disclaimer"]
    assert "Fictitious company with synthetic data" in disclaimer
    assert "Educational, not tax advice" in disclaimer


@pytest.mark.anyio
async def test_dictionary_and_glossary_resources(client: Client) -> None:
    dictionary = await read_text(client, "company://data-dictionary")
    assert "runway" in dictionary
    assert "Fator R" in dictionary
    assert "RBT12" in dictionary
    assert "Open invoice / days overdue" in dictionary
    assert len(dictionary.splitlines()) < 120

    glossary = await read_text(client, "company://glossary")
    assert "RBT12" in glossary
    assert "(inadimplência)" in glossary
    assert "(DRE)" in glossary
    assert "(Anexo III/V)" in glossary


@pytest.mark.anyio
async def test_prompts_are_listed_with_arguments(client: Client) -> None:
    prompts = {item.name: item for item in (await client.list_prompts()).prompts}
    assert set(prompts) == {"monthly_close_review", "client_health_check"}
    for prompt in prompts.values():
        assert prompt.description
    close_args = prompts["monthly_close_review"].arguments or []
    health_args = prompts["client_health_check"].arguments or []
    assert [(arg.name, arg.required) for arg in close_args] == [("month", True)]
    assert [(arg.name, arg.required) for arg in health_args] == [("client_id", True)]


@pytest.mark.anyio
async def test_monthly_close_review_prompt(client: Client) -> None:
    result = await client.get_prompt("monthly_close_review", {"month": "2026-03"})
    text = prompt_text(result)
    assert "2026-03" in text
    assert "2025-10" in text
    assert_in_order(text, CLOSE_TOOLS)
    assert "group_by='total'" in text
    assert "top 3 anomalies" in text
    assert "Brazilian Portuguese" in text
    assert "quote only numbers returned by tools" in text.lower()


@pytest.mark.anyio
async def test_client_health_check_prompt(client: Client) -> None:
    result = await client.get_prompt("client_health_check", {"client_id": "C07"})
    text = prompt_text(result)
    assert "C07" in text
    assert_in_order(text, HEALTH_TOOLS)
    assert "revenue dependency (share)" in text
    assert "keep / renegotiate / reduce dependency" in text
    assert "Brazilian Portuguese" in text
    assert "numbers only from tools" in text


@pytest.mark.anyio
@pytest.mark.parametrize(
    ("name", "arguments", "message"),
    [
        ("monthly_close_review", {"month": "2026-13"}, "invalid month"),
        ("client_health_check", {"client_id": "C7"}, "invalid client_id"),
    ],
)
async def test_invalid_prompt_arguments_are_reported(
    client: Client, name: str, arguments: dict[str, str], message: str
) -> None:
    with pytest.raises(MCPError) as exc:
        await client.get_prompt(name, arguments)
    assert exc.value.code == INVALID_PARAMS
    assert message in str(exc.value)
