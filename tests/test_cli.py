from __future__ import annotations

import io
import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

from srcfold import __version__, ui
from srcfold.cli import main

SAMPLE = Path(__file__).parents[1] / "examples" / "sample-shop"


def test_version_and_help(capsys):
    for option in ("--version", "--help"):
        with pytest.raises(SystemExit) as caught:
            main([option])
        assert caught.value.code == 0
    output = capsys.readouterr().out
    assert __version__ in output
    assert "--budget" in output


def test_preview_reports_real_numbers_and_writes_nothing(auth_repo, capsys):
    before = sorted(auth_repo.rglob("*"))
    assert main([str(auth_repo), "--task", "Fix token expiration"]) == 0
    output = capsys.readouterr().out
    assert "Fix token expiration" in output
    assert "src/demo/auth/tokens.py" in output
    assert "Preview only" in output
    assert "\x1b[" not in output
    assert ["Files", "discovered", "9"] in [line.split() for line in output.splitlines()]
    assert sorted(auth_repo.rglob("*")) == before


def test_default_path_is_the_current_directory(auth_repo, capsys, monkeypatch):
    monkeypatch.chdir(auth_repo)
    assert main([]) == 0
    assert "general overview" in capsys.readouterr().out


def test_export_infers_json_and_does_not_include_itself(auth_repo, capsys):
    target = auth_repo / "context.json"
    for _ in range(2):  # The second run finds, ignores and replaces the first export.
        assert main([str(auth_repo), "--output", str(target)]) == 0
        data = json.loads(target.read_text(encoding="utf-8"))
        assert "context.json" not in [file["path"] for file in data["files"]]
    assert "Context exported to" in capsys.readouterr().out


def test_repeated_export_is_identical(auth_repo):
    target = auth_repo / "context.md"
    main([str(auth_repo), "-q", "-o", str(target)])
    main([str(auth_repo), "-q", "-o", str(target)])
    first = target.read_bytes()
    main([str(auth_repo), "-q", "-o", str(target)])
    assert target.read_bytes() == first


def test_explicit_format_wins_over_the_file_name(auth_repo, tmp_path):
    target = tmp_path / "context.json"
    assert main([str(auth_repo), "-q", "--format", "markdown", "-o", str(target)]) == 0
    assert target.read_text(encoding="utf-8").startswith("<!--")


def test_dry_run_writes_nothing(auth_repo, tmp_path, capsys):
    target = tmp_path / "context.md"
    assert main([str(auth_repo), "--dry-run", "-o", str(target)]) == 0
    assert "was not written" in capsys.readouterr().out
    assert not target.exists()


def test_existing_files_are_protected(auth_repo, tmp_path, capsys):
    target = tmp_path / "notes.md"
    target.write_text("my notes")
    assert main([str(auth_repo), "-o", str(target)]) == 1
    assert "--force" in capsys.readouterr().err
    assert target.read_text() == "my notes"
    assert main([str(auth_repo), "-q", "--force", "-o", str(target)]) == 0
    assert target.read_text(encoding="utf-8").startswith("<!--")


def test_explain(auth_repo, capsys):
    args = [str(auth_repo), "--task", "token expiration zebra", "--explain", "--budget", "430"]
    (auth_repo / ".env").write_text("SECRET_VALUE=1")
    assert main(args) == 0
    output = capsys.readouterr().out
    for part in ("Task keywords", "Not found", "zebra", "file name: token", "score",
                 "Scored files that were left out", "remaining budget too small",
                 "imported by src/demo/auth/tokens.py", "The budget limited the selection",
                 "Potentially sensitive"):  # fmt: skip
        assert part in output
    assert "SECRET_VALUE" not in output


def test_explain_when_the_budget_is_ample(auth_repo, capsys):
    assert main([str(auth_repo), "--task", "token", "--explain"]) == 0
    assert "did not limit the selection" in capsys.readouterr().out


def test_unmatched_task_falls_back_to_an_overview(auth_repo, capsys):
    assert main([str(auth_repo), "--task", "quantum chromodynamics"]) == 0
    output = capsys.readouterr().out
    assert "No file matches the task" in output
    assert "README.md" in output


def test_filters_and_analysis_options(auth_repo, capsys):
    args = [str(auth_repo), "--include", "*.py", "--exclude", "tests/**", "--max-file-size", "1KB",
            "--no-gitignore", "--no-dependencies", "--dependency-depth", "2", "--tokenizer",
            "estimate", "--no-config", "--budget", "8,000", "--no-color"]  # fmt: skip
    assert main(args) == 0
    output = capsys.readouterr().out
    assert "README.md" not in output
    assert "tests/test_tokens.py" not in output
    assert "8,000 estimated tokens" in output


def test_command_line_overrides_configuration(auth_repo, capsys):
    (auth_repo / ".srcfold.toml").write_text('[context]\nbudget = 5000\n[scan]\ninclude=["*.md"]\n')
    main([str(auth_repo)])
    output = capsys.readouterr().out
    assert "5,000" in output
    assert "main.py" not in output
    main([str(auth_repo), "--budget", "7000", "--include", "*.py"])
    output = capsys.readouterr().out
    assert "7,000" in output
    assert "main.py" in output


@pytest.mark.parametrize(
    "args",
    [["--budget", "0"], ["--budget", "many"], ["--format", "xml"], ["--max-file-size", "big"],
     ["--dependency-depth", "9"], ["--unknown"], ["--config", "x", "--no-config"]],
)  # fmt: skip
def test_misuse_exits_with_2(args, capsys):
    with pytest.raises(SystemExit) as caught:
        main([".", *args])
    assert caught.value.code == 2
    assert "error" in capsys.readouterr().err


