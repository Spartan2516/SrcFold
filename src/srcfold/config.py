"""Settings, and the optional ``.srcfold.toml`` file."""

from __future__ import annotations

import re
import tomllib
from collections.abc import Callable
from dataclasses import dataclass, field, replace
from difflib import get_close_matches
from pathlib import Path
from typing import Any

from srcfold.errors import ConfigError
from srcfold.exporters import FORMATS
from srcfold.scanner import ScanOptions
from srcfold.tokenizer import TOKENIZERS

CONFIG_NAME = ".srcfold.toml"
DEFAULT_BUDGET = 16_000
MAX_DEPTH = 5
MAX_SIZE = 1024**3
"""Largest accepted file size limit. Files are read into memory whole."""


@dataclass(frozen=True, slots=True)
class Settings:
    """The effective options of a run."""

    budget: int = DEFAULT_BUDGET
    format: str = "markdown"
    tokenizer: str = "estimate"
    scan: ScanOptions = field(default_factory=ScanOptions)
    dependencies: bool = True
    dependency_depth: int = 1


def load_settings(root: Path, config: Path | None = None) -> Settings:
    """Read ``config``, or the ``.srcfold.toml`` in ``root`` if there is one."""
    path = config or root / CONFIG_NAME
    if config is None and (path.is_symlink() or not path.is_file()):
        return Settings()
    try:
        data = tomllib.loads(path.read_text(encoding="utf-8-sig"))
    except FileNotFoundError:
        raise ConfigError(f"Configuration file not found: {path}") from None
    except (OSError, UnicodeDecodeError) as error:
        raise ConfigError(f"Cannot read {path}: {type(error).__name__}") from None
    except tomllib.TOMLDecodeError as error:
        raise ConfigError(f"Invalid TOML in {path}: {error}") from None
    try:
        return parse_settings(data)
    except ConfigError as error:
        raise ConfigError(f"{path.name}: {error}") from None


def parse_settings(data: dict[str, Any]) -> Settings:
    """Validate parsed TOML. Unknown names are errors, so that typos do not go unnoticed."""
    values: dict[str, dict[str, Any]] = {}
    for section, content in data.items():
        if section not in _SCHEMA:
            raise ConfigError(f"unknown section '{section}'{_suggest(section, _SCHEMA)}")
        if not isinstance(content, dict):
            raise ConfigError(f"'{section}' must be a section, written as [{section}]")
        known = _SCHEMA[section]
        for key, value in content.items():
            if key not in known:
                raise ConfigError(f"unknown option '{section}.{key}'{_suggest(key, known)}")
            values.setdefault(section, {})[key] = known[key](f"{section}.{key}", value)
    context = values.get("context", {})
    dependencies = values.get("dependencies", {})
    settings = Settings(**context, scan=ScanOptions(**values.get("scan", {})))
    return replace(
        settings,
        dependencies=dependencies.get("enabled", settings.dependencies),
        dependency_depth=dependencies.get("depth", settings.dependency_depth),
    )


def parse_size(value: str) -> int:
    """Parse a file size such as ``300000``, ``512KB`` or ``1.5 MB`` (1 KB is 1024 bytes)."""
    match = re.fullmatch(r"\s*(\d+(?:\.\d+)?)\s*(b|kb?|mb?)?\s*", value, re.IGNORECASE)
    size = 0
    if match:
        unit = (match[2] or "b")[0].lower()
        number = float(match[1]) * {"b": 1, "k": 1024, "m": 1024**2}[unit]
        if number > MAX_SIZE:
            raise ConfigError(f"size '{value[:20]}' is too large; the maximum is 1024MB")
        size = int(number)
    if size < 1:
        raise ConfigError(f"invalid size '{value}'; use a value such as 512KB or 2MB")
    return size


def _suggest(name: str, known: dict[str, Any]) -> str:
    close = get_close_matches(name, known, n=1)
    if close:
        return f"; did you mean '{close[0]}'?"
    return f"; expected one of: {', '.join(known)}"


def _boolean(name: str, value: Any) -> bool:
    if not isinstance(value, bool):
        raise ConfigError(f"'{name}' must be true or false")
    return value


def _integer(low: int, high: int | None = None) -> Callable[[str, Any], int]:
    def parse(name: str, value: Any) -> int:
        valid = isinstance(value, int) and not isinstance(value, bool) and value >= low
        if not valid or (high is not None and value > high):
            limits = f"of at least {low}" if high is None else f"from {low} to {high}"
            raise ConfigError(f"'{name}' must be a whole number {limits}")
        return int(value)

    return parse


def _choice(options: tuple[str, ...]) -> Callable[[str, Any], str]:
    def parse(name: str, value: Any) -> str:
        if value not in options:
            raise ConfigError(f"'{name}' must be one of: {', '.join(options)}")
        return str(value)

    return parse


def _strings(name: str, value: Any) -> tuple[str, ...]:
    if not isinstance(value, list) or not all(isinstance(item, str) and item for item in value):
        raise ConfigError(f"'{name}' must be a list of non-empty strings")
    return tuple(value)


def _extensions(name: str, value: Any) -> tuple[str, ...]:
    return tuple(f".{item.lower().lstrip('.')}" for item in _strings(name, value))


def _size(name: str, value: Any) -> int:
    if isinstance(value, bool) or not isinstance(value, int | str):
        raise ConfigError(f"'{name}' must be a size such as \"512KB\"")
    try:
        return parse_size(str(value))
    except ConfigError as error:
        raise ConfigError(f"'{name}': {error}") from None


_SCHEMA: dict[str, dict[str, Callable[[str, Any], Any]]] = {
    "context": {
        "budget": _integer(1),
        "format": _choice(FORMATS),
        "tokenizer": _choice(TOKENIZERS),
    },
    "scan": {
        "include": _strings,
        "exclude": _strings,
        "extensions": _extensions,
        "extra_extensions": _extensions,
        "max_file_size": _size,
        "gitignore": _boolean,
        "detect_secrets": _boolean,
    },
    "dependencies": {"enabled": _boolean, "depth": _integer(1, MAX_DEPTH)},
}
