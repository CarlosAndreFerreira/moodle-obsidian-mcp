#!/usr/bin/env python3
"""Escreve as notas de uma versão para a release no GitHub, a partir do CHANGELOG.

Uso: `python tools/release_notes.py 0.8.10`. Falha se a versão não tiver uma
secção datada ou uma ligação de comparação.
"""

import re
import sys
from pathlib import Path

CHANGELOG = Path(__file__).resolve().parent.parent / "CHANGELOG.md"


def release_notes(changelog: str, version: str) -> str:
    """Devolve a secção da versão, com o comando de atualização e a comparação."""
    v = re.escape(version)
    section = re.search(rf"^## \[{v}\] — \d{{4}}-\d\d-\d\d\n(.*?)(?=^## \[|^\[)", changelog, re.M | re.S)
    if not section or not section[1].strip():
        raise ValueError(f"o CHANGELOG não tem uma secção datada para a {version}")
    link = re.search(rf"^\[{v}\]: (\S+)$", changelog, re.M)
    if not link:
        raise ValueError(f"o CHANGELOG não tem a ligação de comparação da {version}")
    return (
        f"{section[1].strip()}\n\n"
        f"**Pacote:** `moodle-obsidian-mcp` {version} no PyPI (`uv tool upgrade moodle-obsidian-mcp`).\n\n"
        f"**Comparação:** {link[1]}\n"
    )


def main() -> int:
    """Escreve as notas no stdout, em UTF-8."""
    if len(sys.argv) != 2:
        print("uso: python tools/release_notes.py X.Y.Z", file=sys.stderr)
        return 2
    try:
        notes = release_notes(CHANGELOG.read_text(encoding="utf-8"), sys.argv[1])
    except ValueError as error:
        print(error, file=sys.stderr)
        return 1
    sys.stdout.buffer.write(notes.encode("utf-8"))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
