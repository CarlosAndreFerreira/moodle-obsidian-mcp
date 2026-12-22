#!/usr/bin/env python3
"""Atualiza a versão do servidor que o plugin do Claude corre.

Uso, depois de a versão estar no PyPI: `python tools/bump_plugin.py 0.8.10`.
Altera o `plugin.json` e o `pyproject.toml` do plugin e refaz o `uv.lock`.
"""

import re
import subprocess
import sys
from pathlib import Path

PLUGIN = Path(__file__).resolve().parent.parent / "plugin"


def main() -> int:
    """Escreve a versão nova e refaz o lockfile; se o `uv` falhar, repõe os ficheiros."""
    if len(sys.argv) != 2 or not re.fullmatch(r"\d+\.\d+\.\d+", sys.argv[1]):
        print("uso: python tools/bump_plugin.py X.Y.Z", file=sys.stderr)
        return 2
    version = sys.argv[1]
    manifest, project = PLUGIN / ".claude-plugin" / "plugin.json", PLUGIN / "pyproject.toml"
    before = {path: path.read_bytes() for path in (manifest, project)}
    edits = (
        (manifest, r'("version": ")[^"]+'),
        (project, r'(?m)(^version = ")[^"]+'),
        (project, r"(moodle-obsidian-mcp==)[^\"]+"),
    )
    for path, pattern in edits:
        text, count = re.subn(pattern, rf"\g<1>{version}", path.read_text(encoding="utf-8"))
        if count != 1:
            raise SystemExit(f"{path}: esperava uma ocorrência de {pattern}, há {count}")
        path.write_text(text, encoding="utf-8")
    # `--refresh-package`: a cache do uv pode ainda não conhecer uma versão acabada de publicar.
    command = ["uv", "lock", "--no-config", "--refresh-package", "moodle-obsidian-mcp"]
    if subprocess.run(command, cwd=PLUGIN).returncode:
        for path, content in before.items():
            path.write_bytes(content)
        print(f"O uv não conseguiu fixar a {version}. Já está no PyPI?", file=sys.stderr)
        return 1
    print(f"O plugin passa a correr a {version}.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
