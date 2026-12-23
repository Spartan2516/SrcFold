"""Evaluate SrcFold on real commits of public repositories and write HELDOUT.md.

The tasks are the subject lines of commits, and the expected files are those that the commit
changed. ``collect`` chose the commits by fixed rules, once. ``run`` checks out the state before
each commit and compares the ranking methods of ``run.py`` on it. Usage::

    python benchmarks/heldout.py run DIRECTORY

DIRECTORY holds clones of the repositories. Missing ones are cloned, which needs the network.
"""

from __future__ import annotations

import argparse
import json
import os
import platform
import re
import statistics
import subprocess
import tempfile
import tomllib
from collections.abc import Sequence
from concurrent.futures import ProcessPoolExecutor
from dataclasses import dataclass
from pathlib import Path, PurePosixPath

from run import GRAPH, KEYWORD, METHODS, Outcome, Task, quality_tables, recall, run_method

from srcfold import __version__
from srcfold.languages import classify, detect_language
from srcfold.models import FileKind
from srcfold.pipeline import build_context
from srcfold.safety import is_generated_name

HERE = Path(__file__).parent
TASKS = HERE / "heldout.toml"
BUDGETS = (8000, 16000)
PER_REPOSITORY = 5
WORKERS = 4

# Commits about the project's upkeep say nothing about its code.
UPKEEP = re.compile(
    r"\b(?:bump|release|version|changelog|lint|typos?|format(?:ting)?|merge|revert|deps|"
    r"dependenc(?:y|ies)|pre-commit|ci|workflows?|pin|update (?:requirements|dev))\b",
    re.IGNORECASE,
)
HISTORY_FILES = re.compile(r"(?:changes|changelog|history|news|releases?)\b", re.IGNORECASE)


@dataclass(frozen=True)
class RealTask:
    repository: str
    commit: str
    task: Task


@dataclass(frozen=True)
class Evaluation:
    tokens: int
    files: int
    expected_sizes: tuple[int, ...]
    """Tokens of each expected file that is eligible."""
    outcomes: dict[str, Outcome]


def git(repository: Path, *args: str, **environment: str) -> str:
    result = subprocess.run(
        ["git", "-C", str(repository), *args],
        capture_output=True, check=True, encoding="utf-8", env={**os.environ, **environment},
    )  # fmt: skip
    return result.stdout


# --- Choosing tasks ---------------------------------------------------------------------


def collect(directory: Path, repositories: Sequence[str]) -> None:
    """Write heldout.toml with the newest suitable commits of each repository."""
    lines = [
        "# Held-out tasks from public repositories. Chosen by `heldout.py collect`, not by hand.",
        "# See benchmarks/README.md for the rules. Do not edit or replace single tasks.",
        "",
    ]
    for name in repositories:
        clone = directory / name.partition("/")[2]
        found = 0
        for line in git(clone, "log", "--no-merges", "--format=%H %s", "-n", "3000").splitlines():
            commit, _, subject = line.partition(" ")
            subject = re.sub(r"\s*\(#\d+\)", "", subject).strip()
            expected = suitable_files(clone, commit, subject)
            if expected:
                lines += [
                    "[[tasks]]",
                    f'repository = "{name}"',
                    f'commit = "{commit}"',
                    f"task = {json.dumps(subject)}",
                    f"expected = {json.dumps(expected)}",
                    "",
                ]
                found += 1
            if found == PER_REPOSITORY:
                break
    TASKS.write_text("\n".join(lines), encoding="utf-8", newline="\n")


def suitable_files(clone: Path, commit: str, subject: str) -> list[str]:
    """Return the expected files of a commit, or nothing if it makes no fair task."""
    if len(subject.split()) < 4 or UPKEEP.search(subject):
        return []
    changes = git(clone, "diff-tree", "-r", "--no-commit-id", "--name-status", commit).splitlines()
    # Added files do not exist yet in the state that is searched.
    existing = [path for status, _, path in (c.partition("\t") for c in changes) if status != "A"]
    expected = []
    source = False
    for path in existing:
        name = PurePosixPath(path).name
        language = detect_language(path)
        if language is None or HISTORY_FILES.match(name) or is_generated_name(name):
            continue
        expected.append(path)
        source = source or classify(path, language) is FileKind.SOURCE
    return sorted(expected) if source and 2 <= len(expected) <= 8 else []


# --- Running ----------------------------------------------------------------------------


def load_tasks() -> list[RealTask]:
    data = tomllib.loads(TASKS.read_text(encoding="utf-8"))
    return [
        RealTask(
            t["repository"], t["commit"], Task(t["commit"], t["task"], frozenset(t["expected"]))
        )
        for t in data["tasks"]
    ]


def ensure_clone(directory: Path, repository: str) -> Path:
    clone = directory / repository.partition("/")[2]
    if not clone.exists():
        url = f"https://github.com/{repository}.git"
        subprocess.run(["git", "clone", "--quiet", url, str(clone)], check=True)
    return clone


def evaluate(clone: Path, item: RealTask) -> Evaluation:
    """Check out the parent of a commit into a temporary directory and run every method."""
    with tempfile.TemporaryDirectory() as name:
        root = Path(name).resolve() / clone.name
        root.mkdir()
        index = str(Path(name) / "index")
        git(clone, "read-tree", f"{item.commit}^", GIT_INDEX_FILE=index)
        git(clone, "checkout-index", "-a", f"--prefix={root}/", GIT_INDEX_FILE=index)
        scanned = build_context(root).scan
        outcomes = {m: run_method(m, root, item.task, BUDGETS, 1) for m in METHODS}
    sizes = tuple(file.tokens for file in scanned.files if file.path in item.task.expected)
    return Evaluation(scanned.total_tokens, len(scanned.files), sizes, outcomes)


