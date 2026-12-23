"""Compare ranking methods on the synthetic sample repository and write REPORT.md.

Run from any directory with SrcFold installed::

    python benchmarks/run.py
"""

from __future__ import annotations

import platform
import statistics
import time
import tomllib
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, replace
from pathlib import Path

from srcfold import __version__
from srcfold.config import Settings
from srcfold.dependencies import build_graph
from srcfold.models import ContextPackage, DependencyGraph, SourceFile
from srcfold.pipeline import build_context
from srcfold.ranking import rank_for_task
from srcfold.scanner import ScanOptions, read_text, scan
from srcfold.text import STOP_WORDS, parse_query
from srcfold.tokenizer import EstimateCounter

HERE = Path(__file__).parent
SAMPLE = HERE.parent / "examples" / "sample-shop"
LIMITS = (3, 5, 10)
BUDGETS = (2500, 6000)
REPEATS = 5
KEYWORD, TEXT, GRAPH = "Keyword count", "SrcFold, text only", "SrcFold, with imports"
METHODS = (KEYWORD, TEXT, GRAPH)


@dataclass(frozen=True)
class Task:
    id: str
    text: str
    expected: frozenset[str]


@dataclass(frozen=True)
class Outcome:
    ranking: list[str]
    selected: dict[int, list[str]]
    """Selected files for each budget."""
    tokens: dict[int, int]
    seconds: float


def load_tasks() -> list[Task]:
    data = tomllib.loads((HERE / "tasks.toml").read_text(encoding="utf-8"))
    tasks = [Task(t["id"], t["task"], frozenset(t["expected"])) for t in data["tasks"]]
    for task in tasks:
        for path in task.expected:
            if not (SAMPLE / path).is_file():
                raise SystemExit(f"{task.id}: expected file does not exist: {path}")
    return tasks


def keyword_ranking(root: Path, task: str) -> tuple[list[str], dict[str, int]]:
    """The baseline: count case-insensitive occurrences of the task's words, like grep."""
    scanned = scan(root, ScanOptions(), parse_query(None), EstimateCounter().count)
    words = {word for word in task.lower().split() if word not in STOP_WORDS}
    scores = {}
    for file in scanned.files:
        text = read_text(root, file.path, ScanOptions())[0].lower()
        scores[file.path] = sum((file.path.lower() + "\n" + text).count(word) for word in words)
    ranking = sorted((p for p in scores if scores[p]), key=lambda p: (-scores[p], p))
    return ranking, {file.path: file.tokens for file in scanned.files}


def fill(ranking: Sequence[str], tokens: dict[str, int], budget: int) -> tuple[list[str], int]:
    selected, used = [], 0
    for path in ranking:
        if used + tokens[path] <= budget:
            selected.append(path)
            used += tokens[path]
    return selected, used


def run_keyword(root: Path, task: Task, budgets: Sequence[int], repeats: int) -> Outcome:
    seconds = timed(lambda: fill(*keyword_ranking(root, task.text), budgets[-1]), repeats)
    ranking, tokens = keyword_ranking(root, task.text)
    selections = {budget: fill(ranking, tokens, budget) for budget in budgets}
    return Outcome(
        ranking=ranking,
        selected={budget: paths for budget, (paths, _) in selections.items()},
        tokens={budget: used for budget, (_, used) in selections.items()},
        seconds=seconds,
    )


def run_srcfold(
    root: Path, task: Task, budgets: Sequence[int], repeats: int, *, dependencies: bool
) -> Outcome:
    def run(budget: int) -> ContextPackage:
        settings = replace(Settings(), budget=budget, dependencies=dependencies)
        return build_context(root, task.text, settings)

    seconds = timed(lambda: run(budgets[-1]), repeats)
    packages = {budget: run(budget) for budget in budgets}
    chosen = {budget: package.selection.selected for budget, package in packages.items()}
    files = packages[budgets[0]].scan.files
    return Outcome(
        ranking=full_ranking(task.text, files, dependencies=dependencies),
        selected={budget: [item.path for item in items] for budget, items in chosen.items()},
        tokens={budget: sum(i.file.tokens for i in items) for budget, items in chosen.items()},
        seconds=seconds,
    )


def run_method(
    method: str, root: Path, task: Task, budgets: Sequence[int], repeats: int
) -> Outcome:
    if method == KEYWORD:
        return run_keyword(root, task, budgets, repeats)
    return run_srcfold(root, task, budgets, repeats, dependencies=method == GRAPH)


def full_ranking(task: str, files: Sequence[SourceFile], *, dependencies: bool) -> list[str]:
    graph = build_graph(files) if dependencies else DependencyGraph()
    ranked = rank_for_task(files, parse_query(task), graph)
    return [item.path for item in ranked if item.score > 0]


def timed(action: Callable[[], object], repeats: int) -> float:
    samples = []
    for _ in range(repeats):
        start = time.perf_counter()
        action()
        samples.append(time.perf_counter() - start)
    return statistics.median(samples)


def recall(found: Sequence[str], task: Task) -> float:
    return len(task.expected.intersection(found)) / len(task.expected)


