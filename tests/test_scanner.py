from __future__ import annotations

import os
import sys
from pathlib import Path

import pytest

from srcfold.errors import SrcFoldError
from srcfold.models import ExcludeReason, FileKind, ScanResult
from srcfold.scanner import Rejected, ScanOptions, read_text, resolve_root, scan
from srcfold.text import parse_query
from srcfold.tokenizer import EstimateCounter


def run(root: Path, **options: object) -> ScanResult:
    return scan(root, ScanOptions(**options), parse_query(None), EstimateCounter().count)  # type: ignore[arg-type]


def paths(result: ScanResult) -> list[str]:
    return [file.path for file in result.files]


def reasons(result: ScanResult) -> dict[str, ExcludeReason]:
    return {item.path: item.reason for item in result.exclusions}


def test_discovers_files_recursively_with_language_and_kind(auth_repo):
    result = run(auth_repo)
    files = {file.path: file for file in result.files}
    assert files["src/demo/clock.py"].language == "python"
    assert files["src/demo/clock.py"].kind is FileKind.SOURCE
    assert files["src/demo/clock.py"].lines == 5
    assert files["tests/test_tokens.py"].kind is FileKind.TEST
    assert files["README.md"].kind is FileKind.DOCUMENTATION
    assert files["pyproject.toml"].kind is FileKind.CONFIGURATION
    assert result.discovered == 9


def test_empty_directory(make_repo):
    result = run(make_repo({}))
    assert result.files == []
    assert result.discovered == 0


def test_gitignore_rules_and_negation(make_repo):
    root = make_repo({
        ".gitignore": "*.log.txt\n/local/\nnotes/*\n!notes/keep.md\n",
        "a.py": "", "x.log.txt": "", "local/b.py": "", "src/local/c.py": "",
        "notes/drop.md": "", "notes/keep.md": "",
    })  # fmt: skip
    result = run(root)
    assert paths(result) == [".gitignore", "a.py", "notes/keep.md", "src/local/c.py"]
    assert reasons(result)["x.log.txt"] is ExcludeReason.GITIGNORED


def test_nested_gitignore_applies_to_its_directory_and_wins(make_repo):
    root = make_repo({
        ".gitignore": "*.txt\n",
        "sub/.gitignore": "!keep.txt\n/only_here.py\n",
        "sub/keep.txt": "", "sub/drop.txt": "", "sub/only_here.py": "",
        "sub/deep/only_here.py": "", "only_here.py": "", "keep.txt": "",
    })  # fmt: skip
    found = paths(run(root))
    assert "sub/keep.txt" in found
    assert "only_here.py" in found
    assert "sub/deep/only_here.py" in found
    assert not {"keep.txt", "sub/drop.txt", "sub/only_here.py"} & set(found)


def test_parent_gitignore_applies_inside_git_repository(make_repo):
    root = make_repo({
        ".git/info/exclude": "private.py\n",
        ".gitignore": "/app/skip.py\n",
        "app/skip.py": "", "app/private.py": "", "app/keep.py": "",
    })  # fmt: skip
    assert paths(run(root / "app")) == ["keep.py"]


def test_scanning_an_ignored_directory_by_name_still_works(make_repo):
    root = make_repo({".git/HEAD": "", ".gitignore": "/out/\n", "out/a.py": ""})
    assert paths(run(root / "out")) == ["a.py"]


def test_gitignore_can_be_disabled(make_repo):
    root = make_repo({".gitignore": "a.py\n", "a.py": ""})
    assert "a.py" in paths(run(root, gitignore=False))


def test_malformed_gitignore_line_does_not_disable_the_rest(make_repo):
    root = make_repo({".gitignore": "!\na.py\n", "a.py": "", "b.py": ""})
    assert paths(run(root)) == [".gitignore", "b.py"]


@pytest.mark.parametrize(
    "name",
    [
        ".env", ".env.production", "server.pem", "tls.key", "id_rsa", "id_ed25519.pub", ".npmrc",
        "credentials.json", "aws-credentials.ini", "secrets.yaml", "db_password.txt", "cert.crt",
        "terraform.tfstate", "prod.tfvars", "service-account-1.json", ".ENV",
    ],
)  # fmt: skip
def test_sensitive_names_are_excluded(make_repo, name):
    result = run(make_repo({name: "x", "ok.py": ""}))
    assert paths(result) == ["ok.py"]
    assert reasons(result)[name] is ExcludeReason.SENSITIVE