def test_errors_are_short_messages(auth_repo, tmp_path, capsys):
    assert main([str(tmp_path / "missing")]) == 1
    assert "Directory not found" in capsys.readouterr().err
    assert main([str(auth_repo), "--budget", "5"]) == 1
    assert "too small" in capsys.readouterr().err
    (auth_repo / ".srcfold.toml").write_text("nonsense")
    assert main([str(auth_repo)]) == 2
    assert "Invalid TOML" in capsys.readouterr().err


def test_output_link_never_overwrites_target(auth_repo, tmp_path, capsys):
    target = tmp_path / "notes.md"
    target.write_text("notes")
    link = tmp_path / "export.md"
    try:
        link.symlink_to(target)
    except (OSError, NotImplementedError):
        pytest.skip("Symbolic links unavailable")
    assert main([str(auth_repo), "-o", str(link), "--force"]) == 2
    assert "symbolic link" in capsys.readouterr().err
    assert target.read_text() == "notes"
    assert link.is_symlink()


def test_unusable_output_paths_are_reported(auth_repo, capsys):
    for value, message in (("", "needs a file name"), ("~no-such-user-x/a.md", "Cannot resolve")):
        if value.startswith("~") and sys.platform == "win32":
            continue  # Windows guesses a home directory for any user name.
        assert main([str(auth_repo), "-o", value]) == 2
        assert message in capsys.readouterr().err


def test_undecodable_task_is_exported_as_valid_utf8(auth_repo, tmp_path):
    for name in ("context.md", "context.json"):
        target = tmp_path / name
        assert main([str(auth_repo), "-q", "--task", "token \udcff", "-o", str(target)]) == 0
        assert "token ?" in target.read_text(encoding="utf-8")


def test_disabled_secret_detection_is_announced(auth_repo, capsys):
    (auth_repo / ".srcfold.toml").write_text("[scan]\ndetect_secrets = false\n")
    assert main([str(auth_repo)]) == 0
    assert "Secret detection is off" in capsys.readouterr().out


def test_nothing_to_select(make_repo, tmp_path, capsys):
    root = make_repo({})
    assert main([str(root)]) == 0
    assert "contains no files" in capsys.readouterr().out
    target = tmp_path / "context.md"
    assert main([str(root), "-o", str(target)]) == 1
    assert "Nothing to export" in capsys.readouterr().err
    assert not target.exists()
    make_repo({"photo.png": b"\x89PNG"})
    main([str(root)])
    assert "No eligible files" in capsys.readouterr().out
    (root / "photo.png").unlink()
    make_repo({"big.py": "x = 1\n" * 3000})
    main([str(root), "--budget", "300"])
    assert "No file fits the budget" in capsys.readouterr().out


def test_long_selections_are_shortened(make_repo, capsys):
    main([str(make_repo({f"token_{n}.py": "token = 1\n" for n in range(40)})), "-t", "token"])
    assert "and 15 more" in capsys.readouterr().out


def test_interrupt(auth_repo, capsys, monkeypatch):
    def interrupt(*args, **kwargs):
        raise KeyboardInterrupt

    monkeypatch.setattr("srcfold.cli.build_context", interrupt)
    assert main([str(auth_repo)]) == 130
    assert "Interrupted" in capsys.readouterr().err


class Terminal(io.StringIO):
    def isatty(self) -> bool:
        return True


def test_progress_only_on_terminals(monkeypatch):
    monkeypatch.setenv("TERM", "xterm-256color")
    stream = Terminal()
    with ui.scan_progress(ui.make_console(stream)) as progress:
        assert progress is not None
        progress(50)
        progress(51)
    assert "Scanning repository" in stream.getvalue()
    with ui.scan_progress(ui.make_console(io.StringIO())) as progress:
        assert progress is None


def test_colors_can_be_disabled(monkeypatch):
    monkeypatch.setenv("TERM", "xterm-256color")
    for color, expected in ((True, True), (False, False)):
        stream = Terminal()
        ui.print_error(ui.make_console(stream, color=color), "x")
        assert ("\x1b[1;31m" in stream.getvalue()) is expected


def run_process(*args: str, **options: object) -> subprocess.CompletedProcess[bytes]:
    command = [sys.executable, "-m", "srcfold", *args]
    return subprocess.run(command, capture_output=True, check=False, **options)  # type: ignore[call-overload]


def test_document_on_stdout_is_separate_from_the_report(auth_repo):
    result = run_process(str(auth_repo), "--output", "-", "--format", "json")
    assert result.returncode == 0
    assert json.loads(result.stdout)["repository"]["name"] == "repo"
    assert b"Selected files" in result.stderr


def test_legacy_code_page_does_not_crash(make_repo):
    root = make_repo({"测试 token.py": "# 数据 token\n"})
    env = {**os.environ, "PYTHONIOENCODING": "cp1252", "PYTHONUTF8": "0"}
    result = run_process(str(root), "--task", "token", env=env)
    assert result.returncode == 0, result.stderr
    result = run_process(str(root), "-q", "--output", "-", env=env)
    assert "数据" in result.stdout.decode("utf-8")


def test_sample_repository_end_to_end(tmp_path):
    """Exercise the README's example on the bundled sample."""
    target = tmp_path / "context.md"
    task = "Fix authentication token expiration"
    result = run_process(str(SAMPLE), "--task", task, "--budget", "3000", "-o", str(target))
    assert result.returncode == 0, result.stderr
    document = target.read_text(encoding="utf-8")
    assert "### `src/shop/auth/tokens.py`" in document
    assert "avatars.py" not in document
