"""Shared library for the Hugin personal productivity stack.

See CONVENTIONS.md for the contract every hugin-* tool follows.

The names below are resolved lazily (PEP 562): ``import hugin.config`` must
not drag in ``hugin.llm`` and ``hugin.prompts``, since processes that only
read config (the GNOME tray scanning sessions, for one) pay for every import.
"""

from __future__ import annotations

import importlib
from typing import TYPE_CHECKING, Any

_EXPORTS = {
    "SharedConfig": "hugin.config",
    "load_tool": "hugin.config",
    "load_shared": "hugin.config",
    "config_dir": "hugin.config",
    "LLMConfig": "hugin.llm",
    "run_prompt": "hugin.llm",
    "resolve_prompt": "hugin.prompts",
}

__all__ = list(_EXPORTS)

if TYPE_CHECKING:
    from hugin.config import SharedConfig, config_dir, load_shared, load_tool
    from hugin.llm import LLMConfig, run_prompt
    from hugin.prompts import resolve_prompt


def __getattr__(name: str) -> Any:
    module = _EXPORTS.get(name)
    if module is None:
        raise AttributeError(f"module 'hugin' has no attribute {name!r}")
    value = getattr(importlib.import_module(module), name)
    globals()[name] = value
    return value


def __dir__() -> list[str]:
    return sorted([*globals(), *_EXPORTS])
