"""Configuração em camadas, independente do diretório de instalação.

Precedência, da maior para a menor:

1. Variáveis de ambiente — é por aqui que os clientes MCP injetam configuração
   (`env` no Claude Code, `environment` no opencode).
2. `config.toml` no diretório de configuração do utilizador — editado à mão.
3. `credentials.json` no mesmo diretório — escrito pelo servidor, só para segredos.
4. O `.env` legado ao lado do código — lido para retrocompatibilidade e migrado
   na primeira escrita.
5. Omissões.

O diretório é o do sistema operativo, via `platformdirs`:
`~/.config/moodle-mcp` (Linux), `~/Library/Application Support/moodle-mcp`
(macOS), `%LOCALAPPDATA%/moodle-mcp` (Windows). O motivo de não ficar junto ao
código é que, instalado com `uvx` ou `pipx`, o pacote corre de uma cache efémera
e possivelmente só de leitura: escrever o token lá falharia ou perder-se-ia.

Os segredos ficam separados das restantes opções para que o `config.toml` possa
ser partilhado ou versionado sem arrastar credenciais.

As instâncias Moodle são um registo aberto, não uma lista fixa. Declaram-se em
`config.toml`::

    default_instance = "uab"

    [instances.uab]
    url = "https://elearning.uab.pt"

    [instances.utad]
    url = "https://e-learning.utad.pt"

ou por ambiente, com `MOODLE_<NOME>_URL` e `MOODLE_<NOME>_TOKEN`. `MOODLE_URL` e
`MOODLE_TOKEN` sem nome configuram a instância predefinida, o que mantém as
instalações antigas a funcionar sem alterações.
"""

from __future__ import annotations

import json
import logging
import os
import re
import sys
import tempfile
import tomllib
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Any

from platformdirs import user_config_dir

APP_NAME = "moodle-mcp"

logger = logging.getLogger("moodle-mcp.config")

#: Opções não secretas: nome da chave -> (variável de ambiente, omissão).
SETTINGS: dict[str, tuple[str, str]] = {
    "obsidian_vault_dir": ("OBSIDIAN_VAULT_DIR", "~/Doutoramento"),
    "tools": ("MOODLE_MCP_TOOLS", ""),
    "default_instance": ("MOODLE_DEFAULT_INSTANCE", ""),
    # Quando é pedida confirmação ao utilizador antes de agir no Moodle:
    # always | untrusted | client (ver `server._require_confirmation`).
    "confirm_writes": ("MOODLE_MCP_CONFIRM_WRITES", "always"),
    # Tamanho máximo de um ficheiro descarregado, em MB.
    "max_download_mb": ("MOODLE_MCP_MAX_DOWNLOAD_MB", "500"),
    # Subpasta do Vault para o painel e "Unidades Curriculares" (vazio = raiz).
    "sync_subdir": ("MOODLE_MCP_SYNC_SUBDIR", ""),
    # Nome da nota do painel (sem .md); com várias instâncias ganha " (<instância>)".
    # Vazio: mantém a nota "Doutoramento - Painel Moodle" de instalações antigas
    # se já existir; senão "Painel Moodle" / "Moodle Dashboard", conforme a língua.
    "dashboard_name": ("MOODLE_MCP_DASHBOARD_NAME", ""),
    # Língua do texto das notas geradas: pt | en (ver `moodle_mcp.i18n`).
    "language": ("MOODLE_MCP_LANGUAGE", "pt"),
    # Pasta das notas das UCs, dentro da pasta de sincronização.
    "courses_dir": ("MOODLE_MCP_COURSES_DIR", "Unidades Curriculares"),
    # O que o login pelo navegador faz a seguir: off | dashboard | forums
    # (dashboard + exportar os fóruns). Ver `token_catcher.post_login_sync`.
    "sync_after_login": ("MOODLE_MCP_SYNC_AFTER_LOGIN", "dashboard"),
}

#: Opções secretas, guardadas em `credentials.json` em vez de `config.toml`.
#: Os tokens das instâncias não entram aqui: vivem em `credentials.json` sob
#: `instances.<nome>.token`, geridos por `save_instance_token`.
SECRETS: dict[str, str] = {}

