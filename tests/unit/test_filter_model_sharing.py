"""Model lifetime and inference batches remain separate from text-cache lifetime."""

from argparse import Namespace
from contextlib import closing
from datetime import datetime
from pathlib import Path
from typing import Any

import numpy as np
import pytest

from geistfabrik import embeddings
from geistfabrik.commands.invoke import InvokeCommand
from geistfabrik.embeddings import EmbeddingComputer, Session
from geistfabrik.models import Suggestion
from geistfabrik.vault import Vault


class BatchSensitiveModel:
    def __init__(self) -> None:
        self.calls: list[tuple[list[str], int]] = []

    def encode(
        self,
        sentences: str | list[str],
        *,
        convert_to_numpy: bool = True,
        show_progress_bar: bool = False,
        batch_size: int = 32,
        **kwargs: Any,
    ) -> np.ndarray:
        texts = [sentences] if isinstance(sentences, str) else sentences
        self.calls.append((list(texts), batch_size))
        return np.asarray([[len(text), len(texts)] for text in texts], dtype=np.float32)


def test_borrowing_and_empty_batches_do_not_load_a_model(monkeypatch: pytest.MonkeyPatch) -> None:
    def forbidden(*args: Any, **kwargs: Any) -> Any:
        raise AssertionError("model loading must remain lazy")

    monkeypatch.setattr(embeddings, "SentenceTransformer", forbidden)
    source = EmbeddingComputer()
    with source.share_model() as borrower:
        assert borrower.compute_batch_semantic([]).size == 0
        assert borrower._model is None
    assert source._model is None


def test_one_lazy_load_serves_source_and_multiple_borrowers(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    model = BatchSensitiveModel()
    loads = []

    def load(*args: Any, **kwargs: Any) -> BatchSensitiveModel:
        loads.append(kwargs)
        return model

    monkeypatch.setattr(embeddings, "SentenceTransformer", load)
    source = EmbeddingComputer()
    source.device = "cpu"
    with source.share_model() as first, source.share_model() as second:
        assert loads == []
        first.compute_semantic("first")
        second.compute_semantic("second")
        assert first.model is second.model is source.model is model
        assert first.device == second.device == "cpu"
    assert len(loads) == 1
    assert source.model is model


def test_source_cache_hits_do_not_shrink_filter_batches_or_cross_filter_calls() -> None:
    model = BatchSensitiveModel()
    source = EmbeddingComputer(model=model)
    source.compute_semantic("overlap")
    retained = source.text_cache.retained_bytes
    for _ in range(2):
        with source.share_model() as borrower:
            assert borrower.text_cache is not source.text_cache
            assert borrower.text_cache.max_bytes == EmbeddingComputer().text_cache.max_bytes
            result = borrower.compute_batch_semantic(["overlap", "new", "overlap"], batch_size=2)
            np.testing.assert_array_equal(result, [[7, 2], [3, 2], [7, 2]])
            np.testing.assert_array_equal(borrower.compute_semantic("overlap"), [7, 2])
            assert borrower.text_cache.hits == 1
            assert borrower.text_cache.misses == 2
        assert borrower.text_cache.retained_bytes == 0
        assert source.text_cache.retained_bytes == retained
        assert source.text_cache.hits == 0
        assert source.text_cache.misses == 1
    assert model.calls == [(["overlap"], 32), (["overlap", "new"], 2), (["overlap", "new"], 2)]
    # The owner's batch-sensitive cached vector must survive both filter passes.
    np.testing.assert_array_equal(source.compute_semantic("overlap"), [7, 1])
    assert len(model.calls) == 3


def test_loaded_borrower_keeps_model_alive_after_source_close() -> None:
    model = BatchSensitiveModel()
    source = EmbeddingComputer(model=model)
    borrower = source.share_model()
    assert borrower.model is model
    source.close()
    np.testing.assert_array_equal(borrower.compute_semantic("still alive"), [11, 1])
    assert borrower.model is model
    borrower.close()
    assert source._model is borrower._model is None


def test_loader_failure_propagates_and_can_be_retried(monkeypatch: pytest.MonkeyPatch) -> None:
    model = BatchSensitiveModel()
    attempts = []

    def load(*args: Any, **kwargs: Any) -> BatchSensitiveModel:
        attempts.append(1)
        if len(attempts) == 1:
            raise RuntimeError("model unavailable")
        return model

    monkeypatch.setattr(embeddings, "SentenceTransformer", load)
    source = EmbeddingComputer()
    with source.share_model() as borrower:
        with pytest.raises(RuntimeError, match="model unavailable"):
            borrower.compute_semantic("retry")
        assert borrower._model is source._model is None
        np.testing.assert_array_equal(borrower.compute_semantic("retry"), [5, 1])
    assert len(attempts) == 2


@pytest.mark.parametrize("suggestions", [[], [Suggestion("short", ["note"], "test")]])
def test_filtering_rejections_do_not_force_model_loading(
    tmp_path: Path, suggestions: list[Suggestion], monkeypatch: pytest.MonkeyPatch
) -> None:
    def forbidden(*args: Any, **kwargs: Any) -> Any:
        raise AssertionError("no encoding needed")

    monkeypatch.setattr(embeddings, "SentenceTransformer", forbidden)
    with closing(Vault(tmp_path)) as vault:
        owner = EmbeddingComputer()
        command = InvokeCommand(Namespace(no_filter=False, quiet=True))
        command._vault = vault
        command._session = Session(datetime(2024, 1, 31), vault.db, computer=owner)
        filtered, report = command._filter_suggestions(suggestions, datetime(2024, 1, 31))
        assert filtered == []
        assert report is not None
        assert owner._model is None


def test_disabled_filter_does_not_require_a_session() -> None:
    command = InvokeCommand(Namespace(no_filter=True, quiet=True))
    rows = [Suggestion("A valid question about a note?", ["note"], "test")]
    filtered, report = command._filter_suggestions(rows, datetime(2024, 1, 31))
    assert filtered is rows
    assert report is None


def test_filter_error_releases_borrower_without_clearing_owner(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    class FailingModel(BatchSensitiveModel):
        def encode(self, *args: Any, **kwargs: Any) -> np.ndarray:
            raise RuntimeError("encoding failed")

    owner = EmbeddingComputer(model=BatchSensitiveModel())
    owner.compute_semantic("keep cached")
    retained = owner.text_cache.retained_bytes
    borrower = owner.share_model()
    borrower._model = FailingModel()
    monkeypatch.setattr(owner, "share_model", lambda: borrower)
    (tmp_path / "note.md").write_text("# Note\n\nA source note for filtering.\n")
    with closing(Vault(tmp_path)) as vault:
        vault.sync()
        command = InvokeCommand(Namespace(no_filter=False, quiet=True))
        command._vault = vault
        command._session = Session(datetime(2024, 1, 31), vault.db, computer=owner)
        rows = [Suggestion("A long enough question to enter diversity?", ["note"], "test")]
        with pytest.raises(RuntimeError, match="encoding failed"):
            command._filter_suggestions(rows * 2, datetime(2024, 1, 31))
        assert borrower._model is None
        assert borrower.text_cache.retained_bytes == 0
        assert owner._model is not None
        assert owner.text_cache.retained_bytes == retained
