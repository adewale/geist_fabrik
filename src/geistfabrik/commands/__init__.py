"""Command classes for the GeistFabrik CLI.

This package implements the Command pattern for the CLI, providing:
- BaseCommand: Shared infrastructure for all commands
- Individual command classes: InitCommand, InvokeCommand, etc.

Each command encapsulates its own logic while sharing common functionality
like vault validation, config loading, and error handling through BaseCommand.
"""

from importlib import import_module
from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    from .base import BaseCommand, CommandContext, ExecutionContext, find_vault_root
    from .batch_runner import TestAllCommand
    from .initialize import InitCommand
    from .invoke import InvokeCommand
    from .runner import TestCommand
    from .stats import StatsCommand
    from .topics import TopicsCommand
    from .validate import ValidateCommand

# Preserve public imports while loading each implementation only on first access.
_EXPORT_MODULES = {
    "BaseCommand": ".base",
    "CommandContext": ".base",
    "ExecutionContext": ".base",
    "find_vault_root": ".base",
    "TestAllCommand": ".batch_runner",
    "InitCommand": ".initialize",
    "InvokeCommand": ".invoke",
    "TestCommand": ".runner",
    "StatsCommand": ".stats",
    "TopicsCommand": ".topics",
    "ValidateCommand": ".validate",
}

__all__ = [
    "BaseCommand",
    "CommandContext",
    "ExecutionContext",
    "InitCommand",
    "InvokeCommand",
    "StatsCommand",
    "TopicsCommand",
    "TestCommand",
    "TestAllCommand",
    "ValidateCommand",
    "find_vault_root",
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
