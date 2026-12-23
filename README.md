# SrcFold

**Less context. More relevance.**

SrcFold selects the source files that matter for a development task and fits them into a
configurable AI context budget. Everything runs locally, without API keys, external models or cloud
dependencies.

[![CI](https://github.com/Spartan2516/SrcFold/actions/workflows/ci.yml/badge.svg)](https://github.com/Spartan2516/SrcFold/actions/workflows/ci.yml)
![Python 3.11+](https://img.shields.io/badge/python-3.11%2B-3776ab)
[![License: MIT](https://img.shields.io/badge/license-MIT-green)](LICENSE)

![SrcFold selects nine files for an authentication task and exports them](docs/demo.gif)

The output above is real. It comes from the synthetic shop in
[`examples/sample-shop`](examples/sample-shop): 71 files and 11,245 estimated tokens become nine
files in a document of 2,917 tokens. A [still picture](docs/demo.svg) is available too.

## Why SrcFold exists

AI assistants read a limited amount of text, and every irrelevant file costs tokens and attention.
With a large repository you either choose files by hand, and forget the one that matters, or paste
everything and hope that it fits.

SrcFold makes a first choice for you. You describe the task in plain words. It ranks the files,
follows their imports, and writes one Markdown or JSON document that stays within your budget and
works with any assistant. It also shows why each file was chosen, so that you can correct it.

## Quick start

With Python 3.11 or newer:

```console
git clone https://github.com/Spartan2516/SrcFold.git
cd SrcFold
python -m pip install .
```

Then, in any repository:

```console
srcfold . --task "Fix authentication token expiration"
srcfold . --task "Fix authentication token expiration" --output context.md
```

The first command shows a preview and writes nothing. The second one writes the document.

## Installation

SrcFold is not on PyPI yet. Install it from a clone, as above, or keep it apart from other packages
with [pipx](https://pipx.pypa.io/):

```console
pipx install .
```

If the shell does not find `srcfold` afterwards, use `python -m srcfold`. For exact token counts
with two OpenAI encodings, install the optional extra with `python -m pip install ".[tiktoken]"`.

## Core features

- **Task-aware ranking.** Files are scored by names, identifiers and contents with BM25, a
  well-understood search formula.
- **Dependency-aware.** Imports in Python, JavaScript and TypeScript, and the names of tests, bring
  in related files that do not mention the task.
- **A firm budget.** The finished document, including its formatting, never exceeds the limit
  according to the chosen way of counting tokens.
- **Explainable.** `--explain` shows every part of every score, and why files were left out.
- **Private.** There is no network access. Files that usually hold secrets are left out by default.
- **Reproducible.** The same files and options give the same bytes.

## Usage examples

```console
srcfold . --task "Optimize database queries" --budget 8000
srcfold . --task "Understand payment processing" --explain
srcfold . --format json --output context.json
srcfold . --task "Add refunds" --include "src/**" --exclude "*.snap"
srcfold . --task "Add refunds" --output - | pbcopy
```

Without `--task`, SrcFold gives an overview of the most important files. `--output -` writes the
document to standard output and the report to standard error, for use in pipes (`pbcopy` is the
macOS clipboard).

`--explain` shows the reasons for each choice:

![The start of the output of srcfold with --explain](docs/explain.svg)

The [`examples/output`](examples/output) directory has complete exports as
[Markdown](examples/output/context.md) and [JSON](examples/output/context.json). The JSON format is
described in [docs/json-schema.md](docs/json-schema.md).

### Command line

```text
srcfold [PATH] [OPTIONS]
```

| Option | Meaning | Default |
|---|---|---|
| `-t`, `--task TEXT` | What you want to do | general overview |
| `-b`, `--budget TOKENS` | Maximum size of the document | 16000 |
| `--tokenizer NAME` | `estimate`, `o200k_base` or `cl100k_base` | `estimate` |
| `-o`, `--output FILE` | Write to `FILE`; `-` means standard output | preview only |
| `-f`, `--format FORMAT` | `markdown` or `json` | from the name of `FILE`, else `markdown` |
| `--force` | Overwrite any existing `FILE` | only earlier exports |
| `--dry-run` | Report, but write nothing | |
| `--explain` | Show why files were selected or left out | |
| `-q`, `--quiet` | Print errors only | |
| `--no-color` | Disable colors; the `NO_COLOR` variable works too | |
| `-i`, `--include GLOB` | Only consider matching files; repeatable | all |
| `-e`, `--exclude GLOB` | Leave out matching files; repeatable | none |
| `--max-file-size SIZE` | Skip larger files, such as `200KB` | 512KB |
| `--no-gitignore` | Do not apply Git ignore rules | |
| `--no-dependencies` | Ignore imports | |
| `--dependency-depth N` | How many imports to follow, 1 to 5 | 1 |
| `--config FILE`, `--no-config` | Use another configuration file, or none | `PATH/.srcfold.toml` |
| `--version`, `--help` | | |

Patterns use `.gitignore` syntax: `*.py` matches at any depth, `tests/**` only at the top. Quote
them, so that the shell does not expand them.

The exit code is 0 for success, 1 for failures such as a missing directory, and 2 for invalid
options or configuration.

## Configuration

Put a `.srcfold.toml` in the root of the repository to change the defaults:

```toml
[context]
budget = 12000

[scan]
exclude = ["*.snap", "fixtures/**"]
max_file_size = "256KB"

[dependencies]
depth = 2
```

[`examples/srcfold.toml`](examples/srcfold.toml) lists every option. Command line arguments replace
the values in the file; for example, `--exclude` replaces the whole `exclude` list. Misspelled
options are reported as errors.

## How it works

1. **Terms.** "Fix authentication token expiration" becomes *authentication*, *token* and
   *expiration*. `camelCase` and `snake_case` names are split, and related forms match: `expires`
   for *expiration*, and `auth` for *authentication* at half weight.
2. **Text score.** Each term counts in the file name, directories, names of functions and classes,
   and contents. Rare terms count for more, repeating a term has little effect, and long files get
   no advantage.
3. **Relationships.** A file inherits part of the score of files that import it, that it imports,
   or that it tests.
4. **Selection.** The best files fill half of the budget. The rest goes to the combination of files
   with the most relevance for its cost. Files that do not fit are skipped, and smaller ones are
   still considered.

Scores order the files of one run. They are not probabilities.

By default, token counts are **estimates**. Against OpenAI's `o200k_base` encoding, the mean error
was 3 to 10% depending on the kind of file. Other models count differently, so leave a margin below
a hard limit. See [docs/token-estimation.md](docs/token-estimation.md).

## Architecture

```mermaid
flowchart LR
    A[Scan<br/>ignore and safety rules] --> B[Analyse<br/>words, symbols, imports]
    B --> C[Rank<br/>BM25 and relationships]
    C --> D[Select<br/>within the budget]
    D --> E[Render<br/>Markdown or JSON]
    E --> F{Within budget?}
    F -- no --> D
    F -- yes --> G[Preview or write]
```

Files are read one at a time, and only their statistics stay in memory. The selected files are read
again for the export, and every safety check is repeated.
[docs/how-it-works.md](docs/how-it-works.md) describes the modules, the weights and the supported
imports.

## Benchmark results

Recall is the share of the expected files that were found. "Keyword count" orders files by how often
they contain the words of the task. Synthetic and real results are kept apart.

**Real commits.** 40 commits from Flask, Requests, HTTPX, Click, Express, axios, Got and Cobra,
chosen by fixed rules. The task is the subject line of the commit, the expected files are those that
it changed, and the state before it is searched.

| Method | Recall@3 | Recall@5 | Recall@10 | Median time |
|---|---:|---:|---:|---:|
| Keyword count | 29.5% | 44.7% | 53.0% | 293 ms |
| SrcFold, text only | 46.0% | 56.0% | 71.4% | 284 ms |
| SrcFold, with imports | 46.6% | 59.0% | 73.0% | 290 ms |

| Budget | Method | Recall | Files selected | Tokens selected | Context reduction |
|---:|---|---:|---:|---:|---:|
| 8,000 | Keyword count | 14.2% | 4.4 | 7,566 | 97.1% |
| 8,000 | SrcFold, text only | 24.3% | 8.0 | 7,033 | 97.3% |
| 8,000 | SrcFold, with imports | 26.4% | 9.0 | 6,837 | 97.3% |
| 16,000 | Keyword count | 23.0% | 5.2 | 15,174 | 94.1% |
| 16,000 | SrcFold, text only | 40.8% | 11.7 | 14,660 | 94.3% |
| 16,000 | SrcFold, with imports | 37.5% | 13.4 | 14,124 | 94.5% |

**Synthetic sample.** 14 tasks on the small sample shop, with files labelled by hand.

| Method | Recall@3 | Recall@5 | Recall@10 | Median time |
|---|---:|---:|---:|---:|
| Keyword count | 33.0% | 53.7% | 81.8% | 22 ms |
| SrcFold, text only | 56.5% | 74.5% | 89.5% | 24 ms |
| SrcFold, with imports | 59.2% | 76.9% | 87.7% | 27 ms |

| Budget | Method | Recall | Files selected | Tokens selected | Context reduction |
|---:|---|---:|---:|---:|---:|
| 2,500 | Keyword count | 81.5% | 10.9 | 2,466 | 78.1% |
| 2,500 | SrcFold, text only | 80.4% | 7.5 | 1,583 | 85.9% |
| 2,500 | SrcFold, with imports | 83.6% | 7.2 | 1,502 | 86.6% |
| 6,000 | Keyword count | 95.7% | 21.6 | 4,535 | 59.7% |
| 6,000 | SrcFold, text only | 91.2% | 10.5 | 2,324 | 79.3% |
| 6,000 | SrcFold, with imports | 93.6% | 12.6 | 2,850 | 74.7% |

What the numbers say:

- SrcFold places relevant files higher than keyword counting in both sets.
- **On real repositories, much is still missed.** At 16,000 tokens, the default selection contained
  37.5% of the changed files. Files are included whole, and 19 of the 117 expected files were
  larger than that budget on their own.
- Following imports is not always a gain. On the real commits it lowered recall at 16,000 tokens
  from 40.8% to 37.5%. If neighbours of matching files crowd out better matches, try
  `--no-dependencies` or a larger budget.
- On the synthetic shop with 6,000 tokens, plain keyword counting found slightly *more* of the
  expected files, because it takes almost everything that mentions a word.

Context reduction only says how much was left out, not whether the right files remain. The
[method and its limits](benchmarks/README.md), the [report on real commits](benchmarks/HELDOUT.md)
and the [synthetic report](benchmarks/REPORT.md) list every task, including those on which SrcFold
did worse.

## Privacy and limitations

SrcFold has no network code and never executes code from the scanned repository. The scanner skips
symbolic links, including a linked `.srcfold.toml`. It can read `.gitignore` files in parent
directories of the same Git repository. You can also name an external settings file with `--config`.
Exports go to the file you name. SrcFold refuses to overwrite a symbolic link, even with `--force`.

Left out by default, even if `--include` matches them:

- `.env` files, private keys, certificates, credential files and similar, by name
- files that contain a private key or a recognisable AWS, GitHub, Slack, Stripe or Google key
- everything Git ignores, dependency and build directories, lock files, generated and binary files
- earlier SrcFold exports

> [!WARNING]
> Use `--no-config` when scanning an unfamiliar repository. Its `.srcfold.toml` can disable
> secret detection.
>
> These rules cannot find every secret. A password in ordinary source code will be exported if its
> file is selected. Review a document before you send it to a service you do not control.

Known limitations:

- Ranking compares words, not meaning. A task that says "sign out" does not find code that only
  says "session". Use words that occur in the code. English works best.
- Files are included whole or not at all. A file larger than the budget cannot be selected.
- Imports are followed for Python and for relative paths in JavaScript and TypeScript. Path aliases
  and other languages are ranked by text only.
- Directories named `dist`, `build` or `coverage` are always skipped, even if they hold source code.
- The global Git ignore file is not read.
- Files are analysed on every run, without a cache. Django, with about 4,300 eligible files,
  took about 7 seconds and 86 MB of memory on an Apple silicon Mac.

## Development

```console
python -m pip install -e . --group dev
pytest --cov
ruff check .
mypy
```

The package has two dependencies: [Rich](https://github.com/Textualize/rich) (MIT) and
[pathspec](https://github.com/cpburnz/python-pathspec) (MPL 2.0). CI is set up for Linux, macOS and
Windows with Python 3.11 to 3.14.

## Contributing

Bug reports, ideas and pull requests are welcome. [CONTRIBUTING.md](CONTRIBUTING.md) explains the
set-up and the guidelines. Reports of [wrongly selected
files](https://github.com/Spartan2516/SrcFold/issues/new/choose) are especially useful. Please
report vulnerabilities as described in [SECURITY.md](SECURITY.md).

## License

[MIT](LICENSE). Copyright (c) 2026 Yash Patel.