def test_code_about_credentials_is_not_sensitive(make_repo):
    root = make_repo({"credentials.py": "", "password_reset.py": "", "secrets.ts": ""})
    assert len(run(root).files) == 3


def test_include_pattern_cannot_bring_back_sensitive_files(make_repo):
    root = make_repo({".env": "TOKEN=abc", "a.py": ""})
    assert paths(run(root, include=[".env", "*.py"])) == ["a.py"]


FAKE_KEY = "-----BEGIN RSA " + "PRIVATE KEY-----\n" + "MIIEpAIBAAKCAQEA1234567890abcdef\n"


@pytest.mark.parametrize(
    ("content", "label"),
    [
        (FAKE_KEY, "private key"),
        ('key = "' + "AKIA" + 'ABCDEFGHIJKLMNOP"', "AWS access key ID"),
        ("gh" + "p_" + "a" * 36, "GitHub token"),
    ],
)
def test_embedded_secrets_are_excluded_without_showing_them(make_repo, content, label):
    root = make_repo({"settings.py": content})
    result = run(root)
    assert result.files == []
    assert label in result.exclusions[0].detail
    assert content not in result.exclusions[0].detail
    assert paths(run(root, detect_secrets=False)) == ["settings.py"]


def test_mentioning_a_key_header_or_documented_example_is_fine(make_repo):
    root = make_repo({
        "a.py": 'HEADER = "-----BEGIN ' + 'PRIVATE KEY-----"\n',
        "b.md": "AKIA" + "IOSFODNN7EXAMPLE",
    })  # fmt: skip
    assert len(run(root).files) == 2


def test_dependency_and_build_directories_are_skipped(make_repo):
    root = make_repo({
        "node_modules/x/index.js": "", "venv/a.py": "", "dist/b.js": "", "build/c.js": "",
        "coverage/d.js": "", "__pycache__/e.py": "", "my-env/pyvenv.cfg": "", "my-env/f.py": "",
        "src/ok.js": "",
    })  # fmt: skip
    result = run(root)
    assert paths(result) == ["src/ok.js"]
    assert result.skipped_directories == 7


def test_ambiguous_directories_are_skipped_only_next_to_a_manifest(make_repo):
    root = make_repo({
        "target/plan.py": "",
        "rust/Cargo.toml": "", "rust/target/out.rs": "",
        "app/vendor/models.py": "",
        "service/go.mod": "", "service/vendor/dep.go": "",
    })  # fmt: skip
    assert paths(run(root)) == [
        "app/vendor/models.py", "rust/Cargo.toml", "service/go.mod", "target/plan.py",
    ]  # fmt: skip


def test_binary_and_generated_files_are_excluded(make_repo):
    root = make_repo({
        "logo.png": b"\x89PNG", "data.txt": b"abc\0def",
        "noise.txt": bytes(range(1, 32)) * 20 + b"\xff",
        "package-lock.json": "{}", "app.min.js": "", "api_pb2.py": "",
        "gen.go": "// Code generated by protoc. DO NOT EDIT.\n",
        "bundle.js": "var a=1;" * 1000,
        "weird.xyz": "", "ok.py": "",
    })  # fmt: skip
    found = reasons(run(root))
    assert found == {
        "logo.png": ExcludeReason.BINARY,
        "data.txt": ExcludeReason.BINARY,
        "noise.txt": ExcludeReason.BINARY,
        "package-lock.json": ExcludeReason.GENERATED,
        "app.min.js": ExcludeReason.GENERATED,
        "api_pb2.py": ExcludeReason.GENERATED,
        "gen.go": ExcludeReason.GENERATED,
        "bundle.js": ExcludeReason.GENERATED,
        "weird.xyz": ExcludeReason.UNSUPPORTED,
    }


def test_large_files_are_excluded_at_the_exact_limit(make_repo):
    root = make_repo({"ok.py": "x" * 100, "big.py": "x" * 101})
    result = run(root, max_file_size=100)
    assert paths(result) == ["ok.py"]
    assert reasons(result)["big.py"] is ExcludeReason.TOO_LARGE


