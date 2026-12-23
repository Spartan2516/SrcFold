from __future__ import annotations

import pytest

from srcfold.config import Settings, load_settings, parse_settings, parse_size
from srcfold.errors import ConfigError


def test_defaults_without_a_file(tmp_path):
    assert load_settings(tmp_path) == Settings()


def test_automatic_config_ignores_symbolic_links(tmp_path):
    repo = tmp_path / "repo"
    repo.mkdir()
    external = tmp_path / "external.toml"
    external.write_text("[scan]\ndetect_secrets = false\n")
    try:
        (repo / ".srcfold.toml").symlink_to(external)
    except (OSError, NotImplementedError):
        pytest.skip("Symbolic links unavailable")
    assert load_settings(repo).scan.detect_secrets
    assert not load_settings(repo, external).scan.detect_secrets


def test_all_options(tmp_path):
    (tmp_path / ".srcfold.toml").write_text(
        """
        [context]
        budget = 9000
        format = "json"
        tokenizer = "estimate"
        [scan]
        include = ["src/**"]
        exclude = ["*.sql"]
        extensions = ["py", ".TS"]
        extra_extensions = ["foo"]
        max_file_size = "1.5MB"
        gitignore = false
        detect_secrets = false
        [dependencies]
        enabled = false
        depth = 3
        """
    )
    settings = load_settings(tmp_path)
    assert (settings.budget, settings.format) == (9000, "json")
    assert settings.scan.include == ("src/**",)
    assert settings.scan.extensions == (".py", ".ts")
    assert settings.scan.max_file_size == 1_572_864
    assert not settings.scan.gitignore
    assert not settings.dependencies
    assert settings.dependency_depth == 3


@pytest.mark.parametrize(
    ("data", "message"),
    [
        ({"contxt": {}}, "did you mean 'context'"),
        ({"zzz": {}}, "expected one of"),
        ({"context": 5}, "must be a section"),
        ({"context": {"budgt": 1}}, "did you mean 'budget'"),
        ({"context": {"budget": 0}}, "at least 1"),
        ({"context": {"budget": True}}, "whole number"),
        ({"context": {"budget": "9"}}, "whole number"),
        ({"context": {"format": "xml"}}, "one of: markdown, json"),
        ({"scan": {"include": "*.py"}}, "list of non-empty strings"),
        ({"scan": {"exclude": [""]}}, "list of non-empty strings"),
        ({"scan": {"max_file_size": "huge"}}, "invalid size"),
        ({"scan": {"max_file_size": 1.5}}, "must be a size"),
        ({"scan": {"gitignore": 1}}, "true or false"),
        ({"dependencies": {"depth": 9}}, "from 1 to 5"),
    ],
)
def test_invalid_settings(data, message):
    with pytest.raises(ConfigError, match=message):
        parse_settings(data)


def test_unusable_files(tmp_path):
    with pytest.raises(ConfigError, match="not found"):
        load_settings(tmp_path, tmp_path / "missing.toml")
    path = tmp_path / "bad.toml"
    path.write_text("[context\n")
    with pytest.raises(ConfigError, match="Invalid TOML"):
        load_settings(tmp_path, path)
    path.write_bytes(b"\xff\xfe\x00")
    with pytest.raises(ConfigError, match="Cannot read"):
        load_settings(tmp_path, path)


@pytest.mark.parametrize(
    ("text", "size"), [("100", 100), ("2KB", 2048), ("1 mb", 1_048_576), ("3k", 3072), ("7B", 7)]
)
def test_parse_size(text, size):
    assert parse_size(text) == size


@pytest.mark.parametrize("text", ["", "0", "-1", "1GB", "KB", "0.1b", "1025MB", "9" * 400])
def test_parse_size_rejects(text):
    with pytest.raises(ConfigError):
        parse_size(text)
