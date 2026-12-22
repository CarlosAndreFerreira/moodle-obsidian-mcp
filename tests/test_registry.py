"""O `server.json` do MCP Registry tem de bater certo com o pacote publicado."""

import json
import re
import tomllib
from pathlib import Path

import moodle_mcp

ROOT = Path(__file__).resolve().parent.parent


def _server():
    return json.loads((ROOT / "server.json").read_text(encoding="utf-8"))


def test_versions_match_the_package():
    server = _server()
    project = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))["project"]
    assert server["version"] == project["version"] == moodle_mcp.__version__
    assert [p["version"] for p in server["packages"]] == [project["version"]]
    assert server["packages"][0]["identifier"] == project["name"]


def test_readme_carries_the_ownership_marker():
    # O Registry procura `mcp-name: <nome>` na descrição do PyPI (o README), seguido de um limite.
    readme = (ROOT / "README.md").read_text(encoding="utf-8")
    assert re.search(rf"mcp-name: {re.escape(_server()['name'])}(\s|-->)", readme)


def test_uvx_entry_point_has_the_package_name():
    # Os clientes do Registry correm `uvx <identifier>`.
    project = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))["project"]
    assert project["scripts"][project["name"]] == "moodle_mcp.server:main"


def test_description_fits_the_registry_limit():
    assert len(_server()["description"]) <= 100


def _plugin():
    manifest = json.loads((ROOT / "plugin" / ".claude-plugin" / "plugin.json").read_text(encoding="utf-8"))
    servers = json.loads((ROOT / "plugin" / ".mcp.json").read_text(encoding="utf-8"))["mcpServers"]
    return manifest, servers


def _numbers(version):
    return tuple(map(int, version.split(".")))


def test_claude_plugin_runs_one_locked_version():
    # O lockfile só pode fixar uma versão já publicada no PyPI, por isso o plugin
    # pode estar atrás do servidor durante uma release, mas nunca à frente.
    manifest, _ = _plugin()
    version = manifest["version"]
    project = tomllib.loads((ROOT / "plugin" / "pyproject.toml").read_text(encoding="utf-8"))
    lock = tomllib.loads((ROOT / "plugin" / "uv.lock").read_text(encoding="utf-8"))
    locked = {p["name"]: p for p in lock["package"]}
    assert project["project"]["version"] == version
    assert project["project"]["dependencies"] == [f"moodle-obsidian-mcp=={version}"]
    assert locked["moodle-obsidian-mcp"]["version"] == version
    assert _numbers(version) <= _numbers(moodle_mcp.__version__)


def test_claude_plugin_follows_the_directory_rules_for_python():
    # https://claude.com/docs/plugins/pre-submission-checklist#pin-the-packages-a-plugin-installs
    _, servers = _plugin()
    root = "${CLAUDE_PLUGIN_ROOT}"
    assert servers["moodle"]["command"] == "uv"
    assert servers["moodle"]["args"] == [
        *("run", "--directory", root, "--project", root),
        *("--frozen", "--isolated", "--no-dev", "--no-build", "--no-config", "--no-python-downloads"),
        f"{root}/server.py",
    ]
    assert (ROOT / "plugin" / "server.py").is_file()
    project = tomllib.loads((ROOT / "plugin" / "pyproject.toml").read_text(encoding="utf-8"))
    assert set(project) == {"project"} and "dynamic" not in project["project"]
    lockfile = ROOT / "plugin" / "uv.lock"
    assert lockfile.stat().st_size < 256 * 1024
    for package in tomllib.loads(lockfile.read_text(encoding="utf-8"))["package"]:
        if package["source"] == {"virtual": "."}:
            continue
        assert package["source"] == {"registry": "https://pypi.org/simple"}, package["name"]
        assert package.get("wheels"), package["name"]


def test_claude_plugin_only_references_declared_options():
    manifest, servers = _plugin()
    used = set(re.findall(r"\$\{user_config\.(\w+)\}", json.dumps(servers)))
    assert used <= set(manifest["userConfig"])
    # O diretório recusa `options` numa opção usada em `${user_config.…}`.
    assert not any("options" in manifest["userConfig"][key] for key in used)
    # E só aceita passar opções ao servidor com nomes CLAUDE_PLUGIN_OPTION_<CHAVE>,
    # que o servidor traduz (config.PLUGIN_OPTIONS).
    from moodle_mcp import config

    env = servers["moodle"]["env"]
    assert set(env) <= set(config.PLUGIN_OPTIONS)
    for name, value in env.items():
        assert value == "${user_config." + name.removeprefix("CLAUDE_PLUGIN_OPTION_").lower() + "}"
    assert manifest["userConfig"]["moodle_token"].get("sensitive") is True


def test_claude_plugin_readme_is_long_enough():
    readme = (ROOT / "plugin" / "README.md").read_text(encoding="utf-8")
    prose = re.sub(r"```.*?```", "", readme, flags=re.DOTALL)
    assert len(prose.split()) >= 40 and (ROOT / "plugin" / "LICENSE").exists()


def test_plugin_options_fill_the_server_variables_without_overriding():
    from moodle_mcp import config

    env = {
        "CLAUDE_PLUGIN_OPTION_VAULT_DIR": "/v",
        "CLAUDE_PLUGIN_OPTION_LANGUAGE": "en",
        "CLAUDE_PLUGIN_OPTION_MOODLE_TOKEN": "",
        "MOODLE_MCP_LANGUAGE": "pt",
    }
    assert config.apply_plugin_options(env) == ["OBSIDIAN_VAULT_DIR"]
    assert env["OBSIDIAN_VAULT_DIR"] == "/v"
    assert env["MOODLE_MCP_LANGUAGE"] == "pt"  # definida pelo utilizador: ganha
    assert "MOODLE_TOKEN" not in env  # opção vazia não cria nada
