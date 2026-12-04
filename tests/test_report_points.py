"""Pontos 2 a 6 do reporte privado sobre a 0.8.2 (GHSA-h5hw-r4xm-x84p)."""

import asyncio
import io
import logging
import re
from pathlib import Path

import pytest
import responses
from conftest import BASE, TOKEN

from moodle_mcp import server, token_catcher, transport

REST = f"{BASE}/webservice/rest/server.php"


# 2. Chaves reservadas nos parâmetros ------------------------------------------


@responses.activate
@pytest.mark.parametrize("key", ["wsfunction", "WSFUNCTION", "wstoken", "moodlewsrestformat"])
def test_raw_call_cannot_swap_the_function_or_token(key, monkeypatch):
    responses.post(REST, body="{}")
    monkeypatch.setattr(
        server.confirm, "require_confirmation", lambda *a, **k: pytest.fail("não devia perguntar")
    )
    params = f'{{"{key}": "core_message_send_instant_messages"}}'
    with pytest.raises(ValueError, match="reservado"):
        asyncio.run(server.call_any_moodle_wsfunction("core_course_get_courses", params, instance="test"))
    assert not responses.calls, "nada foi enviado ao Moodle"


@responses.activate
def test_the_requested_function_and_token_always_win():
    responses.post(REST, body="{}")
    server._ws_call(BASE, TOKEN, "core_course_get_courses", {"courseid": 3})
    body = responses.calls[0].request.body
    assert (
        "wsfunction=core_course_get_courses" in body and f"wstoken={TOKEN}" in body and "courseid=3" in body
    )


# 3. Redirecionamentos --------------------------------------------------------


@responses.activate
@pytest.mark.parametrize("status", [301, 302, 307, 308])
@pytest.mark.parametrize("method", ["POST", "GET"])
def test_rest_redirect_is_refused_and_the_token_stays_home(status, method):
    responses.add(method, REST, status=status, headers={"Location": "https://evil.example/x"})
    responses.add(method, "https://evil.example/x", body="{}")
    with pytest.raises(transport.MoodleRequestError, match="evil.example") as info:
        server._ws_call(BASE, TOKEN, "core_webservice_get_site_info", method=method)
    assert [c.request.url.split("?")[0] for c in responses.calls] == [REST]
    assert TOKEN not in str(info.value)


# 5. Token nos registos do urllib3 ---------------------------------------------


@pytest.mark.parametrize("logger", ["urllib3.connectionpool", "urllib3.util.retry"])
def test_urllib3_retry_warnings_do_not_carry_the_token(logger):
    stream = io.StringIO()
    handler = logging.StreamHandler(stream)
    log = logging.getLogger(logger)
    log.addHandler(handler)
    try:
        log.warning(
            "Retrying (%r) after connection broken by '%r': %s",
            "Retry(total=3)",
            "ReadTimeout",
            f"/webservice/pluginfile.php/1/a.pdf?forcedownload=1&token={TOKEN}",
        )
        log.warning("Incremented Retry for (url='%s')", f"/x?wstoken={TOKEN}&privatetoken={TOKEN}")
    finally:
        log.removeHandler(handler)
    text = stream.getvalue()
    assert TOKEN not in text
    assert "token=***" in text and "forcedownload=1" in text


def test_redaction_keeps_other_messages_intact():
    record = logging.LogRecord("urllib3.connectionpool", logging.WARNING, "", 0, "pool %s full", ("x",), None)
    assert transport._RedactTokens().filter(record) and record.getMessage() == "pool x full"


# 4. Sincronização depois do login --------------------------------------------


@pytest.mark.parametrize(
    ("value", "calls"),
    [("", [False]), ("dashboard", [False]), ("forums", [True]), ("off", []), ("lixo", [False])],
)
def test_post_login_sync_follows_the_setting(value, calls, monkeypatch, cfg_dir):
    monkeypatch.setenv("MOODLE_MCP_SYNC_AFTER_LOGIN", value)
    seen = []
    monkeypatch.setattr(token_catcher, "_is_repeat_of_accepted_login", lambda url: False)
    monkeypatch.setattr(
        server,
        "decode_mobile_launch_token",
        lambda *a, **k: {"saved": True, "instance": "test", "validation": {"site_info": {"fullname": "A"}}},
    )
    monkeypatch.setattr(
        server, "sync_dashboard", lambda **k: seen.append(k["export_forums"]) or {"courses_synced": 1}
    )
    token_catcher.handle_url("moodlemobile://token=x")
    assert seen == calls
    log = (cfg_dir / "last_auth.log").read_text(encoding="utf-8")
    assert "OK" in log and ("off" in log) == (value == "off")


# 6. Ações do GitHub fixadas por SHA -------------------------------------------


def test_workflow_actions_are_pinned_by_commit_sha():
    root = Path(__file__).resolve().parent.parent / ".github" / "workflows"
    uses = [
        m.group(1) for f in root.glob("*.yml") for m in re.finditer(r"uses:\s*(\S+)", f.read_text("utf-8"))
    ]
    assert uses
    unpinned = [u for u in uses if not re.fullmatch(r"[\w.-]+/[\w.-]+(/[\w./-]+)?@[0-9a-f]{40}", u)]
    assert not unpinned, unpinned
