# How SrcFold works

```text
scan -> analyse -> rank -> select within the budget -> render -> check the real size
```

## Modules

| Module | Responsibility |
|---|---|
| `cli.py`, `ui.py` | Arguments, exit codes and terminal output |
| `pipeline.py` | Runs the stages and writes the output file |
| `config.py` | Settings and `.srcfold.toml` |
| `scanner.py`, `ignore.py`, `safety.py`, `languages.py` | Finding, excluding, reading and classifying files |
| `analysis.py`, `dependencies.py` | Symbols, imports and their resolution to files |
| `text.py`, `ranking.py` | Terms and relevance scores |
| `tokenizer.py`, `budget.py` | Token counts and the choice of files |
| `exporters.py` | Markdown and JSON documents |

Files are read one at a time. SrcFold keeps their statistics in memory, not their contents, and
reads the selected files again for the export, repeating every safety check.

## Ranking for a task

1. **Terms.** The task is split into words, including the parts of `camelCase` and `snake_case`
   names. Stop words and generic verbs such as "fix" are dropped. A small stemmer maps related
   forms together, so that "expiration" finds `expires`. A term also matches a word that starts
   with it, or that it starts with, at half weight: "authentication" finds `auth`.
2. **Text score.** Each term is scored with the BM25 formula in four places: file name (weight
   1.5), directories (0.75), names of functions, classes and headings (1.0), and contents (1.0).
   Rare terms count for more, repetitions saturate, and long files are normalised.
3. **File type.** Text scores are reduced for tests (0.7), documentation and configuration (0.6),
   unless the task mentions them.
4. **Relationships.** A file gains 35% of the text score of a file that imports it, divided by a
   factor that grows with its number of importers; or 15% of the score of a file it imports; or
   30% of the score of the module it is named after, for tests. Only the strongest one counts.

Without a task, or when nothing matches, files are ranked as an overview: README files, project
manifests, entry points, and modules that many others import.

Scores are plain sums. They order the files of one run and mean nothing on their own.

## Selection

Files scoring below 20% of the best file are left out. The first half of the budget is filled in
rank order. For the rest, SrcFold tries three greedy orders (by score, by score per square root of
cost, and by score per token) and keeps the best result. Files that do not fit are skipped, and
smaller ones are still considered.

The document also names up to ten relevant files that did not fit, if there is room for the list.
The finished document is counted as a whole. If it still exceeds the budget, SrcFold chooses again
with a tighter limit.

## Imports

| Language | Supported | Not supported |
|---|---|---|
| Python | `import` and `from ... import`, relative imports, `src` layouts, names re-exported by `__init__.py`. Files with syntax errors use a simpler pattern. | `importlib`, changes to `sys.path`, import hooks, star re-exports |
| JavaScript, TypeScript, Vue, Svelte | Relative paths in `import`, `export ... from`, `require()` and `import()` with a literal string, index files, `.js` specifiers for `.ts` files | Path aliases (`tsconfig.json` `paths`, bundlers), workspace packages, computed paths |
| Others | None: files are ranked by text only | All imports and includes |

Unresolved imports are ignored, not guessed. Nothing in a scanned repository is executed.

## Ignore rules

SrcFold reads `.gitignore` files at every level, those above the scanned directory inside the same
Git repository, and `.git/info/exclude`. Two differences from Git: the global ignore file
(`core.excludesFile`) is not read, and a tracked file that matches an ignore rule is left out.