#: Nome usado quando há um `MOODLE_URL` sem nome de instância associado.
FALLBACK_INSTANCE = "default"

#: Opções do plugin do Claude (`userConfig`) -> variável que o servidor lê.
#:
#: O diretório de plugins da Anthropic só aceita passar uma opção ao servidor
#: numa variável chamada `CLAUDE_PLUGIN_OPTION_<CHAVE>`. Estas são traduzidas
#: para as variáveis de sempre na importação, antes de qualquer módulo as ler.
#: Uma variável já definida (pelo utilizador ou por outro cliente MCP) ganha.
PLUGIN_OPTIONS: dict[str, str] = {
    "CLAUDE_PLUGIN_OPTION_VAULT_DIR": "OBSIDIAN_VAULT_DIR",
    "CLAUDE_PLUGIN_OPTION_LANGUAGE": "MOODLE_MCP_LANGUAGE",
    "CLAUDE_PLUGIN_OPTION_MOODLE_URL": "MOODLE_URL",
    "CLAUDE_PLUGIN_OPTION_MOODLE_TOKEN": "MOODLE_TOKEN",
}


def apply_plugin_options(environ: Any = os.environ) -> list[str]:
    """Copia as opções do plugin do Claude para as variáveis que o servidor lê.

    Returns:
        Os nomes das variáveis preenchidas.

    """
    filled = []
    for source, target in PLUGIN_OPTIONS.items():
        value = (environ.get(source) or "").strip()
        if value and not (environ.get(target) or "").strip():
            environ[target] = value
            filled.append(target)
    return filled


apply_plugin_options()

#: Prefixos de ambiente que configuram o servidor e não uma instância.
_RESERVED_ENV_PREFIXES = ("MOODLE_MCP_", "MOODLE_DEFAULT_")

_ENV_INSTANCE = re.compile(r"^MOODLE_([A-Z0-9][A-Z0-9_]*)_(URL|TOKEN)$")


def config_dir() -> Path:
    """Devolve o diretório de configuração, criando-o se necessário.

    `MOODLE_MCP_CONFIG_DIR` tem precedência, o que serve para testes e para
    instalações portáteis.
    """
    override = os.getenv("MOODLE_MCP_CONFIG_DIR", "").strip()
    path = Path(override).expanduser() if override else Path(user_config_dir(APP_NAME))
    path.mkdir(mode=0o700, parents=True, exist_ok=True)
    return path


def atomic_write(path: Path, text: str, mode: int) -> None:
    """Escreve um ficheiro de forma atómica e já com as permissões finais.

    O conteúdo vai para um temporário no mesmo diretório, criado logo com
    `mode` (não há um instante em que o ficheiro exista com 0644), é sincronizado
    para o disco e só então substitui o original com `os.replace`, que é atómico
    em POSIX e em Windows. Um crash a meio deixa o ficheiro antigo intacto, em
    vez de um JSON truncado que equivaleria a perder todos os tokens.

    Args:
        path: Destino.
        text: Conteúdo.
        mode: Permissões POSIX do ficheiro (ignoradas em Windows).

    """
    fd, tmp = tempfile.mkstemp(dir=path.parent, prefix=f".{path.name}.", suffix=".tmp")
    try:
        if sys.platform != "win32":
            os.fchmod(fd, mode)
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            handle.write(text)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(tmp, path)
    except BaseException:
        Path(tmp).unlink(missing_ok=True)
        raise


def write_private(path: Path, text: str) -> Path:
    """Escreve um ficheiro só legível pelo dono (0600), de forma atómica.

    Para tudo o que possa conter segredos ou dados pessoais: credenciais e
    registos de autenticação.
    """
    atomic_write(path, text, 0o600)
    return path


def config_file() -> Path:
    """Caminho do `config.toml` (pode não existir: tudo tem omissão)."""
    return config_dir() / "config.toml"


def credentials_file() -> Path:
    """Caminho do `credentials.json`, onde ficam os tokens."""
    return config_dir() / "credentials.json"


