# Token counts

## The default estimate

Models split text into tokens with vocabularies of several megabytes. SrcFold's default estimate
needs none. It counts words, letters beyond the fifth of a word, groups of digits, punctuation,
line breaks and non-ASCII characters, and adds them up with fixed weights. The weights were fitted
to the `o200k_base` encoding on several hundred source files.

The table shows the error against `o200k_base` on 1,032 files between 500 bytes and 200 KB. The
last column is the common rule of thumb of four characters per token. This was measured once,
during the development of version 0.1.0. The Python, HTML and reST files come from Django, which
was not used for fitting. The other groups come from the same collections as the fitting data, so
some of their files may have been used for both.

| Files | Number | Median error | Middle 90% of errors | Mean absolute error | Characters / 4 |
|---|---:|---:|---:|---:|---:|
| Python | 200 | +5.2% | -4.0% to +13.6% | 6.2% | 21.0% |
| JavaScript | 200 | -0.9% | -7.6% to +13.8% | 6.0% | 9.1% |
| Text (reST) | 200 | +6.8% | +0.4% to +27.4% | 9.5% | 11.0% |
| HTML | 69 | +1.7% | -2.5% to +10.7% | 3.6% | 8.3% |
| C headers | 200 | +3.0% | -10.1% to +24.6% | 8.6% | 8.8% |
| JSON | 163 | -1.4% | -6.8% to +2.9% | 3.0% | 29.7% |

## Limits

- The estimate can be too low. If a model has a hard limit, set the budget 10 to 15% below it.
- Other models use other vocabularies. Counts for Claude, Gemini, Llama and others can differ
  noticeably from both the estimate and the exact tiktoken counts.
- Text in languages other than English, long random strings such as hashes, and unusual
  formatting have larger errors.
- The budget covers the document that SrcFold writes. Your own prompt, the system prompt and the
  answer need room as well.

SrcFold labels every estimated count as an estimate.

## Exact counts for OpenAI encodings

`--tokenizer o200k_base` and `--tokenizer cl100k_base` use the optional
[tiktoken](https://github.com/openai/tiktoken) package. Install it with the `tiktoken` extra, for
example with `python -m pip install ".[tiktoken]"` in a clone of this repository.

tiktoken downloads a vocabulary the first time it is used. SrcFold never does: it blocks the
download and explains what to do. Run this once while online:

```console
python -c "import tiktoken; tiktoken.get_encoding('o200k_base')"
```

By default tiktoken keeps the vocabulary in the temporary directory of the system. Set
`TIKTOKEN_CACHE_DIR` to a permanent directory to keep it.
