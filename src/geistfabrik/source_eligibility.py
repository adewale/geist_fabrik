"""Shared source boundaries for idea generation and emitted citations.

Template files are still parsed, indexed and embedded by the raw Vault. They
are scaffolding rather than ideas, so the execution context and final boundary
filter leave them out. Lexical-analysis exclusions remain a separate policy.
"""

import os
import posixpath
import stat
from collections.abc import Iterable
from dataclasses import InitVar, dataclass
from pathlib import Path

from .models import NoteLinkIndex, _normalise_vault_path


def _normalise_source(path: str) -> str:
    """Canonical vault-relative spelling; case remains significant."""
    return posixpath.normpath(_normalise_vault_path(path))


def _stored_folder(parent: Path, name: str) -> str | None:
    """Match by directory identity, without following a symlink in either spelling."""
    try:
        wanted = (parent / name).lstat()
    except FileNotFoundError:
        return None
    if not stat.S_ISDIR(wanted.st_mode):
        return None
    with os.scandir(parent) as entries:
        for entry in entries:
            if entry.is_dir(follow_symlinks=False) and os.path.samestat(
                wanted, entry.stat(follow_symlinks=False)
            ):
                return entry.name
    return None


def folder_aliases(root: Path, prefixes: Iterable[str]) -> tuple[str, ...]:
    """Add the stored spellings of excluded directories, never case-fold note names."""
    aliases: list[str] = []
    for prefix in prefixes:
        raw = _normalise_vault_path(prefix)
        path = _normalise_source(raw)
        if path in (".", "..") or path.startswith(("/", "../")):
            continue
        parts = path.split("/")
        parent = root
        for i, part in enumerate(parts):
            if any(char in part for char in "*?["):
                break
            name = _stored_folder(parent, part)
            if name is None:
                break
            parts[i] = name
            parent = parent / name
        stored = "/".join(parts)
        if stored != path:
            # A bare prefix still matches literal filename prefixes. Its
            # alias applies only to the directory lookup we actually verified.
            suffix = "/" if raw.endswith("/") or parts[-1] != path.rsplit("/", 1)[-1] else ""
            aliases.append(stored + suffix)
    return tuple(aliases)


@dataclass(frozen=True)
class SourceEligibility:
    """Literal prefix boundaries, including root Templates/ and its on-disk alias.

    Configured prefixes retain filtering.boundary.exclude_paths semantics:
    ``Private/`` excludes that folder; ``Private`` also excludes a filename
    such as ``Private ideas.md``. Neither patterns nor lexical exclusions are
    inferred here. Slash direction and redundant path segments are normalized.
    """

    exclude_paths: tuple[str, ...] = ()
    root: InitVar[Path | None] = None

    def __post_init__(self, root: Path | None) -> None:
        prefixes = []
        for path in ("Templates/", *self.exclude_paths):
            normalised = _normalise_source(path) if path else ""
            if _normalise_vault_path(path).endswith("/"):
                normalised += "/"
            prefixes.append(normalised)
        if root is not None:
            prefixes.extend(folder_aliases(root, prefixes))
        object.__setattr__(self, "exclude_paths", tuple(prefixes))

    def allows(self, path: str, source_file: str | None = None) -> bool:
        """Check a note's identity and the physical file behind virtual notes."""
        for identity in (path, source_file):
            if identity is None:
                continue
            normalised = _normalise_source(identity)
            if (
                normalised.startswith(("/", "../"))
                or normalised == ".."
                or normalised.startswith(self.exclude_paths)
            ):
                return False
        return True

    def references_allowed(
        self,
        index: NoteLinkIndex,
        targets: Iterable[str],
        source_path: str | None = None,
    ) -> bool:
        """Fail closed on missing references or any excluded alias identity.

        Keep raw matches as well as normalized path matches: a literal title
        may contain a path-like spelling, and must not hide an excluded note.
        """
        for target in targets:
            matches = set(index.matching_paths(target))
            matches.update(index.candidates(target, source_path))
            reference = _normalise_vault_path(target.split("|", 1)[0].strip())
            filename, separator, fragment = reference.partition("#")
            normalised = _normalise_source(filename) if filename else ""
            matches.update(index.matching_paths(normalised + separator + fragment))
            if not matches or any(not self.allows(path, index.sources[path]) for path in matches):
                return False
        return True
