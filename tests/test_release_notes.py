"""As notas da release no GitHub saem do CHANGELOG."""

import importlib.util
from pathlib import Path

import pytest

import moodle_mcp

ROOT = Path(__file__).resolve().parent.parent
_spec = importlib.util.spec_from_file_location("release_notes", ROOT / "tools" / "release_notes.py")
_module = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(_module)
release_notes = _module.release_notes

CHANGELOG = """# Changelog

## [Por publicar]

### Corrigido
- Por sair.

## [1.0.10] — 2026-01-02

### Corrigido
- Dez.

## [1.0.1] — 2026-01-01

### Adicionado
- Um.

[1.0.10]: https://example.org/compare/v1.0.1...v1.0.10
[1.0.1]: https://example.org/compare/v1.0.0...v1.0.1
"""


@pytest.mark.parametrize(
    ("version", "own", "others"), [("1.0.10", "Dez", ("Um", "Por sair")), ("1.0.1", "Um", ("Dez",))]
)
def test_only_the_requested_version(version, own, others):
    notes = release_notes(CHANGELOG, version)
    assert own in notes and f"...v{version}\n" in notes
    assert not any(other in notes for other in others)
    assert "[1.0.1]:" not in notes


@pytest.mark.parametrize("version", ["9.9.9", "Por publicar", "1.0"])
def test_missing_or_undated_version_fails(version):
    with pytest.raises(ValueError):
        release_notes(CHANGELOG, version)


def test_missing_comparison_link_fails():
    with pytest.raises(ValueError):
        release_notes(CHANGELOG.replace("[1.0.10]: ", "[outra]: "), "1.0.10")


def test_current_version_has_notes():
    assert release_notes((ROOT / "CHANGELOG.md").read_text(encoding="utf-8"), moodle_mcp.__version__)