def quality_tables(
    tasks: Sequence[Task],
    results: Mapping[str, Mapping[str, Outcome]],
    originals: Mapping[str, int],
    budgets: Sequence[int],
) -> list[str]:
    """Average results. ``originals`` has the size of each task's repository in tokens."""
    lines = [
        "## Ranking quality, averaged over all tasks",
        "",
        "| Method | " + " | ".join(f"Recall@{k}" for k in LIMITS) + " | Median time |",
        "|---|" + "---:|" * (len(LIMITS) + 1),
    ]
    for method in METHODS:
        outcomes = [(task, results[method][task.id]) for task in tasks]
        cells = [
            f"{statistics.mean(recall(o.ranking[:k], t) for t, o in outcomes):.1%}" for k in LIMITS
        ]
        cells.append(f"{statistics.median(o.seconds for _, o in outcomes) * 1000:.0f} ms")
        lines.append(f"| {method} | " + " | ".join(cells) + " |")
    lines += [
        "",
        "## Selection within a budget, averaged over all tasks",
        "",
        "| Budget | Method | Recall | Files selected | Tokens selected | Context reduction |",
        "|---:|---|---:|---:|---:|---:|",
    ]
    for budget in budgets:
        for method in METHODS:
            outcomes = [(task, results[method][task.id]) for task in tasks]
            tokens = statistics.mean(o.tokens[budget] for _, o in outcomes)
            saved = statistics.mean(1 - o.tokens[budget] / originals[t.id] for t, o in outcomes)
            cells = [
                f"{statistics.mean(recall(o.selected[budget], t) for t, o in outcomes):.1%}",
                f"{statistics.mean(len(o.selected[budget]) for _, o in outcomes):.1f}",
                f"{tokens:,.0f}",
                f"{saved:.1%}",
            ]
            lines.append(f"| {budget:,} | {method} | " + " | ".join(cells) + " |")
    return lines


def report(tasks: list[Task], results: dict[str, dict[str, Outcome]], original: int) -> str:
    lines = [
        "# Benchmark report",
        "",
        "Generated by `python benchmarks/run.py`. Do not edit by hand.",
        "",
        f"- SrcFold {__version__}, Python {platform.python_version()}, "
        f"{platform.system()} {platform.machine()}",
        f"- Repository: `examples/sample-shop`, **synthetic**, {original:,} estimated tokens",
        f"- Tasks: {len(tasks)}, with expected files labelled by hand in `tasks.toml`",
        f"- Budgets: {' and '.join(f'{budget:,}' for budget in BUDGETS)} estimated tokens. "
        "SrcFold counts its whole document; the baseline counts file contents only, which "
        "favours the baseline.",
        "",
        "## Methods",
        "",
        f"- **{KEYWORD}**: files ordered by how often they contain the words of the task, then "
        "taken in order while they fit the budget.",
        f"- **{TEXT}**: SrcFold without import analysis. Test files still gain from the module "
        "they are named after.",
        f"- **{GRAPH}**: SrcFold's default.",
        "",
        *quality_tables(tasks, results, {task.id: original for task in tasks}, BUDGETS),
    ]
    lines += [
        "",
        "Recall@k is the share of expected files among the first k files of a ranking. Timing "
        "covers a whole run, including reading the files, and varies between computers; all "
        "other numbers are reproducible.",
        "",
        "## Expected files found, per task",
        "",
        "Top 5 of the ranking / selection at "
        + " / selection at ".join(f"{budget:,}" for budget in BUDGETS)
        + ".",
        "",
        "| Task | Expected | " + " | ".join(METHODS) + " |",
        "|---|---:|" + "---:|" * len(METHODS),
    ]
    for task in tasks:
        cells = [
            " / ".join(
                str(len(task.expected.intersection(paths)))
                for paths in (o.ranking[:5], *o.selected.values())
            )
            for o in (results[method][task.id] for method in METHODS)
        ]
        lines.append(f"| {task.text} | {len(task.expected)} | " + " | ".join(cells) + " |")
    lines += ["", "## Where the more advanced method does worse", ""]
    for better, worse in ((KEYWORD, GRAPH), (TEXT, GRAPH)):
        lines += [f"### {worse} against {better.lower().replace('srcfold', 'SrcFold')}", ""]
        found = False
        for task in tasks:
            first, second = results[better][task.id], results[worse][task.id]
            for label, a, b in (
                ("top 5", first.ranking[:5], second.ranking[:5]),
                *(
                    (f"{budget:,} tokens", first.selected[budget], second.selected[budget])
                    for budget in BUDGETS
                ),
            ):
                if recall(b, task) < recall(a, task):
                    found = True
                    missed = sorted(task.expected.intersection(a).difference(b))
                    names = ", ".join(f"`{path}`" for path in missed)
                    lines.append(f"- *{task.text}* ({label}): misses {names}")
        lines += [] if found else ["- No task."]
        lines.append("")
    lines += ["See `benchmarks/README.md` for the interpretation and the limits of this benchmark."]
    return "\n".join(lines) + "\n"


def main() -> None:
    tasks = load_tasks()
    results = {
        method: {task.id: run_method(method, SAMPLE, task, BUDGETS, REPEATS) for task in tasks}
        for method in METHODS
    }
    original = build_context(SAMPLE).scan.total_tokens
    text = report(tasks, results, original)
    (HERE / "REPORT.md").write_text(text, encoding="utf-8", newline="\n")
    print(text)


if __name__ == "__main__":
    main()
