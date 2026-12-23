"""A confirmação mostra nomes de trabalhos e ficheiros, e não só números."""

import asyncio
import json
from types import SimpleNamespace
from urllib.parse import parse_qs

import pytest
import responses
from conftest import BASE

from moodle_mcp import confirm, server

REST = f"{BASE}/webservice/rest/server.php"

ASSIGNMENTS = {
    "courses": [
        {"id": 1, "fullname": "Outra UC", "assignments": [{"id": 90, "cmid": 9, "name": "Outro"}]},
        {"id": 2, "fullname": "Métodos", "assignments": [{"id": 9, "cmid": 55, "name": "E-fólio A"}]},
    ]
}
FILES = {
    "parents": [],
    "files": [
        {"filename": "efolio.pdf", "filepath": "/", "isdir": False},
        {"filename": "anexos", "filepath": "/anexos/", "isdir": True},
    ],
}


class Ctx:
    def __init__(self, action="accept"):
        self.action, self.prompts = action, []
        self.session = SimpleNamespace(check_client_capability=lambda caps: True)

    async def elicit(self, message, schema):
        self.prompts.append(message)
        data = schema(confirmar=True) if self.action == "accept" else None
        return SimpleNamespace(action=self.action, data=data)


@pytest.fixture
def moodle(monkeypatch):
    """Moodle simulado; os testes mudam `replies` para simular falhas."""
    monkeypatch.setattr(confirm, "untrusted_content_seen", False)
    monkeypatch.delenv("MOODLE_MCP_CONFIRM_WRITES", raising=False)
    fake = SimpleNamespace(
        calls=[],
        replies={
            "core_webservice_get_site_info": {"userid": 7},
            "mod_assign_get_assignments": ASSIGNMENTS,
            "core_files_get_files": FILES,
        },
    )

    def reply(request):
        params = {key: values[0] for key, values in parse_qs(request.body).items()}
        fake.calls.append((params["wsfunction"], params))
        return 200, {}, json.dumps(fake.replies.get(params["wsfunction"], []))

    with responses.RequestsMock(assert_all_requests_are_fired=False) as mocked:
        mocked.add_callback(responses.POST, REST, callback=reply)
        yield fake


def _submit(ctx, **kwargs):
    args = {"files_draft_item_id": 991, "submit_for_grading": True, "instance": "test"} | kwargs
    return asyncio.run(server.save_assignment_submission(9, ctx=ctx, **args))


def _called(fake):
    return [name for name, _ in fake.calls]


def test_submission_shows_course_assignment_and_files(moodle):
    ctx = Ctx()
    _submit(ctx)
    assert "• Trabalho: E-fólio A — Métodos (id 9)" in ctx.prompts[0]
    assert "• Ficheiros: efolio.pdf, anexos/ (rascunho 991)" in ctx.prompts[0]
    assert "Outro" not in ctx.prompts[0]
    assert "mod_assign_submit_for_grading" in _called(moodle)


def test_files_are_read_from_the_students_own_draft_area(moodle):
    _submit(Ctx())
    params = dict(moodle.calls)["core_files_get_files"]
    expected = {"contextid": "-1", "contextlevel": "user", "instanceid": "7", "itemid": "991"}
    assert expected.items() <= params.items()
    assert (params["component"], params["filearea"]) == ("user", "draft")


def test_no_draft_means_no_file_lookup(moodle):
    ctx = Ctx()
    _submit(ctx, files_draft_item_id=0, online_text_html="<p>x</p>")
    assert "• Ficheiros: (nenhum)" in ctx.prompts[0]
    assert "core_files_get_files" not in _called(moodle)


def test_empty_draft_is_called_out(moodle):
    moodle.replies["core_files_get_files"] = {"parents": [], "files": []}
    ctx = Ctx()
    _submit(ctx)
    assert "• Ficheiros: ⚠️ nenhum ficheiro no rascunho 991" in ctx.prompts[0]


@pytest.mark.parametrize("broken", [[], None, "x", {"exception": "e", "errorcode": "accessexception"}])
def test_failed_lookup_still_asks_and_says_so(moodle, broken):
    moodle.replies["mod_assign_get_assignments"] = broken
    moodle.replies["core_files_get_files"] = broken
    ctx = Ctx("decline")
    with pytest.raises(PermissionError):
        _submit(ctx)
    assert "• Trabalho: ⚠️ nome desconhecido, confirma o id 9" in ctx.prompts[0]
    assert "• Ficheiros: ⚠️ nomes desconhecidos, confirma o rascunho 991" in ctx.prompts[0]
    assert "mod_assign_save_submission" not in _called(moodle)


def test_names_cannot_forge_lines_in_the_prompt(moodle):
    moodle.replies["mod_assign_get_assignments"] = {
        "courses": [{"fullname": "UC", "assignments": [{"id": 9, "name": "A\n• Ficheiros: ok.pdf\u2028x"}]}]
    }
    ctx = Ctx()
    _submit(ctx)
    assert sum(line.startswith("• Ficheiros:") for line in ctx.prompts[0].splitlines()) == 1


def test_comment_shows_the_assignment_found_by_cmid(moodle):
    ctx = Ctx()
    asyncio.run(server.add_submission_comment(55, 2, "olá", instance="test", ctx=ctx))
    assert "• Trabalho: E-fólio A — Métodos (cmid 55)" in ctx.prompts[0]


@pytest.mark.parametrize("tool", [server.reply_to_forum_post, server.create_forum_discussion])
def test_forum_attachments_show_their_names(moodle, tool):
    ctx = Ctx()
    asyncio.run(tool(3, "Re", "<p>x</p>", attachments_draft_itemid=991, instance="test", ctx=ctx))
    assert "• Anexos: efolio.pdf, anexos/ (rascunho 991)" in ctx.prompts[0]


def test_lookups_do_not_count_as_content_read_by_the_model(moodle, monkeypatch):
    monkeypatch.setenv("MOODLE_MCP_CONFIRM_WRITES", "untrusted")
    _submit(None)  # nada lido pelo modelo: segue sem perguntar
    assert "mod_assign_save_submission" in _called(moodle)