def legacy_env_file() -> Path:
    """Caminho do `.env` legado, ao lado do código."""
    return Path(__file__).resolve().parent.parent / ".env"


def _read_toml() -> dict[str, Any]:
    path = config_file()
    if not path.exists():
        return {}
    try:
        with path.open("rb") as handle:
            return tomllib.load(handle)
    except (OSError, tomllib.TOMLDecodeError) as exc:
        logger.warning("Ignorado %s por não ser legível: %s", path, exc)
        return {}


def _read_credentials_raw() -> dict[str, Any]:
    """Lê o `credentials.json` tal como está, incluindo a secção `instances`."""
    path = credentials_file()
    if not path.exists():
        return {}
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        logger.warning("Ignorado %s por não ser legível: %s", path, exc)
        return {}
    return data if isinstance(data, dict) else {}


def _credentials_for_update() -> dict[str, Any]:
    """Lê o `credentials.json` para o reescrever, sem perder um ficheiro ilegível.

    Ler um ficheiro corrompido como `{}` e gravar por cima apagaria os tokens
    das outras instâncias sem aviso. Em vez disso, o ficheiro ilegível é
    guardado ao lado com um sufixo de data, e a escrita parte do vazio.
    """
    path = credentials_file()
    if not path.exists():
        return {}
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        if isinstance(data, dict):
            return data
    except (OSError, json.JSONDecodeError, UnicodeDecodeError):
        pass
    backup = path.with_name(f"{path.name}.corrompido-{datetime.now():%Y%m%d-%H%M%S}")
    path.replace(backup)
    logger.warning("%s estava ilegível; guardado em %s antes de o reescrever.", path, backup)
    return {}


def _read_credentials() -> dict[str, str]:
    """Devolve só as entradas escalares do `credentials.json`."""
    return {k: str(v) for k, v in _read_credentials_raw().items() if not isinstance(v, (dict, list))}


def _read_legacy_env() -> dict[str, str]:
    """Lê o `.env` legado sem depender do python-dotenv.

    Aceita apenas `CHAVE=valor`, ignora comentários e linhas vazias, e remove
    aspas envolventes.
    """
    path = legacy_env_file()
    if not path.exists():
        return {}
    values: dict[str, str] = {}
    try:
        lines = path.read_text(encoding="utf-8").splitlines()
    except OSError:
        return {}
    for line in lines:
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, _, value = line.partition("=")
        values[key.strip()] = value.strip().strip("\"'")
    return values


def get(key: str) -> str:
    """Devolve o valor de uma opção aplicando a ordem de precedência.

    Args:
        key: Nome da opção, de `SETTINGS` ou de `SECRETS`.

    Returns:
        O valor como texto, ou a omissão (`""` para segredos).

    Raises:
        KeyError: Se `key` não for uma opção conhecida.

    """
    if key in SECRETS:
        env_name, default = SECRETS[key], ""
    elif key in SETTINGS:
        env_name, default = SETTINGS[key]
    else:
        raise KeyError(f"Opção desconhecida: {key}")

    from_env = os.getenv(env_name, "").strip()
    if from_env:
        return from_env

    if key in SECRETS:
        stored = _read_credentials().get(key, "").strip()
    else:
        stored = str(_read_toml().get(key, "")).strip()
    if stored:
        return stored

    legacy = _read_legacy_env().get(env_name, "").strip()
    if legacy:
        logger.debug("'%s' veio do .env legado; será migrado na próxima escrita.", key)
        return legacy

    return default


def save_secret(key: str, value: str) -> Path:
    """Grava um segredo em `credentials.json` com permissões restritas.

    Args:
        key: Nome da opção secreta (chave de `SECRETS`).
        value: O valor a guardar.

    Returns:
        O caminho do ficheiro escrito.

    Raises:
        KeyError: Se `key` não for uma opção secreta conhecida.

    """
    if key not in SECRETS:
        raise KeyError(f"'{key}' não é uma opção secreta. Secretas: {', '.join(SECRETS)}")

    data = _credentials_for_update()
    # Traz consigo o que ainda estiver só no .env legado, para que a migração
    # não deixe metade dos tokens atrás.
    legacy = _read_legacy_env()
    for secret_key, env_name in SECRETS.items():
        if secret_key not in data and legacy.get(env_name, "").strip():
            data[secret_key] = legacy[env_name].strip()
    data[key] = value
    return write_private(credentials_file(), json.dumps(data, indent=2, ensure_ascii=False) + "\n")


