# Changelog

The format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/), and versions follow
[Semantic Versioning](https://semver.org/).

## [Unreleased]

## [0.1.0]

First public version.

### Added

- Repository scanner with Git ignore rules and exclusion of sensitive, generated and binary files.
- Task-aware ranking with BM25, identifiers, paths, tests and imports.
- Import analysis for Python, and for relative JavaScript and TypeScript imports.
- Selection within a token budget, with an offline estimate or a local tiktoken vocabulary.
- Markdown and JSON export, `--explain`, and `.srcfold.toml`.
- Benchmarks on a synthetic repository and on real commits of public repositories.