def test_include_and_exclude_patterns(make_repo):
    root = make_repo({"a.py": "", "b.js": "", "tests/c.py": "", "src/tests/d.py": ""})
    assert paths(run(root, include=["*.py"])) == ["a.py", "src/tests/d.py", "tests/c.py"]
    assert paths(run(root, include=["*.py"], exclude=["tests/**"])) == ["a.py", "src/tests/d.py"]
    assert paths(run(root, include=["./src"])) == ["src/tests/d.py"]
    assert paths(run(root, include=["src\\tests"])) == ["src/tests/d.py"]


def test_extension_settings(make_repo):
    root = make_repo({"a.py": "", "b.js": "", "c.foo": "hello"})
    assert paths(run(root, extensions=[".py"])) == ["a.py"]
    result = run(root, extra_extensions=[".foo"])
    assert paths(result) == ["a.py", "b.js", "c.foo"]
    assert result.files[2].language == "text"


def test_unicode_names_spaces_and_encodings(make_repo):
    root = make_repo({
        "src/größe 測試.py": "naïve = '✓'\n",
        "latin.py": "# caf\xe9\n".encode("latin-1"),
        "utf16.txt": "hello".encode("utf-16"),
        "bom.py": b"\xef\xbb\xbfx = 1\r\n",
    })  # fmt: skip
    # macOS may return names in another Unicode normal form, so compare the count.
    assert len(run(root).files) == 4
    options = ScanOptions()
    assert read_text(root, "latin.py", options)[0] == "# café\n"
    assert read_text(root, "utf16.txt", options)[0] == "hello"
    assert read_text(root, "bom.py", options)[0] == "x = 1\n"


def test_broken_utf16_is_binary(make_repo):
    result = run(make_repo({"a.txt": b"\xff\xfea"}))
    assert reasons(result)["a.txt"] is ExcludeReason.BINARY


def symlink(link: Path, target: Path) -> None:
    try:
        link.symlink_to(target, target_is_directory=target.is_dir())
    except (OSError, NotImplementedError):
        pytest.skip("symbolic links are not available")


def test_symbolic_links_are_not_followed(make_repo, tmp_path):
    outside = tmp_path / "outside"
    outside.mkdir()
    (outside / "private.py").write_text("x = 1")
    root = make_repo({"real.py": ""})
    symlink(root / "file.py", outside / "private.py")
    symlink(root / "folder", outside)
    symlink(root / "loop", root)
    result = run(root)
    assert paths(result) == ["real.py"]
    assert set(reasons(result).values()) == {ExcludeReason.SYMLINK}


def test_reading_refuses_paths_that_lead_outside(make_repo, tmp_path):
    outside = tmp_path / "outside"
    outside.mkdir()
    (outside / "a.py").write_text("x = 1")
    root = make_repo({"ok.py": ""})
    symlink(root / "folder", outside)
    for path in ("folder/a.py", "../outside/a.py"):
        with pytest.raises(Rejected) as caught:
            read_text(root, path, ScanOptions())
        assert caught.value.reason is ExcludeReason.SYMLINK


@pytest.mark.skipif(sys.platform == "win32", reason="POSIX permissions")
def test_unreadable_files_and_directories_are_reported(make_repo):
    if os.geteuid() == 0:
        pytest.skip("root can read everything")
    root = make_repo({"a.py": "", "locked.py": "", "closed/b.py": ""})
    (root / "locked.py").chmod(0)
    (root / "closed").chmod(0)
    try:
        result = run(root)
    finally:
        (root / "closed").chmod(0o755)
    assert paths(result) == ["a.py"]
    assert reasons(result) == {
        "locked.py": ExcludeReason.UNREADABLE,
        "closed/": ExcludeReason.UNREADABLE,
    }


def test_previous_exports_are_excluded(make_repo):
    root = make_repo({
        "old.md": "<!-- srcfold:context v1 -->\n# x",
        "old.json": '{\n  "schema": "srcfold.context/1",\n',
        "about.md": "The marker is `<!-- srcfold:context v1 -->`.",
    })  # fmt: skip
    result = run(root)
    assert paths(result) == ["about.md"]
    assert set(reasons(result).values()) == {ExcludeReason.SRCFOLD_OUTPUT}


def test_resolve_root_errors(tmp_path):
    with pytest.raises(SrcFoldError, match="not found"):
        resolve_root(tmp_path / "missing")
    file = tmp_path / "file"
    file.write_text("")
    with pytest.raises(SrcFoldError, match="Not a directory"):
        resolve_root(file)
