"""O que as ferramentas enviam ao Moodle e anunciam ao cliente MCP."""

import asyncio

import pytest
from mcp.shared.memory import create_connected_server_and_client_session as connect

import moodle_mcp
from moodle_mcp import confirm, server

SITE = {
    "sitename": "Teste",
    "userid": 7,
    "functions": [{"name": f"core_fn_{i}", "version": "1"} for i in range(400)],
}


@pytest.fixture
def site(monkeypatch):
    monkeypatch.setattr(server, "_moodle_call", lambda *_a, **_k: dict(SITE))


def test_site_info_leaves_the_function_list_out(site):
    assert server.get_site_info(instance="test") == {"sitename": "Teste", "userid": 7, "functions_count": 400}


def test_site_info_returns_the_function_list_on_request(site):
    assert server.get_site_info(include_functions=True, instance="test") == SITE


def test_submission_comment_sends_the_cmid(monkeypatch):
    sent = {}

    async def accept(*_args, **_kwargs):
        return None

    monkeypatch.setattr(confirm, "require_confirmation", accept)
    monkeypatch.setattr(server, "_moodle_call", lambda fn, params, **_k: sent.update(fn=fn, **params))
    asyncio.run(server.add_submission_comment(cmid=55, item_id=9, content="olá", instance="test"))
    assert sent["fn"] == "core_comment_add_comments"
    assert sent["comments[0][contextlevel]"] == "module"
    assert sent["comments[0][instanceid]"] == 55
    assert sent["comments[0][itemid]"] == 9


def test_server_announces_its_own_version():
    async def handshake():
        async with connect(server.mcp._mcp_server) as client:
            return await client.initialize()

    assert asyncio.run(handshake()).serverInfo.version == moodle_mcp.__version__
