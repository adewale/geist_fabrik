"""Recognize the session journal by directory identity on the vault filesystem."""

from pathlib import Path

from .config import GEIST_JOURNAL_DIR
from .source_eligibility import folder_aliases

JOURNAL_PREFIXES = (f"{GEIST_JOURNAL_DIR}/",)


def geist_journal_prefixes(vault_path: Path) -> tuple[str, ...]:
    """Include stored spellings that refer to the engine's journal directory.

    Case-insensitive filesystems may return ``Geist Journal`` when scanning a
    directory opened as ``geist journal``. Comparing filesystem identities also
    preserves a distinct user folder with that spelling on case-sensitive disks.
    Resolve once per sync or context, rather than doing filesystem I/O per note.
    """
    journal = vault_path / GEIST_JOURNAL_DIR
    prefixes = set((*JOURNAL_PREFIXES, *folder_aliases(vault_path, JOURNAL_PREFIXES)))
    if not journal.is_dir():
        return (*JOURNAL_PREFIXES, *sorted(prefixes.difference(JOURNAL_PREFIXES)))
    for candidate in vault_path.iterdir():
        try:
            if candidate.samefile(journal):
                prefixes.add(f"{candidate.name}/")
        except OSError:
            # An unrelated entry may disappear or be unreadable during discovery.
            continue
    return (*JOURNAL_PREFIXES, *sorted(prefixes.difference(JOURNAL_PREFIXES)))


def is_geist_journal_path(path: str, prefixes: tuple[str, ...] = JOURNAL_PREFIXES) -> bool:
    """True for a note under any spelling of the engine's journal directory."""
    return path.startswith(prefixes)