def save_setting(key: str, value: str) -> Path:
    """Grava uma opção não secreta em `config.toml`.

    O ficheiro é reescrito por completo a partir dos valores conhecidos, pelo que
    comentários e chaves desconhecidas não sobrevivem — é uma troca deliberada
    para não precisar de uma dependência de escrita de TOML.

    Args:
        key: Nome da opção (chave de `SETTINGS`).
        value: O valor a guardar.

    Returns:
        O caminho do ficheiro escrito.

    Raises:
        KeyError: Se `key` não for uma opção conhecida.

    """
    if key not in SETTINGS:
        raise KeyError(f"'{key}' não é uma opção de config. Conhecidas: {', '.join(SETTINGS)}")

    current = {k: str(v) for k, v in _read_toml().items() if k in SETTINGS}
    current[key] = value
    existing = {
        str(k).lower(): str(v.get("url", ""))
        for k, v in (_read_toml().get("instances") or {}).items()
        if isinstance(v, dict)
    }
    return _write_toml(current, existing)


def _toml_escape(value: str) -> str:
    return value.replace("\\", "\\\\").replace('"', '\\"')


def _write_toml(settings: dict[str, str], instance_urls: dict[str, str]) -> Path:
    """Reescreve o `config.toml` por completo a partir dos valores dados.

    Comentários e chaves desconhecidas não sobrevivem — troca deliberada para
    não precisar de uma dependência de escrita de TOML.

    Args:
        settings: Opções de topo (chaves de `SETTINGS`).
        instance_urls: Mapa `nome -> url` das instâncias.

    Returns:
        O caminho do ficheiro escrito.

    """
    lines = [
        f"# Configuração do {APP_NAME}. Os tokens ficam em credentials.json.",
        "# As variáveis de ambiente têm precedência sobre este ficheiro.",
        "",
    ]
    for name, item in sorted(settings.items()):
        if item:
            lines.append(f'{name} = "{_toml_escape(item)}"')
    for name, url in sorted(instance_urls.items()):
        if url:
            lines += ["", f"[instances.{name}]", f'url = "{_toml_escape(url)}"']

    path = config_file()
    atomic_write(path, "\n".join(lines) + "\n", 0o644)
    return path


@dataclass(frozen=True)
class Instance:
    """Uma instância Moodle configurada.

    Attributes:
        name: O nome pelo qual as ferramentas a identificam.
        url: URL base, sem barra final.
        token: O `wstoken`, ou `""` se ainda não estiver configurado.

    """

    name: str
    url: str
    token: str


def _instances_from_toml() -> dict[str, dict[str, str]]:
    raw = _read_toml().get("instances", {})
    if not isinstance(raw, dict):
        return {}
    return {
        str(name).lower(): {"url": str(body.get("url", "")).strip()}
        for name, body in raw.items()
        if isinstance(body, dict)
    }


def _instance_tokens_from_credentials() -> dict[str, str]:
    raw = _read_credentials_raw().get("instances", {})
    if not isinstance(raw, dict):
        return {}
    return {
        str(name).lower(): str(body.get("token", "")).strip()
        for name, body in raw.items()
        if isinstance(body, dict)
    }


def _instances_from_env(source: dict[str, str]) -> dict[str, dict[str, str]]:
    """Extrai instâncias de um mapa de variáveis `MOODLE_<NOME>_URL|TOKEN`."""
    found: dict[str, dict[str, str]] = {}
    for key, value in source.items():
        if not value.strip() or key.startswith(_RESERVED_ENV_PREFIXES):
            continue
        match = _ENV_INSTANCE.match(key)
        if not match:
            continue
        name, field = match.group(1).lower(), match.group(2).lower()
        found.setdefault(name, {})[field] = value.strip()
    return found


