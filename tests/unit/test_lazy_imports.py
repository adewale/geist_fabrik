"""Fresh processes expose import costs hidden by the suite's shared imports."""

import os
import subprocess
import sys
from importlib import import_module
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
BLOCK_NEURAL_IMPORTS = """
import importlib.abc
import sys

class BlockNeuralImports(importlib.abc.MetaPathFinder):
    def find_spec(self, fullname, path=None, target=None):
        if fullname.split('.')[0] in {'torch', 'sentence_transformers', 'transformers'}:
            raise AssertionError('unexpected neural import: ' + fullname)

sys.meta_path.insert(0, BlockNeuralImports())
"""


def _run(code: str, *args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, "-c", BLOCK_NEURAL_IMPORTS + code, *args],
        env={**os.environ, "PYTHONPATH": str(ROOT / "src"), "GEISTFABRIK_OFFLINE": "1"},
        capture_output=True,
        text=True,
        timeout=30,
    )


@pytest.mark.parametrize("args", [("--help",), ("topics", "--help"), ("invoke", "--help")])
def test_help_does_not_import_neural_stack(args: tuple[str, ...]) -> None:
    result = _run("import runpy; runpy.run_module('geistfabrik.cli', run_name='__main__')", *args)
    assert result.returncode == 0, result.stderr
    assert "usage: geistfabrik" in result.stdout


def test_invalid_arguments_fail_before_importing_commands() -> None:
    result = _run("import runpy; runpy.run_module('geistfabrik.cli', run_name='__main__')", "bad")
    assert result.returncode == 2
    assert "invalid choice" in result.stderr
    assert result.stdout == ""


def test_lightweight_public_imports_do_not_load_unrelated_implementations() -> None:
    result = _run("""
import geistfabrik
assert set(geistfabrik.__all__) <= set(dir(geistfabrik))
assert 'geistfabrik.vault' not in sys.modules
from geistfabrik import Note, Suggestion, vault_function
from geistfabrik.models import Note as DirectNote
assert Note is DirectNote
assert Suggestion is geistfabrik.Suggestion
assert 'geistfabrik.vault' not in sys.modules
assert 'geistfabrik.embeddings' not in sys.modules
assert 'geistfabrik.vault_context' not in sys.modules
""")
    assert result.returncode == 0, result.stderr


def test_requesting_session_loads_neural_dependency_and_preserves_import_errors() -> None:
    result = _run("from geistfabrik import Session")
    assert result.returncode != 0
    assert "AssertionError: unexpected neural import: sentence_transformers" in result.stderr


def test_real_topic_command_remains_model_free_on_repeat_and_edit(tmp_path: Path) -> None:
    import json

    note = tmp_path / "cake.md"
    note.write_text("# Chocolate cake\n\nChocolate cake needs cocoa.\n")
    code = "import runpy; runpy.run_module('geistfabrik.cli', run_name='__main__')"
    first = _run(code, "topics", str(tmp_path), "--json")
    repeat = _run(code, "topics", str(tmp_path), "--json")
    assert first.returncode == repeat.returncode == 0, first.stderr + repeat.stderr
    assert first.stdout == repeat.stdout
    assert {"count": 1, "key": "chocolate cake"} in json.loads(first.stdout)["topics"]
    note.write_text("# Distributed systems\n\nDistributed systems use consensus.\n")
    edited = _run(code, "topics", str(tmp_path), "--json")
    assert edited.returncode == 0, edited.stderr
    report = json.loads(edited.stdout)
    assert report["complete"] is True
    assert "distributed systems" in {row["key"] for row in report["topics"]}
    assert "chocolate cake" not in {row["key"] for row in report["topics"]}


@pytest.mark.parametrize("module_name", ["geistfabrik", "geistfabrik.commands"])
def test_public_exports_resolve_to_original_objects_and_unknown_names_fail(
    module_name: str,
) -> None:
    module = import_module(module_name)
    exports = {name: getattr(module, name) for name in module.__all__}
    for name, value in exports.items():
        if name != "__version__":
            defining_module = import_module(value.__module__)
            assert value is getattr(defining_module, name)
        assert getattr(module, name) is value
    with pytest.raises(AttributeError, match="no attribute 'missing_export'"):
        getattr(module, "missing_export")
