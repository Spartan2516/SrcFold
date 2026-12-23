# JSON output

`--format json` writes one UTF-8 object. The `schema` value changes when a field is removed or
changes its meaning. New fields may appear without a change, so readers should ignore unknown ones.

| Field | Type | Meaning |
|---|---|---|
| `schema` | string | `srcfold.context/1` |
| `generator` | object | `name` and `version` of the program |
| `repository.name` | string | Name of the scanned directory; the full path is not exported |
| `repository.files_discovered` | integer | Files seen, outside skipped directories |
| `repository.files_eligible` | integer | Files that passed all exclusion rules |
| `repository.languages` | object | Eligible files per language |
| `task` | string or null | The task as given |
| `task_terms` | array of strings | Search terms taken from the task |
| `budget.limit` | integer | Maximum size of this document in tokens |
| `budget.tokenizer` | string | `estimate`, `o200k_base` or `cl100k_base` |
| `budget.exact` | boolean | `false` if token counts are estimates |
| `statistics.original_tokens` | integer | Tokens in all eligible files |
| `statistics.selected_tokens` | integer | Tokens in the contents of selected files |
| `statistics.files_selected` | integer | Length of `files` |
| `files` | array | Selected files, most relevant first |
| `omitted` | array | Up to 10 relevant files that did not fit: `path`, `tokens`, `reason` |

Each entry of `files` has:

| Field | Type | Meaning |
|---|---|---|
| `path` | string | Path relative to the repository, with `/` separators |
| `language` | string | Such as `python`; also used as the Markdown code fence label |
| `kind` | string | `source`, `test`, `documentation` or `configuration` |
| `lines`, `tokens` | integer | Size of the contents |
| `score` | number | Relevance; comparable within this document only |
| `reasons` | array | Parts of the score: `signal`, `points`, `detail` |
| `imports` | array of strings | Local files it imports, whether selected or not |
| `content` | string | File contents, with line endings normalised to `\n` |

Control characters and undecodable bytes in paths are written as escapes such as `\x1b`.

JSON needs more tokens than Markdown for the same files, because of its field names and escapes.
At the same budget it therefore often contains fewer files.