def instances() -> dict[str, Instance]:
    """Devolve todas as instâncias configuradas, por nome.

    Combina, por ordem crescente de precedência, o `config.toml`, o `.env`
    legado, o `credentials.json` e as variáveis de ambiente. O `credentials.json`
    fica acima do `.env` porque é onde o login (handler ou `set_moodle_token`)
    grava o token novo: com a ordem inversa, um token antigo esquecido no `.env`
    continuaria a ser usado depois de um novo login, sem aviso. Um
    `MOODLE_URL` ou `MOODLE_TOKEN` sem nome é atribuído à instância
    predefinida, o que mantém as instalações anteriores a funcionar.

    Returns:
        Mapa `nome -> Instance`. Pode vir vazio se nada estiver configurado.

    """
    merged: dict[str, dict[str, str]] = {}

    def absorb(found: dict[str, dict[str, str]]) -> None:
        for name, body in found.items():
            slot = merged.setdefault(name, {})
            slot.update({k: v for k, v in body.items() if v})

    absorb(_instances_from_toml())
    absorb(_instances_from_env(_read_legacy_env()))
    absorb({name: {"token": tok} for name, tok in _instance_tokens_from_credentials().items() if tok})
    absorb(_instances_from_env(dict(os.environ)))

    # `MOODLE_URL` / `MOODLE_TOKEN` sem nome formam a sua própria instância, e
    # SÓ quando não há nenhuma instância nomeada. Atribuí-los à instância
    # predefinida quando existem nomes faria um token de uma universidade ser
    # enviado para o servidor de outra, pelo que é preferível ignorá-los e
    # dizê-lo.
    legacy = _read_legacy_env()
    bare_url = (os.getenv("MOODLE_URL") or legacy.get("MOODLE_URL") or "").strip().rstrip("/")
    bare_token = (os.getenv("MOODLE_TOKEN") or legacy.get("MOODLE_TOKEN") or "").strip()
    if bare_url or bare_token:
        if merged:
            logger.debug(
                "MOODLE_URL/MOODLE_TOKEN sem nome ignorados: há instâncias nomeadas (%s). "
                "Usa MOODLE_<NOME>_URL / MOODLE_<NOME>_TOKEN.",
                ", ".join(sorted(merged)),
            )
        else:
            target = (get("default_instance") or "").strip().lower() or FALLBACK_INSTANCE
            merged[target] = {"url": bare_url, "token": bare_token}

    return {
        name: Instance(name=name, url=body.get("url", "").rstrip("/"), token=body.get("token", ""))
        for name, body in sorted(merged.items())
        if body.get("url") or body.get("token")
    }


def default_instance() -> str:
    """Devolve o nome da instância usada quando nenhuma é indicada.

    Usa `default_instance` da configuração se existir e for válido; senão, a
    única instância configurada; senão, `FALLBACK_INSTANCE`.
    """
    available = instances()
    configured = (get("default_instance") or "").strip().lower()
    if configured and configured in available:
        return configured
    if configured:
        logger.warning(
            "default_instance='%s' não está configurada; instâncias conhecidas: %s",
            configured,
            ", ".join(available) or "(nenhuma)",
        )
    if len(available) == 1:
        return next(iter(available))
    return FALLBACK_INSTANCE


def resolve_instance(name: str = "") -> Instance:
    """Resolve um nome de instância para a sua URL e token.

    Args:
        name: Nome da instância; vazio usa a predefinida.

    Returns:
        A `Instance` correspondente. O `token` pode vir vazio, o que as camadas
        de cima reportam como falta de configuração.

    Raises:
        ValueError: Se o nome não existir e não houver uma única instância para
            onde o encaminhar.

    """
    available = instances()
    wanted = (name or default_instance()).strip().lower()

    if wanted in available:
        return available[wanted]

    if len(available) == 1:
        # Nome desconhecido mas só há uma instância: encaminha em vez de falhar,
        # o que mantém a funcionar quem passe o nome antigo.
        only = next(iter(available.values()))
        logger.info("Instância '%s' desconhecida; a usar a única configurada ('%s').", wanted, only.name)
        return only

    if not available:
        return Instance(name=wanted, url="", token="")

    raise ValueError(
        f"Instância '{wanted}' não está configurada. Conhecidas: {', '.join(available)}. "
        "Ver `moodle-mcp --show-config`."
    )