def report(items: Sequence[RealTask], evaluations: Sequence[Evaluation]) -> str:
    tasks = [item.task for item in items]
    originals = {i.task.id: e.tokens for i, e in zip(items, evaluations, strict=True)}
    results = {
        method: {i.task.id: e.outcomes[method] for i, e in zip(items, evaluations, strict=True)}
        for method in METHODS
    }
    sizes = [size for evaluation in evaluations for size in evaluation.expected_sizes]
    too_large = " and ".join(
        f"{sum(size > budget for size in sizes)} at {budget:,}" for budget in BUDGETS
    )
    repositories = list(dict.fromkeys(item.repository for item in items))
    lines = [
        "# Held-out report",
        "",
        "Generated by `python benchmarks/heldout.py run DIRECTORY`. Do not edit by hand.",
        "",
        f"- SrcFold {__version__}, Python {platform.python_version()}, "
        f"{platform.system()} {platform.machine()}",
        f"- Tasks: {len(tasks)} **real commits** from {len(repositories)} public repositories, "
        "chosen by fixed rules (`heldout.toml`)",
        f"- Expected files: those that the commit changed, "
        f"{statistics.mean(len(task.expected) for task in tasks):.1f} per task on average",
        f"- Repository size: {min(originals.values()):,} to {max(originals.values()):,} "
        "estimated tokens",
        f"- Budgets: {' and '.join(f'{budget:,}' for budget in BUDGETS)} estimated tokens",
        f"- Expected files that are larger than the whole budget, so that no method can select "
        f"them: {too_large}, of {sum(len(task.expected) for task in tasks)}",
        "- Times are single runs, with several tasks running at once. Compare them with each "
        "other only.",
        "",
        *quality_tables(tasks, results, originals, BUDGETS),
        "",
        "## Per repository",
        "",
        "Recall@10, and recall of the selection at " + f"{BUDGETS[-1]:,} tokens.",
        "",
        "| Repository | Files | Tokens | " + " | ".join(METHODS) + " |",
        "|---|---:|---:|" + "---:|" * len(METHODS),
    ]
    for repository in repositories:
        rows = [
            (i, e) for i, e in zip(items, evaluations, strict=True) if i.repository == repository
        ]
        cells = []
        for method in METHODS:
            top = statistics.mean(recall(e.outcomes[method].ranking[:10], i.task) for i, e in rows)
            chosen = statistics.mean(
                recall(e.outcomes[method].selected[BUDGETS[-1]], i.task) for i, e in rows
            )
            cells.append(f"{top:.0%} / {chosen:.0%}")
        files = statistics.median(e.files for _, e in rows)
        size = statistics.median(e.tokens for _, e in rows)
        lines.append(f"| {repository} | {files:,.0f} | {size:,.0f} | " + " | ".join(cells) + " |")
    lines += [
        "",
        "## Per task",
        "",
        "Expected files found in the top 10 / in the selection at "
        + " / at ".join(f"{budget:,}" for budget in BUDGETS)
        + " tokens. A ▼ marks tasks on which SrcFold's default found fewer files than the "
        "keyword count in at least one of the three.",
        "",
        "| Repository and commit | Task | Expected | " + " | ".join(METHODS) + " |",
        "|---|---|---:|" + "---:|" * len(METHODS),
    ]
    for item, evaluation in zip(items, evaluations, strict=True):
        outcomes = evaluation.outcomes
        found = {
            method: [
                len(item.task.expected.intersection(paths))
                for paths in (outcomes[method].ranking[:10], *outcomes[method].selected.values())
            ]
            for method in METHODS
        }
        worse = any(a < b for a, b in zip(found[GRAPH], found[KEYWORD], strict=True))
        cells = [" / ".join(map(str, found[method])) for method in METHODS]
        link = f"https://github.com/{item.repository}/commit/{item.commit}"
        name = item.repository.partition("/")[2]
        text = re.sub(r"([\\`*_<>\[\]|])", r"\\\1", item.task.text)
        lines.append(
            f"| [{name} {item.commit[:7]}]({link}) | {text}{' ▼' if worse else ''} | "
            f"{len(item.task.expected)} | " + " | ".join(cells) + " |"
        )
    lines += ["", "See `benchmarks/README.md` for the method and its limits."]
    return "\n".join(lines) + "\n"


def main() -> None:
    parser = argparse.ArgumentParser(description="Held-out evaluation on real commits")
    parser.add_argument("command", choices=("run", "collect"))
    parser.add_argument("directory", type=Path, help="holds the clones")
    parser.add_argument("repositories", nargs="*", help="for collect, such as pallets/flask")
    args = parser.parse_args()
    if args.command == "collect":
        for repository in args.repositories:
            ensure_clone(args.directory, repository)
        collect(args.directory, args.repositories)
        return
    items = load_tasks()
    clones = {name: ensure_clone(args.directory, name) for name in {i.repository for i in items}}
    with ProcessPoolExecutor(WORKERS) as pool:
        evaluations = list(pool.map(evaluate, [clones[i.repository] for i in items], items))
    text = report(items, evaluations)
    (HERE / "HELDOUT.md").write_text(text, encoding="utf-8", newline="\n")
    print(text)


if __name__ == "__main__":
    main()
