# Benchmarks

There are two evaluations. Their results are kept apart, because they mean different things.

| | Synthetic | Real commits |
|---|---|---|
| Report | [REPORT.md](REPORT.md) | [HELDOUT.md](HELDOUT.md) |
| Tasks | 14, in [tasks.toml](tasks.toml) | 40, in [heldout.toml](heldout.toml) |
| Repository | `examples/sample-shop`, written for this project | 8 public repositories |
| Expected files | labelled by hand | the files that the commit changed |
| Command | `python benchmarks/run.py` | `python benchmarks/heldout.py run DIRECTORY` |
| Network | none | clones missing repositories into `DIRECTORY` |

## Method

Both compare three ways to order files: counting the words of the task (the baseline), SrcFold
without imports, and SrcFold's default.

- **Recall@k** is the share of expected files among the first k files of the ranking.
- **Recall** within a budget is the share of expected files that were selected.
- **Tokens selected** are estimated tokens in the contents of the selected files. **Context
  reduction** compares them with all eligible files. The `srcfold` command counts the whole
  document instead, so it reports slightly less reduction.
- The baseline does not pay for headings and notes, while SrcFold's document does. This favours the
  baseline.
- **Time** covers a whole run, including reading the files. The baseline reuses SrcFold's scanner
  and reads each file twice, so its time is not that of an optimised search tool.

### How the real commits were chosen

`heldout.py collect` took the newest five commits of each repository that satisfy these rules,
starting from the state of 23 December 2026:

- not a merge, and a subject line of at least four words
- no word that indicates upkeep, such as "bump", "release", "lint" or "typo"
- two to eight changed files that existed before and have a supported type, not counting history
  files and lock files, with at least one source file among them

The task is the subject line without the number of the pull request. The rules were written before
the first run, and neither the tasks nor the ranking was changed after it. One flaw was seen too
late and left in place: `PRE_RELEASE_CHANGELOG.md` in axios is not recognised as a history file, so
it counts as an expected file in all five axios tasks. This lowers the recall of every method.

## Reading the results

- **SrcFold puts relevant files nearer the top**, in both sets and at every k.
- **On real repositories, much is missed within a budget.** Many expected files are large, and files
  are included whole. `HELDOUT.md` counts the expected files that are larger than each budget. No
  method can select those.
- **Import analysis is a mixed blessing.** It finds files that do not mention the task's words, but
  also promotes neighbours of matching files, which can displace a better match. On the real commits
  it helps at 8,000 tokens and hurts at 16,000. On the synthetic tasks it lowers recall@10.
- **The baseline finds more when there is room for almost everything.** It has no relevance
  threshold. With 6,000 tokens on the synthetic shop it takes over 21 files on average, against 12
  to 13. That raises recall, at the cost of many more irrelevant tokens.
- **No method understands meaning.** "People are signed out of the storefront while they are still
  active" shares few words with the code for sessions and token lifetimes, and all methods do badly.

The reports show every task, and mark those on which SrcFold did worse than a simpler method.

## Review of the synthetic tasks

The expected files were reviewed again before the release. They are reasonable, but a second person
could disagree on some:

- `avatar-upload` expects `user_repository.py`, which stores the path of an avatar. Supporting WebP
  needs only `avatars.py`.
- `payment-processing` leaves out `refunds.py`, `retry.py` and the payment tests, which also help to
  understand payments.
- `query-performance` leaves out `order_repository.py`.

They were **not** changed, since adjusting labels after seeing results would make the numbers
meaningless.

### Results before and after the release review

The project was renamed and reviewed after the first benchmark run. All recall, token and reduction
values of the 14 tasks are identical before and after. Only the times differ:

| Method | Recall@3 | Recall@5 | Recall@10 | Time, first run | Time, now |
|---|---:|---:|---:|---:|---:|
| Keyword count | 33.0% | 53.7% | 81.8% | 24 ms | 22 ms |
| SrcFold, text only | 56.5% | 74.5% | 89.5% | 27 ms | 24 ms |
| SrcFold, with imports | 59.2% | 76.9% | 87.7% | 30 ms | 27 ms |

## Limits

- The synthetic repository is small and was written for SrcFold by the author of the ranking. Its
  labels are a single judgement.
- Its scoring weights were chosen before the first run and not adjusted to the results. One scoring
  rule changed after the first run, because the output showed a test file credited twice for the
  same module. That moved some averages of the default method up by up to 2.4 points.
- The files that a commit changed are not all the files needed to understand it, and some are
  incidental. A subject line often names the changed function, which is easier than a bug report, or
  says very little, which is harder.
- Forty commits from eight libraries, mostly Python and JavaScript, do not represent all software.
  Small differences are noise.
- Recall measures whether the right files are found, not whether an AI assistant then gives a better
  answer.