def instance_names() -> list[str]:
    """Nomes das instâncias configuradas, para a schema das ferramentas."""
    names = list(instances())
    return names or [default_instance()]


def save_instance_token(name: str, token: str) -> Path:
    """Grava o token de uma instância em `credentials.json`.

    Args:
        name: Nome da instância.
        token: O `wstoken` a guardar.

    Returns:
        O caminho do ficheiro escrito.

    """
    data = _credentials_for_update()
    bucket = data.setdefault("instances", {})
    if not isinstance(bucket, dict):
        bucket = data["instances"] = {}
    slot = bucket.setdefault(name.strip().lower(), {})
    if not isinstance(slot, dict):
        slot = bucket[name.strip().lower()] = {}
    slot["token"] = token
    return write_private(credentials_file(), json.dumps(data, indent=2, ensure_ascii=False) + "\n")


def save_instance_url(name: str, url: str) -> Path:
    """Grava a URL de uma instância em `config.toml`.

    Args:
        name: Nome da instância.
        url: URL base, com ou sem barra final.

    Returns:
        O caminho do ficheiro escrito.

    """
    toml = _read_toml()
    bucket = toml.get("instances")
    existing = {
        str(k).lower(): str(v.get("url", "")) for k, v in (bucket or {}).items() if isinstance(v, dict)
    }
    existing[name.strip().lower()] = url.strip().rstrip("/")
    return _write_toml(
        {k: str(v) for k, v in toml.items() if k in SETTINGS},
        existing,
    )


def _exists(path: Path) -> str:
    """Devolve "existe" ou "ausente", para o resumo de `describe()`."""
    return "existe" if path.exists() else "ausente"


def describe() -> dict[str, str]:
    """Resume a configuração efetiva para diagnóstico, sem revelar segredos.

    Returns:
        Dicionário com os caminhos em uso, os valores não secretos e, para cada
        segredo, apenas `"definido"` ou `"ausente"`.

    """
    summary: dict[str, str] = {
        "config_dir": str(config_dir()),
        "config_file": f"{config_file()} ({_exists(config_file())})",
        "credentials_file": f"{credentials_file()} ({_exists(credentials_file())})",
        "legacy_env": f"{legacy_env_file()} ({_exists(legacy_env_file())})",
    }
    summary.update({key: get(key) or "(omissão vazia)" for key in SETTINGS})
    summary.update({key: "definido" if get(key) else "ausente" for key in SECRETS})

    found = instances()
    summary["default_instance_efetiva"] = default_instance()
    if not found:
        summary["instances"] = "(nenhuma configurada)"
    for name, inst in found.items():
        token_state = "token definido" if inst.token else "SEM TOKEN"
        summary[f"instance[{name}]"] = f"{inst.url or '(sem url)'} — {token_state}"
    for index, warning in enumerate(security_warnings(), start=1):
        summary[f"AVISO {index}"] = warning
    return summary


def security_warnings() -> list[str]:
    """Problemas de configuração que expõem segredos, em linguagem acionável.

    Returns:
        Uma frase por problema; lista vazia se estiver tudo bem.

    """
    warnings: list[str] = []
    if sys.platform != "win32":
        for path in (credentials_file(), legacy_env_file(), config_dir() / "last_auth.log"):
            try:
                mode = path.stat().st_mode
            except OSError:
                continue
            if mode & 0o077:
                warnings.append(f"{path} é legível por outros utilizadores: chmod 600 '{path}'")
    legacy_tokens = sorted(k for k, v in _read_legacy_env().items() if k.endswith("TOKEN") and v.strip())
    if legacy_tokens:
        warnings.append(
            f"{legacy_env_file()} ainda tem {', '.join(legacy_tokens)}: o credentials.json tem precedência, "
            "pelo que pode ser um token antigo. Apaga a linha depois de confirmares o login."
        )
    return warnings
