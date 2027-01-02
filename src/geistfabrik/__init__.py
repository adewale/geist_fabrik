"""GeistFabrik: A Python-based divergence engine for Obsidian vaults."""

from importlib import import_module
from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    from .config_loader import GeistFabrikConfig, generate_default_config, load_config, save_config
    from .embeddings import EmbeddingComputer, Session, cosine_similarity, find_similar_notes
    from .filtering import SuggestionFilter, select_suggestions
    from .function_registry import (
        DuplicateFunctionError,
        FunctionRegistry,
        FunctionRegistryError,
        vault_function,
    )
    from .geist_executor import GeistExecutor, GeistMetadata
    from .journal_writer import JournalWriter
    from .metadata_system import (
        MetadataConflictError,
        MetadataInferenceError,
        MetadataLoader,
    )
    from .models import Link, Note, Suggestion
    from .vault import Vault
    from .vault_context import ChurnResult, VaultContext
    from .voice_analysis import VoiceMetadata
    from .word_burst_analysis import WordBurstFinding

# Preserve public imports while loading each implementation only on first access.
_EXPORT_MODULES = {
    "GeistFabrikConfig": ".config_loader",
    "generate_default_config": ".config_loader",
    "load_config": ".config_loader",
    "save_config": ".config_loader",
    "EmbeddingComputer": ".embeddings",
    "Session": ".embeddings",
    "cosine_similarity": ".embeddings",
    "find_similar_notes": ".embeddings",
    "SuggestionFilter": ".filtering",
    "select_suggestions": ".filtering",
    "DuplicateFunctionError": ".function_registry",
    "FunctionRegistry": ".function_registry",
    "FunctionRegistryError": ".function_registry",
    "vault_function": ".function_registry",
    "GeistExecutor": ".geist_executor",
    "GeistMetadata": ".geist_executor",
    "JournalWriter": ".journal_writer",
    "MetadataConflictError": ".metadata_system",
    "MetadataInferenceError": ".metadata_system",
    "MetadataLoader": ".metadata_system",
    "Link": ".models",
    "Note": ".models",
    "Suggestion": ".models",
    "Vault": ".vault",
    "ChurnResult": ".vault_context",
    "VaultContext": ".vault_context",
    "VoiceMetadata": ".voice_analysis",
    "WordBurstFinding": ".word_burst_analysis",
}

__version__ = "0.11.0"

__all__ = [
    "__version__",
    "Link",
    "Note",
    "Suggestion",
    "Vault",
    "VaultContext",
    "ChurnResult",
    "VoiceMetadata",
    "WordBurstFinding",
    "EmbeddingComputer",
    "Session",
    "cosine_similarity",
    "find_similar_notes",
    "GeistExecutor",
    "GeistMetadata",
    "SuggestionFilter",
    "select_suggestions",
    "JournalWriter",
    "MetadataLoader",
    "MetadataInferenceError",
    "MetadataConflictError",
    "FunctionRegistry",
    "FunctionRegistryError",
    "DuplicateFunctionError",
    "vault_function",
    "GeistFabrikConfig",
    "load_config",
    "save_config",
    "generate_default_config",
]


def __getattr__(name: str) -> Any:
    module = _EXPORT_MODULES.get(name)
    if module is None:
        raise AttributeError(f"module {__name__!r} has no attribute {name!r}")
    value = getattr(import_module(module, __name__), name)
    globals()[name] = value
    return value


def __dir__() -> list[str]:
    return sorted(set(globals()) | set(__all__))
